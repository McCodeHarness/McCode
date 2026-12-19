"""One execution of the task under one harness — McCode's "rollout".

A rollout is a real run_agent call: the candidate harness is materialised into
the run's `_harness` config and the agent works in a workspace seeded with a
copy of a single task-start snapshot. Trials use McCode's normal tool runtime,
including command execution and tests. The recorded event
stream is serialised to the shared trajectory grammar and the final reply plus
the files it created or modified become the deliverable. After adoption,
`apply_back` copies only those changed files into the real workspace.
"""
import asyncio,hashlib,json,os,re,shutil,threading,time,uuid
from dataclasses import dataclass,field
from pathlib import Path

from ..agent import run_agent
from .paths import scoped,is_link,relative
from .progress import forward,mark_activity,watch_activity
from .isolation import TrialIsolation

_EXCLUDE_DIRS={'.git','.venv','venv','node_modules','__pycache__','dist','build',
               'data','.pytest_cache','reference','.codex-reference','backup','.dart_tool','.mccode-private-solver-trials'}
# Windows device names (a stray 'NUL' from an MSYS redirect etc.) can exist on
# disk but can never be scoped paths — skip them instead of failing the run.
_RESERVED=re.compile(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$')
_MAX_FILE=20*1024*1024
_MAX_FILES=5000
_MAX_TOTAL=300*1024*1024

@dataclass
class Rollout:
    label:str
    ok:bool=False
    delivered:bool=False
    final_text:str=''
    trajectory_path:Path|None=None
    workspace:Path|None=None
    files:list=field(default_factory=list)
    error:str=''
    wall_s:float=0.0
    manifest:dict=field(default_factory=dict)
    checks:list=field(default_factory=list)
    goal_complete:str=''

def _trajectory(events):
    """Shared [ACTION]/[OBSERVATION]/[ERROR] grammar over the run's event stream."""
    out=['# Trajectory\n']
    pending={}
    for ev in events:
        t=ev.get('type')
        if t=='tool_start':
            pending[ev.get('id')]=(ev.get('tool'),ev.get('arguments'))
        elif t=='tool_result':
            tool,args=pending.pop(ev.get('id'),(ev.get('tool'),''))
            result=ev.get('result')
            body=result if isinstance(result,str) else json.dumps(result,ensure_ascii=False,default=str)
            out.append(f'\n## [ACTION] {tool}\n\n```json\n{str(args)[:4000]}\n```')
            out.append(f'\n## [OBSERVATION] ({ev.get("duration_ms","?")} ms)\n\n{body[:20000]}')
        elif t=='message' and ev.get('content'):
            out.append(f'\n## [ASSISTANT]\n\n{ev["content"][:20000]}')
        elif t=='error':
            out.append(f'\n## [ERROR]\n\n{ev.get("message","")}')
        elif t=='fallback':
            out.append(f'\n## [NOTE] fell back to profile {ev.get("to")}')
    return '\n'.join(out)

def _snapshot_ignores(root):
    path=Path(root)/'.mccodeignore'
    if not path.is_file():return ()
    patterns=[]
    for line in path.read_text('utf-8-sig').splitlines():
        value=line.strip().replace('\\','/').strip('/')
        if not value or value.startswith('#'):continue
        if '..' in value.split('/') or ':' in value or '*' in value or '?' in value:
            raise ValueError('.mccodeignore entries must be literal workspace-relative paths')
        patterns.append(value.casefold())
    return tuple(patterns)


def _snapshot_ignored(path,root,patterns):
    value=Path(path).relative_to(root).as_posix().casefold()
    return any(value==pattern or value.startswith(pattern+'/') for pattern in patterns)


def _seed_workspace(src,dst):
    """Snapshot eligible source files once; fail rather than seed partial/empty data."""
    src=Path(src);dst=Path(dst);eligible=[];total=0;patterns=_snapshot_ignores(src)
    scoped(src,'.',allow_root=True)
    if not src.is_dir():raise ValueError('Workspace must be an existing directory')
    dst.mkdir(parents=True,exist_ok=True)
    for folder,dirs,files in os.walk(src,followlinks=False):
        # Links are outside source snapshots; prune before walking or hashing.
        dirs[:]=[d for d in dirs if d not in _EXCLUDE_DIRS and not _snapshot_ignored(Path(folder)/d,src,patterns) and not _RESERVED.match(d)
                 and not is_link(Path(folder)/d)]
        for name in files:
            if _RESERVED.match(name) or is_link(Path(folder)/name) or _snapshot_ignored(Path(folder)/name,src,patterns):continue
            p=Path(folder)/name
            scoped(src,p.relative_to(src).as_posix())
            st=p.stat()
            # Oversized binaries/media are never useful in a trial snapshot —
            # skip them instead of failing the whole run. _inventory applies
            # the same limit so verification and diffing stay consistent.
            if st.st_size>_MAX_FILE:continue
            total+=st.st_size
            if len(eligible)+1>_MAX_FILES or total>_MAX_TOTAL:
                raise ValueError(f'Workspace exceeds snapshot cap ({_MAX_FILES} files / {_MAX_TOTAL} bytes)')
            eligible.append((p,st))
    manifest={}
    for p,st in eligible:
        rel=p.relative_to(src).as_posix()
        data=p.read_bytes()
        if len(data)!=st.st_size or p.stat().st_mtime_ns!=st.st_mtime_ns:
            raise ValueError(f'Workspace changed during snapshot: {rel}; retry')
        out=scoped(dst,rel);out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(data);manifest[rel]=hashlib.sha256(data).hexdigest()
    # Catch changes during the copy, including newly created files.
    if _inventory(src,exclude=True)!=manifest:
        raise ValueError('Workspace changed during snapshot; retry')
    return manifest,''

def _inventory(ws,*,exclude=False):
    result={};patterns=_snapshot_ignores(ws) if exclude else ()
    for folder,dirs,files in os.walk(ws,followlinks=False):
        dirs[:]=[d for d in dirs if not _RESERVED.match(d)
                 and (not exclude or (d not in _EXCLUDE_DIRS and not _snapshot_ignored(Path(folder)/d,ws,patterns)))
                 and not is_link(Path(folder)/d)]
        for name in files:
            if _RESERVED.match(name) or is_link(Path(folder)/name) or _snapshot_ignored(Path(folder)/name,ws,patterns):continue
            rel=(Path(folder)/name).relative_to(ws).as_posix()
            p=scoped(ws,rel)
            if p.stat().st_size>_MAX_FILE:continue
            result[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
    return result

def _changed(manifest,ws):
    """Relpaths the rollout created or modified — not every seeded file."""
    return sorted(rel for rel,digest in _inventory(ws,exclude=True).items() if manifest.get(rel)!=digest)


_APPLY_LOCKS={}
_APPLY_LOCKS_GUARD=threading.Lock()

def _workspace_apply_lock(root):
    key=os.path.normcase(os.path.realpath(str(root)))
    with _APPLY_LOCKS_GUARD:
        return _APPLY_LOCKS.setdefault(key,threading.Lock())

def _apply_back_unlocked(rv,real_workspace,backup_dir):
    """Preflight EVERY path/content conflict before writing; preserve user edits.

    This is not a transactional filesystem lock against other local processes.
    Atomic replacement avoids partially-written files; backups preserve old data.
    """
    real=Path(real_workspace);backup=Path(backup_dir);applied=[]
    pending=[]
    for rel in rv.files:
        rel=relative(rel)
        src=scoped(rv.workspace,rel)
        if not src.is_file():raise ValueError(f'Missing deliverable: {rel}')
        dst=scoped(real,rel)
        actual=hashlib.sha256(dst.read_bytes()).hexdigest() if dst.is_file() else None
        if dst.exists() and not dst.is_file():raise ValueError(f'Apply conflict: {rel} is not a file')
        if actual!=rv.manifest.get(rel):
            raise ValueError(f'Apply conflict: {rel} changed since task snapshot; nothing applied')
        # Also preflight parent directories and backup destinations.
        for parent in dst.parents:
            if parent==real.parent:break
            if parent.exists() and not parent.is_dir():raise ValueError(f'Apply conflict: {parent} is not a directory')
        scoped(backup,rel)
        pending.append((rel,src,dst,src.read_bytes()))
    for rel,src,dst,data in pending:
        if dst.exists():
            b=scoped(backup,rel);b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,b)
            from ..backups import rotate
            rotate(real,dst)
        dst.parent.mkdir(parents=True,exist_ok=True)
        temp=dst.with_name(dst.name+'.h2-'+uuid.uuid4().hex+'.tmp')
        try:
            with temp.open('xb') as f:f.write(data)
            os.replace(temp,dst)
        finally:
            if temp.exists():temp.unlink()
        applied.append(rel)
    return applied

def apply_back(rv,real_workspace,backup_dir):
    """Atomically enough for cooperating McCode workers: serialize the
    preflight-and-commit sequence per real workspace, including across
    threads/event loops, so parallel Harness² assignments cannot interleave
    conflict checks and writes."""
    with _workspace_apply_lock(real_workspace):
        return _apply_back_unlocked(rv,real_workspace,backup_dir)

async def rollout(cfg,label,task_text,tree,work,emit,*,solver_profile=None):
    """Materialise `tree`, run the task under it, serialise trajectory + deliverable."""
    from . import surface
    rdir=Path(work)/'rollouts'/label
    ws=rdir/'workspace';ws.mkdir(parents=True,exist_ok=True)
    hdir=None
    if tree is not None:hdir=surface.write_tree(tree,rdir/'harness')
    snapshot=cfg.get('_h2_snapshot')
    if not snapshot:raise ValueError('Harness² rollout requires the common task snapshot')
    manifest=dict(cfg['_h2_manifest'])
    await asyncio.to_thread(shutil.copytree,snapshot,ws,dirs_exist_ok=True)
    events=[]
    async def collect(ev):
        mark_activity(ev,touch)
        events.append(ev)
        await forward(cfg,label,ev,emit)
    from ..terminal_service import Terminal
    child={key:value for key,value in cfg.items() if key!='_h2_restricted'}|{
               'workspace':str(ws),'_browser_session':uuid.uuid4().hex,'_h2_trial':True,
               '_h2_source_workspace':cfg['workspace'],
               '_h2_terminal':Terminal(),'_h2_tool_checks':[],
               '_harness':{'tree':tree or {},'dir':str(hdir) if hdir else None}}
    isolation=TrialIsolation.for_config(child)
    trial_task_text=isolation.rewrite_text(task_text) if isolation else task_text
    started=time.perf_counter()
    rv=Rollout(label=label,workspace=ws,manifest=manifest)
    try:
        options={}
        if cfg.get('_h2_goal'):options['goal']=cfg['_h2_goal']
        if cfg.get('_h2_trial_control'):options['control']=cfg['_h2_trial_control']
        async with watch_activity(cfg.get('_h2_idle_timeout',300)) as touch:
            child['_h2_touch']=touch
            history=[]
            if cfg.get('_roster_assignment_prompt'):
                history.append({'role':'system','content':cfg['_roster_assignment_prompt']})
            history.append({'role':'user','content':trial_task_text})
            rv.final_text=await run_agent(child,history,collect,
                                        solver_profile,depth=0,name=f'h2:{label}',**options)
        rv.ok=True
    except Exception as exc:
        rv.error=f'{type(exc).__name__}: {exc}'
    finally:
        terminal=child.get('_h2_terminal')
        if terminal is not None:
            try:await terminal.kill()
            except Exception:pass
    rv.wall_s=round(time.perf_counter()-started,1)
    rv.goal_complete=next((ev.get('summary') or 'Goal completed' for ev in reversed(events) if ev.get('type')=='goal_done'),'')
    for check in child.get('_h2_tool_checks',[]):
        # Keep execution evidence anonymous when copied into blind selection.
        encoded=json.dumps(check,ensure_ascii=False,default=str)
        for path in (str(ws),ws.as_posix()):
            encoded=encoded.replace(json.dumps(path,ensure_ascii=False)[1:-1],'<workspace>')
        rv.checks.append(json.loads(encoded))
    (rdir/'checks.json').write_text(json.dumps(rv.checks,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
    if rv.error:
        events.append({'type':'error','message':rv.error})
    traj=rdir/'trajectory.md'
    try:
        traj.write_text(_trajectory(events),encoding='utf-8')
        rv.trajectory_path=traj
    except OSError:pass
    rv.files=await asyncio.to_thread(_changed,manifest,ws) if ws.is_dir() else []
    rv.delivered=bool((rv.final_text or '').strip() or rv.files)
    (rdir/'status.json').write_text(json.dumps({
        'ok':rv.ok,'delivered':rv.delivered,'error':rv.error,
        'wall_s':rv.wall_s,'files':rv.files},indent=2),encoding='utf-8')
    (rdir/'deliverable.md').write_text((rv.final_text or '')+'\n\n# files\n'+'\n'.join(rv.files),encoding='utf-8')
    return rv
