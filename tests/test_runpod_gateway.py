import asyncio
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException


SCRIPT = Path(__file__).parents[1] / 'scripts' / 'runpod_gateway.py'
KEY = 'inference-key-that-is-long-enough'


def gateway(monkeypatch):
    monkeypatch.setenv('RUNPOD_POD_ID', 'pod_test_123')
    monkeypatch.setenv('RUNPOD_API_KEY', 'control-key')
    monkeypatch.setenv('MCCODE_INFERENCE_KEY', KEY)
    spec = importlib.util.spec_from_file_location('runpod_gateway_' + uuid4().hex, SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Response:
    is_success = True
    content = b'{"data":[{"id":"model"}]}'
    headers = {'content-type':'application/json'}
    status_code = 200

    def json(self):
        return {'data': [{'id': 'model'}]}

    def raise_for_status(self):
        return None


class ReadyClient:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, *args, **kwargs):
        return Response()


def auth():
    return {'Authorization': 'Bearer ' + KEY}


def test_inference_rejects_unauthenticated_request(monkeypatch):
    gw = gateway(monkeypatch)
    with TestClient(gw.app) as client:
        response = client.get('/v1/models')
    assert response.status_code == 401
    assert response.json()['detail'] == 'Invalid inference key'


def test_lease_preserves_pod_identity_and_cannot_extend_deadline(monkeypatch):
    gw = gateway(monkeypatch)
    now = {'monotonic': 100.0, 'wall': 1_000.0}
    monkeypatch.setattr(gw.time, 'monotonic', lambda: now['monotonic'])
    monkeypatch.setattr(gw.time, 'time', lambda: now['wall'])
    monkeypatch.setattr(gw.httpx, 'AsyncClient', lambda **kwargs: ReadyClient())
    gw.deadline = 500.0
    gw.lease_until = 400.0
    with TestClient(gw.app) as client:
        first = client.post('/mccode/lease', headers=auth(), json={'deadline': 1100}).json()
        second = client.post('/mccode/lease', headers=auth(), json={'deadline': 1300}).json()
    assert first['watchdog'] is True
    assert first['pod_id'] == 'pod_test_123'
    assert first['gateway_sha256'] == gw.GATEWAY_SHA256
    assert first['deadline'] == second['deadline'] == 1100.0
    assert gw.deadline == 200.0


def test_expired_lease_cannot_be_revived(monkeypatch):
    gw = gateway(monkeypatch)
    monkeypatch.setattr(gw.time, 'monotonic', lambda: 100.0)
    gw.deadline = 500.0
    gw.lease_until = 100.0

    class Request:
        headers = {'authorization': 'Bearer ' + KEY}

        async def json(self):
            return {'deadline': 150}

    with pytest.raises(HTTPException) as exc:
        asyncio.run(gw.lease(Request()))
    assert exc.value.status_code == 409
    assert exc.value.detail == 'Lease expired; shutdown pending'


def test_only_supported_inference_routes_are_admitted(monkeypatch):
    gw = gateway(monkeypatch)
    with TestClient(gw.app) as client:
        response = client.post('/v1/files/delete', headers=auth())
    assert response.status_code == 404
    assert response.json()['detail'] == 'Unsupported inference route'


class ProxyClient:
    def __init__(self, body=b'', content_type='application/json', error=None):
        self.body=body
        self.content_type=content_type
        self.error=error

    def build_request(self, method, url, **kwargs):
        return httpx.Request(method,url,**kwargs)

    async def send(self, request, stream=False):
        if self.error:raise self.error
        return httpx.Response(200,headers={'content-type':self.content_type},content=self.body,request=request)

    async def aclose(self):return None


def test_inference_returns_retryable_503_when_model_api_is_not_listening(monkeypatch):
    gw=gateway(monkeypatch)
    now={'monotonic':100.0,'wall':1000.0}
    monkeypatch.setattr(gw.time,'monotonic',lambda:now['monotonic'])
    monkeypatch.setattr(gw.time,'time',lambda:now['wall'])
    gw.deadline=500.0
    gw.lease_until=150.0
    monkeypatch.setattr(gw.httpx,'AsyncClient',lambda **kwargs:ProxyClient(error=httpx.ConnectError('backend unavailable')))
    with TestClient(gw.app) as client:
        for _ in range(3):
            response=client.post('/v1/chat/completions',headers=auth(),json={'model':'model','messages':[]})
            now['monotonic']+=10.0
    assert response.status_code==503
    assert response.json()['detail']=='Model API is not ready; retry shortly.'
    assert gw.lease_until==150.0
    assert gw.last_inference_at==0.0


