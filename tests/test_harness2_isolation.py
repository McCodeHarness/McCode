import asyncio,json,os,sys,time
from pathlib import Path

import pytest

from mccode import store
from mccode.harness2 import engine, library as h2lib, rollout as h2rollout
from mccode.tools import ToolRuntime
from mccode import terminal_service


def configured(workspace,k=2):
    return store.DEFAULT|{
        'workspace':str(workspace),
        'providers':[{'id':'test','base_url':'http://test','api_key':'key'}],
        'profiles':[{'id':'main','provider':'test','model':'model'},
                    {'id':'jev','name':'JEV','provider':'test','model':'jev-model'}],
        'default_profile':'main','mcp_servers':{},
        'harness2':{'mode':'parallel','k':k,'classify':False,'reflect':False},
    }


def make_project(root):
    root.mkdir()
    (root/'src').mkdir()
    (root/'src'/'app.txt').write_text('original',encoding='utf-8')
    (root/'tests').mkdir()
    (root/'tests'/'test_sample.py').write_text(
        "from pathlib import Path\n"
        "def test_trial_source_file():\n"
        "    assert Path('src/app.txt').read_text(encoding='utf-8').startswith('trial')\n",
        encoding='utf-8')


def test_parallel_trials_isolate_absolute_project_writes_until_selection(tmp_path,monkeypatch):
    """Reproduce the live failure: both candidates use the same absolute source path."""
    source=tmp_path/'project';make_project(source)
    source_file=source/'src'/'app.txt'
    monkeypatch.setattr(engine,'DATA',tmp_path/'data')
    monkeypatch.setattr(h2lib,'DATA',tmp_path/'data')
    monkeypatch.setattr(terminal_service,'auto_elevate_enabled',lambda:False)
    entered=set();both_entered=asyncio.Event();write_results={};tool_results={}

    async def fake_agent(cfg,history,emit,profile=None,depth=0,name='',**kwargs):
        root=Path(cfg['workspace'])
        if name.startswith('h2:select'):
            chosen=next(path.parent.parent.parent.name for path in (root/'context'/'candidates').glob('*/files/src/app.txt')
                        if path.read_text(encoding='utf-8')=='trial2')
            return f'```choice\n{chosen}\n```\n<why>trial2 has the selected artifact</why>'
        label=name.removeprefix('h2:')
        assert label in ('trial1','trial2')
        # The user task names the original absolute file. Before the trial starts,
        # Harness² must make that reference denote this trial's private copy.
        history_text=history[-1]['content'].replace(chr(92),'/').casefold()
        assert source_file.as_posix().casefold() not in history_text
        assert (root/'src'/'app.txt').as_posix().casefold() in history_text
        rt=ToolRuntime(cfg,emit,None)
        entered.add(label)
        if len(entered)==2:both_entered.set()
        await asyncio.wait_for(both_entered.wait(),5)
        write_results[label]=await rt.run('write_file',{'path':str(source_file),'content':label})
        code=("from pathlib import Path\n"
              f"p=Path(r'{source_file}')\n"
              f"assert p.read_text(encoding='utf-8') == {label!r}, p.read_text(encoding='utf-8')\n"
              "print('python absolute path check passed')\n")
        python_result=await rt.run('python',{'code':code,'cwd':str(source),'timeout':20})
        command=(
            f"$sourceFile = '{source_file.as_posix()}'; "
            f"if ((Get-Content -Raw -LiteralPath $sourceFile).Trim() -ne '{label}') {{ exit 9 }}; "
            f"& '{sys.executable}' -m pytest tests/test_sample.py -q"
        )
        terminal_result=await rt.run('terminal',{'command':command,'cwd':str(source),'timeout':40})
        outside=tmp_path/(label+'-outside-write.txt')
        try:
            await rt.run('write_file',{'path':str(outside),'content':'must not escape'})
            outside_write_error=''
        except ValueError as exc:
            outside_write_error=str(exc)
        tool_results[label]={'python':python_result,'terminal':terminal_result,
                             'outside_write_error':outside_write_error,'outside':outside}
        return label

    monkeypatch.setattr(engine,'run_agent',fake_agent)
    monkeypatch.setattr(h2rollout,'run_agent',fake_agent)
    async def emit(event):pass

    task=f'Update {source_file.as_posix()} and run the project tests.'
    final=asyncio.run(engine.run_task(configured(source),task,emit))

    assert 'Harness² adopted' in final
    assert (source/'src'/'app.txt').read_text(encoding='utf-8')=='trial2'
    assert 'trial1' not in (source/'src'/'app.txt').read_text(encoding='utf-8')
    for label in ('trial1','trial2'):
        written=Path(write_results[label]['written'])
        assert written.name=='app.txt' and written.parents[2].name==label
        results=tool_results[label]
        assert results['python']['exit_code']==0,results['python']['output']
        assert results['terminal']['exit_code']==0,results['terminal']['output']
        assert 'passed' in results['terminal']['output']
        assert Path(results['terminal']['cwd']).resolve()==written.parents[1].resolve()
        assert results['outside_write_error']
        assert not results['outside'].exists()
    record=next((tmp_path/'data'/'harness2'/'runs').iterdir())
    summary=json.loads((record/'summary.json').read_text(encoding='utf-8'))
    assert summary['selection']['chosen_label']=='trial2'
    assert summary['applied']==['src/app.txt']
    assert not summary['apply_error']
    for label in ('trial1','trial2'):
        status=json.loads((record/'rollouts'/label/'status.json').read_text(encoding='utf-8'))
        assert status['files']==['src/app.txt']
        checks=json.loads((record/'rollouts'/label/'checks.json').read_text(encoding='utf-8'))
        assert {check['tool'] for check in checks}=={'python','terminal'}


