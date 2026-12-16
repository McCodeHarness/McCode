import asyncio,json
from pathlib import Path
import pytest
from mccode import agent,store
from mccode.harness2 import surface,engine
from mccode.harness2.library import Library
from mccode.harness2 import hooks as h2hooks
from mccode.harness2 import library as h2lib
from mccode.harness2 import rollout as h2rollout

def configured(tmp_path):
    return store.DEFAULT|{'workspace':str(tmp_path),'providers':[{'id':'test','base_url':'http://test','api_key':'test-key'}],'profiles':[{'id':'main','provider':'test','model':'main-model'},{'id':'worker','provider':'test','model':'worker-model'}],'default_profile':'main'}

def valid_tree():
    return {'system_prompt.md':'You are an agent. When writing reports, load the `report` skill.',
            'guardrails.md':'Be careful.','memory.md':'','tool_guidance.md':'',
            'skills/report/SKILL.md':'---\nname: report\ndescription: writing reports\n---\nRun python scripts/report.py',
            'scripts/report.py':'print(1)'}

def test_validate_accepts_valid_tree():
    census=surface.validate(valid_tree())
    assert census['skills']==1 and census['scripts']==1

@pytest.mark.parametrize('mutate,needle',[
    (lambda t:t.update({'system_prompt.md':'You are an agent.'}),'never named'),
    (lambda t:t.update({'system_prompt.md':'  '}),'system_prompt.md is empty'),
    (lambda t:t.pop('scripts/report.py'),'invokes `scripts/report.py`'),
    (lambda t:t.update({'hooks.json':json.dumps({'hooks':{'SessionStart':[{'matcher':'*','hooks':[{'type':'command','command':'x'}]}]}})}),'unknown event'),
])
def test_validate_rejects(mutate,needle):
    tree=valid_tree();mutate(tree)
    with pytest.raises(ValueError) as exc:surface.validate(tree)
    assert needle in str(exc.value)

def test_autotrigger_adds_trigger_line():
    tree=valid_tree();tree['system_prompt.md']='You are an agent.'
    assert surface.autotrigger(tree)==['report']
    assert 'report' in tree['system_prompt.md']
    surface.validate(tree)

def test_write_read_roundtrip_and_rejected(tmp_path):
    tree=valid_tree();d=tmp_path/'h'
    surface.write_tree(tree,d)
    (d/'evil.txt').write_text('off surface')
    rejected=[]
    back=surface.read_tree(d,rejected=rejected)
    assert back==tree and rejected==['evil.txt']

def test_diff_summary():
    a={'system_prompt.md':'x','guardrails.md':'g'}
    b={'system_prompt.md':'y','memory.md':'m'}
    d=surface.diff_summary(a,b)
    assert d['added']==['memory.md'] and d['removed']==['guardrails.md'] and d['modified']==['system_prompt.md']

def test_default_tree_validates():
    surface.validate(engine.default_tree())

def test_library_add(tmp_path):
    lib=Library(tmp_path/'lib','testing')
    exp={'cue':'when reports need reconciliation','lesson':'add a check skill','evidence':'inv1 diff contrast','confidence':'low'}
    d=lib.add('task1',valid_tree(),why='best of two',label='agg1',experience=exp)
    assert d is not None
    assert (d/'EXPERIENCE.md').is_file()
    assert 'when reports need reconciliation' in lib.index.read_text('utf-8')
    assert lib.add('task2',valid_tree(),experience={'cue':'x','lesson':'','evidence':'y'}) is None

def test_hooks_block_and_matcher(tmp_path):
    d=tmp_path/'h';d.mkdir()
    (d/'hooks.json').write_text(json.dumps({'hooks':{'PreToolUse':[
        {'matcher':'terminal','hooks':[{'type':'command','command':"Write-Output '{\"decision\":\"block\",\"reason\":\"nope\"}'"}]},
        {'matcher':'python','hooks':[{'type':'command','command':"Write-Output '{\"decision\":\"block\",\"reason\":\"nope\"}'"}]}]}}),'utf-8')
    h=h2hooks.Hooks(d)
    async def work():
        assert await h.fire('PreToolUse','browser',{})==[]
        assert await h.fire('PreToolUse','python',{})==['nope']
    asyncio.run(work())

