import asyncio,json,time

import pytest

from mccode import agent,model_pacing,schedules,store
from mccode.tools import TOOLS,ToolRuntime


def _cfg(tmp_path):
    return store.DEFAULT|{'workspace':str(tmp_path),'providers':[{'id':'test','base_url':'http://test','api_key':'k'}],
                          'profiles':[{'id':'main','provider':'test','model':'m'}],'default_profile':'main'}


@pytest.fixture
def tmpstore(tmp_path,monkeypatch):
    """Isolate the SQLite store and todos file inside tmp_path."""
    monkeypatch.setattr(store,'DATA',tmp_path)
    monkeypatch.setattr(store,'TODOS_FILE',tmp_path/'todos.json')
    return tmp_path


# ---------- cross-thread references ----------

def test_resolve_thread_full_prefix_and_title(tmpstore):
    store.save_chat('abcdef1234567890','Fix the runpod gateway',[{'role':'user','content':'runpod is down'}])
    store.save_chat('ffffee0011223344','Tidy the sidebar',[{'role':'user','content':'sidebar'}])
    assert store.resolve_thread('abcdef1234567890')['title']=='Fix the runpod gateway'
    assert store.resolve_thread('abcdef')['id']=='abcdef1234567890'
    assert store.resolve_thread('@thread:abcdef12')['id']=='abcdef1234567890'
    assert store.resolve_thread('#thread:ffffee')['id']=='ffffee0011223344'
    assert store.resolve_thread('runpod gateway')['id']=='abcdef1234567890'
    assert store.resolve_thread('zzzzz-no-match') is None

def test_expand_thread_references_omits_images_and_self(tmpstore):
    store.save_chat('aaaabbbbccccdddd','Vision chat',[
        {'role':'user','content':[{'type':'text','text':'look at this'},{'type':'image_url','image_url':{'url':'data:image/png;base64,AAAA'}}]},
        {'role':'assistant','content':'screenshot analyzed'}])
    text,refs=store.expand_thread_references('continue from @thread:aaaabbbb')
    assert refs and refs[0]['id']=='aaaabbbbccccdddd'
    assert 'look at this' in text and 'screenshot analyzed' in text
    assert 'base64' not in text and 'data:image' not in text
    text2,refs2=store.expand_thread_references('x @thread:aaaabbbb',exclude_id='aaaabbbbccccdddd')
    assert refs2==[] and 'Referenced Thread' not in text2

def test_thread_context_list_read_search(tmpstore,tmp_path):
    store.save_chat('1111222233334444','Deploy runbook',[
        {'role':'user','content':'how do I deploy?'},
        {'role':'assistant','content':'run deploy.ps1'}])
    store.save_chat('5555666677778888','UI polish',[{'role':'user','content':'make the sidebar pink'}])
    rt=ToolRuntime(_cfg(tmp_path),None,None)
    listed=asyncio.run(rt.run('thread_context',{'action':'list'}))
    assert {t['short_id'] for t in listed['threads']}=={'11112222','55556666'}
    read=asyncio.run(rt.run('thread_context',{'action':'read','thread_id':'1111'}))
    assert read['title']=='Deploy runbook' and 'deploy.ps1' in read['excerpt']
    found=asyncio.run(rt.run('thread_context',{'action':'search','query':'sidebar pink'}))
    assert found['count']==1 and found['threads'][0]['id']=='5555666677778888'


# ---------- edit_file ----------

def test_edit_file_exact_match_aliases_and_multi(tmp_path):
    f=tmp_path/'a.py';f.write_text('one\ntwo\nthree\n')
    rt=ToolRuntime(_cfg(tmp_path),None,None)
    r=asyncio.run(rt.run('edit_file',{'path':'a.py','old':'two','new':'TWO'}))
    assert f.read_text()=='one\nTWO\nthree\n' and r['replacements']==1
    asyncio.run(rt.run('edit_file',{'path':'a.py','old_string':'three','new_string':'3'}))
    assert '3' in f.read_text()
    with pytest.raises(ValueError,match='not found'):
        asyncio.run(rt.run('edit_file',{'path':'a.py','old':'missing','new':'x'}))
    f.write_text('dup\ndup\n')
    with pytest.raises(ValueError,match='matched 2'):
        asyncio.run(rt.run('edit_file',{'path':'a.py','old':'dup','new':'x'}))
    asyncio.run(rt.run('edit_file',{'path':'a.py','old':'dup','new':'x','replace_all':True}))
    assert f.read_text()=='x\nx\n'


