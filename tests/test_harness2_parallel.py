import asyncio
from pathlib import Path

from mccode import store
from mccode.harness2 import engine, library as h2lib, rollout as h2rollout


def configured(workspace):
    return store.DEFAULT|{
        'workspace':str(workspace), 'providers':[{'id':'test','base_url':'http://test','api_key':'key'}],
        'profiles':[{'id':'main','provider':'test','model':'model'},
                    {'id':'jev','name':'JEV','provider':'test','model':'jev-model'}], 'default_profile':'main',
        'mcp_servers':{}, 'harness2':{'mode':'parallel','k':3,'classify':False,'reflect':False},
    }


def test_parallel_defaults_are_three_concurrent_trials():
    settings=engine.settings({})
    assert settings['mode']=='parallel' and settings['k']==3


def test_parallel_rollouts_enter_together_and_use_independent_workspaces(tmp_path, monkeypatch):
    source=tmp_path/'project';source.mkdir();(source/'input.txt').write_text('source')
    snapshot=tmp_path/'snapshot';manifest,_=h2rollout._seed_workspace(source,snapshot)
    entered=set();all_entered=asyncio.Event();release=asyncio.Event();workspaces={}

    async def fake_agent(cfg, history, emit, profile=None, depth=0, name='', **kwargs):
        label=name.removeprefix('h2:')
        entered.add(label);workspaces[label]=Path(cfg['workspace'])
        if len(entered)==3:all_entered.set()
        await release.wait()
        Path(cfg['workspace'],'result.txt').write_text(label)
        return label

    monkeypatch.setattr(h2rollout,'run_agent',fake_agent)
    cfg=configured(source)|{'_h2_snapshot':str(snapshot),'_h2_manifest':manifest}
    async def emit(event): pass
    async def run():
        task=asyncio.create_task(engine.run_concurrent(cfg,'solve',3,base_tree=engine.default_tree(),
                                                        work=tmp_path/'run',emit=emit,
                                                        st={'_domain':'general','solver_profile':'main'}))
        await asyncio.wait_for(all_entered.wait(),.5)
        assert not task.done()
        release.set()
        return await task
    result=asyncio.run(run())
    assert set(result['rollouts'])=={'trial1','trial2','trial3'}
    assert len(set(workspaces.values()))==3
    assert all((path/'input.txt').read_text()=='source' for path in workspaces.values())
    assert [result['rollouts'][label].files for label in sorted(result['rollouts'])]==[['result.txt']]*3


def test_parallel_selection_applies_only_chosen_and_excludes_failed(tmp_path, monkeypatch):
    workspace=tmp_path/'project';workspace.mkdir();(workspace/'input.txt').write_text('source')
    monkeypatch.setattr(engine,'DATA',tmp_path/'data');monkeypatch.setattr(h2lib,'DATA',tmp_path/'data')
    calls=[]
    trial_profiles=[]
    judge_profiles=[]
    async def fake_agent(cfg, history, emit, profile=None, depth=0, name='', **kwargs):
        calls.append(name)
        if name.startswith('h2:trial'):
            trial_profiles.append(profile)
        elif name.startswith('h2:select'):
            judge_profiles.append(profile)
        root=Path(cfg['workspace'])
        if name.startswith('h2:select'):
            chosen=next(path.parent.parent.name for path in (root/'context'/'candidates').glob('*/files/result.txt')
                        if path.read_text()=='trial2')
            return f'```choice\n{chosen}\n```\n<why>selected evidence</why>'
        label=name.removeprefix('h2:')
        if label=='trial3':raise RuntimeError('candidate failed')
        (root/'result.txt').write_text(label)
        return label
    monkeypatch.setattr(engine,'run_agent',fake_agent)
    monkeypatch.setattr(h2rollout,'run_agent',fake_agent)
    async def emit(event): pass
    cfg=configured(workspace)
    cfg['harness2']['solver_profile']='stale-saved-profile'
    final=asyncio.run(engine.run_task(cfg,'solve',emit))
    assert 'Harness² adopted' in final
    assert (workspace/'result.txt').read_text()=='trial2'
    record=next((tmp_path/'data'/'harness2'/'runs').iterdir())
    summary=__import__('json').loads((record/'summary.json').read_text())
    assert summary['selection']['chosen_label']=='trial2'
    failed=__import__('json').loads((record/'rollouts'/'trial3'/'status.json').read_text())
    assert failed['ok'] is False
    assert calls.count('h2:select.parallel3')==1
    assert set(calls)=={'h2:trial1','h2:trial2','h2:trial3','h2:select.parallel3'}
    assert trial_profiles==['main','main','main']
    assert judge_profiles==['jev']


def test_parallel_selector_failure_never_applies_a_candidate(tmp_path, monkeypatch):
    workspace=tmp_path/'project';workspace.mkdir();(workspace/'input.txt').write_text('source')
    monkeypatch.setattr(engine,'DATA',tmp_path/'data');monkeypatch.setattr(h2lib,'DATA',tmp_path/'data')
    async def fake_agent(cfg, history, emit, profile=None, depth=0, name='', **kwargs):
        if name.startswith('h2:select'):return 'no valid choice'
        Path(cfg['workspace'],'result.txt').write_text(name.removeprefix('h2:'))
        return 'candidate'
    monkeypatch.setattr(engine,'run_agent',fake_agent)
    monkeypatch.setattr(h2rollout,'run_agent',fake_agent)
    async def emit(event): pass
    final=asyncio.run(engine.run_task(configured(workspace),'solve',emit))
    assert 'nothing was adopted' in final
    assert not (workspace/'result.txt').exists()


def test_parallel_trials_use_composer_model_and_configured_jev_judge(tmp_path,monkeypatch):
    workspace=tmp_path/'project';workspace.mkdir();(workspace/'input.txt').write_text('source')
    monkeypatch.setattr(engine,'DATA',tmp_path/'data');monkeypatch.setattr(h2lib,'DATA',tmp_path/'data')
    cfg=configured(workspace)
    cfg['profiles'].append({'id':'manual-judge','name':'Manual judge','provider':'test','model':'judge-model'})
    cfg['harness2']['solver_profile']='stale-solver'
    cfg['harness2']['selector_profile']='manual-judge'
    profiles={}
    async def fake_agent(cfg,history,emit,profile=None,depth=0,name='',**kwargs):
        profiles[name]=profile
        if name.startswith('h2:select'):
            candidate=next(path.parent.parent.name for path in (Path(cfg['workspace'])/'context'/'candidates').glob('*/files/result.txt')
                           if path.read_text()=='trial2')
            return f'```choice\n{candidate}\n```\n<why>manual judge selected the strongest candidate</why>'
        label=name.removeprefix('h2:')
        Path(cfg['workspace'],'result.txt').write_text(label)
        return label
    monkeypatch.setattr(engine,'run_agent',fake_agent)
    monkeypatch.setattr(h2rollout,'run_agent',fake_agent)
    async def emit(event):pass
    asyncio.run(engine.run_task(cfg,'solve',emit))
    assert [profiles[f'h2:trial{i}'] for i in range(1,4)]==['main']*3
    assert profiles['h2:select.parallel3']=='jev'
