import asyncio
import pytest
from mccode import missions as m, bot_runtime, team_assignments, tools

@pytest.fixture
def context(monkeypatch,tmp_path):
    bots=[dict(id=i,name='Worker '+i,role='developer',model_profile_id='p',instructions='check output',
               allowed_builtin_tools=['bot_computer'],allowed_mcp_servers=[]) for i in ['a','b']]
    bots.append(dict(id='manager',is_manager=True))
    cfg=dict(workspace=str(tmp_path),profiles=[dict(id='p')],_roster_snapshot=dict(bots=bots))
    monkeypatch.setattr(m.store,'DATA',tmp_path)
    monkeypatch.setattr(m.store,'config',lambda:cfg)
    return cfg

def plan(cfg):
    return dict(title='test',workspace=cfg['workspace'],parallel=3,steps=[
        dict(id='build',bot_id='a',task='build',review=True,checks=['proof']),
        dict(id='inspect',bot_id='a',task='inspect'),
        dict(id='compare',bot_id='b',task='compare'),
        dict(id='release',bot_id='b',task='release',after=['build','compare'])])

class Request:
    def __init__(self,**body):self.body=body
    async def json(self):return self.body

def test_validation(context):
    for invalid in [dict(bot_id='manager'),dict(bot_id='missing'),dict(after=['build']),dict(after=['release']),
                    dict(id='release'),dict(checks=['']),dict(task=''),dict(after=['?'])]:
        p=plan(context)
        p['steps'][0].update(invalid)
        with pytest.raises(ValueError):m.validate(p,context)

def test_execution(context,monkeypatch):
    busy=set()
    seen=[]
    async def fake(cfg,messages,emit,profile,depth,name):
        worker=cfg['_roster_bot']['id']
        assert worker not in busy and depth==1 and cfg['_roster_delegation_disabled']
        assert cfg['_roster_allowed_builtin_tools']=={'bot_computer'}
        busy.add(worker)
        seen.append(messages[-1]['content'])
        await emit({'type':'tool_start','tool':'bot_computer'})
        await asyncio.sleep(.02)
        busy.remove(worker)
        return 'proof '+worker
    monkeypatch.setattr(m.agent,'run_agent',fake)
    async def case():
        job=await m.command(Request(action='launch',plan=plan(context)))
        mid=job['id']
        await m._tasks[mid][1]
        j=await m.detail(mid)
        assert j['state']=='waiting' and len(seen)==3
        assert j['steps'][0]['state']=='review' and j['steps'][3]['state']=='pending'
        await m.command(Request(action='reject',id=mid,revision=j['revision'],step='build',reason='Reproduce it'))
        if mid in m._tasks:await m._tasks[mid][1]
        j=await m.detail(mid)
        await m.command(Request(action='retry',id=mid,step='build',revision=j['revision'],bot_id='b',task='reproduce'))
        await m._tasks[mid][1]
        j=await m.detail(mid)
        assert j['steps'][0]['attempts'][0]['error']=='Reproduce it'
        assert j['steps'][0]['bot_id']=='b'
        await m.command(Request(action='approve',id=mid,step='build',revision=j['revision']))
        await m._tasks[mid][1]
        assert (await m.listing())[0]['state']=='done'
        assert len(seen)==5 and seen[-1].startswith('release') and 'proof b' in seen[-1]
        with m.store.db() as db:
            rows=team_assignments.list_assignments(db,chat_id=mid)
            assert len(rows)==5 and all(r['status']=='completed' for r in rows)
        with pytest.raises(ValueError):m.get(mid,'other')
    asyncio.run(case())

def test_pause_cancel(context,monkeypatch):
    signal=asyncio.Event()
    async def wait(*args):
        signal.set()
        await asyncio.sleep(60)
    monkeypatch.setattr(m.agent,'run_agent',wait)
    async def case():
        job=await m.command(Request(action='launch',plan=plan(context)))
        await asyncio.wait_for(signal.wait(),2)
        for action in ('pause','resume','stop'):
            await m.command(Request(action=action,id=job['id'],revision=job['revision']))
        assert job['state']=='stopped' and not m._tasks and not m._busy
    asyncio.run(case())

def test_failed_checks_and_restart(context,monkeypatch):
    async def no_proof(*args):return 'incomplete'
    monkeypatch.setattr(m.agent,'run_agent',no_proof)
    async def case():
        j=await m.command(Request(action='launch',plan=plan(context)))
        await m._tasks[j['id']][1]
        assert j['steps'][0]['state']=='failed' and j['steps'][-1]['state']=='pending'
        j.update(boot='old',state='running')
        j['steps'][0]['state']='running'
        m.save(j)
        resumed=await m.detail(j['id'])
        assert resumed['state']=='paused'
        assert 'Interrupted' in resumed['steps'][0]['error']
    asyncio.run(case())

def test_package_tool(monkeypatch,context):
    async def start():return {}
    async def ssh(script,**kwargs):
        assert 'doas -n /sbin/apk --no-cache add' in script and not kwargs['workspace']
        return 0,'verified jq\nverified tree\n',''
    monkeypatch.setattr(bot_runtime,'start',start)
    monkeypatch.setattr(bot_runtime,'_ssh',ssh)
    for bad in ([],['-u'],[';halt'],['a.apk'],['/bin/foo'],['echo $(test)'],['name\nid'],['--allow-untrusted']):
        with pytest.raises(ValueError):bot_runtime.package_names(bad)
    for settings in [{'_h2_trial':True},{'_roster_allowed_builtin_tools':[]}]:
        rt=tools.ToolRuntime(context|settings,None,None)
        with pytest.raises(ValueError):asyncio.run(rt.run('bot_computer',{'action':'install','packages':['jq']}))
    rt=tools.ToolRuntime(context|{'_roster_allowed_builtin_tools':['bot_computer']},None,None)
    assert asyncio.run(rt.run('bot_computer',{'action':'install','packages':['jq','tree','jq']}))['ok']

