"""The editable harness tree for McCode: read, validate, write, diff.

A harness is a mapping of relative path -> content over a fixed editable surface:

    system_prompt.md     role and procedure            ALWAYS ON
    guardrails.md        standing rules                ALWAYS ON
    memory.md            durable domain facts          ALWAYS ON
    tool_guidance.md     how to use the tools          ALWAYS ON
    skills/<n>/SKILL.md  reusable workflow             on demand
    skills/<n>/scripts/* helpers carried with a skill  on demand
    sub_agents/<n>/AGENT.md  delegated agent role      own context
    scripts/<n>.py       deterministic helper          via terminal/python
    hooks.json           PreToolUse/PostToolUse hooks  inside the tool loop

The edit contract is omitted-is-inherited: a proposal emits only what it
changes, so files a proposer does not touch stay as they were.
"""
import json,re
from dataclasses import dataclass
from pathlib import Path
from .paths import relative,scoped,is_link

Tree=dict[str,str]

_NAME=r"[a-z0-9][a-z0-9_\-]*"
ALWAYS_ON=('system_prompt.md','guardrails.md','memory.md','tool_guidance.md')
ALWAYS_ON_MAX=24000
HOOKS_FILE='hooks.json'
HOOK_EVENTS=frozenset({'PreToolUse','PostToolUse'})
RESERVED_SCRIPTS=frozenset()

_R_SKILL=re.compile(rf"skills/({_NAME})/SKILL\.md")
_R_SKILL_SCRIPT=re.compile(rf"skills/{_NAME}/scripts/[A-Za-z0-9_.\-]+")
_R_SUBAGENT=re.compile(rf"sub_agents/({_NAME})/AGENT\.md")
_R_SCRIPT=re.compile(r"scripts/[a-z0-9_][a-z0-9_]*\.py")
_R_SCRIPT_REF=re.compile(r"(?:python3?\s+|python\.exe\s+)((?:skills/[\w\-]+/)?scripts/[\w.\-]+\.py)")

def normalize_rel(rel):
    return relative(rel)

def is_allowed(rel):
    try:rel=normalize_rel(rel)
    except ValueError:return False
    return rel in ALWAYS_ON or rel==HOOKS_FILE or bool(
        _R_SKILL.fullmatch(rel) or _R_SKILL_SCRIPT.fullmatch(rel)
        or _R_SUBAGENT.fullmatch(rel) or _R_SCRIPT.fullmatch(rel))

def skill_names(tree):return sorted({m.group(1) for rel in tree if (m:=_R_SKILL.fullmatch(rel))})
def subagent_names(tree):return sorted({m.group(1) for rel in tree if (m:=_R_SUBAGENT.fullmatch(rel))})

def read_tree(d,rejected=None):
    """rel -> content for every file on the editable surface. `rejected` collects off-surface paths."""
    d=Path(d);out={}
    if not d.is_dir():return out
    scoped(d,'.',allow_root=True)
    for p in sorted(d.rglob('*')):
        if is_link(p):continue
        if not p.is_file() or '__pycache__' in p.parts:continue
        rel=str(p.relative_to(d)).replace('\\','/')
        if is_allowed(rel):out[rel]=p.read_text('utf-8',errors='replace')
        elif rejected is not None:rejected.append(rel)
    return out

def write_tree(tree,dest):
    """Materialise an exact editable tree. Editable files present are replaced; others preserved."""
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    scoped(dest,'.',allow_root=True)
    canonical={}
    for rel,content in tree.items():
        key=normalize_rel(rel)
        if not is_allowed(key):raise ValueError(f'Off-surface harness path: {rel}')
        if key in canonical:raise ValueError(f'Duplicate harness path: {key}')
        canonical[key]=content
    tree=canonical
    for p in sorted(dest.rglob('*'),reverse=True):
        if is_link(p):continue
        if p.is_file() and is_allowed(str(p.relative_to(dest))):p.unlink()
    for a in ALWAYS_ON:
        p=dest/a
        if a not in tree and not p.exists():p.write_text('',encoding='utf-8')
    for rel,content in tree.items():
        p=scoped(dest,rel);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,'utf-8')
    return dest

def always_on_text(tree):return '\n\n'.join(tree.get(a,'') for a in ALWAYS_ON)

def autotrigger(tree,cap=ALWAYS_ON_MAX):
    """Every skill needs a trigger line in always-on text; add it or skip when over cap."""
    fixed=[]
    for name in skill_names(tree):
        if name in always_on_text(tree):continue
        fm=tree.get(f'skills/{name}/SKILL.md','')[:600]
        m=re.search(r'^description:\s*(.+)$',fm,re.M)
        desc=m.group(1).strip().rstrip('.') if m else f'the {name} workflow applies'
        line=f'When {desc}, load the `{name}` skill.'
        cur=tree.get('system_prompt.md','')
        if len(always_on_text(tree))+len(line)+2>cap:continue
        tree['system_prompt.md']=(cur.rstrip()+'\n'+line) if cur.strip() else line
        fixed.append(name)
    return fixed

