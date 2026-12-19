import asyncio
import json
import pytest
from mccode import agent, store, persist_text, chat_queue

class Controller:
    def __init__(self):
        self.changed=asyncio.Event()
        self.resume=asyncio.Event();self.resume.set()
        self.goal_paused=False
        self.items=[];self.compaction=None
    def pending(self):return bool(self.items)
    def drain(self):
        self.changed.clear()
        items,self.items=self.items,[]
        return items
    def steer(self):
        self.items.append(dict(id='correct',message='Use the new requirements'))
        self.changed.set()

def test_plain_markers():
    assert persist_text.parse('[[DONE]]\nmore')[0]=='continue'
    assert persist_text.parse('[[WAIT 90 poll progress]]')==('wait',dict(seconds=90,reason='poll progress'))
    assert persist_text.parse('[[WAIT 0 spin]]')[0]=='continue'
    assert persist_text.parse('[[BLOCKED]]')[0]=='blocked'

@pytest.mark.parametrize('kind',['native','text','stop','blocked','pause'])
def test_loop(tmp_path,monkeypatch,kind):
    cfg=store.DEFAULT|{'workspace':str(tmp_path),'providers':[dict(id='fixture',base_url='http://test.invalid',api_key='fixture')],'profiles':[dict(id='local',provider='fixture',model='mock-local-model')],'default_profile':'local','mcp_servers':{},'_todos':[]}
    events=[];sent=[];history=[{'role':'user','content':'Check periodically until ready'}]
    async def test():
        control=Controller();resting=asyncio.Event()
        async def emit(e):
            events.append(e)
            if e['type']=='persistent_rest':resting.set()
        async def complete(cfg,profile,messages,tools=None,**kwargs):
            if kind=='text' and tools:raise ValueError('Model does not support tools')
            sent.append(json.dumps(messages))
            if kind=='blocked':return {'role':'assistant','content':'Need input\n[[BLOCKED]]'},{}
            if len(sent)==1:
                if kind=='text':return {'role':'assistant','content':'[[WAIT 600 check again]]'},{}
                assert 'persistent_rest' in [t['function']['name'] for t in tools]
                return {'role':'assistant','content':'','tool_calls':[dict(id='rest',type='function',function={'name':'persistent_rest','arguments':json.dumps({'seconds':600,'reason':'Poll later'})})]},{}
            assert len(sent)==2
            return {'role':'assistant','content':'Verified\n[[DONE]]'},{}
        monkeypatch.setattr(agent,'completion',complete)
        job=asyncio.create_task(agent.run_agent(cfg,history,emit,control=control,goal=dict(text='Check periodically until ready',max=5,persistent=True)))
        if kind=='blocked':
            await job
            assert len(sent)==1 and not any(e['type']=='goal_done' for e in events)
            return
        for _ in range(100):
            if job.done():await job;pytest.fail(str(events[-3:]))
            if resting.is_set():break
            await asyncio.sleep(.025)
        assert resting.is_set(),events[-3:]
        await asyncio.sleep(.08)
        assert len(sent)==1
        if kind=='stop':
            job.cancel()
            with pytest.raises(asyncio.CancelledError):await job
            assert len(sent)==1
            return
        if kind=='pause':control.goal_paused=True;control.resume.clear()
        control.steer()
        if kind=='pause':
            await asyncio.sleep(.15)
            assert len(sent)==1
            control.goal_paused=False;control.resume.set()
        await asyncio.wait_for(job,4)
        assert len(sent)==2 and 'Use the new requirements' in sent[1]
        assert any(e['type']=='goal_done' for e in events)
    asyncio.run(test())

def test_text_adapter():
    async def check():
        events=[];calls=[]
        async def emit(e):events.append(e)
        async def respond(prompt):calls.append(prompt);return 'Ready\n[[DONE]]'
        await persist_text.run(dict(text='Look for the result',max=4),[],Controller(),emit,respond)
        assert 'Look for the result' in calls[0] and events[-1]['type']=='goal_done'
    asyncio.run(check())