def _capture_completion(monkeypatch):
    captured=[]
    async def complete(cfg,profile,messages,tools=None,**kw):
        captured.append(messages);return {'role':'assistant','content':'ok'},{}
    monkeypatch.setattr(agent,'completion',complete)
    return captured

def test_harness_tree_overrides_instructions(tmp_path,monkeypatch):
    captured=_capture_completion(monkeypatch)
    tree={'system_prompt.md':'HARNESS PROMPT','guardrails.md':'never break things','memory.md':'','tool_guidance.md':''}
    cfg=configured(tmp_path)|{'_harness':{'tree':tree,'dir':None}}
    async def emit(e):pass
    asyncio.run(agent.run_agent(cfg,[{'role':'user','content':'hi'}],emit))
    sysmsg=captured[0][0]['content']
    assert 'HARNESS PROMPT' in sysmsg and '# Guardrails' in sysmsg and 'never break things' in sysmsg

def test_no_harness_uses_system(tmp_path,monkeypatch):
    captured=_capture_completion(monkeypatch)
    async def emit(e):pass
    asyncio.run(agent.run_agent(configured(tmp_path),[{'role':'user','content':'hi'}],emit))
    assert 'You are McCode' in captured[0][0]['content']

def _fake_agent_factory():
    async def fake(cfg,history,emit,profile=None,depth=0,name='McCode',control=None,goal=None):
        if '_harness' in cfg:
            Path(cfg['workspace'],'out.txt').write_text('done by '+name)
            return 'done'
        if name.startswith('h2:select'):
            await emit({'type':'message','agent':name,'id':'m','content':'```choice\nA\n```'})
        elif name.startswith('h2:reflect'):
            await emit({'type':'message','agent':name,'id':'m','content':
                '<edits>\ncomponent: guardrails.md\ncandidates: inv1\nchange: added rule\nobserved: diverged\nverdict: helped\n</edits>\n'
                '<experience>\ncue: workspace tasks needing rules\nlesson: put a rule in guardrails.md\nevidence: inv1 contrast\nconfidence: low\n</experience>'})
        else:
            hd=Path(cfg['workspace'])/'context'/'harness';hd.mkdir(parents=True,exist_ok=True)
            g=hd/'guardrails.md';g.write_text((g.read_text('utf-8') if g.exists() else '')+'\nrule from '+name)
            await emit({'type':'message','agent':name,'id':'m','content':'<notes>changed</notes>'})
        return 'reply'
    return fake

def _run_engine(tmp_path,monkeypatch,h2cfg):
    ws=tmp_path/'ws';ws.mkdir();(ws/'keep.txt').write_text('keep')
    cfg=configured(ws)|{'harness2':h2cfg}
    monkeypatch.setattr(engine,'DATA',tmp_path/'data')
    monkeypatch.setattr(h2lib,'DATA',tmp_path/'data')
    fake=_fake_agent_factory()
    monkeypatch.setattr(engine,'run_agent',fake)
    monkeypatch.setattr(h2rollout,'run_agent',fake)
    async def fake_completion(cfg,profile,messages,tools=None,on_delta=None):
        return {'role':'assistant','content':'testing'},{}
    monkeypatch.setattr(engine,'completion',fake_completion)
    async def emit(e):pass
    final=asyncio.run(engine.run_task(cfg,'do the thing',emit))
    return ws,final,tmp_path/'data'/'harness2'

def test_engine_end_to_end_seq(tmp_path,monkeypatch):
    ws,final,root=_run_engine(tmp_path,monkeypatch,{'k':1,'mode':'seq'})
    assert 'Harness² adopted' in final
    assert (ws/'out.txt').is_file()
    rec=next((root/'runs').iterdir())
    summary=json.loads((rec/'summary.json').read_text('utf-8'))
    assert summary['domain']=='testing' and summary['k']==1 and summary['mode']=='seq'
    idx=root/'library'/'seq'/'testing'/'INDEX.md'
    assert idx.is_file() and 'workspace tasks needing rules' in idx.read_text('utf-8')

def test_engine_end_to_end_agg(tmp_path,monkeypatch):
    ws,final,root=_run_engine(tmp_path,monkeypatch,{'k':2,'mode':'agg'})
    assert 'Harness² adopted' in final
    assert (ws/'out.txt').is_file()
    idx=root/'library'/'agg'/'testing'/'INDEX.md'
    assert idx.is_file() and 'workspace tasks needing rules' in idx.read_text('utf-8')


