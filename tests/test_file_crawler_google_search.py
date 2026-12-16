import asyncio,json
import httpx,pytest
from fastapi.testclient import TestClient
from tools.file_crawler.discovery import search_urls
from tools.file_crawler.engine import validate_config
from tools.file_crawler.server import create_app


def test_google_serper_preserves_dork_and_sends_key_only_to_provider():
    query='site:example.com intitle:"annual report" -draft (pdf OR csv)'
    calls=[]
    def handle(request):
        calls.append(request)
        assert request.url.host=='google.serper.dev'
        assert request.headers['X-API-KEY']=='fixture-secret'
        payload=json.loads(request.content)
        assert payload['q']=='('+query+') (filetype:pdf OR filetype:csv)'
        return httpx.Response(200,json={'organic':[{'link':'https://example.com/report.pdf'}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await search_urls(client,'google_serper',query,['pdf','csv'],google_search_api_key='fixture-secret')
    assert asyncio.run(run())==['https://example.com/report.pdf']
    assert len(calls)==1


def test_google_requires_key():
    with pytest.raises(ValueError,match='Serper API key'):
        validate_config({'search_provider':'google_serper'})


def test_google_key_encrypted_and_dork_reference(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app,base_url='http://127.0.0.1:5127') as client:
        response=client.post('/api/settings',headers={'X-File-Scout':'1'},json={'google_search_api_key':'fixture-secret'})
        assert response.status_code==200
        assert response.json()['has_google_search_key']
        assert 'fixture-secret' not in response.text
        assert 'google_search_api_key' not in app.state.manager.store.get_config()
        assert b'fixture-secret' not in (tmp_path/'google-search-key.dpapi').read_bytes()
        assert app.state.manager.private_key(google=True)=='fixture-secret'
        assert client.get('/api/dork-reference').status_code==200