def test_authenticated_inference_refreshes_lease_and_reports_activity(monkeypatch):
    gw=gateway(monkeypatch)
    now={'monotonic':100.0,'wall':1000.0}
    monkeypatch.setattr(gw.time,'monotonic',lambda:now['monotonic'])
    monkeypatch.setattr(gw.time,'time',lambda:now['wall'])
    gw.deadline=500.0
    gw.lease_until=400.0
    monkeypatch.setattr(gw.httpx,'AsyncClient',lambda **kwargs:ProxyClient(b'{"data":[]}'))
    with TestClient(gw.app) as client:
        response=client.post('/v1/chat/completions',headers=auth(),json={'model':'model','messages':[]})
        now['monotonic']=110.0
        lease_response=client.post('/mccode/lease',headers=auth(),json={'deadline':1200.0})
    assert response.status_code==200
    assert gw.lease_until==200.0
    assert lease_response.json()['last_inference_at']==1000.0
    assert lease_response.json()['active_requests']==0


def test_gateway_model_listing_does_not_hold_an_inference_lease(monkeypatch):
    gw=gateway(monkeypatch)
    gw.lease_until=gw.time.monotonic()+100.0
    original_lease=gw.lease_until
    gw.last_inference_at=123.0

    class ActiveClient(ReadyClient):
        async def get(self, *args, **kwargs):
            assert gw.active_inferences==0
            return Response()

    monkeypatch.setattr(gw.httpx,'AsyncClient',lambda **kwargs:ActiveClient())
    with TestClient(gw.app) as client:
        response=client.get('/v1/models',headers=auth())
        assert response.status_code==200
    assert gw.active_inferences==0
    assert gw.lease_until==original_lease
    assert gw.last_inference_at==123.0


def test_inference_after_expired_lease_is_rejected_but_model_listing_stays_available(monkeypatch):
    gw=gateway(monkeypatch)
    gw.lease_until=gw.time.monotonic()+100.0
    class Client(ReadyClient):
        def build_request(self, method,url,**kwargs):return httpx.Request(method,url,**kwargs)
        async def send(self,request,stream=False):return httpx.Response(200,json={'data':[]},request=request)
        async def aclose(self):return None
    monkeypatch.setattr(gw.httpx,'AsyncClient',lambda **kwargs:Client())
    with TestClient(gw.app) as client:
        models=client.get('/v1/models',headers=auth())
        gw.lease_until=gw.time.monotonic()
        completion=client.post('/v1/chat/completions',headers=auth(),json={'model':'model','messages':[]})
    assert models.status_code==200
    assert completion.status_code==503


def test_nonstream_tool_response_uses_openai_tool_calls_finish_reason(monkeypatch):
    gw=gateway(monkeypatch)
    body={'choices':[{'message':{'role':'assistant','tool_calls':[{'id':'call_1','type':'function','function':{'name':'probe','arguments':'{}'}}]},'finish_reason':'stop'}]}
    monkeypatch.setattr(gw.httpx,'AsyncClient',lambda **kwargs:ProxyClient(json.dumps(body).encode()))
    with TestClient(gw.app) as client:
        response=client.post('/v1/chat/completions',headers=auth(),json={'model':'model','messages':[]})
    assert response.status_code==200
    assert response.json()['choices'][0]['finish_reason']=='tool_calls'
    assert response.json()['choices'][0]['message']['tool_calls'][0]['function']['name']=='probe'


