from fastapi.testclient import TestClient
from tools.file_crawler.server import create_app

def test_dashboard_and_settings_do_not_start_a_scan(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app,base_url='http://127.0.0.1:5127') as client:
        health=client.get('/api/health')
        assert health.status_code==200 and health.json()=={'ok':True,'service':'file-scout'}
        assert client.get('/').status_code==200
        state=client.get('/api/state').json()
        assert not state['status']['running']
        assert state['config']['start_date']==state['config']['end_date']
        denied=client.post('/api/settings',json={})
        assert denied.status_code==403
        saved=client.post('/api/settings',headers={'X-File-Scout':'1'},json={'terms':[],'extensions':['iso'],'brave_api_key':'synthetic-secret'})
        assert saved.status_code==200 and saved.json()['has_search_key']
        assert 'synthetic-secret' not in saved.text
        assert b'synthetic-secret' not in (tmp_path/'search-key.dpapi').read_bytes()
        assert 'synthetic-secret' not in app.state.manager.store.get_config().values()

def test_csv_export_has_exact_headers_and_protects_formula_values(tmp_path):
    app=create_app(tmp_path)
    app.state.manager.store.add_result({'search_term':'=bad()','hosting_site_url':'https://example.com','date_uploaded':'2026-10-20','file_url':'https://example.com/test.pdf','date_source':'upload'})
    with TestClient(app,base_url='http://localhost:5127') as client:
        response=client.get('/api/export.csv')
        assert response.status_code==200
        assert response.text.splitlines()[0]=='search term,hosting site URL,date uploaded,link to file for download'
        assert "'=bad()" in response.text
        assert client.get('/api/state',headers={'Host':'unrelated.example'}).status_code==403

def test_missing_google_client_is_a_clear_setup_error(tmp_path):
    app=create_app(tmp_path)
    app.state.manager.config['oauth_client_path']=str(tmp_path/'missing.json')
    with TestClient(app,base_url='http://127.0.0.1:5127') as client:
        response=client.post('/api/google/connect',headers={'X-File-Scout':'1'},json={})
        assert response.status_code==400
        assert 'OAuth' in response.json()['detail']