# ---------- todo_write ----------

def test_todo_write_persists_and_emits(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'TODOS_FILE',tmp_path/'todos.json')
    events=[]
    async def emit(e):events.append(e)
    cfg=_cfg(tmp_path)|{'_browser_session':'chat-1'}
    rt=ToolRuntime(cfg,emit,None)
    todos=[{'content':'step 1','status':'completed'},{'content':'step 2','status':'in_progress'}]
    r=asyncio.run(rt.run('todo_write',{'todos':todos}))
    assert r['summary']=='1/2 completed' and cfg['_todos']==todos
    assert json.loads(store.TODOS_FILE.read_text())['chat-1']==todos
    assert any(e['type']=='todo_update' for e in events)
    assert store.load_todos('chat-1')==todos

def test_tools_schema_includes_new_tools():
    names={t['function']['name'] for t in TOOLS}
    assert {'edit_file','todo_write','thread_context'}<=names


# ---------- when_limits_reset schedules ----------

def _insert(data):
    with schedules.connection() as c:
        c.execute('INSERT INTO schedules(id,payload) VALUES(?,?)',(data['id'],json.dumps(data)))

def _row(id):
    with schedules.connection() as c:
        return c.execute('SELECT * FROM schedules WHERE id=?',(id,)).fetchone()

def test_when_limits_reset_trigger(tmpstore):
    from apscheduler.triggers.interval import IntervalTrigger
    assert isinstance(schedules.trigger({'type':'when_limits_reset'}),IntervalTrigger)
    assert isinstance(schedules.trigger({'type':'when_ready','seconds':45}),IntervalTrigger)

def test_when_limits_reset_waits_for_explicit_time(tmpstore):
    _insert({'id':'job1','type':'when_limits_reset','prompt':'do it','run_at':'2999-01-01T00:00:00','timezone':'UTC'})
    asyncio.run(schedules.fire('job1'))
    assert 'waiting until' in _row('job1')['last_status']

def test_when_limits_reset_waits_for_cooldown(tmpstore,monkeypatch):
    monkeypatch.setattr(model_pacing,'profile_cooldown_remaining',lambda cfg,p:120.0)
    _insert({'id':'job2','type':'when_limits_reset','prompt':'do it','timezone':'UTC'})
    asyncio.run(schedules.fire('job2'))
    assert 'cooldown' in _row('job2')['last_status']

def test_when_limits_reset_retries_on_rate_limit(tmpstore,monkeypatch):
    monkeypatch.setattr(model_pacing,'profile_cooldown_remaining',lambda cfg,p:0.0)
    from mccode import server
    async def boom(req):raise RuntimeError('HTTP 429: rate limit exceeded')
    monkeypatch.setattr(server,'launch_run',boom)
    _insert({'id':'job3','type':'when_limits_reset','prompt':'retry me','timezone':'UTC'})
    asyncio.run(schedules.fire('job3'))
    row=_row('job3')
    assert 'waiting for limits to reset' in row['last_status']
    assert json.loads(row['payload'])['id']=='job3'  # the job is retained for the next poll