def test_stream_tool_response_uses_openai_tool_calls_finish_reason(monkeypatch):
    gw=gateway(monkeypatch)
    events=[
        {'choices':[{'index':0,'delta':{'tool_calls':[{'index':0,'id':'call_1','type':'function','function':{'name':'probe','arguments':'{}'}}]}}]},
        {'choices':[{'index':0,'delta':{},'finish_reason':'stop'}]},
    ]
    body=(''.join('data: '+json.dumps(event)+'\n\n' for event in events)+'data: [DONE]\n\n').encode()
    monkeypatch.setattr(gw.httpx,'AsyncClient',lambda **kwargs:ProxyClient(body,'text/event-stream'))
    with TestClient(gw.app) as client:
        response=client.post('/v1/chat/completions',headers=auth(),json={'model':'model','messages':[],'stream':True})
    assert response.status_code==200
    chunks=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: {')]
    assert chunks[0]['choices'][0]['delta']['tool_calls'][0]['function']['name']=='probe'
    assert chunks[-1]['choices'][0]['finish_reason']=='tool_calls'
    assert response.text.rstrip().endswith('data: [DONE]')


def test_lease_reports_not_ready_when_backend_probe_fails(monkeypatch):
    gw = gateway(monkeypatch)

    class FailedClient(ReadyClient):
        async def get(self, *args, **kwargs):
            raise httpx.ConnectError('backend unavailable')

    monkeypatch.setattr(gw.httpx, 'AsyncClient', lambda **kwargs: FailedClient())
    with TestClient(gw.app) as client:
        response = client.post('/mccode/lease', headers=auth(), json={'deadline': gw.time.time() + 60})
    assert response.status_code == 200
    assert response.json()['ready'] is False


def test_supervisor_stops_pod_after_lost_lease(monkeypatch):
    gw = gateway(monkeypatch)
    monkeypatch.setattr(gw.time, 'monotonic', lambda: 100.0)
    gw.deadline = 200.0
    gw.lease_until = 100.0
    stopped = []

    async def stop():
        stopped.append(True)

    async def end_loop(seconds):
        raise asyncio.CancelledError()

    gw.stop_pod = stop
    monkeypatch.setattr(gw.asyncio, 'sleep', end_loop)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(gw.supervise())
    assert stopped == [True]
    assert gw.stopping is True


def test_supervisor_allows_active_inference_past_lost_lease(monkeypatch):
    gw = gateway(monkeypatch)
    monkeypatch.setattr(gw.time, 'monotonic', lambda: 150.0)
    gw.deadline = 500.0
    gw.lease_until = 100.0
    gw.active_inferences = 1
    stopped = []

    async def stop():
        stopped.append(True)

    async def end_loop(seconds):
        raise asyncio.CancelledError()

    gw.stop_pod = stop
    monkeypatch.setattr(gw.asyncio, 'sleep', end_loop)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(gw.supervise())
    assert stopped == []
    assert gw.stopping is False


def test_supervisor_still_stops_active_inference_at_hard_deadline(monkeypatch):
    gw = gateway(monkeypatch)
    monkeypatch.setattr(gw.time, 'monotonic', lambda: 200.0)
    gw.deadline = 200.0
    gw.lease_until = 400.0
    gw.active_inferences = 1
    stopped = []

    async def stop():
        stopped.append(True)

    async def end_loop(seconds):
        raise asyncio.CancelledError()

    gw.stop_pod = stop
    monkeypatch.setattr(gw.asyncio, 'sleep', end_loop)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(gw.supervise())
    assert stopped == [True]
    assert gw.stopping is True


def test_completed_long_inference_renews_only_bounded_lease(monkeypatch):
    gw = gateway(monkeypatch)
    now = {'monotonic': 100.0, 'wall': 1_000.0}
    monkeypatch.setattr(gw.time, 'monotonic', lambda: now['monotonic'])
    monkeypatch.setattr(gw.time, 'time', lambda: now['wall'])
    gw.deadline = 500.0
    gw.lease_until = 190.0

    class LongClient(ProxyClient):
        async def send(self, request, stream=False):
            now['monotonic'] = 250.0
            now['wall'] = 1_150.0
            return await super().send(request, stream)

    monkeypatch.setattr(gw.httpx, 'AsyncClient', lambda **kwargs: LongClient(b'{"data":[]}'))
    with TestClient(gw.app) as client:
        response = client.post('/v1/chat/completions', headers=auth(),json={'model':'model','messages':[]})
    assert response.status_code == 200
    assert gw.active_inferences == 0
    assert gw.lease_until == 340.0
    assert gw.lease_until <= gw.deadline


def test_stop_pod_uses_only_runpod_stop_action(monkeypatch):
    gw = gateway(monkeypatch)
    calls = []

    class ControlClient(ReadyClient):
        async def get(self, url, **kwargs):
            calls.append(('GET', url, kwargs))
            status = 'EXITED' if any(method == 'POST' for method, *_ in calls) else 'RUNNING'
            return type('Status', (), {'json': lambda self: {'status': status},
                                       'raise_for_status': lambda self: None})()

        async def post(self, url, **kwargs):
            calls.append(('POST', url, kwargs))
            return Response()

    monkeypatch.setattr(gw.httpx, 'AsyncClient', lambda **kwargs: ControlClient())
    assert asyncio.run(gw.stop_pod()) is True
    assert calls == [
        ('GET', 'https://api.runpod.io/v2/pods/pod_test_123', {'headers': {'Authorization': 'Bearer control-key'}}),
        ('POST', 'https://api.runpod.io/v2/pods/pod_test_123/action',
         {'headers': {'Authorization': 'Bearer control-key'}, 'json': {'action': 'stop'}}),
        ('GET', 'https://api.runpod.io/v2/pods/pod_test_123', {'headers': {'Authorization': 'Bearer control-key'}}),
    ]
