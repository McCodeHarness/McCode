import asyncio,json,time
from pathlib import Path
import httpx,pytest
from mccode import agent,store
from mccode.tools import ToolRuntime
from test_agent import configured

def test_model_connections_reused_within_run_scope(tmp_path,monkeypatch):
    real=httpx.AsyncClient;clients=[];requests=[]
    def respond(request):
        requests.append(request)
        return httpx.Response(200,json={'choices':[{'message':{'role':'assistant','content':'ok'}}]})
    def make(**kwargs):
        client=real(transport=httpx.MockTransport(respond));clients.append(client);return client
    monkeypatch.setattr(agent.httpx,'AsyncClient',make)
    async def work():
        async with agent.model_http_client():
            await agent.completion(configured(tmp_path),'main',[{'role':'user','content':'one'}])
            await agent.completion(configured(tmp_path),'worker',[{'role':'user','content':'two'}])
        assert clients[0].is_closed
    asyncio.run(work())
    assert len(clients)==1 and len(requests)==2
    assert json.loads(requests[1].content)['model']=='worker-model'

def test_background_python_returns_without_waiting_for_server(tmp_path):
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        started=time.perf_counter()
        job=await rt.run('python',{'code':'import time\nprint("ready",flush=True)\ntime.sleep(30)','background':True})
        try:
            assert time.perf_counter()-started<5
            assert job['started'] and job['pid']
            for _ in range(30):
                if 'ready' in Path(job['log']).read_text('utf-8'):break
                await asyncio.sleep(.1)
            assert 'ready' in Path(job['log']).read_text('utf-8')
        finally:
            await rt.process(['taskkill','/PID',str(job['pid']),'/T','/F'],str(tmp_path),10)
    asyncio.run(work())

def test_millisecond_style_timeout_fails_immediately(tmp_path):
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        with pytest.raises(ValueError,match='SECONDS'):
            await rt.run('terminal',{'command':'Start-Sleep 1000','timeout':10000})
    asyncio.run(work())

@pytest.fixture
def local_terminal(monkeypatch):
    # Exercise the real terminal without opening a Windows elevation dialog.
    from mccode import terminal_service
    async def isolated(*a,**kw):return None
    monkeypatch.setattr(terminal_service,'broker_request',isolated)
    monkeypatch.setattr(terminal_service,'auto_elevate_enabled',lambda:False)
    monkeypatch.setattr(terminal_service,'_terminal',terminal_service.Terminal())
    return terminal_service.terminal()

def test_windows_commands_have_no_console(tmp_path,local_terminal):
    import os
    if os.name!='nt':pytest.skip('Windows console behavior')
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        result=await rt.run('python',{'code':'import ctypes\nprint(ctypes.windll.kernel32.GetConsoleWindow())'})
        assert result['exit_code']==0 and result['output'].strip()=='0',result
        result=await rt.run('terminal',{'command':"Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class ConsoleProbe { [DllImport(\"kernel32.dll\")] public static extern IntPtr GetConsoleWindow(); }'; [ConsoleProbe]::GetConsoleWindow().ToInt64()"})
        await local_terminal.kill()
        assert result['exit_code']==0 and result['output'].strip()=='0',result
    asyncio.run(work())

def test_cmd_and_file_discovery_search_and_paging(tmp_path,local_terminal):
    (tmp_path/'proof.txt').write_text('first\nThe answer is 42\nlast','utf-8')
    (tmp_path/'node_modules').mkdir();(tmp_path/'node_modules'/'hidden.txt').write_text('answer','utf-8')
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        cmd=await rt.run('terminal',{'shell':'cmd','command':'echo 42'})
        await local_terminal.kill()
        assert cmd['exit_code']==0 and cmd['output'].strip()=='42'
        files=await rt.run('list_files',{'recursive':True,'pattern':'*.txt'})
        assert [Path(r['path']).name for r in files['results']]==['proof.txt']
        found=await rt.run('search_text',{'query':'ANSWER'})
        assert found['results'][0]['line']==2 and len(found['results'])==1
        assert await rt.run('read_file',{'path':'proof.txt','offset':6,'limit':3})=='The'
    asyncio.run(work())
