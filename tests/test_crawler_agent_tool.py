import asyncio
import httpx
import pytest
from mccode import crawler_tool
from mccode.tools import TOOLS,ToolRuntime


def test_crawler_is_registered_and_dispatches(monkeypatch):
    spec=next(t['function'] for t in TOOLS if t['function']['name']=='crawler')
    assert {'file_name','extensions','web_text'} <= spec['parameters']['properties']['settings']['properties'].keys()
    async def run(a):return {'action':a['action']}
    monkeypatch.setattr(crawler_tool,'run',run)
    runtime=ToolRuntime({'workspace':'.'},None,None)
    assert asyncio.run(runtime.run('crawler',{'action':'status'}))=={'action':'status'}


def test_agent_crawler_filters_preserve_destination_and_hide_credentials(monkeypatch):
    calls=[]
    state={'config':{'spreadsheet_url':'https://docs.google.com/spreadsheets/d/fixture','credentials_path':'private','oauth_client_path':'private','extensions':['iso']},'status':{'running':False},'sheets':{'state':'ready'},'results':[{'file_url':'https://example.com/result.pdf'}]}
    def handle(request):
        calls.append(request)
        if request.method=='POST':
            import json
            payload=json.loads(request.content)
            assert payload['file_name']=='report'
            assert payload['extensions']==[]
            assert payload['spreadsheet_url']==state['config']['spreadsheet_url']
            assert request.headers['X-File-Scout']=='1'
        return httpx.Response(200,json=state)
    original=httpx.AsyncClient
    monkeypatch.setattr(crawler_tool.httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handle),**kw))
    result=asyncio.run(crawler_tool.run({'action':'start','settings':{'file_name':'report','extensions':[]}}))
    assert len(calls)==2 and calls[-1].url.path=='/api/start'
    assert 'credentials_path' not in result['settings']
    result=asyncio.run(crawler_tool.run({'action':'results','limit':1}))
    assert len(result['results'])==1
    with pytest.raises(ValueError,match='Unsupported'):
        asyncio.run(crawler_tool.run({'action':'configure','settings':{'credentials_path':'other'}}))

def test_agent_can_create_list_and_address_independent_bot(monkeypatch):
    base={'instance_id':'main','config':{},'status':{'running':False},'sheets':{},'results':[]}
    secondary=base|{'instance_id':'abcdef123456'}
    calls=[]
    opened=[]
    async def open_desktop(url):
        opened.append(url)
        return {'target':url}
    monkeypatch.setattr(crawler_tool,'open_desktop_crawler',open_desktop)
    monkeypatch.setattr(crawler_tool,'desktop_is_available',lambda:True)
    def handle(request):
        calls.append((request.method,request.url.path))
        if request.url.path=='/api/instances':
            return httpx.Response(200,json=[{'instance_id':'main'},{'instance_id':'abcdef123456'}] if request.method=='GET' else secondary)
        return httpx.Response(200,json=secondary if '/bots/' in request.url.path else base)
    original=httpx.AsyncClient
    monkeypatch.setattr(crawler_tool.httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handle),**kw))
    created=asyncio.run(crawler_tool.run({'action':'create'}))
    assert created['instance_id']=='abcdef123456'
    assert created['dashboard_url'].endswith('/bots/abcdef123456/')
    assert created['desktop_window_opened'] is True
    assert opened==[created['dashboard_url']]
    assert len(asyncio.run(crawler_tool.run({'action':'list'}))['instances'])==2
    asyncio.run(crawler_tool.run({'action':'stop','instance_id':'abcdef123456'}))
    assert ('POST','/bots/abcdef123456/api/stop') in calls

def test_create_requires_a_running_native_desktop(monkeypatch):
    async def service(client):
        return {'instance_id':'main','config':{},'status':{},'sheets':{},'results':[]}
    monkeypatch.setattr(crawler_tool,'ensure_service',service)
    monkeypatch.setattr(crawler_tool,'desktop_is_available',lambda:False)
    with pytest.raises(RuntimeError,match='native McCode'):
        asyncio.run(crawler_tool.run({'action':'create'}))
