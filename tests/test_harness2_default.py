import asyncio

import pytest

from mccode import chat_queue, server, store
from test_agent import configured

def no_jev_configured(workspace):
    cfg=configured(workspace)
    cfg['profiles']=[profile for profile in cfg['profiles']
                     if str(profile.get('id') or '').strip().casefold()!='jev'
                     and str(profile.get('name') or '').strip().casefold()!='jev']
    return cfg


def h2_configured(workspace):
    cfg=no_jev_configured(workspace) | {'h2_enabled':True}
    cfg['profiles'].append({'id':'jev','name':'JEV','provider':'test','model':'jev-model'})
    return cfg


@pytest.mark.parametrize('requested', [None, True])
def test_launch_uses_harness2_when_opted_in(tmp_path, monkeypatch, requested):
    monkeypatch.setattr(store, 'DATA', tmp_path)
    store.save_config(h2_configured(tmp_path))
    calls=[]

    async def fake_run_task(cfg, task, emit, *, profile=None, control=None, history=None, goal=None):
        calls.append((task, profile, list(history), goal, control))
        return 'completed: '+task

    monkeypatch.setattr(server, 'run_task', fake_run_task)

    async def work():
        request={'message':'ordinary task','chat_id':'always-on'}
        if requested is not None:
            request['harness2']=requested
        result=await server.launch_run(request)
        assert result['harness2'] is True
        await server.RUNS[result['run_id']]['task']

    asyncio.run(work())
    assert len(calls)==1
    task, profile, history, goal, control=calls[0]
    assert task=='ordinary task' and profile is None and goal is None
    assert history[-1]=={'role':'user','content':'ordinary task'}
    assert control.chat_id=='always-on'


@pytest.mark.parametrize('saved,requested', [(True, False), (False, None), (None, None)])
def test_unchecked_runs_single_agent_without_judge(tmp_path, monkeypatch, saved, requested):
    monkeypatch.setattr(store, 'DATA', tmp_path)
    store.save_config(no_jev_configured(tmp_path) | ({'h2_enabled':saved} if saved is not None else {}))
    calls=[]
    async def single(cfg, messages, emit, **kwargs):
        calls.append(cfg['h2_enabled'])
        return 'done'
    monkeypatch.setattr(server, 'run_agent', single)
    async def work():
        request={'message':'ordinary task','chat_id':'direct'}
        if requested is not None:
            request['harness2']=requested
        result=await server.launch_run(request)
        assert result['harness2'] is False
        await server.RUNS[result['run_id']]['task']
    asyncio.run(work())
    assert calls==[False]
    assert store.config()['h2_enabled'] is bool(saved)


def test_launch_forwards_goal_history_and_routes_followups_to_harness2(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'DATA', tmp_path)
    store.save_config(h2_configured(tmp_path))
    calls=[]

    async def fake_run_task(cfg, task, emit, *, profile=None, control=None, history=None, goal=None):
        calls.append((task, list(history), goal))
        if task=='first':
            chat_queue.enqueue(cfg['_browser_session'], 'queued next', 'worker')
        elif task=='queued next':
            chat_queue.enqueue(cfg['_browser_session'], 'use revised request', kind='steer')
        return 'finished '+task

    monkeypatch.setattr(server, 'run_task', fake_run_task)

    async def work():
        result=await server.launch_run({'message':'first','chat_id':'followups',
                                        'goal':True,'goal_max':3})
        await server.RUNS[result['run_id']]['task']
        return result

    result=asyncio.run(work())
    assert result['harness2'] is True
    assert [call[0] for call in calls]==['first','queued next','use revised request']
    for _, history, goal in calls:
        assert goal=={'text':'first','max':3}
        assert history[0]=={'role':'user','content':'first'}
    assert any(message=={'role':'user','content':'use revised request'}
               for message in calls[-1][1])
    events=server.RUNS[result['run_id']]['events']
    assert any(event['type']=='steering_applied' and event['content']=='use revised request'
               for event in events)

def test_parallel_launch_requires_configured_jev_before_creating_chat(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    store.save_config(no_jev_configured(tmp_path) | {'h2_enabled':True})
    async def work():
        with pytest.raises(server.HTTPException) as error:
            await server.launch_run({'message':'must not start without JEV','chat_id':'no-jev'})
        assert error.value.status_code==409
        assert 'profile named JEV' in error.value.detail
    asyncio.run(work())
    assert store.get_chat('no-jev') is None