@pytest.mark.parametrize('path',[
    '../x','/x','C:/x','C:x','\\\\host\\share\\x','a/../x','a//x',
    'a/./x','scripts/x.py:stream','NUL','foo.','foo ','./system_prompt.md',
])
def test_canonical_paths_reject_escapes(path,tmp_path):
    from mccode.harness2.paths import scoped
    with pytest.raises(ValueError):scoped(tmp_path,path)
    assert not surface.is_allowed(path)


def test_surface_rejects_off_surface_and_drive_paths(tmp_path):
    for path in ('C:/system_prompt.md','../system_prompt.md','other.txt'):
        tree=valid_tree()|{path:'bad'}
        with pytest.raises(ValueError):surface.validate(tree)
        with pytest.raises(ValueError):surface.write_tree(tree,tmp_path/'harness')


def test_restricted_runtime_enforces_read_only_evidence_and_tools(tmp_path):
    from mccode.harness2.runtime import RestrictedRuntime
    evidence=tmp_path/'context';evidence.mkdir()
    (evidence/'task.md').write_text('original',encoding='utf-8')
    cfg={'workspace':str(tmp_path),'_h2_restricted':{'writable':['context/harness']}}
    rt=RestrictedRuntime(cfg)
    async def work():
        assert (await rt.run('read_file',{'path':'context/task.md'}))['content']=='original'
        await rt.run('write_file',{'path':'context/harness/guardrails.md','content':'check facts'})
        for path in ('context/task.md','context/rollouts/fake.md','context/harness/evil.txt',
                     str(tmp_path/'escape.txt'),'../escape.txt','C:/escape.txt'):
            with pytest.raises(ValueError):
                await rt.run('write_file',{'path':path,'content':'bad'})
        for name in ('terminal','python','computer','browser','web_fetch','memory','subagent',
                     'mcp_call','mcp_enable','ssh','voice','goal_done'):
            with pytest.raises(ValueError):await rt.run(name,{})
        read_only=RestrictedRuntime(cfg|{'_h2_restricted':{'writable':[]}})
        assert 'write_file' not in {x['function']['name'] for x in read_only.schemas()}
        with pytest.raises(ValueError):await read_only.run('write_file',{'path':'x','content':'no'})
    asyncio.run(work())
    assert (evidence/'task.md').read_text()=='original'
    assert not (tmp_path/'escape.txt').exists()


def test_symlinks_rejected_in_runtime_surface_and_apply_but_skipped_in_snapshot(tmp_path):
    from mccode.harness2.runtime import RestrictedRuntime
    source=tmp_path/'source';source.mkdir()
    outside=tmp_path/'outside';outside.mkdir();(outside/'secret').write_text('secret')
    link=source/'link'
    try:link.symlink_to(outside,target_is_directory=True)
    except OSError:pytest.skip('Windows account cannot create symlinks')
    rt=RestrictedRuntime({'workspace':str(source),'_h2_restricted':{'writable':['.']}})
    with pytest.raises(ValueError):asyncio.run(rt.run('read_file',{'path':'link/secret'}))
    manifest,_=h2rollout._seed_workspace(source,tmp_path/'snapshot')
    assert manifest=={}  # unsafe links are omitted rather than blocking the project scan
    assert surface.read_tree(source)=={}  # harness-tree discovery also omits links
    rv=h2rollout.Rollout('candidate',workspace=source,files=['link/secret'])
    with pytest.raises(ValueError):h2rollout.apply_back(rv,tmp_path/'real',tmp_path/'backup')


def test_snapshot_caps_fail_and_content_hash_detects_same_stat_edit(tmp_path,monkeypatch):
    import os
    src=tmp_path/'src';src.mkdir();f=src/'a.txt';f.write_text('old')
    monkeypatch.setattr(h2rollout,'_MAX_FILES',0)
    with pytest.raises(ValueError,match='snapshot cap'):
        h2rollout._seed_workspace(src,tmp_path/'too-big')
    monkeypatch.setattr(h2rollout,'_MAX_FILES',5000)
    dst=tmp_path/'snapshot'
    manifest,_=h2rollout._seed_workspace(src,dst)
    file=dst/'a.txt';st=file.stat();file.write_text('new')
    os.utime(file,ns=(st.st_atime_ns,st.st_mtime_ns))
    assert h2rollout._changed(manifest,dst)==['a.txt']

