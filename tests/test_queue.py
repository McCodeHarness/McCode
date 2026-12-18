import asyncio,json,time
from fastapi.testclient import TestClient
from mccode import store,chat_queue,agent,server
from test_agent import configured

def test_persistent_queue_edit_reorder_pause(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    first=chat_queue.enqueue('chat','first','main');second=chat_queue.enqueue('chat','second','worker')
    chat_queue.edit('chat',second,'edited');chat_queue.reorder('chat',[second,first]);chat_queue.pause('chat')
    assert chat_queue.take('chat') is None
    assert chat_queue.listing('chat')['items'][0]['message']=='edited'
    chat_queue.pause('chat',False)
    assert chat_queue.take('chat')['profile']=='worker'
    chat_queue.remove('chat',first);assert chat_queue.listing('chat')['items']==[]

def test_steering_interrupts_model_and_preserves_user_message(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path);control=chat_queue.Steering('chat');calls=[];events=[]
    async def complete(cfg,profile,messages,tools=None,**kwargs):
        calls.append(list(messages))
        if len(calls)==1:
            await kwargs['on_delta']('Outdated partial answer')
            chat_queue.enqueue('chat','Use the revised requirements',kind='steer');control.signal()
            await asyncio.sleep(30)
        return {'role':'assistant','content':'Revised result'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):events.append(e)
        history=[{'role':'user','content':'Initial task'}]
        result=await asyncio.wait_for(agent.run_agent(configured(tmp_path),history,emit,control=control),3)
        assert result=='Revised result'
        assert history[-2]=={'role':'user','content':'Use the revised requirements'}
    asyncio.run(work())
    assert any(e['type']=='response_interrupted' for e in events)
    assert calls[1][-1]['content']=='Use the revised requirements'

def test_steering_skips_unstarted_tools(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path);control=chat_queue.Steering('chat');calls=0
    async def complete(cfg,profile,messages,tools=None,**kwargs):
        nonlocal calls
        calls+=1
        if calls==1:return {'role':'assistant','tool_calls':[{'id':'1','type':'function','function':{'name':'write_file','arguments':json.dumps({'path':'first.txt','content':'first'})}},{'id':'2','type':'function','function':{'name':'write_file','arguments':json.dumps({'path':'second.txt','content':'second'})}}]},{}
        return {'role':'assistant','content':'Changed course'},{}
    monkeypatch.setattr(agent,'completion',complete)
    async def work():
        async def emit(e):
            if e['type']=='tool_result' and e.get('id')=='1':
                chat_queue.enqueue('chat','Do not write the second file',kind='steer');control.signal()
        history=[{'role':'user','content':'Write two files'}]
        await agent.run_agent(configured(tmp_path),history,emit,control=control)
        assert (tmp_path/'first.txt').exists() and not (tmp_path/'second.txt').exists()
        assert any(m['role']=='tool' and m['tool_call_id']=='2' and 'Skipped' in m['content'] for m in history)
    asyncio.run(work())

def test_http_queue_runs_in_order_with_separate_profiles(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path);store.save_config(configured(tmp_path)|{'h2_enabled':True});observed=[]
    async def fake_agent(cfg,task_text,emit,*,profile=None,history=None,control=None,goal=None):
        observed.append((task_text,profile));await asyncio.sleep(.15)
        return 'done'
    monkeypatch.setattr(server,'run_task',fake_agent)
    with TestClient(server.app) as client:
        h={'X-McCode':'1'}
        first=client.post('/api/run',headers=h,json={'message':'first','profile':'main','harness2':True}).json()
        for text in ('second','third'):
            r=client.post('/api/chats/'+first['chat_id']+'/messages',headers=h,json={'message':text,'mode':'queue','profile':'worker'})
            assert r.status_code==200 and r.json()['queued']
        stream=client.get('/api/events/'+first['run_id']).text
        assert 'queued_message' in stream and 'done' in stream
        assert observed==[('first','main'),('second','worker'),('third','worker')]
        assert client.get('/api/chats/'+first['chat_id']+'/queue').json()['items']==[]

def test_stale_settings_cannot_overwrite_external_changes(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path);store.save_config(configured(tmp_path))
    with TestClient(server.app) as c:
        old=c.get('/api/config').json()
        updated=store.config();updated['mcp_servers']['external']={'command':'test'};store.save_config(updated)
        response=c.post('/api/config',headers={'X-McCode':'1'},json=old)
        assert response.status_code==409
        assert 'external' in store.config()['mcp_servers']