def trial_cfg(workspace,source):
    return store.DEFAULT|{'workspace':str(workspace),'mcp_servers':{},
                          '_h2_trial':True,'_h2_source_workspace':str(source)}


@pytest.mark.skipif(os.name!='nt',reason='Windows terminal lifecycle')
def test_parallel_trial_terminals_overlap_keep_cwd_and_separate_logs(tmp_path,monkeypatch):
    monkeypatch.setattr(terminal_service,'auto_elevate_enabled',lambda:False)
    source=tmp_path/'source';source.mkdir()
    ws1=tmp_path/'trial-one';ws1.mkdir()
    ws2=tmp_path/'trial-two';ws2.mkdir()
    cfg1=trial_cfg(ws1,source);cfg2=trial_cfg(ws2,source)
    rt1=ToolRuntime(cfg1,None,None);rt2=ToolRuntime(cfg2,None,None)

    async def work():
        try:
            await asyncio.gather(
                rt1.run('terminal',{'command':'Write-Output READY_ONE','cwd':str(source),'timeout':12}),
                rt2.run('terminal',{'command':'Write-Output READY_TWO','cwd':str(source),'timeout':12}))
            started=time.perf_counter()
            one,two=await asyncio.gather(
                rt1.run('terminal',{'command':'Start-Sleep -Seconds 2; Write-Output TRIAL_ONE','cwd':str(source),'timeout':12}),
                rt2.run('terminal',{'command':'Start-Sleep -Seconds 2; Write-Output TRIAL_TWO','cwd':str(source),'timeout':12}))
            elapsed=time.perf_counter()-started
            assert one['exit_code']==0 and two['exit_code']==0
            assert 'TRIAL_ONE' in one['output'] and 'TRIAL_TWO' in two['output']
            assert elapsed<3.8,f'independent trial terminals serialized for {elapsed:.2f}s'
            assert Path(one['cwd']).resolve()==ws1.resolve()
            assert Path(two['cwd']).resolve()==ws2.resolve()
            t1=cfg1.get('_h2_terminal');t2=cfg2.get('_h2_terminal')
            assert t1 is not None and t2 is not None and t1 is not t2
            log1='\n'.join(str(e.get('text',''))+str(e.get('command','')) for e in t1.events)
            log2='\n'.join(str(e.get('text',''))+str(e.get('command','')) for e in t2.events)
            assert 'TRIAL_ONE' in log1 and 'TRIAL_ONE' not in log2
            assert 'TRIAL_TWO' in log2 and 'TRIAL_TWO' not in log1
            return t1,t2
        finally:
            for cfg in (cfg1,cfg2):
                terminal=cfg.get('_h2_terminal')
                if terminal is not None:await terminal.kill()
            await terminal_service.terminal().kill()
    t1,t2=asyncio.run(work())
    assert not t1.state()['shell_alive'] and not t2.state()['shell_alive']



