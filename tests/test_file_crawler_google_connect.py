import asyncio,json,time
from types import SimpleNamespace
import httpx,pytest
from tools.file_crawler.google_connect import GoogleConnect

class Manager:
    def __init__(self,path):self.data=path;self.config={'google_account':'user@example.invalid'}

def test_pending_oauth_state_survives_service_restart_encrypted(tmp_path):
    client=tmp_path/'client.json'
    client.write_text(json.dumps({'installed':{'client_id':'fixture.apps.googleusercontent.com','client_secret':'fixture-secret','auth_uri':'https://accounts.google.com/o/oauth2/auth','token_uri':'https://oauth2.googleapis.com/token','redirect_uris':['http://localhost']}}))
    manager=Manager(tmp_path);manager.config['oauth_client_path']=str(client)
    first=GoogleConnect(manager);first.begin('http://127.0.0.1:5127')
    assert len(first.pending)==1
    assert b'fixture-secret' not in (tmp_path/'google-consent.dpapi').read_bytes()
    second=GoogleConnect(manager)
    assert list(first.pending)==list(second.pending)
    state=next(iter(first.pending))
    assert first.pending[state]['flow'].code_verifier==second.pending[state]['flow'].code_verifier

def test_wrong_google_account_cannot_create_a_sheet(tmp_path,monkeypatch):
    from tools.file_crawler import google_connect
    manager=Manager(tmp_path);connection=GoogleConnect(manager)
    flow=SimpleNamespace(fetch_token=lambda **kwargs:None,credentials=SimpleNamespace(token='fixture-token'))
    connection.pending={'fixture-state':{'flow':flow,'expires':time.monotonic()+60,'account':'user@example.invalid'}}
    requests=[];original=httpx.AsyncClient
    def handler(request):
        requests.append(request)
        return httpx.Response(200,json={'email':'different@example.com'})
    monkeypatch.setattr(google_connect.httpx,'AsyncClient',lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))
    with pytest.raises(ValueError,match='different Google account'):
        asyncio.run(connection.finish('fixture-code','fixture-state'))
    assert len(requests)==1 and requests[0].method=='GET'
    assert 'spreadsheet_url' not in manager.config