def test_when_limits_reset_completes_and_disables(tmpstore,monkeypatch):
    monkeypatch.setattr(model_pacing,'profile_cooldown_remaining',lambda cfg,p:0.0)
    from mccode import server
    async def ok(req):return {'chat_id':'c1','run_id':'r1'}
    monkeypatch.setattr(server,'launch_run',ok)
    _insert({'id':'job4','type':'when_limits_reset','prompt':'finish me','timezone':'UTC'})
    async def go():
        server.RUNS['r1']={'task':asyncio.create_task(asyncio.sleep(0)),'events':[]}
        try:
            await schedules.fire('job4')
        finally:
            server.RUNS.pop('r1',None)
    asyncio.run(go())
    assert 'r1' not in server.RUNS
    row=_row('job4')
    assert row['last_status']=='completed'
    assert json.loads(row['payload'])['enabled'] is False


# ---------- model pacing reset headers ----------

def test_retry_after_standard_headers():
    assert model_pacing.retry_after({'retry-after':'30'})==30
    assert model_pacing.retry_after({'x-ratelimit-reset-requests':'1m30s'})==90
    assert model_pacing.retry_after({'x-ratelimit-reset':'60'})==60
    epoch=str(time.time()+45)
    assert 40<model_pacing.retry_after({'anthropic-ratelimit-tokens-reset':epoch})<=45
    assert model_pacing.retry_after({})==0

def test_profile_cooldown_remaining_uses_gate(monkeypatch):
    g=model_pacing.Gate(clock=lambda:100.0)
    g.cooldown_until=160.0
    monkeypatch.setattr(model_pacing,'gate_for',lambda provider,model=None:g)
    cfg={'profiles':[{'id':'main','provider':'p','model':'m'}],'providers':[{'id':'p','base_url':'http://x'}],'default_profile':'main'}
    assert model_pacing.profile_cooldown_remaining(cfg,'main')==60.0
    g.cooldown_until=100.0
    assert model_pacing.profile_cooldown_remaining(cfg,'main')==0.0


# ---------- Jev decision maker ----------

def test_jev_credentials_detection(tmp_path):
    from mccode.harness2 import engine
    cfg=_cfg(tmp_path)
    assert engine._jev_credentials(cfg,'main') is None
    cfg['providers'].append({'id':'jev','base_url':'https://api.typesafe.ai/v1','api_key':'k'})
    cfg['profiles'].append({'id':'jev','provider':'jev','model':'jev-latest'})
    creds=engine._jev_credentials(cfg,'jev')
    assert creds and creds[0]['id']=='jev' and creds[1]['model']=='jev-latest'

def test_jev_decide_maps_choice(tmp_path,monkeypatch):
    from mccode.harness2 import engine
    import httpx2
    class FakeClient:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):return False
        async def post(self,url,json=None,headers=None):
            assert url.endswith('/systemone')
            assert 'CANDIDATE A' in json['state'] and 'CANDIDATE B' in json['state']
            import httpx2 as _h
            return _h.Response(200,json={'model':'jev-1.14.0','answers':{
                'pick':{'type':'choice','choice':'B','confidence':0.9},
                'why':{'answer':'B covers the request completely'}}})
    monkeypatch.setattr(httpx2,'AsyncClient',lambda **kw:FakeClient())
    class RV:
        def __init__(self,t):self.final_text=t;self.files=[]
    pool={'trial1':RV('answer one'),'trial2':RV('answer two')}
    id_map={'A':'trial1','B':'trial2'}
    creds=({'id':'jev','base_url':'https://api.typesafe.ai/v1','api_key':'k'},{'id':'jev','provider':'jev','model':'jev-latest'})
    events=[]
    async def emit(e):events.append(e)
    result=asyncio.run(engine._jev_decide(creds,'do the thing',pool,id_map,emit))
    assert result['chosen_id']=='B' and result['chosen_label']=='trial2' and result['jev'] is True
    assert 'completely' in result['why']


# ---------- research/tool restriction ----------

def test_mixed_research_and_code_task_keeps_full_tools():
    assert agent.is_public_web_research_task('Search YouTube for top GitHub repositories')
    assert not agent.is_public_web_research_task('Find the repo on github, clone it, and inspect the workspace files')
    assert not agent.is_public_web_research_task('Search github for a fix then edit main.py')