@pytest.mark.skipif(os.name!='nt',reason='Windows terminal lifecycle')
def test_trial_terminal_does_not_block_normal_shared_terminal(tmp_path,monkeypatch):
    monkeypatch.setattr(terminal_service,'auto_elevate_enabled',lambda:False)
    source=tmp_path/'source';source.mkdir()
    trial=tmp_path/'trial';trial.mkdir()
    cfg=trial_cfg(trial,source)
    rt=ToolRuntime(cfg,None,None)

    async def work():
        try:
            await rt.run('terminal',{'command':'Write-Output READY_TRIAL','cwd':str(source),'timeout':12})
            await terminal_service.execute({'command':'Write-Output READY_SHARED','cwd':str(tmp_path),'timeout':12})
            started=time.perf_counter()
            trial_result,shared_result=await asyncio.gather(
                rt.run('terminal',{'command':'Start-Sleep -Seconds 2; Write-Output TRIAL_SIDE','cwd':str(source),'timeout':12}),
                terminal_service.execute({'command':'Start-Sleep -Seconds 2; Write-Output SHARED_SIDE','cwd':str(tmp_path),'timeout':12}))
            elapsed=time.perf_counter()-started
            assert trial_result['exit_code']==0 and shared_result['exit_code']==0
            assert 'TRIAL_SIDE' in trial_result['output'] and 'SHARED_SIDE' in shared_result['output']
            assert elapsed<3.8,f'trial terminal blocked the shared terminal for {elapsed:.2f}s'
            assert Path(trial_result['cwd']).resolve()==trial.resolve()
            assert Path(shared_result['cwd']).resolve()==tmp_path.resolve()
        finally:
            terminal=cfg.get('_h2_terminal')
            if terminal is not None:await terminal.kill()
            await terminal_service.terminal().kill()
    asyncio.run(work())

@pytest.mark.skipif(os.name!='nt',reason='Windows terminal lifecycle')
def test_rollout_cancellation_cleans_up_private_trial_terminal(tmp_path,monkeypatch):
    monkeypatch.setattr(terminal_service,'auto_elevate_enabled',lambda:False)
    source=tmp_path/'source';source.mkdir()
    snapshot=tmp_path/'snapshot';snapshot.mkdir()
    cfg=configured(source,k=1)|{'_h2_snapshot':str(snapshot),'_h2_manifest':{}}
    seen=[];started=asyncio.Event()

    async def fake_agent(child_cfg,history,emit,*args,**kwargs):
        seen.append(child_cfg)
        rt=ToolRuntime(child_cfg,emit,None)
        command=asyncio.create_task(rt.run('terminal',{'command':'Start-Sleep -Seconds 30','timeout':60}))
        started.set()
        return await command

    monkeypatch.setattr(h2rollout,'run_agent',fake_agent)
    async def work():
        task=asyncio.create_task(h2rollout.rollout(cfg,'cancel','task',None,tmp_path/'run',None))
        await asyncio.wait_for(started.wait(),5)
        await asyncio.sleep(.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        terminal=seen[0].get('_h2_terminal')
        assert terminal is not None
        assert not terminal.state()['shell_alive']
    asyncio.run(work())

def test_trial_path_mapper_rewrites_root_mentions_and_confines_writes(tmp_path):
    from mccode.harness2.isolation import TrialIsolation
    source=tmp_path/'project';source.mkdir()
    trial=tmp_path/'trial';trial.mkdir()
    isolation=TrialIsolation(str(source),str(trial))
    target=source/'src'/'app.txt'

    assert isolation.path(str(target),write=True)==trial/'src'/'app.txt'
    assert isolation.path(target.as_posix(),write=True)==trial/'src'/'app.txt'
    assert isolation.path('src/app.txt',write=True)==trial/'src'/'app.txt'
    with pytest.raises(ValueError):isolation.path(str(tmp_path/'outside.txt'),write=True)
    with pytest.raises(ValueError):isolation.path('../escape.txt',write=True)

    bs=chr(92)
    msys='/' + str(source)[0].lower() + str(source).replace(bs,'/')[2:]
    text=' | '.join([str(target),target.as_posix(),msys+'/src/app.txt',str(target).replace(bs,bs+bs)])
    rewritten=isolation.rewrite_text(text)
    folded=rewritten.replace(chr(92),'/').casefold()
    assert str(source).replace(chr(92),'/').casefold() not in folded and source.as_posix().casefold() not in folded and msys.casefold() not in folded
    assert folded.count(trial.as_posix().casefold())==4
    sibling=str(source)+'-sibling/file.txt'
    assert isolation.rewrite_text(sibling)==sibling
