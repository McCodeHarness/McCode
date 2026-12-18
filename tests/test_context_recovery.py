import asyncio,json
from fastapi.testclient import TestClient
from mccode import agent,server,store,chat_queue
from test_agent import configured

def test_subagent_inherits_four_prompts_and_resolves_profile_name(tmp_path,monkeypatch):
    cfg=configured(tmp_path);cfg['profiles'][1]['name']='Fast Worker'
    seen=[];events=[]
    async def complete(cfg,profile,messages,tools=None,**kw):
        seen.append((profile,json.loads(json.dumps(messages))))
        if len(seen)==1:return {'role':'assistant','function_call':{'name':'subagent','arguments':{'task':'Check 42','profile':'Fast Worker'}}},{}
        return {'role':'assistant','content':'42'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):events.append(e)
        history=[{'role':'user','content':f'Prompt {i}'} for i in range(6)]
        assert await agent.run_agent(cfg,history,emit)=='42'
    asyncio.run(work())
    assert seen[1][0]=='worker'
    brief=seen[1][1][1]['content']
    assert 'Prompt 1' not in brief and all(f'Prompt {i}' in brief for i in range(2,6))
    assert any(e['type']=='agent_done' and e['state']=='completed' for e in events)

def test_compaction_interrupts_thinking_but_keeps_newest_prompt(tmp_path,monkeypatch):
    control=chat_queue.Steering('test');events=[];seen=[]
    history=[{'role':'user','content':'Old task'},{'role':'assistant','content':'Old answer'},{'role':'user','content':'Keep this prompt'}]
    async def complete(cfg,profile,messages,tools=None,**kw):
        seen.append(json.loads(json.dumps(messages)))
        if len(seen)==1:
            control.compaction={'cut':2,'prefix':history[:2],'summary':'Old work summary','was_messages':3};control.signal()
            await asyncio.sleep(30)
        return {'role':'assistant','content':'Continued'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):events.append(e)
        await asyncio.wait_for(agent.run_agent(configured(tmp_path),history,emit,control=control),3)
    asyncio.run(work())
    assert 'Old work summary' in seen[1][1]['content']
    assert seen[1][-1]['content']=='Keep this prompt'
    assert all('Automatically loaded skill: computer-use' not in request[0]['content'] for request in seen)
    assert all('computer' in request[0]['content'] for request in seen)
    assert any(e['type']=='response_interrupted' for e in events)

def test_compaction_during_tool_preserves_result(tmp_path,monkeypatch):
    control=chat_queue.Steering('test');history=[{'role':'user','content':'Old'},{'role':'assistant','content':'Before'},{'role':'user','content':'Write proof'}];seen=[]
    async def complete(cfg,profile,messages,tools=None,**kw):
        seen.append(json.loads(json.dumps(messages)))
        if len(seen)==1:return {'role':'assistant','tool_calls':[{'id':'write','function':{'name':'write_file','arguments':{'path':'proof.txt','content':'42'}}}]},{}
        return {'role':'assistant','content':'Verified'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):
            if e['type']=='tool_start':control.compaction={'cut':2,'prefix':history[:2],'summary':'Summary','was_messages':len(history)};control.signal()
        await agent.run_agent(configured(tmp_path),history,emit,control=control)
    asyncio.run(work())
    assert (tmp_path/'proof.txt').read_text()=='42'
    assert seen[1][-1]['tool_call_id']=='write' and 'written' in seen[1][-1]['content']

def test_empty_context_recovers_same_chat_last_four(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    store.save_chat('recover','Title',[{'role':'user','content':f'Prompt {i}'} for i in range(7)])
    captured=[]
    async def complete(cfg,profile,messages,tools=None,**kw):
        captured.extend(messages);return {'role':'assistant','content':'Recovered'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):pass
        await agent.run_agent(configured(tmp_path)|{'_browser_session':'recover'},[],emit)
    asyncio.run(work())
    assert [m['content'] for m in captured if m['role']=='user']==[f'Prompt {i}' for i in range(3,7)]

def test_active_compact_http_returns_while_model_running(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path);store.save_config(configured(tmp_path)|{'h2_enabled':True});state={}
    async def fake_agent(cfg,task_text,emit,*,profile=None,history=None,control=None,goal=None):
        state['control']=control;await asyncio.sleep(30)
    async def summary(*args,**kwargs):return {'role':'assistant','content':'Work summary'},{}
    monkeypatch.setattr(server,'run_task',fake_agent);monkeypatch.setattr(server,'completion',summary)
    store.save_chat('active','Title',[{'role':'user','content':f'Prompt {i}'} for i in range(6)])
    with TestClient(server.app) as client:
        r=client.post('/api/run',json={'chat_id':'active','message':'Continue'},headers={'X-McCode':'1'}).json()
        response=client.post('/api/chats/active/compact',json={},headers={'X-McCode':'1'})
        assert response.status_code==200 and response.json()['compacting']
        import time
        for _ in range(30):
            if state.get('control') and state['control'].compaction:break
            time.sleep(.01)
        assert 'Prompt 6' not in state['control'].compaction['summary']
        assert 'Continue' in state['control'].compaction['summary']
        client.post('/api/stop/'+r['run_id'],json={},headers={'X-McCode':'1'})