def test_seed_workspace_empty_dir_creates_snapshot(tmp_path):
    """An empty project folder must still yield a snapshot dir for copytree."""
    src=tmp_path/'empty';src.mkdir()
    manifest,_=h2rollout._seed_workspace(src,tmp_path/'snapshot')
    assert manifest=={} and (tmp_path/'snapshot').is_dir()

def test_seed_workspace_skips_reserved_device_names(tmp_path):
    """A stray NUL file (from an MSYS `> nul` redirect) must not break snapshots."""
    import os,sys
    src=tmp_path/'src';src.mkdir();(src/'a.txt').write_text('x')
    if sys.platform=='win32':
        fd=os.open('\\\\?\\'+str(src/'NUL'),os.O_WRONLY|os.O_CREAT)
        os.close(fd)
        assert os.path.lexists(src/'NUL')
    manifest,_=h2rollout._seed_workspace(src,tmp_path/'snap')
    assert 'a.txt' in manifest
    if sys.platform=='win32':assert 'NUL' not in manifest


def test_apply_preflights_all_conflicts_and_preserves_concurrent_edits(tmp_path):
    real=tmp_path/'real';real.mkdir();(real/'a').write_text('old-a');(real/'z').write_text('old-z')
    scratch=tmp_path/'scratch';manifest,_=h2rollout._seed_workspace(real,scratch)
    (scratch/'a').write_text('new-a');(scratch/'z').write_text('new-z')
    rv=h2rollout.Rollout('candidate',workspace=scratch,files=['a','z'],manifest=manifest)
    (real/'z').write_text('user edit')
    with pytest.raises(ValueError,match='Apply conflict'):
        h2rollout.apply_back(rv,real,tmp_path/'backup')
    assert (real/'a').read_text()=='old-a' and (real/'z').read_text()=='user edit'
    assert not (tmp_path/'backup').exists()
    (real/'z').write_text('old-z')
    assert h2rollout.apply_back(rv,real,tmp_path/'backup')==['a','z']
    assert (real/'a').read_text()=='new-a'
    assert (tmp_path/'backup'/'z').read_text()=='old-z'


def test_apply_rejects_new_file_collision_and_traversal(tmp_path):
    real=tmp_path/'real';real.mkdir()
    scratch=tmp_path/'scratch';scratch.mkdir();(scratch/'new').write_text('candidate')
    (real/'new').write_text('user')
    rv=h2rollout.Rollout('candidate',workspace=scratch,files=['new'])
    with pytest.raises(ValueError,match='Apply conflict'):
        h2rollout.apply_back(rv,real,tmp_path/'backup')
    rv.files=['../escape']
    with pytest.raises(ValueError):h2rollout.apply_back(rv,real,tmp_path/'backup')
    assert (real/'new').read_text()=='user'


def test_same_task_rollouts_use_one_snapshot(tmp_path,monkeypatch):
    real=tmp_path/'real';real.mkdir();(real/'input.txt').write_text('original')
    snapshot=tmp_path/'snapshot';manifest,_=h2rollout._seed_workspace(real,snapshot)
    cfg=configured(real)|{'_h2_snapshot':str(snapshot),'_h2_manifest':manifest}
    observed=[]
    async def fake(cfg,history,emit,*args,**kwargs):
        observed.append(Path(cfg['workspace'],'input.txt').read_text())
        (real/'input.txt').write_text('concurrent user change')
        Path(cfg['workspace'],'output.txt').write_text('output')
        assert '_h2_restricted' not in cfg
        assert cfg['_h2_trial'] is True
        return 'done'
    monkeypatch.setattr(h2rollout,'run_agent',fake)
    async def work():
        first=await h2rollout.rollout(cfg,'first','task',valid_tree(),tmp_path/'run',None)
        second=await h2rollout.rollout(cfg,'second','task',valid_tree(),tmp_path/'run',None)
        assert first.manifest==second.manifest==manifest
    asyncio.run(work())
    assert observed==['original','original']
    assert (real/'input.txt').read_text()=='concurrent user change'


