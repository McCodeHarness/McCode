import hashlib
import json
from fastapi.testclient import TestClient
from mccode import server, store
from mccode import runpod_control as rc


def fixture_config(tmp_path):
    return store.DEFAULT | {'workspace':str(tmp_path), 'runpod': rc.DEFAULTS | {
        'pod_id':'pod_123', 'api_key':'control-secret', 'inference_key':'inference-secret', 'hf_token':'hf-private-secret'},
        'providers':[{'id':'old','base_url':'https://example.test/v1','api_key':'existing-secret'}],
        'profiles':[{'id':'old','provider':'old','model':'old-model'}], 'default_profile':'old'}


def test_local_config_visibility_revision_and_profile_preparation(tmp_path,monkeypatch):
    cfg=fixture_config(tmp_path)
    monkeypatch.setattr(server,'config',lambda:json.loads(json.dumps(cfg)))
    monkeypatch.setattr(server,'save_config',lambda v:(cfg.clear(),cfg.update(v)))
    monkeypatch.setattr(server.runpod,'session',None)
    c=TestClient(server.app)
    public=c.get('/api/config').json()
    # The local-only settings UI intentionally shows provider credentials so
    # the owner can inspect and edit them directly.
    serialized=json.dumps(public)
    assert 'existing-secret' in serialized
    assert public['runpod']['hf_token']=='hf-private-secret'
    assert public['runpod']['api_key']=='control-secret'
    assert public['runpod']['inference_key']=='inference-secret'
    assert public['runpod']['has_hf_token'] is True
    assert public['_revision']==hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest()
    assert c.post('/api/config',json=public,headers={'X-McCode':'1'}).status_code==200
    assert cfg['runpod']['api_key']=='control-secret'
    assert cfg['runpod']['inference_key']=='inference-secret'
    assert cfg['runpod']['hf_token']=='hf-private-secret'
    assert c.post('/api/runpod/prepare',json={},headers={'X-McCode':'1'}).status_code==200
    assert cfg['default_profile']=='old'
    managed=next(p for p in cfg['providers'] if p.get('runpod_managed'))
    assert managed['base_url']=='https://pod_123-8000.proxy.runpod.net/v1'
    assert managed['api_key']=='inference-secret'
    assert len(cfg['profiles'])==2
    assert c.post('/api/runpod/prepare',json={},headers={'X-McCode':'1'}).status_code==200
    assert len(cfg['profiles'])==2


def test_active_session_cannot_change_configuration(tmp_path,monkeypatch):
    cfg=fixture_config(tmp_path)
    monkeypatch.setattr(server,'config',lambda:cfg)
    monkeypatch.setattr(rc,'config',lambda:cfg)
    monkeypatch.setattr(server.runpod,'session',{'pod_id':'pod_123'})
    c=TestClient(server.app)
    changed=json.loads(json.dumps(cfg))
    changed['runpod']['pod_id']='other-pod'
    r=c.post('/api/config',json=changed,headers={'X-McCode':'1'})
    assert r.status_code==400
    assert 'Shut down' in r.json()['detail']


def test_runpod_save_persists_hourly_cap_above_legacy_limit(tmp_path,monkeypatch):
    persisted=fixture_config(tmp_path)
    monkeypatch.setattr(server,'config',lambda:persisted)
    def save(value):
        saved=json.loads(json.dumps(value))
        persisted.clear()
        persisted.update(saved)
    monkeypatch.setattr(server,'save_config',save)
    monkeypatch.setattr(server.runpod,'session',None)
    c=TestClient(server.app)
    settings=persisted['runpod']|{'max_hourly_usd':1.50}
    response=c.post('/api/runpod/save',json=settings,headers={'X-McCode':'1'})
    assert response.status_code==200
    assert response.json()=={'saved':True}
    assert persisted['runpod']['max_hourly_usd']==1.50
    assert c.get('/api/config').json()['runpod']['max_hourly_usd']==1.50
    settings['max_hourly_usd']=2.50
    assert c.post('/api/runpod/save',json=settings,headers={'X-McCode':'1'}).status_code==400


def test_control_endpoint_requires_local_client_header():
    c=TestClient(server.app)
    assert c.post('/api/runpod/start',json={}).status_code==403
    assert c.post('/api/runpod/stop',json={},headers={'X-McCode':'1','Origin':'https://foreign.test'}).status_code==403
