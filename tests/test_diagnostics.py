import asyncio
import json
import ssl

import httpx

from mccode import agent, store
from mccode import diagnostics


def configured(tmp_path):
    return store.DEFAULT | {
        'workspace': str(tmp_path),
        'providers': [{'id': 'test', 'base_url': 'https://example.test/v1', 'api_key': 'test-key'}],
        'profiles': [{'id': 'main', 'provider': 'test', 'model': 'test-model'}],
        'default_profile': 'main',
    }


def test_diagnostic_record_has_only_connection_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'DATA', tmp_path / 'data')
    diagnostics.log_model_request(
        request_id='abc', provider='provider', profile='profile', model='model',
        endpoint='https://example.test/v1/chat/completions', payload_bytes=22,
        message_count=1, tool_count=0, attempt=1, duration_ms=3.2,
        status=200, outcome='success', streamed=False,
    )
    row = json.loads((tmp_path / 'data' / 'logs' / 'model-requests.jsonl').read_text('utf-8'))
    assert row['endpoint_host'] == 'example.test'
    assert 'endpoint' not in row
    assert row['outcome'] == 'success' and row['utc'].endswith('Z')
    assert diagnostics.request_metrics({'x': 'y'}, [], [{'type': 'function'}])['tool_count'] == 1


def test_tls_retry_uses_an_isolated_client_and_logs_safe_chain(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'DATA', tmp_path / 'data')
    real = httpx.AsyncClient
    clients = []
    calls = {'count': 0}

    def respond(request):
        calls['count'] += 1
        if calls['count'] == 1:
            raise ssl.SSLError(1, 'bad record mac')
        return httpx.Response(200, json={'choices': [{'message': {'role': 'assistant', 'content': 'recovered'}}]})

    def make(**kwargs):
        client = real(transport=httpx.MockTransport(respond), **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(agent.httpx, 'AsyncClient', make)

    async def work():
        message, _ = await agent.completion(configured(tmp_path), 'main', [{'role': 'user', 'content': 'secret prompt'}])
        assert message['content'] == 'recovered'

    asyncio.run(work())
    assert len(clients) == 2 and all(client.is_closed for client in clients)
    rows = [json.loads(line) for line in (tmp_path / 'data' / 'logs' / 'model-requests.jsonl').read_text('utf-8').splitlines()]
    assert [row['outcome'] for row in rows] == ['started', 'retry', 'started', 'success']
    assert rows[1]['reason'] == 'tls_transport_error' and rows[1]['fresh_client_next'] is True
    assert any(name.endswith('.SSLError') for name in rows[1]['exception_chain'])
    assert 'secret prompt' not in json.dumps(rows)


def test_stream_failure_after_visible_text_does_not_duplicate_output(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path/'data')
    real=httpx.AsyncClient
    requests=[]
    class BrokenStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Partial reply"}}]}\n\n'
            raise ssl.SSLError(1,'bad record mac')
    def respond(request):
        requests.append(request)
        return httpx.Response(200,headers={'content-type':'text/event-stream'},stream=BrokenStream())
    monkeypatch.setattr(agent.httpx,'AsyncClient',lambda **kw:real(transport=httpx.MockTransport(respond),**kw))
    chunks=[]
    async def work():
        async def delta(text):chunks.append(text)
        try:await agent.completion(configured(tmp_path),'main',[{'role':'user','content':'test'}],on_delta=delta)
        except RuntimeError as exc:assert 'not retried' in str(exc)
        else:raise AssertionError('Broken stream must fail')
    asyncio.run(work())
    assert len(requests)==1 and chunks==['Partial reply']
    rows=[json.loads(line) for line in (tmp_path/'data/logs/model-requests.jsonl').read_text('utf-8').splitlines()]
    assert rows[-1]['reason']=='transport_after_stream_output'