def test_selection_reads_actual_artifacts_without_trajectories(tmp_path,monkeypatch):
    rollouts={}
    for label,content in [('agg1','incorrect'),('agg2','correct')]:
        ws=tmp_path/label;ws.mkdir();(ws/'answer.txt').write_text(content)
        traj=ws/'trajectory.md';traj.write_text('SECRET TRAJECTORY '+label)
        rollouts[label]=h2rollout.Rollout(label,ok=True,delivered=True,workspace=ws,
            files=['answer.txt'],final_text='same claim',trajectory_path=traj)
    async def choose(cfg,mission,ctx,label,emit,profile):
        assert not (ctx/'rollouts').exists()
        assert all('SECRET TRAJECTORY' not in p.read_text() for p in ctx.rglob('*') if p.is_file())
        chosen=next(p.parent.parent.name for p in (ctx/'candidates').glob('*/files/answer.txt')
                    if p.read_text()=='correct')
        return f'```choice\n{chosen}\n```',ctx/'harness'
    monkeypatch.setattr(engine,'_improver',choose)
    st=engine.settings({})|{'_domain':'testing'}
    result=asyncio.run(engine._select({},'write correct answer',2,'agg',list(rollouts),
                                     rollouts,tmp_path,None,st))
    assert result['chosen_label']=='agg2'


def test_selection_failure_does_not_adopt_arbitrary_first(tmp_path,monkeypatch):
    rs={name:h2rollout.Rollout(name,ok=True,delivered=True,final_text=name)
        for name in ('agg1','agg2')}
    async def bad(*args,**kw):return 'not a choice',tmp_path
    monkeypatch.setattr(engine,'_improver',bad)
    st=engine.settings({})|{'_domain':'testing'}
    result=asyncio.run(engine._select({},'task',2,'agg',list(rs),rs,tmp_path,None,st))
    assert not result['ok'] and 'chosen_label' not in result


@pytest.mark.parametrize('key,value',[('k',0),('k',5),('idle_timeout',0),('idle_timeout',7201)])
def test_run_settings_are_bounded(key,value):
    with pytest.raises(ValueError):engine.settings({'harness2':{key:value}})


def test_restricted_hooks_never_execute(tmp_path):
    (tmp_path/'hooks.json').write_text(json.dumps({'hooks':{'PreToolUse':[
        {'matcher':'*','hooks':[{'type':'command','command':'SHOULD NEVER RUN'}]}]}}))
    assert h2hooks.for_run({'_harness':{'dir':str(tmp_path)},
                           '_h2_restricted':{'writable':['.']}}) is None


