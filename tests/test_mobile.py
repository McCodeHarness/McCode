import asyncio

import pytest
from fastapi.testclient import TestClient
from mccode import mobile,store

def test_phone_pairing_gates_desktop_and_mirrors_same_interface(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    with TestClient(mobile.create_app()) as client:
        assert client.get('/api/config').status_code==401
        assert client.get('/').status_code==401
        assert client.post('/pair',json={'token':'wrong'}).status_code==401
        paired=client.post('/pair',json={'token':mobile.settings()['token']})
        assert paired.status_code==200 and 'HttpOnly' in paired.headers['set-cookie']
        page=client.get('/')
        assert page.status_code==200 and '/static/app.js' in page.text and '/static/extensions.js' in page.text
        assert '/static/phone-transport.js' in page.text
        assert 'McCode' in page.text and 'id="compactChat"' in page.text
        assert client.get('/',headers={'Origin':'https://unrelated.example'}).status_code==403

def test_phone_pairing_persists_without_changing_model_config(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    first=mobile.settings();second=mobile.settings()
    assert first['token']==second['token'] and len(first['token'])>=40
    assert not (tmp_path/'config.json').exists()

def test_iis_subpath_assets_and_pairing(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    cfg=mobile.settings();cfg['public_url']='https://desktop.example.com/McCode/';mobile.save(cfg)
    with TestClient(mobile.create_app()) as client:
        paired=client.post('/McCode/pair',json={'token':cfg['token']})
        assert paired.status_code==200
        page=client.get('/McCode/',headers={'Origin':'https://desktop.example.com'})
        assert page.status_code==200
        assert '/McCode/static/app.js' in page.text
        assert 'window.MCCODE_PHONE_PREFIX="/McCode"' in page.text


def test_two_named_devices_can_pair_and_disconnect_independently(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    code=mobile.settings()['token']
    app=mobile.create_app()
    with TestClient(app) as first, TestClient(app) as second:
        assert first.post('/pair',json={'token':code,'name':'Laptop'}).status_code==200
        assert second.post('/pair',json={'token':code,'name':'Second PC'}).status_code==200
        assert first.cookies.get('mccode_phone')!=second.cookies.get('mccode_phone')
        assert first.get('/').status_code==200 and second.get('/').status_code==200
        entries={row['name']:row for row in mobile.devices()['devices']}
        assert entries.keys()=={'Laptop','Second PC'}
        assert entries['Laptop']['recent'] and 'session' not in entries['Laptop']
        assert mobile.forget_device(entries['Laptop']['id'])
        assert first.get('/').status_code==401 and second.get('/').status_code==200

def test_phone_listener_bind_failure_is_runtime_error(monkeypatch):
    class FakeGateway:
        started=False
        def __init__(self,*args,**kwargs):pass
        async def serve(self):raise SystemExit(3)

    monkeypatch.setattr(mobile,'GatewayServer',FakeGateway)
    monkeypatch.setattr(mobile.uvicorn,'Config',lambda *args,**kwargs:None)
    mobile._server=None;mobile._task=None
    try:
        with pytest.raises(RuntimeError,match='Phone companion listener did not start'):
            asyncio.run(mobile.start())
    finally:
        mobile._server=None;mobile._task=None

