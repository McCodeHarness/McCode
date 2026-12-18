import asyncio,json,sys
import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from mccode import store
from mccode.tools import ToolRuntime
from mccode import agent
from mccode.server import app

def test_storage_roundtrip(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    store.save_config(store.DEFAULT|{'workspace':str(tmp_path)})
    assert store.config()['workspace']==str(tmp_path)
    store.save_chat('one','First',[{'role':'user','content':'hello'}])
    store.save_chat('one','First',[{'role':'assistant','content':'world'}])
    assert store.get_chat('one')['messages'][0]['content']=='world'
    assert store.chats()[0]['title']=='First'
    assert store.memory('project','McCode')['project']=='McCode'

def test_tools_execute_real_programs(tmp_path, monkeypatch):
    # This arithmetic smoke test runs real commands without requesting UAC.
    from mccode import terminal_service
    monkeypatch.setattr(terminal_service,'auto_elevate_enabled',lambda:False)
    monkeypatch.setattr(terminal_service,'_terminal',terminal_service.Terminal())
    async def no_broker(*a,**kw):return None
    monkeypatch.setattr(terminal_service,'broker_request',no_broker)
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        await rt.run('write_file',{'path':'test.txt','content':'hello'})
        assert await rt.run('read_file',{'path':'test.txt'})=='hello'
        result=await rt.run('python',{'code':'from pathlib import Path\nPath("result.txt").write_text(str(6*7))\nprint("worked")'})
        assert result['exit_code']==0 and 'worked' in result['output']
        assert (tmp_path/'result.txt').read_text()=='42'
        result=await rt.run('terminal',{'command':'Write-Output (21 * 2)'})
        assert result['exit_code']==0 and '42' in result['output']
        await terminal_service.terminal().kill()
    asyncio.run(work())

def test_write_file_backups_and_three_level_undo(tmp_path):
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        target=tmp_path/'src'/'app.py';target.parent.mkdir();target.write_text('v0')
        for i in (1,2,3,4):await rt.run('write_file',{'path':'src/app.py','content':f'v{i}'})
        b=tmp_path/'backup'/'src'
        assert (b/'app.py.bak1').read_text()=='v3'
        assert (b/'app.py.bak2').read_text()=='v2'
        assert (b/'app.py.bak3').read_text()=='v1'
        assert not (b/'app.py.bak4').exists()
        for content,left in (('v3',2),('v2',1),('v1',0)):
            result=await rt.run('undo',{'path':'src/app.py'})
            assert target.read_text()==content and result['remaining_undos']==left
        with pytest.raises(ValueError):await rt.run('undo',{'path':'src/app.py'})
        await rt.run('write_file',{'path':'new.txt','content':'fresh'})
        assert not (tmp_path/'backup'/'new.txt.bak1').exists()
        with pytest.raises(ValueError):await rt.run('undo',{'path':'new.txt'})
        await rt.run('write_file',{'path':'backup/notes.txt','content':'x'})
        assert not (tmp_path/'backup'/'backup').exists()
    asyncio.run(work())

def test_version_history_snapshots_diff_and_restore(tmp_path):
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        await rt.run('write_file',{'path':'a.txt','content':'v1'})
        entry=await rt.run('history',{'action':'snapshot','label':'first'})
        assert entry['n']==1
        await rt.run('write_file',{'path':'a.txt','content':'v2'})
        await rt.run('write_file',{'path':'b.txt','content':'new'})
        listing=await rt.run('history',{'action':'list'})
        assert listing['versions'][0]['n']==1
        d=await rt.run('history',{'action':'diff','version':1})
        assert d['added']==['b.txt'] and d['modified']==['a.txt']
        shown=await rt.run('history',{'action':'show','version':1,'path':'a.txt'})
        assert shown['content']=='v1'
        await rt.run('history',{'action':'restore','version':1,'path':'a.txt'})
        assert (tmp_path/'a.txt').read_text()=='v1'
        assert (tmp_path/'backup'/'a.txt.bak1').read_text()=='v2'
        full=await rt.run('history',{'action':'restore','version':1,'all':True,'prune':True})
        assert 'b.txt' in full['pruned'] and not (tmp_path/'b.txt').exists()
        assert (tmp_path/'a.txt').read_text()=='v1'
    asyncio.run(work())

def test_set_workspace_switches_and_persists(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path/'data');(tmp_path/'data').mkdir()
    (tmp_path/'ws1').mkdir();(tmp_path/'proj').mkdir()
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path/'ws1')},None,None)
        r=await rt.run('set_workspace',{'path':str(tmp_path/'proj')})
        assert r['workspace']==str((tmp_path/'proj').resolve())
        assert store.config()['workspace']==r['workspace']
        await rt.run('write_file',{'path':'x.txt','content':'hi'})
        assert (tmp_path/'proj'/'x.txt').exists()
        await rt.run('set_workspace',{'path':str(tmp_path/'fresh'),'create':True})
        assert (tmp_path/'fresh').is_dir()
        with pytest.raises(ValueError):await rt.run('set_workspace',{'path':str(tmp_path/'missing')})
    asyncio.run(work())