def check_hooks(src,errs):
    try:doc=json.loads(src)
    except json.JSONDecodeError as exc:errs.append(f'{HOOKS_FILE} is not valid JSON: {exc}');return
    hooks=doc.get('hooks') if isinstance(doc,dict) else None
    if not isinstance(hooks,dict) or not hooks:
        errs.append(f'{HOOKS_FILE} needs a top-level {{"hooks": {{"<Event>": [...]}}}} object');return
    for event,entries in hooks.items():
        if event not in HOOK_EVENTS:
            errs.append(f'{HOOKS_FILE}: unknown event {event!r}; McCode dispatches PreToolUse, PostToolUse');continue
        if not isinstance(entries,list):errs.append(f'{HOOKS_FILE}: {event} must map to a LIST of matcher entries');continue
        for i,entry in enumerate(entries):
            if not isinstance(entry,dict) or not isinstance(entry.get('hooks'),list):
                errs.append(f'{HOOKS_FILE}: {event}[{i}] needs a `hooks` list');continue
            for h in entry['hooks']:
                if not isinstance(h,dict) or h.get('type')!='command':
                    errs.append(f'{HOOKS_FILE}: {event}[{i}] hook type must be "command"')
                elif not str(h.get('command','')).strip():
                    errs.append(f'{HOOKS_FILE}: {event}[{i}] has an empty `command`')

def _py_compiles(rel,src,errs):
    try:compile(src,rel,'exec')
    except (SyntaxError,ValueError) as exc:
        detail=f'{type(exc).__name__}: {exc.msg} (line {exc.lineno})' if isinstance(exc,SyntaxError) else f'{type(exc).__name__}: {exc}'
        errs.append(f'{rel} does not compile: {detail[:160]}')

def validate(tree,*,allow_subagents=True,always_on_max=ALWAYS_ON_MAX):
    """Raise ValueError listing every problem; return a census of the validated tree."""
    errs=[];body=always_on_text(tree)
    seen=set()
    for rel in tree:
        if not is_allowed(rel):errs.append(f'off-surface or invalid path: {rel!r}')
        else:
            canonical=normalize_rel(rel)
            if rel!=canonical:errs.append(f'noncanonical harness path: {rel!r}')
            if canonical in seen:errs.append(f'duplicate harness path: {rel!r}')
            seen.add(canonical)
    if len(body)>always_on_max:
        errs.append(f'always-on content is {len(body)} chars, over the {always_on_max} cap; every always-on token competes with the agent\'s output budget on every run')
    if not tree.get('system_prompt.md','').strip():
        errs.append('system_prompt.md is empty — a harness with no system prompt carries no standing instruction at all')
    for name in skill_names(tree):
        fm=tree[f'skills/{name}/SKILL.md'][:600]
        if not re.search(r'^description:\s*\S',fm,re.M):
            errs.append(f'skills/{name}/SKILL.md needs a `description:` in its frontmatter, or the skill is dropped silently at load')
        m_name=re.search(r'^name:\s*(\S+)\s*$',fm,re.M)
        if m_name and m_name.group(1)!=name:
            errs.append(f'skills/{name}/SKILL.md frontmatter `name: {m_name.group(1)}` mismatches its directory; the directory name is what the skills tool loads')
        if name not in body:
            errs.append(f"skill '{name}' is never named in the always-on text, so the agent will not know to invoke it — add a trigger line such as: When <situation>, load the `{name}` skill.")
    subs=subagent_names(tree)
    if subs and not allow_subagents:errs.append(f'sub_agents are not available on this deployment: {subs}')
    for name in subs:
        fm=tree[f'sub_agents/{name}/AGENT.md'][:600]
        if not re.search(r'^description:\s*\S',fm,re.M):
            errs.append(f'sub_agents/{name}/AGENT.md needs a `description:`')
    for rel,src in tree.items():
        if _R_SCRIPT.fullmatch(rel) or (_R_SKILL_SCRIPT.fullmatch(rel) and rel.endswith('.py')):
            _py_compiles(rel,src,errs)
    if HOOKS_FILE in tree:check_hooks(tree[HOOKS_FILE],errs)
    have={rel for rel in tree if _R_SCRIPT.fullmatch(rel) or _R_SKILL_SCRIPT.fullmatch(rel)}
    for rel,src in tree.items():
        if not (_R_SKILL.fullmatch(rel) or rel in ALWAYS_ON):continue
        for ref in _R_SCRIPT_REF.findall(src):
            if ref not in have and ref.rsplit('/',1)[-1] not in RESERVED_SCRIPTS:
                errs.append(f'{rel} invokes `{ref}` but that file is not in the harness')
    if errs:raise ValueError(' | '.join(errs))
    return {'always_on_chars':len(body),'n_files':len(tree),'skills':len(skill_names(tree)),
            'sub_agents':len(subs),'scripts':sum(1 for rel in tree if _R_SCRIPT.fullmatch(rel)),
            'hooks':1 if HOOKS_FILE in tree else 0}

def diff_summary(before,after):
    return {'added':sorted(set(after)-set(before)),
            'removed':sorted(set(before)-set(after)),
            'modified':sorted(rel for rel in set(before)&set(after) if before[rel]!=after[rel]),
            'always_on_char_delta':len(always_on_text(after))-len(always_on_text(before))}

def diversity(trees):
    """Pairwise line-Jaccard over candidate trees, so collapse to one body is visible."""
    names=sorted(trees)
    if len(names)<2:return {'n':len(names),'n_distinct':len(names),'mean_line_jaccard':1.0}
    def lines(t):return {f'{rel}:{ln}' for rel,c in t.items() for ln in c.splitlines() if ln.strip()}
    sets={n:lines(trees[n]) for n in names};sims=[]
    for i,a in enumerate(names):
        for b in names[i+1:]:
            u=sets[a]|sets[b];sims.append(len(sets[a]&sets[b])/len(u) if u else 1.0)
    return {'n':len(names),'n_distinct':len({tuple(sorted(t.items())) for t in trees.values()}),
            'mean_line_jaccard':round(sum(sims)/len(sims),4)}
