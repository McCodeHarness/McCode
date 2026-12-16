"""The per-domain experience library: what earlier tasks in this domain produced.

    data/harness2/library/<mode>/<domain>/INDEX.md
    data/harness2/library/<mode>/<domain>/harnesses/<task>/harness/<rel>   adopted tree
    data/harness2/library/<mode>/<domain>/harnesses/<task>/EXPERIENCE.md   why + lesson

Retrieval is by construction: a domain directory only ever holds same-domain
entries. The whole tree is carried, never a summary.
"""
import re,shutil
from dataclasses import dataclass
from pathlib import Path

from . import surface
from ..store import DATA

def slug(task_id):return re.sub(r'[^A-Za-z0-9_-]+','_',str(task_id))[:60].strip('_') or 'unknown'
def domain_dir(domain):return slug(str(domain).lower().replace(' ','_'))

def has_experience(exp):
    return isinstance(exp,dict) and all(isinstance(exp.get(k),str) and exp[k].strip() for k in ('cue','lesson','evidence'))

@dataclass
class Library:
    root:Path
    domain:str

    @property
    def dir(self):return Path(self.root)/domain_dir(self.domain)
    @property
    def index(self):return self.dir/'INDEX.md'
    def entry_dir(self,task_id):return self.dir/'harnesses'/slug(task_id)
    def exists(self):return self.index.is_file()
    def context_dir(self):
        return self.dir if self.exists() and any(self.dir.rglob('EXPERIENCE.md')) else None
    def entries(self):
        d=self.dir/'harnesses'
        return sorted(p.name for p in d.iterdir() if p.is_dir()) if d.is_dir() else []
    def tree_of(self,task_id):return surface.read_tree(self.entry_dir(task_id)/'harness')

    def add(self,task_id,harness,*,why='',label='',run_id='',experience=None):
        """Store one adopted harness plus why it was adopted, and rebuild INDEX.md."""
        if not has_experience(experience):return None
        d=self.entry_dir(task_id)
        shutil.rmtree(d/'harness',ignore_errors=True)
        (d/'harness').mkdir(parents=True,exist_ok=True)
        surface.write_tree(harness,d/'harness')
        lines=[f'# {task_id}','',f'- adopted: `{label}`'+(f'  (run `{run_id}`)' if run_id else ''),
               f'- components: {_inventory(harness)}','']
        if why.strip():lines+=['## Why this was chosen',why.strip(),'']
        if experience.get('edits'):lines+=['## What each edit did',str(experience['edits']).strip(),'']
        lines+=['## Transferable lesson']
        lines+=[f'- **{f}**: {str(experience[f]).strip()}' for f in ('cue','lesson','evidence','confidence') if experience.get(f)]
        lines+=['']
        (d/'EXPERIENCE.md').write_text('\n'.join(lines),encoding='utf-8')
        self.rebuild_index()
        return d

    def rebuild_index(self):
        rows=[f'# Library — {self.domain}','',
              'Each entry is an earlier task in THIS domain whose harness was chosen, stored '
              'with its FULL component tree and why it was picked. Browse this index, then '
              'open the entries that look relevant to the matter in front of you.','']
        names=self.entries()
        if not names:rows.append('_(empty — this is the first task in this domain)_')
        for name in names:
            ed=self.dir/'harnesses'/name
            cue=_field(ed/'EXPERIENCE.md','cue')
            tree=surface.read_tree(ed/'harness')
            rows+=[f'## `harnesses/{name}/`',
                   f'- harness: `harnesses/{name}/harness/` — {_inventory(tree)}',
                   f'- why:     `harnesses/{name}/EXPERIENCE.md`']
            if cue:rows.append(f'- cue:     {cue}')
            rows.append('')
        self.dir.mkdir(parents=True,exist_ok=True)
        self.index.write_text('\n'.join(rows),encoding='utf-8')
        return self.index

def _inventory(tree):
    st={'skills':0,'sub_agents':0,'scripts':0}
    for rel in tree:
        if rel.startswith('skills/') and rel.endswith('SKILL.md'):st['skills']+=1
        elif rel.startswith('sub_agents/'):st['sub_agents']+=1
        elif rel.startswith('scripts/'):st['scripts']+=1
        elif rel=='hooks.json':st['hooks']=st.get('hooks',0)+1
    on=len(surface.always_on_text(tree))
    bits=[f'{v} {k}' for k,v in st.items() if v] or ['always-on edits only']
    return ', '.join(bits)+f'; {on:,} always-on chars'

def _field(path,name):
    if not path.is_file():return ''
    for line in path.read_text('utf-8',errors='replace').splitlines():
        if line.startswith(f'- **{name}**:'):return line.split(':',1)[1].strip()
    return ''

def root_for(mode):return DATA/'harness2'/'library'/mode
