"""The evidence tree handed to an improver/composer session.

Everything a stage needs lands under one directory the session can browse:

    context/task.md                  the task as the agent received it
    context/decisions/<label>.md     earlier edit and composition notes
    context/rollouts/<label>.md      FULL trajectories
    context/deliverables/<label>/    what each rollout produced
    context/harness/                 the harness the session is editing
    context/pool/<label>/            a candidate: its harness + its rollout
    context/library/                 earlier tasks in this domain

The mission lists only what exists. Files are evidence for inspection; the
session's reply text is notes, never a patch format.
"""
import json,shutil
from dataclasses import dataclass,field
from pathlib import Path
from .paths import scoped,is_link

def copy_deliverable(rv,dest):
    """Copy complete file bytes, not reply assertions or filename-only evidence."""
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    (dest/'REPLY.md').write_text(rv.final_text or '(no final reply)',encoding='utf-8')
    (dest/'STATUS.json').write_text(json.dumps({
        'ok':rv.ok,'delivered':rv.delivered,'error':rv.error,
        'wall_s':rv.wall_s},indent=2),encoding='utf-8')
    (dest/'CHECKS.json').write_text(json.dumps(rv.checks,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
    lines=['# Produced files (complete bytes)','']
    for rel in rv.files:
        src=scoped(rv.workspace,rel)
        if not src.is_file():raise ValueError(f'Missing produced file: {rel}')
        out=scoped(dest/'files',rel);out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,out)
        lines.append(f'- `files/{rel}` ({src.stat().st_size} bytes)')
    (dest/'INDEX.md').write_text('\n'.join(lines),encoding='utf-8')

@dataclass
class ContextTree:
    root:Path
    rollouts:list=field(default_factory=list)
    deliverables:list=field(default_factory=list)
    harness_files:int=0
    library:bool=False
    pool:list=field(default_factory=list)
    decisions:int=0
    failed:list=field(default_factory=list)
    source:bool=False

    @property
    def layout(self):
        lines=['context/task.md                  the task as the agent received it']
        if self.source:lines.append('context/source/                 common task-start source files (read-only evidence)')
        if self.decisions:lines.append('context/decisions/              earlier edits and composition decisions')
        if self.rollouts:
            names=', '.join(f'{r}.md' for r in self.rollouts[:6])
            more=f' (+{len(self.rollouts)-6} more)' if len(self.rollouts)>6 else ''
            lines.append(f'context/rollouts/               FULL trajectories: {names}{more}')
        if self.deliverables:
            lines.append('context/deliverables/<label>/   what each rollout produced -- final reply plus written files')
        if self.harness_files:
            lines.append(f'context/harness/                the harness you are editing ({self.harness_files} files)')
        if self.pool:
            lines.append(f'context/pool/                   {len(self.pool)} candidates, each with its harness and its rollout')
        if self.library:
            lines.append('context/library/                earlier tasks in this area -- browse INDEX.md first, then open what looks relevant')
        return '\n'.join(lines)

def _copy_tree(src,dst):
    n=0
    for p in sorted(Path(src).rglob('*')):
        if is_link(p):continue
        if not p.is_file() or '__pycache__' in p.parts:continue
        out=Path(dst)/p.relative_to(src);out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,out);n+=1
    return n

def build(dest,task_text,rollouts=(),*,harness_dir=None,library_dir=None,pool=(),decisions=None,source_dir=None):
    """Write the evidence tree; return what landed so the mission describes only that.

    rollouts: Rollout records (rollout.py). pool: (label, harness_dir, Rollout) tuples.
    """
    dest=Path(dest)
    if dest.exists():shutil.rmtree(dest,ignore_errors=True)
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'task.md').write_text(task_text,encoding='utf-8')
    source=bool(source_dir and Path(source_dir).is_dir())
    if source:_copy_tree(source_dir,dest/'source')
    for label,notes in (decisions or {}).items():
        p=dest/'decisions'/f'{label}.md';p.parent.mkdir(exist_ok=True)
        p.write_text(notes or 'No decision notes returned.',encoding='utf-8')
    got_r=[];got_d=[];failed=[]
    if rollouts:
        (dest/'rollouts').mkdir(exist_ok=True);(dest/'deliverables').mkdir(exist_ok=True)
    for r in rollouts:
        traj=getattr(r,'trajectory_path',None)
        if traj and Path(traj).is_file():
            shutil.copy2(traj,dest/'rollouts'/f'{r.label}.md');got_r.append(r.label)
        else:failed.append(r.label)
        ddir=dest/'deliverables'/r.label
        copy_deliverable(r,ddir)
        got_d.append(r.label)
    n_h=_copy_tree(harness_dir,dest/'harness') if harness_dir and Path(harness_dir).is_dir() else 0
    got_p=[]
    for label,hdir,rv in pool:
        pd=dest/'pool'/label
        pd.mkdir(parents=True,exist_ok=True)
        if hdir and Path(hdir).is_dir():_copy_tree(hdir,pd/'harness')
        if rv is not None:
            traj=getattr(rv,'trajectory_path',None)
            if traj and Path(traj).is_file():shutil.copy2(traj,pd/'rollout.md')
            (pd/'DELIVERABLE.md').write_text(getattr(rv,'final_text','') or '',encoding='utf-8')
            copy_deliverable(rv,pd/'deliverable')
        got_p.append(label)
    lib=False
    if library_dir and Path(library_dir).is_dir() and any(Path(library_dir).iterdir()):
        _copy_tree(library_dir,dest/'library');lib=True
    if rollouts and not got_r:
        raise RuntimeError('no trajectory could be rendered for ANY rollout -- the proposer would be adapting on nothing: '+'; '.join(failed[:4]))
    return ContextTree(root=dest,rollouts=got_r,deliverables=got_d,harness_files=n_h,
                       library=lib,pool=got_p,decisions=len(decisions or {}),failed=failed,source=source)

def mission(tree,*,job):
    return job+'\n\n# YOUR EVIDENCE\n\nIt is on disk in your workspace. Read it -- do not answer from this message alone.\n\n'+tree.layout
