import asyncio
import json
import time

import pytest

from mccode.harness2 import engine
from mccode.harness2.rollout import Rollout


async def quiet(event):
    pass


def _patch_skill_catalog(monkeypatch):
    from mccode import agent
    class Catalog:
        def __init__(self, cfg):
            self.entries={'computer-use':('fixture','description: fixture')}
        def read(self, name):
            return 'description: fixture\n'
        def listing(self):
            return []
        def prompt_summary(self):
            return []
        def instructions(self, name):
            return ''
    monkeypatch.setattr(agent,'SkillCatalog',Catalog)


def test_trial_returns_first_deliverable_without_repeating_outer_goal(tmp_path, monkeypatch):
    from mccode import agent, store
    _patch_skill_catalog(monkeypatch)
    calls=[]
    async def complete(cfg,profile,messages,tools=None,**kwargs):
        calls.append(messages)
        assert len(calls)==1, 'A trial must not repeat the persistent outer goal'
        return {'role':'assistant','content':'Verified this attempt; remaining goal work is stated explicitly.'},{}
    monkeypatch.setattr(agent,'completion',complete)
    cfg=store.DEFAULT|{'workspace':str(tmp_path),'_h2_trial':True,'_h2_max_rounds':8,
        'providers':[{'id':'fixture','base_url':'http://fixture','api_key':''}],
        'profiles':[{'id':'fixture','provider':'fixture','model':'fixture'}],
        'default_profile':'fixture'}
    events=[]
    async def emit(event):events.append(event)
    result=asyncio.run(agent.run_agent(cfg,[{'role':'user','content':'Work on a larger goal'}],emit,
        goal={'text':'A larger goal that needs several attempts','max':0}))
    assert result.startswith('Verified this attempt') and len(calls)==1
    assert not any(event['type'] in ('goal_iteration','goal_done') for event in events)


def _items():
    return [(f'trial{i}', {'system_prompt.md':'x'}) for i in range(1,4)]


def test_parallel_quorum_returns_after_two_fast_rollouts_and_cancels_stall(monkeypatch, tmp_path):
    cancelled=asyncio.Event()
    async def fake_rollout(cfg, label, *args, **kwargs):
        if label!='trial3':
            return Rollout(label, ok=True, delivered=True, final_text=label)
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
    monkeypatch.setattr(engine, 'rollout', fake_rollout)

    async def run():
        started=time.monotonic()
        result=await engine._roll_many({'_h2_quorum_grace_seconds':.01,
                                        '_h2_single_grace_seconds':.01}, 'task', _items(),
                                       tmp_path, quiet, solver_profile='main')
        return result, time.monotonic()-started
    result, elapsed=asyncio.run(run())
    assert elapsed < .3 and cancelled.is_set()
    assert {label for label, rv in result.items() if rv.ok and rv.delivered}=={'trial1','trial2'}


def test_parallel_single_success_survives_failed_and_stalled_peers(monkeypatch, tmp_path):
    cancelled=asyncio.Event()
    async def fake_rollout(cfg, label, *args, **kwargs):
        if label=='trial1':
            return Rollout(label, ok=True, delivered=True, final_text='usable')
        if label=='trial2':
            return Rollout(label, error='provider failed')
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
    monkeypatch.setattr(engine, 'rollout', fake_rollout)
    result=asyncio.run(engine._roll_many({'_h2_quorum_grace_seconds':.01,
                                           '_h2_single_grace_seconds':.01}, 'task', _items(),
                                          tmp_path, quiet, solver_profile='main'))
    valid=[rv for rv in result.values() if rv.ok and rv.delivered]
    assert len(valid)==1 and valid[0].label=='trial1' and cancelled.is_set()


def test_parallel_all_fail_has_no_adoptable_rollout(monkeypatch, tmp_path):
    async def fake_rollout(cfg, label, *args, **kwargs):
        return Rollout(label, error='failed '+label)
    monkeypatch.setattr(engine, 'rollout', fake_rollout)
    result=asyncio.run(engine._roll_many({'_h2_quorum_grace_seconds':.01,
                                           '_h2_single_grace_seconds':.01}, 'task', _items(),
                                          tmp_path, quiet, solver_profile='main'))
    assert result and not any(rv.ok and rv.delivered for rv in result.values())