def test_agent_run_end_snapshots_workspace(tmp_path,monkeypatch):
    responses=[{'role':'assistant','content':None,'tool_calls':[{'id':'c','type':'function','function':{'name':'write_file','arguments':json.dumps({'path':'out.txt','content':'done'})}}]},{'role':'assistant','content':'ok'}]
    async def mock_completion(cfg,p,messages,tools=None,**kwargs):return responses.pop(0),{}
    monkeypatch.setattr(agent,'completion',mock_completion)
    async def work():
        async def emit(e):pass
        history=[{'role':'user','content':'go'}]
        await agent.run_agent(store.DEFAULT|{'workspace':str(tmp_path)},history,emit)
        from mccode import backups
        shown=backups.command(tmp_path,{'action':'show','version':1,'path':'out.txt'})
        assert shown['content']=='done'
    asyncio.run(work())

def test_agent_tool_loop_and_errors(tmp_path,monkeypatch):
    responses=[{'role':'assistant','content':None,'tool_calls':[{'id':'call1','type':'function','function':{'name':'write_file','arguments':json.dumps({'path':'output.txt','content':'done'})}}]}, {'role':'assistant','content':'Complete.'}]
    async def mock_completion(cfg,p,messages,tools=None,**kwargs):return responses.pop(0),{}
    monkeypatch.setattr(agent,'completion',mock_completion)
    async def work():
        events=[]
        async def emit(e):events.append(e)
        history=[{'role':'user','content':'write a file'}]
        result=await agent.run_agent(store.DEFAULT|{'workspace':str(tmp_path)},history,emit)
        assert result=='Complete.' and (tmp_path/'output.txt').read_text()=='done'
        assert history[2]['role']=='tool' and history[2]['tool_call_id']=='call1'
        assert any(e['type']=='tool_result' for e in events)
    asyncio.run(work())

def test_local_control_api(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    with TestClient(app) as c:
        assert c.get('/').status_code==200
        assert c.post('/api/memory',json={'key':'x','value':'y'}).status_code==403
        assert c.post('/api/memory',json={'key':'x','value':'y'},headers={'X-McCode':'1','Origin':'https://example.com'}).status_code==403
        assert c.post('/api/memory',json={'key':'x','value':'y'},headers={'X-McCode':'1'}).status_code==200
        assert c.get('/api/memory').json()=={'x':'y'}

def test_cancel_terminates_process(tmp_path):
    async def work():
        rt=ToolRuntime(store.DEFAULT|{'workspace':str(tmp_path)},None,None)
        task=asyncio.create_task(rt.run('python',{'code':'import time\nfrom pathlib import Path\ntime.sleep(4)\nPath("should-not-exist").touch()'}))
        await asyncio.sleep(.5);task.cancel()
        try:await task
        except asyncio.CancelledError:pass
        await asyncio.sleep(4.2)
        assert not (tmp_path/'should-not-exist').exists()
    asyncio.run(work())

def test_stop_and_repair_interrupted_chat(tmp_path,monkeypatch):
    from mccode import server
    from test_agent import configured
    monkeypatch.setattr(store,'DATA',tmp_path)
    store.save_config(configured(tmp_path)|{'h2_enabled':True})
    store.save_chat('interrupted','Interrupted',[{'role':'user','content':'Test'},{'role':'assistant','tool_calls':[{'id':'unfinished','type':'function','function':{'name':'terminal','arguments':'{}'}}]}])
    async def pending(cfg,task_text,emit,*,profile=None,history=None,control=None,goal=None):
        await asyncio.sleep(30)
    monkeypatch.setattr(server,'run_task',pending)
    with TestClient(app) as c:
        r=c.post('/api/run',headers={'X-McCode':'1'},json={'chat_id':'interrupted','message':'Continue'})
        assert r.status_code==200
        id=r.json()['run_id']
        assert c.post('/api/stop/'+id,headers={'X-McCode':'1'},json={}).status_code==200
        result=c.get('/api/events/'+id).text
        assert 'stopped' in result and 'done' in result
        messages=store.get_chat('interrupted')['messages']
        assert messages[2]['role']=='tool' and messages[2]['tool_call_id']=='unfinished'

def test_editor_api_and_config_key_preservation(tmp_path,monkeypatch):
    from test_agent import configured
    monkeypatch.setattr(store,'DATA',tmp_path);store.save_config(configured(tmp_path))
    with TestClient(app) as c:
        cfg=c.get('/api/config').json()
        assert cfg['providers'][0]['api_key']=='test-key' and cfg['providers'][0]['has_key']
        assert c.post('/api/config',json=cfg,headers={'X-McCode':'1'}).status_code==200
        assert store.config()['providers'][0]['api_key']=='test-key'
        path=str(tmp_path/'new.txt')
        assert c.post('/api/file',headers={'X-McCode':'1'},json={'path':path,'content':'editor test'}).status_code==200
        assert c.get('/api/file',params={'path':path}).json()['content']=='editor test'
        assert any(e['name']=='new.txt' for e in c.get('/api/files').json()['entries'])