def test_rollout_timeout_and_cancel_cleanup(tmp_path,monkeypatch):
    real=tmp_path/'real';real.mkdir()
    snapshot=tmp_path/'snapshot';snapshot.mkdir()
    cfg=configured(real)|{'_h2_snapshot':str(snapshot),'_h2_manifest':{},'_h2_idle_timeout':.08}
    closed=[]
    started=asyncio.Event()
    async def forever(cfg,history,emit,*args,**kw):
        started.set()
        try:
            while True:
                await emit({'type':'status','message':'Still working'})
                await asyncio.sleep(.02)
        finally:closed.append(True)
    monkeypatch.setattr(h2rollout,'run_agent',forever)
    async def work():
        rv=await h2rollout.rollout(cfg,'timeout','task',valid_tree(),tmp_path/'run',None)
        assert not rv.ok and 'No progress for' in rv.error and closed==[True]
        cfg['_h2_idle_timeout']=60
        started.clear()
        task=asyncio.create_task(h2rollout.rollout(cfg,'cancel','task',valid_tree(),tmp_path/'run',None))
        await asyncio.wait_for(started.wait(),5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert closed==[True,True]
    asyncio.run(work())


@pytest.mark.parametrize('mode',['seq','agg'])
def test_real_agent_model_loop_runs_candidate_tests_end_to_end(tmp_path,monkeypatch,mode):
    """Fake only the model: trial code and its test execute through ToolRuntime."""
    ws=tmp_path/'ws';ws.mkdir();(ws/'input.txt').write_text('source fact')
    cfg=configured(ws)|{'mcp_servers':{},'harness2':{'mode':mode,'k':2,'classify':False}}
    monkeypatch.setattr(engine,'DATA',tmp_path/'data')
    monkeypatch.setattr(h2lib,'DATA',tmp_path/'data')
    calls={};selected_files=[];read_library=[]
    def tool(name,args):
        return {'role':'assistant','content':None,'tool_calls':[{
            'id':'call_'+str(sum(calls.values())),'type':'function',
            'function':{'name':name,'arguments':json.dumps(args)}}]},{}
    async def model(cfg,profile,messages,tools=None,**kw):
        workspace=Path(cfg['workspace']);key=str(workspace)
        turn=calls.get(key,0);calls[key]=turn+1
        names={x['function']['name'] for x in tools or []}
        if '_harness' in cfg:
            label=workspace.parent.name
            assert cfg.get('_h2_trial') is True
            assert '_h2_restricted' not in cfg
            assert {'python','terminal','write_file'} <= names
            if turn==0:
                value='correct' if label in ('agg2','c2') else 'incorrect'
                return tool('write_file',{'path':'answer.py',
                                          'content':f"def answer():\n    return {value!r}\n"})
            if turn==1:
                return tool('python',{'code':"import os, sys\nsys.path.insert(0, os.getcwd())\nfrom answer import answer\nassert answer() == 'correct'\nprint('pytest-style check passed')"})
            return {'role':'assistant','content':'The artifact is ready.'},{}
        if 'selection' in workspace.parts:
            policy=cfg['_h2_restricted']['writable']
            assert policy==[]
            if turn==0:return tool('files',{'path':'context/candidates'})
            paths=json.loads(next(m['content'] for m in messages if m['role']=='tool'))
            answers=[p for p in paths if p.endswith('/files/answer.py')]
            selected_files[:]=answers
            if turn<=len(answers):return tool('read_file',{'path':answers[turn-1]})
            read_results=[json.loads(m['content']) for m in messages if m['role']=='tool'][1:]
            index=next(i for i,result in enumerate(read_results) if "'correct'" in result['content'])
            chosen=answers[index].split('/')[2]
            return {'role':'assistant','content':f'```choice\n{chosen}\n```\n<why>Actual file contains correct.</why>'},{}
        if 'reflection' in workspace.parts:
            policy=cfg['_h2_restricted']['writable']
            assert policy==[]
            return {'role':'assistant','content':
                '<experience>\ncue: file artifacts\nlesson: compare complete contents\n'
                'evidence: final output contrast\nconfidence: low\n</experience>'},{}
        policy=cfg['_h2_restricted']['writable']
        assert policy==['context/harness']
        label=workspace.name
        if turn==0:return tool('read_file',{'path':'context/harness/guardrails.md'})
        if turn==1:
            before=json.loads(messages[-1]['content'])['content']
            return tool('write_file',{'path':'context/harness/guardrails.md',
                                      'content':before+'\nRule from '+label})
        return {'role':'assistant','content':'<notes>Evidence-supported rule.</notes>'},{}
    monkeypatch.setattr(agent,'completion',model)
    async def emit(event):pass
    final=asyncio.run(engine.run_task(cfg,'Produce the correct artifact using input.txt.',emit))
    assert 'Harness² adopted' in final
    assert (ws/'answer.py').read_text().strip().endswith("'correct'")
    assert len(selected_files)==2
    record=next((tmp_path/'data'/'harness2'/'runs').iterdir())
    summary=json.loads((record/'summary.json').read_text())
    assert summary['selection']['chosen_label']==('c2' if mode=='seq' else 'agg2')
    assert len(summary['stages'])==6
    for label in ('c1','c2') if mode=='seq' else ('agg1','agg2'):
        status=json.loads((record/'rollouts'/label/'status.json').read_text())
        checks=json.loads((record/'rollouts'/label/'checks.json').read_text())
        assert len(checks)==1
        assert checks[0]['tool']=='python'
        assert checks[0]['result']['exit_code'] == (0 if label.endswith('2') else 1)
        assert status['files'] == ['answer.py']
    assert summary['applied'] == ['answer.py']
    if mode=='seq':
        tree=surface.read_tree(record/'rollouts'/'c2'/'harness')
        assert 'Rule from c1' in tree['guardrails.md'] and 'Rule from c2' in tree['guardrails.md']
    assert (tmp_path/'data'/'harness2'/'library'/mode/'general'/'INDEX.md').is_file()


def test_normal_trial_ignores_legacy_round_cap(tmp_path,monkeypatch):
    (tmp_path/'input.txt').write_text('x')
    cfg=configured(tmp_path)|{'mcp_servers':{},'_h2_trial':True,'_h2_max_rounds':1}
    calls=0
    async def model(cfg,profile,messages,tools=None,**kw):
        nonlocal calls
        calls+=1
        if calls==10:
            return {'role':'assistant','content':'Finished after nine tool rounds.'},{}
        return {'role':'assistant','content':None,'tool_calls':[{
            'id':'read-'+str(calls),'type':'function',
            'function':{'name':'read_file','arguments':json.dumps({'path':'input.txt'})}}]},{}
    monkeypatch.setattr(agent,'completion',model)
    async def emit(event): pass
    reply=asyncio.run(agent.run_agent(cfg,[{'role':'user','content':'keep reading'}],emit))
    assert reply=='Finished after nine tool rounds.'
    assert calls==10


def test_trial_can_keep_working_past_idle_interval(tmp_path,monkeypatch):
    real=tmp_path/'real';real.mkdir()
    snapshot=tmp_path/'snapshot';snapshot.mkdir()
    cfg=configured(real)|{'_h2_snapshot':str(snapshot),'_h2_manifest':{},
                          '_h2_idle_timeout':.2,'_h2_stage_timeout':.01}
    async def model(cfg,history,emit,*args,**kwargs):
        for index in range(8):
            await asyncio.sleep(.05)
            await emit({'type':'tool_result','id':str(index),'result':'completed'})
        return 'Finished'
    monkeypatch.setattr(h2rollout,'run_agent',model)
    rv=asyncio.run(h2rollout.rollout(cfg,'active','task',valid_tree(),tmp_path/'run',None))
    assert rv.ok and rv.final_text=='Finished' and rv.wall_s>=.4


def test_hook_process_cancel_terminates_and_reaps(monkeypatch):
    class Process:
        returncode=None
        pid=123
        async def communicate(self,data):await asyncio.sleep(60)
    process=Process();terminated=[]
    async def spawn(*args,**kwargs):return process
    async def terminate(p):terminated.append(p);p.returncode=-1
    monkeypatch.setattr(asyncio,'create_subprocess_exec',spawn)
    monkeypatch.setattr(h2hooks,'_terminate',terminate)
    async def work():
        task=asyncio.create_task(h2hooks.Hooks(None)._run('placeholder',{}))
        await asyncio.sleep(.01);task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert terminated==[process]
    asyncio.run(work())


def test_editor_context_contains_common_source_and_failure_evidence(tmp_path):
    from mccode.harness2 import context
    source=tmp_path/'snapshot';source.mkdir()
    (source/'input.txt').write_text('original source',encoding='utf-8')
    traj=tmp_path/'trajectory.md';traj.write_text('# failed trajectory',encoding='utf-8')
    rv=h2rollout.Rollout('base1',error='TimeoutError',trajectory_path=traj)
    tree=context.build(tmp_path/'context','task',[rv],source_dir=source)
    assert 'context/source/' in tree.layout
    assert (tree.root/'source'/'input.txt').read_text()=='original source'
    status=json.loads((tree.root/'deliverables'/'base1'/'STATUS.json').read_text())
    assert status['ok'] is False and status['error']=='TimeoutError'


def test_restricted_prompt_does_not_advertise_unavailable_execution(tmp_path,monkeypatch):
    captured=_capture_completion(monkeypatch)
    tree=valid_tree()|{'sub_agents/reviewer/AGENT.md':'description: review code'}
    cfg=configured(tmp_path)|{'_harness':{'tree':tree,'dir':str(tmp_path/'harness')},
                              '_h2_restricted':{'writable':['.']}}
    async def emit(e):pass
    asyncio.run(agent.run_agent(cfg,[{'role':'user','content':'hi'}],emit))
    instructions=captured[0][0]['content']
    assert 'Spawn one with' not in instructions
    assert 'run them with the python/terminal tool' not in instructions


def test_failed_rollout_records_timeout_in_trajectory(tmp_path,monkeypatch):
    snapshot=tmp_path/'snapshot';snapshot.mkdir()
    cfg=configured(tmp_path)|{'_h2_snapshot':str(snapshot),'_h2_manifest':{}}
    async def failed(*args,**kwargs):raise RuntimeError('provider unavailable')
    monkeypatch.setattr(h2rollout,'run_agent',failed)
    rv=asyncio.run(h2rollout.rollout(cfg,'failed','task',valid_tree(),tmp_path/'run',None))
    assert not rv.ok
    assert '[ERROR]' in rv.trajectory_path.read_text()
    assert 'provider unavailable' in rv.trajectory_path.read_text()
    assert json.loads((rv.trajectory_path.parent/'status.json').read_text())['ok'] is False
