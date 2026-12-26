import asyncio
import base64
import json
import zlib

import pytest

from mccode import runpod_control as rc


def configured(**overrides):
    return rc.DEFAULTS | {
        'pod_id': 'pod_123',
        'api_key': 'control-key',
        'inference_key': 'gateway-key',
        'hf_token': 'hf-test-token',
        'watchdog_installed': True,
    } | overrides


def controller(tmp_path, monkeypatch, **overrides):
    value = configured(**overrides)
    monkeypatch.setattr(rc, 'settings', lambda cfg=None: value)
    async def allow_hf_access(_value):return None
    monkeypatch.setattr(rc, 'preflight_huggingface_access', allow_hf_access)
    c = rc.RunPodController()
    c.path = tmp_path / 'runpod-session.json'
    c.replacement_path = tmp_path / 'runpod-replacement-intent.json'
    async def catalog():
        return {'gpus':[{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','memory':96}]}
    c.gpu_catalog = catalog
    return c


def test_tick_never_auto_starts_an_unowned_pod(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    calls = []

    async def api(*args):
        calls.append(args)

    c.api = api
    asyncio.run(c.tick())
    assert calls == []
    assert c.session is None


def test_start_automatically_installs_gateway_before_paid_start(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch, watchdog_installed=False)
    calls = []

    async def api(*args):
        calls.append(args[0])
        if args[0] == 'GET':
            return {'status': 'EXITED', 'cost': .1, 'gpu': {'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}}
        return {'status': 'STARTING'}

    async def details(*args):
        return {'id': 'pod_123', 'imageName': rc.VLLM_IMAGE}

    async def install(*args):
        calls.append('INSTALL_AND_VERIFY')
        return {'id': 'pod_123', 'imageName': rc.VLLM_IMAGE}

    c.api = api
    c.pod_details = details
    c.install_pod_service = install
    monkeypatch.setattr(rc, 'pod_template_has_watchdog', lambda pod: False)
    async def work():
        status=await c.start()
        await c.start_task
        return status

    status = asyncio.run(work())
    assert calls == ['GET', 'INSTALL_AND_VERIFY', 'POST']
    assert status['session'] is True
    assert c.session['ready_once'] is False


def test_paid_start_preflight_uses_catalog_vram_not_system_ram():
    with pytest.raises(ValueError, match='gated repository.*62.2 GB'):
        rc.preflight_model_resources(
            rc.DEFAULTS | {'hf_token': ''},
            {'gpu': {'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}},
            {'gpus':[{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','memory':50}]},
        )
    rc.preflight_model_resources(
        rc.DEFAULTS | {'hf_token':'hf-test-token'},
        {'gpu': {'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}},
        {'gpus':[{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','memory':96}]},
    )


def test_replacement_candidates_require_live_community_96gb_locations_under_cap():
    rows={'gpus':[
        {'id':'too-small','memory':80,'community':True,'price':{'community':.5},
         'dataCenters':[{'id':'US-NC-1','availability':'HIGH'}]},
        {'id':'too-expensive','memory':96,'community':True,'price':{'community':1.70},
         'dataCenters':[{'id':'US-NC-1','availability':'HIGH'}]},
        {'id':'secure-only','memory':96,'community':False,'price':{'community':1.00},
         'dataCenters':[{'id':'US-NC-1','availability':'HIGH'}]},
        {'id':'no-live-location','memory':96,'community':True,'price':{'community':1.00},
         'dataCenters':None},
        {'id':'malformed-community','memory':96,'community':'false','price':{'community':1.00},
         'dataCenters':[{'id':'US-NC-1','availability':'HIGH'}]},
        {'id':'malformed-vram','memory':float('nan'),'community':True,'price':{'community':1.00},
         'dataCenters':[{'id':'US-NC-1','availability':'HIGH'}]},
        {'id':'listed-low','memory':96,'community':True,'price':{'community':1.69},
         'dataCenters':[{'id':'US-NE-1','availability':'LOW'}]},
        {'id':'listed-high','memory':96,'community':True,'price':{'community':1.60},
         'dataCenters':[{'id':'US-PA-1','availability':'HIGH'}]},
    ]}
    assert rc.replacement_candidates(rows,1.69)==[
        ('listed-high','US-PA-1',1.60),('listed-low','US-NE-1',1.69)]


def replacement_pod(**overrides):
    return {'id':'replacement_123','name':'unique-mccode-name','status':'PROVISIONING',
            'cost':1.69,'cloud':'COMMUNITY','image':rc.VLLM_IMAGE,
            # RunPod reports host RAM here; the selected catalog GPU carries VRAM.
            'gpu':{'id':'gpu-96','count':1,'memory':227}} | overrides


def test_replacement_placement_uses_authoritative_price_and_catalog_vram():
    assert rc.validate_replacement_pod(
        replacement_pod(),pod_id='replacement_123',pod_name='unique-mccode-name',
        gpu_id='gpu-96',gpu_memory_gb=96,hourly_cap=1.69)==1.69


@pytest.mark.parametrize('changes,expected',[('cost','authoritative hourly cost'),
    ('cloud','Community tier'),('gpu','GPU type'),('name','unique replacement intent')])
def test_replacement_placement_rejects_unverified_identity_or_spend(changes,expected):
    values={'cost':2.49,'cloud':'SECURE','gpu':{'id':'wrong-gpu','count':1,'memory':227},
            'name':'different-pod'}
    with pytest.raises(ValueError,match=expected):
        rc.validate_replacement_pod(
            replacement_pod(**{changes:values[changes]}),pod_id='replacement_123',
            pod_name='unique-mccode-name',gpu_id='gpu-96',gpu_memory_gb=96,hourly_cap=1.69)


def test_billing_snapshot_reports_provider_totals_and_caches(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    calls=[]
    class Response:
        def raise_for_status(self):pass
        def json(self):
            return {'metadata':{'recordCount':2,'query':{'startTime':'start','endTime':'end'},
                                'totals':{'totalAmount':.75,'gpuAmount':.7,'cpuAmount':0,'diskAmount':.05}},
                    'records':[{'startTime':'2026-10-30T20:00:00Z','endTime':'2026-10-30T21:00:00Z',
                                'totalAmount':.01,'gpuAmount':.01,'diskAmount':0},
                               {'startTime':'2026-10-30T21:00:00Z','endTime':'2026-10-30T22:00:00Z',
                                'totalAmount':.065445,'gpuAmount':.064288,'diskAmount':.001157}]}
    class Client:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,url,headers,params):
            calls.append((url,headers,params));return Response()
    monkeypatch.setattr(rc.httpx,'AsyncClient',Client)
    async def work():
        first=await c.refresh_billing(force=True)
        second=await c.refresh_billing()
        return first,second
    first,second=asyncio.run(work())
    assert first==second
    assert first=={'window':'last_24_hours','currency':'USD','total_usd':.75,'gpu_usd':.7,
                   'cpu_usd':0,'disk_usd':.05,'record_count':2,'start_time':'start','end_time':'end'}
    assert calls[0][2]=={'podId':'pod_123','bucketSize':'hour','lastN':24}
    assert len(calls)==1
    assert c.status()['billing_24h']==first
    assert c.status()['billing_latest']=={'start_time':'2026-10-30T21:00:00Z','end_time':'2026-10-30T22:00:00Z',
                                          'total_usd':.065445,'gpu_usd':.064288,'disk_usd':.001157}


def test_billing_failure_is_visible_without_blocking_server_controls(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    class Client:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,*args,**kwargs):raise rc.httpx.ConnectError('billing offline')
    monkeypatch.setattr(rc.httpx,'AsyncClient',Client)
    asyncio.run(c.refresh_billing(force=True))
    assert c.billing_snapshot is None
    assert 'billing offline' in c.status()['billing_error']
    assert c.session is None


def _verified_pod_config(monkeypatch, entrypoint):
    synthetic=configured()
    monkeypatch.setattr(rc,'settings',lambda cfg=None: synthetic)
    monkeypatch.delenv('HF_TOKEN',raising=False)
    monkeypatch.delenv('HUGGING_FACE_HUB_TOKEN',raising=False)
    files={name:(rc.ROOT/'scripts'/name).read_text('utf-8') for name in ('runpod_start.sh','runpod_gateway.py','runpod_resolve_pod_id.py')}
    env={'MCCODE_BOOTSTRAP':base64.b64encode(zlib.compress(json.dumps(files,separators=(',',':')).encode(),9)).decode(),
         'MODEL_ID':synthetic['model'],'MCCODE_MAX_MODEL_LEN':str(synthetic['context_tokens']),
         'MCCODE_MAX_NUM_SEQS':'2','MCCODE_MAX_IMAGES':'4','MCCODE_TOOL_CALL_PARSER':'qwen3_json',
         'HF_TOKEN':synthetic['hf_token'],'RUNPOD_POD_ID':'pod_123'}
    cmd="python3 -c \"bootstrap reads MCCODE_BOOTSTRAP and runpod_start.sh\""
    return {'id':'pod_123','imageName':rc.VLLM_IMAGE,'entrypoint':entrypoint,'cmd':[cmd],
            'args':json.dumps({'entrypoint':entrypoint,'cmd':[cmd]}),'env':env,'ports':['8000/http']}


def test_pod_watchdog_verification_requires_shell_entrypoint(monkeypatch):
    correct=_verified_pod_config(monkeypatch,['/bin/bash','-lc'])
    wrong=_verified_pod_config(monkeypatch,None)
    assert rc.pod_template_has_watchdog(correct)
    assert not rc.pod_template_has_watchdog(wrong)


def test_session_hard_deadline_can_be_unlimited_or_set_to_eight_hours():
    assert rc.validate({'max_minutes':0})['max_minutes']==0
    assert rc.validate({'max_minutes':480})['max_minutes']==480
    assert rc.validate({'max_minutes':60})['max_minutes']==60
    assert rc.session_deadline(rc.validate({'max_minutes':0}),1000) is None
    assert rc.session_deadline(rc.validate({'max_minutes':480}),1000)==1000+480*60
    with pytest.raises(ValueError,match=r'max_minutes must be 0 \(unlimited\) or between 5 and 5256000'):
        rc.validate({'max_minutes':4})
    with pytest.raises(ValueError,match=r'max_minutes must be 0 \(unlimited\) or between 5 and 5256000'):
        rc.validate({'max_minutes':-1})
    assert rc.validate({'max_hourly_usd':0.99})['max_hourly_usd']==0.99
    assert rc.validate({'max_hourly_usd':1.50})['max_hourly_usd']==1.50
    assert rc.validate({'max_hourly_usd':2.49})['max_hourly_usd']==2.49
    with pytest.raises(ValueError,match='max_hourly_usd must be between 0.01 and 2.49'):
        rc.validate({'max_hourly_usd':2.50})


def test_pod_install_explicitly_overrides_vllm_entrypoint(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    original={'id':'pod_123','imageName':rc.VLLM_IMAGE,'env':{}}
    request={}

    class Response:
        is_error=False
        def json(self):return {'id':'pod_123'}

    class Client:
        def __init__(self,**kwargs):assert kwargs['timeout']==rc.RUNPOD_CONFIG_TIMEOUT
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def patch(self,url,headers,json):
            assert url.endswith('/v2/pods/pod_123')
            request.update(json)
            return Response()

    monkeypatch.setattr(rc.httpx,'AsyncClient',Client)
    async def details(*args):
        cmd=request['cmd']
        return {'id':'pod_123','imageName':rc.VLLM_IMAGE,'entrypoint':request['entrypoint'],
                'cmd':cmd,'args':json.dumps({'entrypoint':request['entrypoint'],'cmd':cmd}),
                'ports':request['ports'],'env':request['env']}
    c.pod_details=details
    monkeypatch.setattr(rc,'save_config',lambda value:None)
    updated=asyncio.run(c.install_pod_service(rc.settings(),original))
    assert request['entrypoint']==['/bin/bash','-lc']
    assert 'MCCODE_BOOTSTRAP' in request['cmd'][0]
    assert request['ports']==['8000/http']
    assert rc.pod_template_has_watchdog(updated)


def test_huggingface_preflight_blocks_unaccepted_model_before_paid_start(monkeypatch):
    class Response:
        status_code = 401
        headers = {'X-Error-Code': 'GatedRepo'}

    class Client:
        def __init__(self, **kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self, *args):pass
        async def head(self, url, headers):
            assert url.endswith('/resolve/main/config.json')
            assert headers['Authorization']=='Bearer hf-test-token'
            return Response()

    monkeypatch.setattr(rc.httpx, 'AsyncClient', Client)
    with pytest.raises(ValueError, match='accept the repository access conditions'):
        asyncio.run(rc.preflight_huggingface_access(configured()))


def test_huggingface_preflight_accepts_access_without_following_model_redirect(monkeypatch):
    class Response:
        status_code = 302
        headers = {'Location': 'https://cdn-lfs.huggingface.co/signed-model-file'}

    class Client:
        def __init__(self, **kwargs):
            assert kwargs['follow_redirects'] is False
        async def __aenter__(self):return self
        async def __aexit__(self, *args):pass
        async def head(self, url, headers):return Response()

    monkeypatch.setattr(rc.httpx, 'AsyncClient', Client)
    asyncio.run(rc.preflight_huggingface_access(configured()))


def test_start_checks_huggingface_access_before_install_or_paid_start(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    calls=[]
    async def api(method, *args):
        calls.append(method)
        return {'status':'EXITED','cost':0.99,'gpu':{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}}
    async def reject_access(value):
        raise ValueError('Hugging Face gated access not accepted')
    c.api=api
    monkeypatch.setattr(rc, 'preflight_huggingface_access', reject_access)
    with pytest.raises(ValueError, match='not accepted'):
        asyncio.run(c.start())
    assert calls==['GET']
    assert c.session is None
    assert not c.path.exists()


def test_stopped_over_cap_pod_searches_replacements_without_starting_it(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch, max_hourly_usd=.25)
    calls=[]

    async def api(method, *args):
        calls.append(method)
        assert method == 'GET'
        return {'status': 'EXITED', 'cost': .26}

    async def no_placement(_):return None,'RunPod lists no 96 GB Community GPU location within the authorized hourly cap.'
    c.api = api
    c.create_replacement_pod=no_placement
    async def work():
        status=await c.start()
        assert status['capacity_retry'] is True
        assert status['remote_status']=='EXITED'
        assert status['hourly_usd']==0.0
        await c.stop('Cancel the in-capacity search')
    asyncio.run(work())
    assert c.session is None
    assert calls==['GET','GET']
    assert json.loads(c.path.read_text('utf-8')) is None


def test_start_does_not_adopt_running_pod_when_gateway_probe_fails(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    calls = []
    states = iter([
        {'status': 'RUNNING', 'cost': .10, 'gpu': {'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}},
        {'status': 'EXITED', 'cost': .10, 'gpu': {'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}},
    ])

    async def api(method, *args):
        action = args[-1] if method == 'POST' else None
        calls.append((method, action))
        if method == 'GET':return next(states)
        return {'status': 'STOPPING'}

    async def probe(*args):
        raise ValueError('Pod watchdog identity/deadline verification failed')

    async def details(*args):
        raise ValueError('stale template blocks paid start')

    async def no_wait(*args):
        return None

    c.api = api
    c.probe = probe
    c.pod_details = details
    monkeypatch.setattr(rc.asyncio, 'sleep', no_wait)
    with pytest.raises(ValueError, match='stale template'):
        asyncio.run(c.start())
    assert c.session is None
    assert not c.path.exists()
    assert calls == [('GET', None), ('POST', 'stop'), ('GET', None)]


def test_start_adopts_verified_running_gateway_without_start_post(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch, max_minutes=60)
    monkeypatch.setattr(rc.time, 'time', lambda: 1_000.0)
    calls = []

    async def api(method, *args):
        calls.append(method)
        return {'status': 'RUNNING', 'cost': .10,
                'gpu':{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}}

    async def probe(value, requested_deadline):
        assert requested_deadline == 4_600.0
        return {'pod_id': 'pod_123', 'model': rc.settings()['model'], 'watchdog': True, 'deadline': 1_120.0, 'ready': True}

    c.api = api
    c.probe = probe
    status = asyncio.run(c.start())
    assert calls == ['GET']
    assert c.session['deadline'] == 1_120.0
    assert status['ready'] is True
    assert status['remote_status'] == 'RUNNING'


def test_start_adopts_booting_pod_with_verified_watchdog_without_interrupting_it(tmp_path, monkeypatch):
    c=controller(tmp_path,monkeypatch)
    calls=[]
    async def api(method,*args):
        calls.append(method)
        return {'status':'RUNNING','cost':0.99,'gpu':{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}}
    async def probe(*args):raise RuntimeError('gateway port is still opening')
    async def details(*args):return {'id':'pod_123','imageName':rc.VLLM_IMAGE}
    c.api=api;c.probe=probe;c.pod_details=details
    monkeypatch.setattr(rc,'pod_template_has_watchdog',lambda pod:True)
    status=asyncio.run(c.start())
    assert calls==['GET']
    assert status['session'] is True
    assert status['starting'] is False
    assert c.session['compute_started'] is not None


def test_capacity_start_retries_until_gpu_becomes_available(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    attempts=[]
    monkeypatch.setattr(rc,'CAPACITY_RETRY_DELAYS',(0,0))
    async def no_wait(*args):return None
    monkeypatch.setattr(rc.asyncio,'sleep',no_wait)

    async def api(method, *args):
        if method == 'GET':
            return {'status': 'EXITED', 'cost': .10, 'gpu': {'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}}
        attempts.append(1)
        if len(attempts)<3:raise RuntimeError('RunPod control API HTTP 400: not enough free GPUs')
        return {'status':'STARTING'}

    async def details(*args):
        return {'id': 'pod_123', 'imageName': rc.VLLM_IMAGE}

    async def install(*args):
        return {'id': 'pod_123', 'imageName': rc.VLLM_IMAGE}

    c.api = api
    c.pod_details = details
    monkeypatch.setattr(rc, 'pod_template_has_watchdog', lambda pod: False)
    c.install_pod_service = install
    async def work():
        await c.start()
        await c.start_task
    asyncio.run(work())
    assert len(attempts)==3
    assert c.session['stopping'] is False
    assert c.phase=='Waiting for Pod watchdog and model API readiness'


def test_capacity_retry_backoff_stays_bounded_while_search_remains_open():
    assert rc.CAPACITY_RETRY_DELAYS[:4]==(10,10,10,10)
    assert sum(rc.CAPACITY_RETRY_DELAYS)>=100
    assert max(rc.CAPACITY_RETRY_DELAYS)==10
    assert rc.CAPACITY_REPLACEMENT_SCAN_SECONDS==30
    assert rc.retryable_replacement_error('RunPod lists no 96 GB Community GPU location within the authorized hourly cap.')
    assert rc.retryable_replacement_error('RunPod rejected all 14 listed GPU locations for the authorized Community tier.')
    assert not rc.retryable_replacement_error('RunPod rejected the replacement request: HTTP 401: unauthorized')


def test_capacity_retries_continue_past_initial_schedule_until_cancelled(tmp_path, monkeypatch):
    c=controller(tmp_path,monkeypatch)
    monkeypatch.setattr(rc,'CAPACITY_RETRY_DELAYS',(0,))
    monkeypatch.setattr(rc,'CAPACITY_REPLACEMENT_SCAN_SECONDS',10_000)
    calls=[]
    async def stop_after_many_attempts(*_):
        if calls.count('POST')>=15:c.session['stopping']=True
    monkeypatch.setattr(rc.asyncio,'sleep',stop_after_many_attempts)

    async def api(method,*args):
        calls.append(method)
        if method=='GET':return {'status':'EXITED','cost':.1,'gpu':{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}}
        raise RuntimeError('RunPod control API HTTP 400: not enough free GPUs')

    async def no_placement(_):return None,'RunPod lists no 96 GB Community GPU location within the authorized hourly cap.'
    c.api=api;c.create_replacement_pod=no_placement
    c.session={'pod_id':'pod_123','started':100,'deadline':rc.time.time()+60,
               'idle_seconds':600,'hourly_usd':.1,'stopping':False,'ready_once':False}

    asyncio.run(c.request_start_with_capacity_retries(configured()))
    assert calls.count('POST')==15
    assert c.session['stopping'] is True
    assert c.remote_status=='EXITED'
    assert 'No GPU capacity' in c.error


def test_capacity_search_obeys_existing_hard_session_deadline(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.session={'pod_id':'pod_123','started':100,'deadline':rc.time.time()-1,
               'idle_seconds':600,'hourly_usd':0.0,'stopping':False,
               'ready_once':False,'capacity_retry':True,'replacement_only':True}
    c.persist()
    asyncio.run(c.request_start_with_capacity_retries(configured()))
    assert c.session['stopping'] is True
    assert c.phase=='Start paused: capacity search reached its session limit'
    assert 'No eligible Pod became available' in c.error


def test_over_cap_stopped_pod_searches_within_cap_without_starting_it(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch,max_hourly_usd=1.50)
    entered=asyncio.Event();calls=[]
    async def api(method,*args):
        calls.append((method,args[-1] if method=='POST' else None))
        if method=='GET':return {'status':'EXITED','cost':1.69,'gpu':{'id':'NVIDIA RTX PRO 6000 Blackwell Workstation Edition','count':1,'memory':227}}
        raise AssertionError('The over-cap configured Pod must never receive a start request')
    async def wait_for_catalog(_):
        entered.set()
        await asyncio.Event().wait()
    c.api=api;c.create_replacement_pod=wait_for_catalog

    async def work():
        status=await c.start()
        assert status['capacity_retry'] is True
        assert status['session'] is True
        assert status['remote_status']=='EXITED'
        await entered.wait()
        stopped=await c.stop('User cancelled the in-capacity search')
        assert stopped['session'] is False
    asyncio.run(work())
    assert calls==[('GET',None),('GET',None)]
    assert c.session is None


def test_replacement_create_skips_full_location_then_verifies_and_switches_profile(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.replacement_path=tmp_path/'replacement-intent.json'
    v=rc.settings()|{'max_hourly_usd':1.69}
    c.session={'pod_id':'pod_123','stopping':False,'started':100,'deadline':3700,
               'idle_seconds':600,'hourly_usd':1.69,'compute_started':100}
    c.persist()
    catalog={'gpus':[{'id':'gpu-96','memory':96,'community':True,
        'price':{'community':1.69},'dataCenters':[
            {'id':'US-NC-1','availability':'HIGH'},
            {'id':'US-NE-1','availability':'LOW'}]}]}
    async def live_catalog():return catalog
    c.gpu_catalog=live_catalog
    config_data={'runpod':v.copy(),
        'providers':[{'id':'runpod-provider','runpod_managed':True,'base_url':'old','api_key':'key'}],
        'profiles':[{'id':'runpod-profile','provider':'runpod-provider','model':v['model']}]}
    monkeypatch.setattr(rc,'config',lambda:config_data)
    saved=[]
    monkeypatch.setattr(rc,'save_config',lambda value:saved.append(json.loads(json.dumps(value))))
    monkeypatch.setattr(rc,'pod_template_has_watchdog',lambda pod:
        pod['env'].get('RUNPOD_POD_ID')==pod.get('id'))
    calls=[];created_body={};patched_env={}

    class Response:
        def __init__(self,status,payload):self.status_code=status;self._payload=payload;self.is_error=status>=400
        def json(self):return self._payload
        def raise_for_status(self):
            if self.is_error:raise rc.httpx.HTTPStatusError('status',request=None,response=None)

    class Client:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,headers,json):
            calls.append(('POST',url))
            if url.endswith('/v2/pods'):
                created_body.update(json)
                if len([item for item in calls if item[0]=='POST' and item[1].endswith('/v2/pods')])==1:
                    return Response(400,{'detail':'There are no longer any instances available'})
                return Response(201,{'id':'replacement_123','name':json['name'],'status':'PROVISIONING',
                    'cost':1.69,'cloud':'COMMUNITY','image':rc.VLLM_IMAGE,
                    'gpu':{'id':'gpu-96','count':1,'memory':227}})
            return Response(200,{'status':'STOPPING'})
        async def patch(self,url,headers,json):
            calls.append(('PATCH',url));patched_env.update(json['env'])
            return Response(200,{'id':'replacement_123'})
        async def get(self,url,headers):
            calls.append(('GET',url))
            return Response(200,{'id':'replacement_123','name':created_body['name'],'status':'PROVISIONING',
                'cost':1.69,'cloud':'COMMUNITY','image':rc.VLLM_IMAGE,
                'gpu':{'id':'gpu-96','count':1,'memory':227},'env':patched_env})

    monkeypatch.setattr(rc.httpx,'AsyncClient',Client)
    pod,problem=asyncio.run(c.create_replacement_pod(v))
    assert problem==''
    assert pod['id']=='replacement_123'
    create_calls=[url for method,url in calls if method=='POST' and url.endswith('/v2/pods')]
    assert len(create_calls)==2
    assert created_body['cloud']=='COMMUNITY'
    assert created_body['gpu']=={'id':'gpu-96','count':1}
    assert created_body['dataCenterIds']==['US-NE-1']
    assert patched_env['RUNPOD_POD_ID']=='replacement_123'
    assert c.session['pod_id']=='replacement_123'
    assert c.session['hourly_usd']==1.69
    assert c.session['replacement_from_pod']=='pod_123'
    assert not c.replacement_path.exists()
    assert config_data['runpod']['pod_id']=='replacement_123'
    assert config_data['providers'][0]['base_url']==rc.base_url(config_data['runpod'])+'/v1'
    assert saved


def test_replacement_over_cap_is_stopped_before_template_patch_and_kept_tracked(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.replacement_path=tmp_path/'replacement-intent.json'
    v=rc.settings()|{'max_hourly_usd':1.69}
    c.session={'pod_id':'pod_123','stopping':False,'started':100,'deadline':3700,
               'idle_seconds':600,'hourly_usd':1.69,'compute_started':100}
    c.persist()
    c.gpu_catalog=lambda:asyncio.sleep(0,result={'gpus':[{'id':'gpu-96','memory':96,
        'community':True,'price':{'community':1.69},
        'dataCenters':[{'id':'US-NC-1','availability':'HIGH'}]}]})
    calls=[]
    class Response:
        status_code=201
        is_error=False
        def json(self):return {'id':'replacement_123','name':'unique','status':'PROVISIONING',
            'cost':2.49,'cloud':'COMMUNITY','image':rc.VLLM_IMAGE,
            'gpu':{'id':'gpu-96','count':1,'memory':227}}
    class Ok:
        status_code=200
        is_error=False
    class Client:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,headers,json):calls.append((url,json));return Response() if url.endswith('/v2/pods') else Ok()
        async def patch(self,*args,**kwargs):pytest.fail('out-of-cap replacement must not install a template')
    monkeypatch.setattr(rc.httpx,'AsyncClient',Client)
    pod,problem=asyncio.run(c.create_replacement_pod(v))
    assert pod is None
    assert 'exceeds the authorized cap' in problem
    assert len(calls)==2 and calls[1][1]=={'action':'stop'}
    assert c.session['pod_id']=='replacement_123' and c.session['stopping'] is True
    assert c.session['hourly_usd']==2.49
    assert json.loads(c.replacement_path.read_text('utf-8'))['pod_id']=='replacement_123'


def test_non_capacity_forbidden_replacement_does_not_try_more_locations(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.replacement_path=tmp_path/'replacement-intent.json'
    v=rc.settings()|{'max_hourly_usd':1.69};c.session={'pod_id':'pod_123','stopping':False};c.persist()
    c.gpu_catalog=lambda:asyncio.sleep(0,result={'gpus':[{'id':'gpu-96','memory':96,
        'community':True,'price':{'community':1.69},'dataCenters':[
            {'id':'US-NC-1','availability':'HIGH'},{'id':'US-NE-1','availability':'HIGH'}]}]})
    creates=[]
    class Response:
        status_code=403
        is_error=True
        def json(self):return {'detail':'Account policy forbids pod creation'}
    class Client:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,headers,json):creates.append(url);return Response()
    monkeypatch.setattr(rc.httpx,'AsyncClient',Client)
    pod,problem=asyncio.run(c.create_replacement_pod(v))
    assert pod is None
    assert 'HTTP 403' in problem and 'Account policy forbids pod creation' in problem
    assert len(creates)==1
    assert not c.replacement_path.exists()


def test_uncertain_create_resolves_unique_name_and_confirms_stop_before_retry(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.replacement_path=tmp_path/'replacement-intent.json'
    v=rc.settings()|{'max_hourly_usd':1.69}
    c.session={'pod_id':'pod_123','stopping':False,'started':100,'deadline':3700,
               'idle_seconds':600,'hourly_usd':1.69,'compute_started':100}
    c.persist()
    c.gpu_catalog=lambda:asyncio.sleep(0,result={'gpus':[{'id':'gpu-96','memory':96,
        'community':True,'price':{'community':1.69},
        'dataCenters':[{'id':'US-NC-1','availability':'HIGH'}]}]})
    creates=[]
    class Response:
        status_code=503
        is_error=True
        def json(self):return {'detail':'temporary provider failure'}
    class Client:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,headers,json):creates.append(url);return Response()
    monkeypatch.setattr(rc.httpx,'AsyncClient',Client)
    pod,problem=asyncio.run(c.create_replacement_pod(v))
    assert pod is None and 'unconfirmed' in problem
    intent=json.loads(c.replacement_path.read_text('utf-8'))
    assert intent['name'].startswith('mccode-qwen3vl-') and 'pod_id' not in intent

    # Simulate startup after the old session is cleared. Resolve by the unique
    # name, then stop and confirm the possibly-created Pod before another start.
    c.session=None;c.persist()
    states=iter([{'status':'RUNNING'},{'status':'EXITED'}]);api_calls=[]
    async def api(method,pod_id,key,action=None):
        api_calls.append((method,pod_id,action))
        if method=='POST':return {'status':'STOPPING'}
        return next(states)
    c.api=api
    async def no_wait(*_):return None
    monkeypatch.setattr(rc.asyncio,'sleep',no_wait)
    class ListResponse:
        is_error=False
        def raise_for_status(self):pass
        def json(self):return {'pods':[{'id':'replacement_123','name':intent['name'],'status':'RUNNING'}]}
    class LookupClient:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,*args,**kwargs):return ListResponse()
    monkeypatch.setattr(rc.httpx,'AsyncClient',LookupClient)
    assert asyncio.run(c.reconcile_replacement_intent()) is True
    assert creates==['https://api.runpod.io/v2/pods']
    assert api_calls==[('GET','replacement_123',None),('POST','replacement_123','stop'),
                       ('GET','replacement_123',None)]
    assert not c.replacement_path.exists()
    assert c.remote_status=='EXITED'


def test_stale_replacement_intent_needs_repeated_absence_and_original_exit(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.replacement_path=tmp_path/'replacement-intent.json'
    now=rc.time.time()
    intent={'name':'mccode-qwen3vl-old','old_pod_id':'pod_123','gpu_id':'gpu-96',
            'data_center_id':'US-NC-1','hourly_usd':1.69,'time':now-3600,
            'absence_rounds':1,'first_absence_at':now-120}
    c.write_replacement_intent(**intent)
    async def no_wait(*_):return None
    monkeypatch.setattr(rc.asyncio,'sleep',no_wait)
    statuses=iter(['RUNNING','EXITED']);old_calls=[]
    async def api(method,pod_id,key,action=None):
        old_calls.append((method,pod_id,action))
        return {'id':pod_id,'status':next(statuses)}
    c.api=api
    class EmptyList:
        is_error=False
        def raise_for_status(self):pass
        def json(self):return {'pods':[]}
    class LookupClient:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,*args,**kwargs):return EmptyList()
    monkeypatch.setattr(rc.httpx,'AsyncClient',LookupClient)
    assert asyncio.run(c.reconcile_replacement_intent()) is False
    assert c.replacement_path.exists()
    assert c.remote_status=='RUNNING'
    assert 'not confirmed EXITED' in c.error
    assert asyncio.run(c.reconcile_replacement_intent()) is True
    assert not c.replacement_path.exists()
    assert c.remote_status=='EXITED'
    assert 'repeated account checks' in c.phase
    assert old_calls==[('GET','pod_123',None),('GET','pod_123',None)]


def test_startup_resumes_capacity_search_only_after_confirmed_exit(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    now=rc.time.time()
    c.path.write_text(json.dumps({'pod_id':'pod_123','started':now-30,'deadline':now+900,
        'idle_seconds':600,'hourly_usd':0,'compute_started':None,'capacity_retry':True,
        'replacement_only':True,'stopping':False,'ready_once':False,'last_used':now-20}),'utf-8')
    c.refresh_billing=lambda force=False:asyncio.sleep(0)
    api_calls=[]
    async def api(method,pod_id,key,action=None):
        api_calls.append((method,pod_id,action));return {'id':pod_id,'status':'EXITED'}
    c.api=api
    started=asyncio.Event()
    async def resume(_value):
        started.set()
        await asyncio.Event().wait()
    c.request_start_with_capacity_retries=resume
    async def work():
        await c.startup()
        await asyncio.wait_for(started.wait(),1)
        assert c.session and c.session['capacity_retry'] and not c.session['stopping']
        assert c.remote_status=='EXITED'
        c.task.cancel();c.start_task.cancel()
        await asyncio.gather(c.task,c.start_task,return_exceptions=True)
    asyncio.run(work())
    assert api_calls==[('GET','pod_123',None)]


def test_user_can_stop_while_capacity_retry_waits(tmp_path, monkeypatch):
    c=controller(tmp_path,monkeypatch)
    monkeypatch.setattr(rc,'CAPACITY_RETRY_DELAYS',(60,))
    entered=asyncio.Event()
    async def held_delay(*args):
        entered.set()
        await asyncio.Event().wait()
    monkeypatch.setattr(rc.asyncio,'sleep',held_delay)
    calls=[]

    async def api(method,*args):
        calls.append((method,args[-1] if method=='POST' else None))
        if method=='GET':return {'status':'EXITED','cost':.1,'gpu':{'id':'NVIDIA RTX PRO 6000 Blackwell Server Edition','count':1,'memory':62}}
        raise RuntimeError('RunPod control API HTTP 400: not enough free GPUs')

    async def details(*args):return {'id':'pod_123','imageName':rc.VLLM_IMAGE}
    async def install(*args):return {'id':'pod_123','imageName':rc.VLLM_IMAGE}
    c.api=api;c.pod_details=details;c.install_pod_service=install
    monkeypatch.setattr(rc,'pod_template_has_watchdog',lambda pod:False)

    async def work():
        await c.start()
        await entered.wait()
        stopped=await c.stop('User cancelled the capacity retry')
        assert stopped['session'] is False
    asyncio.run(work())
    assert calls.count(('POST','start'))==1
    assert c.session is None


def test_stop_retains_session_until_runpod_confirms_exited(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    c.session = {'pod_id': 'pod_123', 'started': 1, 'deadline': 100, 'idle_seconds': 10,
                 'hourly_usd': .1, 'stopping': False}
    states = iter([{'status': 'RUNNING'}, {'status': 'RUNNING'}, {'status': 'RUNNING'}, {'status': 'EXITED'}])
    calls = []

    async def api(method, pod_id, key, action=None):
        calls.append((method, action))
        return next(states)

    async def no_wait(*_):pass
    monkeypatch.setattr(rc.asyncio,'sleep',no_wait)

    c.api = api
    first = asyncio.run(c.stop('test stop'))
    assert c.session is None
    assert c.session is None
    assert first['session'] is False
    assert c.remote_status=='EXITED'
    assert calls == [('GET', None), ('POST', 'stop'), ('GET', None), ('GET', None)]


def test_manual_stop_shuts_down_untracked_running_pod_and_confirms_exit(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    states=iter([
        {'id':'pod_123','status':'RUNNING'},
        {'id':'pod_123','status':'STOPPING'},
        {'id':'pod_123','status':'EXITED'},
    ])
    calls=[]

    async def api(method,pod_id,key,action=None):
        calls.append((method,pod_id,action))
        if action=='stop':return {'id':'pod_123','status':'STOPPING'}
        return next(states)

    async def no_wait(*_):pass
    monkeypatch.setattr(rc.asyncio,'sleep',no_wait)
    c.api=api
    status=asyncio.run(c.stop('Manual untracked Pod stop'))
    assert calls==[
        ('GET','pod_123',None),('POST','pod_123','stop'),
        ('GET','pod_123',None),('GET','pod_123',None)]
    assert status['session'] is False
    assert status['stop_pending'] is False
    assert status['remote_status']=='EXITED'
    assert c.session is None
    assert json.loads(c.path.read_text('utf-8')) is None


def test_manual_stop_persists_unknown_running_pod_intent_after_control_error(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    calls=[]

    async def api(method,pod_id,key,action=None):
        calls.append((method,pod_id,action))
        if action=='stop':raise RuntimeError('RunPod control API unavailable')
        return {'id':'pod_123','status':'RUNNING'}

    c.api=api
    status=asyncio.run(c.stop('Manual untracked Pod stop'))
    assert calls==[('GET','pod_123',None),('POST','pod_123','stop')]
    assert status['session'] is True
    assert status['stop_pending'] is True
    assert status['unmanaged_stop'] is True
    assert status['estimate_at_authorized_cap'] is True
    assert status['remote_status']=='RUNNING'
    assert 'RunPod control API unavailable' in status['error']
    assert json.loads(c.path.read_text('utf-8'))['unmanaged_stop'] is True


def test_manual_stop_requires_authoritative_pod_identity(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    calls=[]

    async def api(method,*args):
        calls.append(method)
        return {'id':'different-pod','status':'RUNNING'}

    c.api=api
    status=asyncio.run(c.stop('Manual untracked Pod stop'))
    assert calls==['GET']
    assert status['session'] is True and status['stop_pending'] is True
    assert 'did not confirm the configured Pod identity' in status['error']


def test_startup_retries_persisted_stop_without_renewing_watchdog_lease(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.session={'pod_id':'pod_123','started':1,'deadline':4_000,'idle_seconds':600,
        'hourly_usd':1.69,'stopping':True,'unmanaged_stop':True}
    c.persist()
    calls=[]

    async def api(method,pod_id,key,action=None):
        calls.append((method,action))
        return {'id':'pod_123','status':'EXITED'}

    async def no_billing(*args,**kwargs):return None
    async def forbidden_probe(*args):raise AssertionError('an explicit shutdown must never renew the Pod lease')
    c.api=api
    c.probe=forbidden_probe
    c.refresh_billing=no_billing
    async def work():
        await c.startup()
        await c.shutdown()
    asyncio.run(work())
    assert calls==[('GET',None)]
    assert c.session is None
    assert c.remote_status=='EXITED'


def test_stop_timeout_retains_pending_session_for_supervisor_retry(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.session={'pod_id':'pod_123','started':1,'deadline':100,'idle_seconds':10,'hourly_usd':.1,'stopping':False}
    calls=[]
    async def api(method,*args):
        calls.append(method)
        return {'status':'RUNNING'}
    async def no_wait(*_):pass
    monkeypatch.setattr(rc.asyncio,'sleep',no_wait)
    import time as real_time
    real_monotonic=real_time.monotonic
    clock={'calls':0}
    def monotonic():
        clock['calls']+=1
        return real_monotonic()+(121.0 if clock['calls']>3 else 0.0)
    monkeypatch.setattr(rc.time,'monotonic',monotonic)
    c.api=api
    status=asyncio.run(c.stop('timeout test'))
    assert status['session'] is True and status['stop_pending'] is True
    assert c.remote_status=='RUNNING'
    assert c.session['stopping'] is True
    assert calls.count('POST')==1


def test_idle_waits_for_active_request_but_deadline_still_stops(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    c.session = {'pod_id': 'pod_123', 'started': 1, 'deadline': 200, 'idle_seconds': 10,
                 'hourly_usd': .1, 'stopping': False, 'ready_once': True}
    c.last_used = 1
    c.active = 1
    stopped = []

    async def stop(reason):
        stopped.append(reason)

    c.stop = stop

    async def probe(*args):
        return {'pod_id': 'pod_123', 'model': rc.settings()['model'], 'watchdog': True, 'deadline': 200, 'ready': True}

    c.probe = probe
    monkeypatch.setattr(rc.time, 'time', lambda: 100)
    asyncio.run(c.tick())
    assert stopped == []
    monkeypatch.setattr(rc.time, 'time', lambda: 200)
    asyncio.run(c.tick())
    assert stopped == ['Session limit or idle shutdown']


def test_tick_tracks_recent_authenticated_external_api_use(tmp_path, monkeypatch):
    c=controller(tmp_path,monkeypatch,idle_minutes=1)
    c.session={'pod_id':'pod_123','started':1,'deadline':500,'idle_seconds':60,
               'hourly_usd':.1,'stopping':False,'ready_once':True}
    c.last_used=150
    stopped=[]
    async def stop(reason):stopped.append(reason)
    async def probe(*args):
        return {'pod_id':'pod_123','model':rc.settings()['model'],'watchdog':True,
                'deadline':500,'ready':True,'last_inference_at':199}
    c.stop=stop
    c.probe=probe
    monkeypatch.setattr(rc.time,'time',lambda:200)
    asyncio.run(c.tick())
    assert c.last_used==199
    assert stopped==[]


def test_session_persists_idle_clock_and_exposes_shutdown_deadline(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch,idle_minutes=10)
    c.session={'pod_id':'pod_123','started':100,'deadline':3700,'idle_seconds':600,
               'hourly_usd':1.69,'stopping':False,'ready_once':True}
    c.last_used=200
    c.persist()
    saved=json.loads(c.path.read_text('utf-8'))
    assert saved['last_used']==200
    status=c.status()
    assert status['last_used']==200
    assert status['idle_seconds']==600
    assert status['idle_deadline']==800
    assert status['next_retry_at'] is None
    c.session.update(capacity_retry=True,next_retry_at=1234.5)
    assert c.status()['next_retry_at']==1234.5
    c.session.pop('capacity_retry')
    assert c.status()['next_retry_at'] is None


def test_startup_preserves_persisted_idle_clock_when_adopting_live_session(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch,idle_minutes=10)
    c.session={'pod_id':'pod_123','started':100,'deadline':5000,'idle_seconds':600,
               'hourly_usd':1.69,'stopping':False,'ready_once':True,'last_used':1400}
    c.last_used=1400
    c.persist()
    stopped=[]
    async def refresh_billing(force=False):return None
    async def probe(*args):
        return {'pod_id':'pod_123','model':rc.settings()['model'],'watchdog':True,
                'deadline':5000,'ready':True,'gateway_sha256':c.gateway_sha256(),
                'last_inference_at':1400,'active_requests':0}
    async def stop(reason):stopped.append(reason)
    c.refresh_billing=refresh_billing
    c.probe=probe
    c.stop=stop
    monkeypatch.setattr(rc.time,'time',lambda:1500)
    async def work():
        await c.startup()
        c.task.cancel()
        await asyncio.gather(c.task,return_exceptions=True)
    asyncio.run(work())
    assert c.last_used==1400
    assert json.loads(c.path.read_text('utf-8'))['last_used']==1400
    assert c.status()['idle_deadline']==2000
    assert stopped==[]


def test_tick_does_not_idle_stop_while_direct_api_request_is_active(tmp_path, monkeypatch):
    c=controller(tmp_path,monkeypatch,idle_minutes=1)
    c.session={'pod_id':'pod_123','started':1,'deadline':500,'idle_seconds':60,
               'hourly_usd':.1,'stopping':False,'ready_once':True}
    c.last_used=100
    stopped=[]
    async def stop(reason):stopped.append(reason)
    async def probe(*args):
        return {'pod_id':'pod_123','model':rc.settings()['model'],'watchdog':True,
                'deadline':500,'ready':True,'last_inference_at':110,'active_requests':1}
    c.stop=stop
    c.probe=probe
    monkeypatch.setattr(rc.time,'time',lambda:200)
    asyncio.run(c.tick())
    assert c.last_used==110
    assert stopped==[]


def test_tick_reports_watchdog_source_freshness_without_stopping_live_pod(tmp_path, monkeypatch):
    c=controller(tmp_path,monkeypatch,idle_minutes=10)
    c.session={'pod_id':'pod_123','started':1,'deadline':500,'idle_seconds':600,
               'hourly_usd':.1,'stopping':False,'ready_once':True}
    monkeypatch.setattr(rc.time,'time',lambda:200)
    c.last_used=199
    lease={'pod_id':'pod_123','model':rc.settings()['model'],'watchdog':True,
           'deadline':500,'ready':True,'last_inference_at':199,'active_requests':1}
    async def probe(*args):return dict(lease)
    c.probe=probe
    asyncio.run(c.tick())
    assert c.status()['watchdog_current'] is False
    assert c.session and c.remote_status=='RUNNING'
    lease['gateway_sha256']=c.gateway_sha256()
    asyncio.run(c.tick())
    assert c.status()['watchdog_current'] is True
    assert c.session and c.remote_status=='RUNNING'


def test_startup_model_loading_uses_hard_deadline_before_idle_timer(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    c.session = {'pod_id': 'pod_123', 'started': 1, 'deadline': 4000, 'idle_seconds': 10,
                 'hourly_usd': .1, 'stopping': False, 'ready_once': False}
    c.last_used = 1
    stopped = []

    async def stop(reason):
        stopped.append(reason)

    async def probe(*args):
        return {'pod_id': 'pod_123', 'model': rc.settings()['model'], 'watchdog': True,
                'deadline': 4000, 'ready': False}

    c.stop = stop
    c.probe = probe
    monkeypatch.setattr(rc.time, 'time', lambda: 1000)
    asyncio.run(c.tick())
    assert stopped == []
    assert c.phase == 'Watchdog is responding; waiting for the model to load'
    assert c.session['ready_once'] is False


def test_api_includes_runpod_capacity_detail_in_error(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)

    class Response:
        is_error = True
        status_code = 409
        content = b'failure'

        def json(self):
            return {'detail': 'not enough free GPUs'}

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def request(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(rc.httpx, 'AsyncClient', lambda **kwargs: Client())
    with pytest.raises(RuntimeError, match='not enough free GPUs') as exc:
        asyncio.run(c.api('POST', 'pod_123', 'control-key', 'start'))
    assert 'Stopping releases the GPU' in str(exc.value)


@pytest.mark.parametrize('lease', [
    {'pod_id': 'different-pod', 'model': rc.DEFAULTS['model'], 'watchdog': True, 'deadline': 1_050.0},
    {'pod_id': 'pod_123', 'model': rc.DEFAULTS['model'], 'watchdog': True, 'deadline': 1_000.0},
    {'pod_id': 'pod_123', 'model': rc.DEFAULTS['model'], 'watchdog': True, 'deadline': 1_102.0},
])
def test_probe_rejects_wrong_identity_and_expired_or_extended_lease(tmp_path, monkeypatch, lease):
    c = controller(tmp_path, monkeypatch)
    monkeypatch.setattr(rc.time, 'time', lambda: 1_000.0)
    calls = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return lease

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return Response()

    monkeypatch.setattr(rc.httpx, 'AsyncClient', lambda **kwargs: Client())
    with pytest.raises(ValueError, match='identity/deadline'):
        asyncio.run(c.probe(configured(), 1_100.0))
    assert calls == [
        ('https://pod_123-8000.proxy.runpod.net/mccode/lease',
         {'headers': {'Authorization': 'Bearer gateway-key'}, 'json': {'deadline': 1_100.0}})
    ]


def test_managed_request_is_blocked_when_off_and_cleans_up_when_cancelled(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)

    async def blocked():
        async with c.request({'runpod_managed': True}):
            raise AssertionError('request must not be admitted while off')

    with pytest.raises(RuntimeError, match='off or not ready'):
        asyncio.run(blocked())

    c.session = {'pod_id': 'pod_123', 'started': 1, 'deadline': 9999999999, 'idle_seconds': 10,
                 'hourly_usd': .1, 'stopping': False}
    c.ready = True

    async def work():
        entered = asyncio.Event()

        async def held():
            async with c.request({'runpod_managed': True}):
                entered.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(held())
        await entered.wait()
        assert c.active == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(work())
    assert c.active == 0


def test_startup_recovers_persisted_session_by_stopping_it(tmp_path, monkeypatch):
    c = controller(tmp_path, monkeypatch)
    c.path.write_text(json.dumps({'pod_id': 'pod_123', 'started': 1, 'deadline': 100,
                                  'idle_seconds': 10, 'hourly_usd': .1, 'stopping': False}), 'utf-8')
    calls = []

    async def api(method, pod_id, key, action=None):
        calls.append((method, action))
        return {'status': 'EXITED'}

    c.api = api

    async def work():
        await c.startup()
        assert c.session is None
        await c.shutdown()

    asyncio.run(work())
    assert calls == [('GET', None)]


def test_startup_tolerates_invalid_session_json_and_checks_pod_read_only(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.path.write_text('{not valid json','utf-8')
    preserved=c.path.read_text('utf-8')
    calls=[]
    checked=asyncio.Event()
    async def refresh_billing(force=False):return None
    async def api(method,pod_id,key,action=None):
        calls.append((method,pod_id,action))
        checked.set()
        return {'id':pod_id,'status':'EXITED'}
    c.refresh_billing=refresh_billing
    c.api=api
    async def work():
        await c.startup()
        await asyncio.wait_for(checked.wait(),1)
        await c.shutdown()
    asyncio.run(work())
    assert c.session is None
    assert c.remote_status=='EXITED'
    assert 'record is invalid' in c.error
    assert c.path.read_text('utf-8')==preserved
    assert calls==[('GET','pod_123',None)]

def test_startup_without_paid_lease_checks_pod_status_in_background(tmp_path,monkeypatch):
    c=controller(tmp_path,monkeypatch)
    c.path.write_text('null','utf-8')
    network_started=asyncio.Event()
    release_network=asyncio.Event()

    async def api(method,pod_id,key,action=None):
        network_started.set()
        await release_network.wait()
        return {'id':pod_id,'status':'EXITED'}

    async def refresh_billing(force=False):return None
    c.refresh_billing=refresh_billing
    c.api=api

    async def work():
        try:
            await asyncio.wait_for(c.startup(),1)
            assert c.task is not None
            await asyncio.wait_for(network_started.wait(),1)
        finally:
            release_network.set()
            if c.task:
                c.task.cancel()
                await asyncio.gather(c.task,return_exceptions=True)

    asyncio.run(work())