def test_parallel_outer_cancellation_reaps_every_child(monkeypatch, tmp_path):
    cancelled=set()
    async def fake_rollout(cfg, label, *args, **kwargs):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.add(label)
    monkeypatch.setattr(engine, 'rollout', fake_rollout)
    async def run():
        task=asyncio.create_task(engine._roll_many({'_h2_quorum_grace_seconds':.01,
                                                     '_h2_single_grace_seconds':.01}, 'task', _items(),
                                                    tmp_path, quiet, solver_profile='main'))
        await asyncio.sleep(.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(run())
    assert cancelled=={'trial1','trial2','trial3'}


def _answers(*texts, checks=False):
    return {f'trial{i}':Rollout(f'trial{i}', ok=True, delivered=True, final_text=text,
                                checks=[{'tool':'python'}] if checks else [])
            for i,text in enumerate(texts,1)}


def _selection_settings():
    return {'_domain':'general','selector_profile':'main','improver_profile':'main'}


def test_parallel_identical_concise_answers_choose_without_model_or_improver(tmp_path, monkeypatch):
    calls=[]
    async def forbidden(*args, **kwargs):
        calls.append(args)
        raise AssertionError('identical concise answers must not invoke a model')
    monkeypatch.setattr(engine, 'completion', forbidden)
    monkeypatch.setattr(engine, '_improver', forbidden)
    rolls=_answers('same answer', 'same answer')
    async def emit(event): pass
    result=asyncio.run(engine._select({'profiles':[]}, 'current request', 2, 'parallel',
                                       list(rolls), rolls, tmp_path, emit, _selection_settings()))
    assert result['ok'] and result['compact'] and result['why'].startswith('Completed candidates')
    assert calls==[]


def test_parallel_concise_different_answers_use_one_short_judge_with_full_text(tmp_path, monkeypatch):
    seen=[]
    async def judge(cfg, profile, messages, **kwargs):
        seen.append((cfg, profile, messages))
        candidates=json.loads(messages[-1]['content'])['candidates']
        return {'role':'assistant','content':json.dumps({'choice':next(key for key,value in candidates.items() if value=='correct full answer'),
                                                         'why':'more correct'})}, {}
    async def forbidden(*args, **kwargs):
        raise AssertionError('concise candidates must not use the file-based improver')
    monkeypatch.setattr(engine, 'completion', judge)
    monkeypatch.setattr(engine, '_improver', forbidden)
    rolls=_answers('incorrect answer', 'correct full answer')
    cfg={'profiles':[{'id':'main','max_tokens':9000}], 'max_tokens':9000}
    async def emit(event): pass
    result=asyncio.run(engine._select(cfg, 'current request', 2, 'parallel', list(rolls), rolls,
                                       tmp_path, emit, _selection_settings()))
    assert result['ok'] and result['compact'] and rolls[result['chosen_label']].final_text=='correct full answer'
    assert len(seen)==1
    judge_cfg, profile, messages=seen[0]
    payload=json.loads(messages[-1]['content'])
    assert profile=='main' and payload['request']=='current request'
    assert set(payload['candidates'].values())=={'incorrect answer','correct full answer'}
    assert judge_cfg['_model_wait_budget']==5 and judge_cfg['_model_attempts']==1


def test_parallel_invalid_compact_judge_id_fails_without_selection(tmp_path, monkeypatch):
    async def judge(*args, **kwargs):
        return {'role':'assistant','content':'{"choice":"unknown","why":"bad"}'}, {}
    monkeypatch.setattr(engine, 'completion', judge)
    rolls=_answers('one', 'two')
    async def emit(event): pass
    result=asyncio.run(engine._select({'profiles':[{'id':'main'}]}, 'current request', 2, 'parallel',
                                       list(rolls), rolls, tmp_path, emit, _selection_settings()))
    assert not result['ok'] and 'unknown candidate' in result['error']


def test_parallel_command_evidence_uses_full_file_selector(tmp_path, monkeypatch):
    called=[]
    async def full_selector(cfg, mission, ctx, label, emit, profile):
        called.append((cfg, label))
        return '```choice\nA\n```\n<why>checked command output</why>', tmp_path
    monkeypatch.setattr(engine, '_improver', full_selector)
    async def forbidden(*args, **kwargs):
        raise AssertionError('checked candidates must not use concise judging')
    monkeypatch.setattr(engine, 'completion', forbidden)
    rolls=_answers('one', 'two', checks=True)
    async def emit(event): pass
    result=asyncio.run(engine._select({'profiles':[{'id':'main'}]}, 'request', 2, 'parallel',
                                       list(rolls), rolls, tmp_path, emit, _selection_settings()))
    assert result['ok'] and not result.get('compact') and len(called)==1
    assert called[0][0]['_h2_max_rounds']==8 and called[0][0]['_h2_stage_timeout']==60



def _agent_config(tmp_path, **extra):
    from mccode import store
    return store.DEFAULT|{'workspace':str(tmp_path),
        'providers':[{'id':'fixture','base_url':'http://fixture','api_key':''}],
        'profiles':[{'id':'fixture','provider':'fixture','model':'fixture'}],
        'default_profile':'fixture','auto_fallback':False,**extra}


def _files_call(index):
    return {'id':f'files{index}','type':'function','function':{'name':'files','arguments':'{"path":"."}'}}


def test_h2_max_rounds_bounds_restricted_selector_tool_loop(tmp_path, monkeypatch):
    from mccode import agent
    calls=0
    async def complete(cfg,profile,messages,tools=None,**kwargs):
        nonlocal calls
        calls+=1
        return {'role':'assistant','tool_calls':[_files_call(calls)]},{}
    monkeypatch.setattr(agent,'completion',complete)
    cfg=_agent_config(tmp_path,_h2_restricted={'writable':[]},_h2_max_rounds=2)
    async def run():
        async def emit(event):pass
        return await asyncio.wait_for(agent.run_agent(cfg,[{'role':'user','content':'Compare evidence'}],emit),1)
    with pytest.raises(RuntimeError,match='round limit'):
        asyncio.run(run())
    assert calls==2


def test_h2_max_rounds_allows_final_answer_within_limit(tmp_path, monkeypatch):
    from mccode import agent
    calls=0
    async def complete(cfg,profile,messages,tools=None,**kwargs):
        nonlocal calls
        calls+=1
        if calls==1:return {'role':'assistant','tool_calls':[_files_call(calls)]},{}
        return {'role':'assistant','content':'```choice\nA\n```\n<why>enough evidence</why>'},{}
    monkeypatch.setattr(agent,'completion',complete)
    cfg=_agent_config(tmp_path,_h2_restricted={'writable':[]},_h2_max_rounds=2)
    async def run():
        async def emit(event):pass
        return await agent.run_agent(cfg,[{'role':'user','content':'Compare evidence'}],emit)
    assert asyncio.run(run()).startswith('```choice')
    assert calls==2


def test_ordinary_chat_has_no_hidden_h2_round_limit(tmp_path, monkeypatch):
    from mccode import agent
    _patch_skill_catalog(monkeypatch)
    calls=0
    async def complete(cfg,profile,messages,tools=None,**kwargs):
        nonlocal calls
        calls+=1
        if calls<=3:return {'role':'assistant','tool_calls':[_files_call(calls)]},{}
        return {'role':'assistant','content':'ordinary chat finished'},{}
    monkeypatch.setattr(agent,'completion',complete)
    cfg=_agent_config(tmp_path)
    async def run():
        async def emit(event):pass
        return await agent.run_agent(cfg,[{'role':'user','content':'Normal chat work'}],emit)
    assert asyncio.run(run())=='ordinary chat finished'
    assert calls==4


def test_model_wait_budget_rejects_long_provider_cooldown(tmp_path):
    from mccode import agent
    from mccode.model_pacing import gate_for
    cfg=_agent_config(tmp_path,_model_wait_budget=.01)
    async def run():
        selected,provider=agent.profile_config(cfg,'fixture')
        gate=gate_for(provider,selected.get('model'))
        gate.cooldown_until=gate.clock()+10
        with pytest.raises(RuntimeError,match='cooldown'):
            await agent.completion(cfg,'fixture',[{'role':'user','content':'hi'}])
    asyncio.run(run())


def test_parallel_workers_do_not_get_selector_round_or_stage_caps(monkeypatch, tmp_path):
    captured=[]
    async def fake_roll_many(cfg, task_text, items, work, emit, *, solver_profile):
        captured.append(cfg)
        return {}
    monkeypatch.setattr(engine,'_roll_many',fake_roll_many)
    st={'_domain':'general','solver_profile':'main'}
    result=asyncio.run(engine.run_concurrent({'profiles':[]},'task',2,base_tree={'system_prompt.md':'x'},
                                             work=tmp_path,emit=quiet,st=st))
    assert result['rollouts']=={} and len(captured)==1
    assert captured[0]['_model_wait_budget']==15
    assert '_h2_max_rounds' not in captured[0]
    assert '_h2_stage_timeout' not in captured[0]


def test_h2_stage_timeout_bounds_improver_wall_time_despite_activity(tmp_path, monkeypatch):
    async def active_but_never_done(cfg,history,emit,*args,**kwargs):
        while True:
            await emit({'type':'delta','content':'still working'})
            await asyncio.sleep(.005)
    monkeypatch.setattr(engine,'run_agent',active_but_never_done)
    cfg={'_h2_stage_timeout':.03,'_h2_idle_timeout':30}
    async def run():
        started=time.monotonic()
        with pytest.raises(TimeoutError,match='stage wall timeout'):
            await asyncio.wait_for(engine._improver(cfg,'mission',tmp_path/'ctx','select.parallel2',quiet,'main'),1)
        return time.monotonic()-started
    assert asyncio.run(run())<.5
