"""Task-level and harnessing-level recursion, adapted to McCode's asyncio loop.

Parallel mode (`agg`): k INV + k DOM proposer stages -> probe each candidate ->
k independent compositions -> k final rollouts -> blind selection.
Sequential mode (`seq`): k rounds of propose inv/dom -> probe both -> compose
checkpoint c_t -> roll it out; the checkpoint carries forward.

After adoption, the reflector distils an evidence-supported lesson and the
adopted harness into the per-domain library, which later tasks' proposers read.
"""
import asyncio,json,re,time,uuid
from dataclasses import dataclass,field
from datetime import datetime
from pathlib import Path

from ..agent import run_agent,completion,active_roster_manager
from ..store import DATA
from . import context,surface,prompts
from .library import Library,root_for,slug
from .rollout import Rollout,rollout,apply_back,_seed_workspace
from .progress import forward,mark_activity,watch_activity

STAGE_ATTEMPTS=2

class _TrialControl:
    """Share pause/resume; steering and compaction belong to the outer cycle."""
    def __init__(self,control):
        self.control=control;self.resume=control.resume;self.changed=asyncio.Event();self.compaction=None
    @property
    def goal_paused(self):return self.control.goal_paused
    def pending(self):return False
    def drain(self):return []

def settings(cfg):
    h=cfg.get('harness2') or {}
    if not isinstance(h,dict):raise ValueError('harness2 settings must be an object')
    def bounded(key,default,lo,hi):
        value=h.get(key,default)
        try:value=int(value)
        except (TypeError,ValueError):raise ValueError(f'harness2.{key} must be an integer') from None
        if not lo<=value<=hi:raise ValueError(f'harness2.{key} must be between {lo} and {hi}')
        return value
    mode=h.get('mode','parallel')
    if mode not in ('seq','agg','parallel'):mode='parallel'
    return {'k':bounded('k',3 if mode=='parallel' else 1,1,4),
            'mode':mode,
            'improver_profile':h.get('improver_profile') or '',
            'solver_profile':h.get('solver_profile') or '',
            'selector_profile':h.get('selector_profile') or '',
            'idle_timeout':bounded('idle_timeout',300,1,7200),
            'reflect':bool(h.get('reflect',True)),
            'classify':bool(h.get('classify',True))}

def jev_profile_id(cfg):
    """Return the explicitly configured JEV model profile, if present."""
    for profile in cfg.get('profiles',[]):
        if (str(profile.get('id') or '').strip().casefold()=='jev'
                or str(profile.get('name') or '').strip().casefold()=='jev'):
            return profile.get('id')
    return None

def _jev_credentials(cfg,profile_id):
    """Return (provider,profile) when the resolved selector profile points at a
    TypeSafe System One (Jev) decision endpoint. Jev is not an OpenAI chat
    model — it answers typed choice/score/noul questions, so it must be called
    through its own /systemone API instead of a selector chat session. A
    'jev'-named profile on an ordinary chat provider stays a chat judge."""
    for p in cfg.get('profiles',[]):
        if p.get('id')!=profile_id:continue
        prov=next((x for x in cfg.get('providers',[]) if x.get('id')==p.get('provider')),None)
        if prov and ('typesafe.ai' in str(prov.get('base_url','')) or prov.get('system_one')):
            return prov,p
    return None

def _noul_text(answer):
    if not isinstance(answer,dict):return ''
    for key in ('answer','value','text','noul','result'):
        v=answer.get(key)
        if isinstance(v,str) and v.strip():return v.strip()
    return ''

async def _jev_decide(creds,task_text,pool,id_map,emit,idle_timeout=300):
    """Ask TypeSafe System One (Jev) to pick the winning candidate. Returns the
    selection fields on success, or None so the caller can fall back to a
    chat-model selector session."""
    provider,profile=creds
    url=provider['base_url'].rstrip('/')+'/systemone'
    parts=[f"USER REQUEST:\n{task_text[:8000]}",'','CANDIDATE ANSWERS (anonymous):']
    for anon,lbl in sorted(id_map.items()):
        rv=pool[lbl];txt=(rv.final_text or '').strip()[:6000]
        files='\n[Changed files: '+', '.join(list(rv.files)[:20])+']' if getattr(rv,'files',None) else ''
        parts.append(f"--- CANDIDATE {anon} ---\n{txt or '(no text answer)'}{files}")
    body={'model':profile.get('model') or 'jev-latest','state':'\n\n'.join(parts)[:60000],
          'questions':{'pick':{'type':'choice','instructions':'Which candidate best and most completely answers the user request? Judge correctness, relevance, completeness, and unsupported claims.',
                               'criteria':{anon:f'Candidate {anon}' for anon in sorted(id_map)}},
                       'why':{'type':'noul','instructions':'In one sentence, why did the winning candidate beat the others?'}}}
    try:
        import httpx2
        async with httpx2.AsyncClient(timeout=idle_timeout) as client:
            r=await client.post(url,json=body,headers={'Authorization':'Bearer '+str(provider.get('api_key','')),'Content-Type':'application/json'})
        if r.status_code!=200:
            await emit({'type':'status','agent':'h2','message':f'Jev decision endpoint returned {r.status_code}; falling back to a model selector'})
            return None
        data=r.json();answers=data.get('answers') or {}
        pick=answers.get('pick') or {};anon=str(pick.get('choice') or '').strip().upper()
        if anon not in id_map:
            await emit({'type':'status','agent':'h2','message':'Jev returned an unknown candidate; falling back to a model selector'})
            return None
        conf=pick.get('confidence')
        await emit({'type':'status','agent':'h2','message':f"Jev chose candidate {anon}"+(f" (confidence {conf:.2f})" if isinstance(conf,(int,float)) else '')})
        return {'chosen_id':anon,'chosen_label':id_map[anon],
                'why':_noul_text(answers.get('why')) or 'Selected by the Jev decision engine.',
                'jev':True,'compact':True}
    except Exception as exc:
        await emit({'type':'status','agent':'h2','message':f'Jev decision failed ({exc}); falling back to a model selector'})
        return None

CORE_HARNESS_SKILLS=('coding','computer-use','undo','voicestudio')

def default_tree():
    """The unmodified base harness: McCode's real system prompt plus core shipped skills."""
    from ..agent import SYSTEM
    from ..store import ROOT
    guidance=''  # ToolUse.md is requested per integration, including in trials.
    tree={'system_prompt.md':SYSTEM,'guardrails.md':'','memory.md':'','tool_guidance.md':guidance}
    for name in CORE_HARNESS_SKILLS:
        p=ROOT/'skills'/name/'SKILL.md'
        if not p.is_file():continue
        tree[f'skills/{name}/SKILL.md']=p.read_text('utf-8')
        for s in (p.parent/'scripts').glob('*') if (p.parent/'scripts').is_dir() else []:
            if s.is_file():tree[f'skills/{name}/scripts/{s.name}']=s.read_text('utf-8',errors='replace')
    surface.autotrigger(tree)
    return tree


def configured_default_tree(cfg):
    """Base tree plus the explicitly promoted Harness improvement gym genome, if one exists."""
    from .genome import apply_configured
    return apply_configured(default_tree(), cfg)

@dataclass
class Stage:
    label:str
    dim:str
    tree:surface.Tree
    kept_base:bool=False
    fell_back:bool=False
    error:str=''
    notes:str=''

def _stage_wall_seconds(cfg):
    raw=cfg.get('_h2_stage_timeout')
    if raw is None:return None
    try:return max(0.0,float(raw))
    except (TypeError,ValueError):raise ValueError('_h2_stage_timeout must be a number of seconds') from None

async def _wall_bounded(seconds,awaitable):
    if seconds is None:return await awaitable
    try:
        async with asyncio.timeout(seconds) as timer:
            return await awaitable
    except TimeoutError:
        if timer.expired():raise TimeoutError(f'stage wall timeout after {seconds:g} seconds') from None
        raise

async def _improver(cfg,mission,ctx_dir,label,emit,profile):
    """One improver session: a real run_agent whose workspace wraps the evidence
    at `context/`; it edits context/harness/ in place. Selector/reflector labels
    run read-only. Returns (reply_text, edited_tree_dir).

    Improvers run under plain McCode — no `_harness` — so an adapted harness can
    never make its own review session behave differently."""
    session_dir=Path(ctx_dir).parent
    history=[{'role':'user','content':mission}]
    texts=[]
    async def collect(ev):
        mark_activity(ev,touch)
        if ev.get('type')=='message' and ev.get('content'):texts.append(ev['content'])
        await forward(cfg,label,ev,emit)
    writable=[] if label.startswith(('select.','reflect.')) else ['context/harness']
    plain={k:v for k,v in cfg.items()
           if k not in ('_harness','_h2_restricted','_h2_trial','_h2_source_workspace')}
    session_cfg=plain|{'workspace':str(session_dir),'_browser_session':uuid.uuid4().hex,
                       '_h2_restricted':{'writable':writable}}
    wall=_stage_wall_seconds(session_cfg)
    async with watch_activity(cfg.get('_h2_idle_timeout',300)) as touch:
        reply=await _wall_bounded(wall,run_agent(
            session_cfg|{'_h2_touch':touch},
            history,collect,profile,depth=1,name=f'h2:{label}'))
    return '\n\n'.join(texts) or (reply or ''),session_dir/'context'/'harness'

async def _accept(tree,fallback):
    """Repair then validate a proposed tree: (kept_base, error)."""
    surface.autotrigger(tree)
    changed=surface.diff_summary(fallback,tree)
    kept=not (changed['added'] or changed['removed'] or changed['modified'])
    try:surface.validate(tree)
    except ValueError as exc:return kept,str(exc)
    return kept,''

async def _run_stage(cfg,*,label,dim,job,fallback,ctx_root,task_text,rollouts,harness_dir,library_dir,pool=(),decisions=None,emit,improver_profile):
    """Build evidence, run one improver session, retry an invalid proposal once."""
    try:
        cdir=Path(ctx_root)/label/'context'
        tree=context.build(cdir,task_text,rollouts,harness_dir=harness_dir,
                           library_dir=library_dir,pool=pool,decisions=decisions,
                           source_dir=cfg.get('_h2_snapshot'))
        mission=context.mission(tree,job=job)
    except Exception as exc:
        return Stage(label=label,dim=dim,tree=dict(fallback),fell_back=True,
                     error=f'could not build evidence: {type(exc).__name__}: {exc}'[:400])
    err=''
    for attempt in range(1,STAGE_ATTEMPTS+1):
        try:
            reply,hdir=await _improver(cfg,mission+(
                f'\n\n# YOUR PREVIOUS ATTEMPT WAS REJECTED\n\n{err}\n\nFix it in `context/harness/` and reply again.'
                if err else ''),cdir,label,emit,improver_profile)
        except Exception as exc:
            err=f'{type(exc).__name__}: {exc}';break
        rejected=[]
        try:new=surface.read_tree(hdir,rejected=rejected)
        except ValueError as exc:
            err=str(exc);continue
        if not new:
            err='`context/harness/` came back empty -- edit the files, do not delete them all';continue
        if rejected:
            err=('these files are off the editable surface and were not applied: '
                 +', '.join(sorted(rejected)[:6])
                 +'. Component names must be lowercase letters, digits, `_` or `-`.')
            continue
        kept,err=await _accept(new,fallback)
        if err:
            surface.write_tree(new,hdir)
            continue
        m=re.search(r'<notes>(.*?)</notes>',reply,re.S)
        return Stage(label=label,dim=dim,tree=new,kept_base=kept,
                     notes=m.group(1).strip() if m else reply.strip())
    return Stage(label=label,dim=dim,tree=dict(fallback),fell_back=True,error=err[:400])

async def _roll_many(cfg,task_text,items,work,emit,*,solver_profile):
    items=list(items)
    out={}
    async def one(label,tree):
        agent=f'h2:{cfg.get("_h2_run_id","trial")}:{label}'
        await emit({'type':'status','agent':agent,'message':'Starting independent solution'})
        out[label]=await rollout(cfg,label,task_text,tree,work,emit,
                                 solver_profile=solver_profile)
        rv=out[label]
        await emit({'type':'agent_done','agent':agent,
                    'message':f'Completed in {rv.wall_s:.1f}s' if rv.ok else f'Failed: {rv.error}'})
    tasks={asyncio.create_task(one(l,t)):l for l,t in items}
    pending=set(tasks)
    deadline=None
    loop=asyncio.get_running_loop()
    try:
        while pending:
            remaining=None if deadline is None else max(0,deadline-loop.time())
            done,pending=await asyncio.wait(pending,timeout=remaining,return_when=asyncio.FIRST_COMPLETED)
            for task in done:task.result()
            if not done:
                await emit({'type':'status','agent':'h2',
                            'message':'Useful solutions are ready; stopping slower trials and comparing completed results'})
                for task in pending:
                    label=tasks[task]
                    await emit({'type':'agent_done','agent':f'h2:{cfg.get("_h2_run_id","trial")}:{label}',
                                'message':'Stopped after completed candidates became available'})
                break
            grace=cfg.get('_h2_quorum_grace_seconds')
            if grace is not None:
                valid=sum(bool(rv.ok and rv.delivered) for rv in out.values())
                if valid:
                    limit=loop.time()+float(grace if valid>=2 else cfg.get('_h2_single_grace_seconds',30))
                    deadline=limit if deadline is None else min(deadline,limit)
    finally:
        for task in tasks:
            if not task.done():task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
    return {label:out[label] for label,_ in items if label in out}

async def run_concurrent(cfg,task_text,k,*,base_tree,work,emit,st):
    """Three independent solutions, with learned harnesses reused before solving.

    The research propose/probe/compose pipeline remains available internally;
    interactive chat avoids repeating that serial training cycle on each turn.
    """
    learned=dict(base_tree)
    for mode in ('parallel','agg','seq'):
        library=Library(root_for(mode),st['_domain'])
        for entry in reversed(library.entries()):
            try:
                tree=library.tree_of(entry)
                surface.validate(tree)
                learned=tree
                break
            except (ValueError,OSError):continue
        if learned!=base_tree:break
    strategies=(
        'Implement the simplest complete solution. Verify the requested behavior.',
        'Prioritize correctness and failure paths. Run relevant checks and fix failures.',
        'Prioritize a focused implementation and independent validation. Avoid unnecessary scope.')
    trees={}
    for i in range(k):
        tree=dict(base_tree if i==0 else learned)
        guidance=strategies[i%len(strategies)]
        if guidance not in tree.get('tool_guidance.md',''):
            tree['tool_guidance.md']=tree.get('tool_guidance.md','')+'\n\n'+guidance
        trees[f'trial{i+1}']=tree
    await emit({'type':'status','agent':'h2','message':f'Running {k} independent solutions concurrently'})
    interactive=cfg|{'_h2_quorum_grace_seconds':cfg.get('_h2_quorum_grace_seconds',10),
                     '_h2_single_grace_seconds':cfg.get('_h2_single_grace_seconds',30),
                     '_model_wait_budget':15,'_model_attempts':2}
    rolls=await _roll_many(interactive,task_text,trees.items(),work,emit,solver_profile=st['solver_profile'])
    return {'mode':'parallel','stages':[],'trees':trees,'rollouts':rolls,
            'finals':list(trees),'similarity':surface.diversity(trees)}

async def run_parallel(cfg,task_text,k,bases,*,base_tree,library_dir,work,emit,st):
    """WIDTH: 2k independent candidates from shared evidence, then k independent compositions."""
    stages=[];trees={};rollouts={r.label:r for r in bases}
    ctx_root=Path(work)/'sessions'
    base_dir=surface.write_tree(base_tree,Path(work)/'harnesses'/'base')
    specs=[(f'{d.lower()}{i}',d,i) for i in range(1,k+1) for d in ('INV','DOM')]
    await emit({'type':'status','agent':'h2','message':f'Propose: {2*k} candidates'})
    async def one(s):
        return await _run_stage(cfg,label=s[0],dim=s[1],
            job=prompts.propose(s[1],st['_domain'],k=k,index=s[2]),
            fallback=base_tree,ctx_root=ctx_root,task_text=task_text,rollouts=bases,
            harness_dir=base_dir,library_dir=library_dir,emit=emit,
            improver_profile=st['improver_profile'])
    stages=list(await asyncio.gather(*(one(s) for s in specs)))
    for s in stages:trees[s.label]=s.tree
    await emit({'type':'status','agent':'h2','message':f'Probe: rolling {len(stages)} candidates'})
    rollouts.update(await _roll_many(cfg,task_text,[(s.label,s.tree) for s in stages],work,emit,
                                     solver_profile=st['solver_profile']))
    pool_ev=[(s.label,Path(work)/'rollouts'/s.label/'harness',rollouts.get(s.label)) for s in stages]
    dec={s.label:s.notes or s.error for s in stages}
    await emit({'type':'status','agent':'h2','message':f'Compose: {k} aggregators'})
    async def agg(lbl):
        return await _run_stage(cfg,label=lbl,dim='AGG',
            job=prompts.aggregate(st['_domain'],k=k,index=int(lbl[3:])),
            fallback=base_tree,ctx_root=ctx_root,task_text=task_text,rollouts=bases,
            harness_dir=base_dir,library_dir=library_dir,pool=pool_ev,decisions=dec,
            emit=emit,improver_profile=st['improver_profile'])
    aggs=list(await asyncio.gather(*(agg(f'agg{i}') for i in range(1,k+1))))
    stages+=aggs
    for s in aggs:trees[s.label]=s.tree
    rollouts.update(await _roll_many(cfg,task_text,[(s.label,s.tree) for s in aggs],work,emit,
                                     solver_profile=st['solver_profile']))
    return {'mode':'agg','stages':stages,'trees':trees,'rollouts':rollouts,
            'finals':[s.label for s in aggs],'similarity':surface.diversity({s.label:s.tree for s in aggs})}

async def run_sequential(cfg,task_text,k,bases,*,base_tree,library_dir,work,emit,st):
    """DEPTH: k nested passes; each round's compose checkpoint carries forward."""
    stages=[];trees={};rollouts={r.label:r for r in bases}
    ctx_root=Path(work)/'sessions'
    current=dict(base_tree);history=[]
    for t in range(1,k+1):
        clabel=f'c{t-1}' if t>1 else 'base'
        cdir=surface.write_tree(current,Path(work)/'harnesses'/clabel)
        specs=[(f'inv{t}','INV'),(f'dom{t}','DOM')]
        await emit({'type':'status','agent':'h2','message':f'Round {t}/{k}: propose'})
        async def one(s):
            return await _run_stage(cfg,label=s[0],dim=s[1],
                job=prompts.propose(s[1],st['_domain'],k=k,index=t,round_t=(t if k>1 else None)),
                fallback=current,ctx_root=ctx_root,task_text=task_text,rollouts=bases,
                harness_dir=cdir,library_dir=library_dir,pool=list(history),
                decisions={s2.label:s2.notes or s2.error for s2 in stages},
                emit=emit,improver_profile=st['improver_profile'])
        pair=list(await asyncio.gather(*(one(s) for s in specs)))
        stages+=pair
        for s in pair:trees[s.label]=s.tree
        rollouts.update(await _roll_many(cfg,task_text,[(s.label,s.tree) for s in pair],work,emit,
                                         solver_profile=st['solver_profile']))
        round_pool=list(history)+[(s.label,Path(work)/'rollouts'/s.label/'harness',rollouts.get(s.label)) for s in pair]
        ck=f'c{t}'
        comp_job=(prompts.aggregate(st['_domain'],k=1,index=1) if k==1
                  else prompts.compose_round(st['_domain'],t=t,k=k))
        await emit({'type':'status','agent':'h2','message':f'Round {t}/{k}: compose {ck}'})
        comp=await _run_stage(cfg,label=ck,dim='COMPOSE',job=comp_job,fallback=current,
            ctx_root=ctx_root,task_text=task_text,rollouts=bases,harness_dir=cdir,
            library_dir=library_dir,pool=round_pool,
            decisions={s2.label:s2.notes or s2.error for s2 in stages},
            emit=emit,improver_profile=st['improver_profile'])
        stages.append(comp);trees[ck]=comp.tree
        rollouts[ck]=await rollout(cfg,ck,task_text,comp.tree,work,emit,
                                   solver_profile=st['solver_profile'])
        history=round_pool+[(ck,Path(work)/'rollouts'/ck/'harness',rollouts[ck])]
        current=comp.tree
    return {'mode':'seq','stages':stages,'trees':trees,'rollouts':rollouts,
            'finals':[f'c{i}' for i in range(1,k+1)],
            'similarity':surface.diversity({s.label:s.tree for s in stages if s.dim=='COMPOSE'})}

_CHOICE=re.compile(r'```choice\s*\n?\s*([A-Za-z0-9_-]+)\s*\n?\s*```',re.S)
_WHY=re.compile(r'<why>(.*?)</why>',re.S)
_EXP=re.compile(r'<experience>(.*?)</experience>',re.S)
_EDITS=re.compile(r'<edits>(.*?)</edits>',re.S)

def _anon(i):
    out='';n=i+1
    while n:n,rem=divmod(n-1,26);out=chr(65+rem)+out
    return out

async def _select(cfg,task_text,k,mode,finals,rollouts,work,emit,st):
    """Blind selection over final deliverables; k=1 adopts without a session."""
    pool={l:r for l,r in ((l,rollouts.get(l)) for l in finals) if r and r.ok and r.delivered}
    if not pool:return {'ok':False,'error':'no candidate produced an artifact'}
    if len(pool)==1:
        label=next(iter(pool))
        return {'ok':True,'chosen_label':label,'chosen_id':'A','id_map':{'A':label},
                'trivial':True,
                'why':'trivial pool: single final; delivered without a selector session'}
    import hashlib,random,shutil
    seed=int(hashlib.sha1(f'{task_text[:80]}|{k}|{mode}'.encode()).hexdigest()[:12],16)
    labels=sorted(pool);random.Random(seed).shuffle(labels)
    id_map={_anon(i):l for i,l in enumerate(labels)}
    root=Path(work)/'selection'/f'{mode}{k}';ctx=root/'context'
    if ctx.exists():shutil.rmtree(ctx,ignore_errors=True)
    (ctx/'candidates').mkdir(parents=True,exist_ok=True)
    (ctx/'task.md').write_text(task_text,encoding='utf-8')
    if cfg.get('_h2_snapshot'):
        context._copy_tree(cfg['_h2_snapshot'],ctx/'source')
    for anon,lbl in id_map.items():
        context.copy_deliverable(pool[lbl],ctx/'candidates'/anon)
    ids=', '.join(sorted(id_map))
    mission=(prompts.select(st['_domain'],len(pool),pool_kind='finals')
             +'\n\n# YOUR EVIDENCE\n\nIt is on disk under `context/`. Read it -- do not answer '
             f'from this message alone.\n\nOpen every candidate before choosing. Choose exactly one of: {ids}.')
    sel={'ok':False,'id_map':id_map,'trivial':False,'fallback':False,'why':'','error':''}
    st=dict(st)
    jev=_jev_credentials(cfg,st['selector_profile'] or st['improver_profile'])
    if jev:
        decided=await _jev_decide(jev,task_text,pool,id_map,emit,st['idle_timeout'])
        if decided:
            sel.update(ok=True,**decided)
            try:(root/'selection.json').write_text(json.dumps(sel,indent=2),encoding='utf-8')
            except OSError:pass
            return sel
        # The Jev endpoint is unreachable or answered badly — hand the decision
        # to a normal chat model instead of failing the whole run.
        st['selector_profile']=st['improver_profile']
    try:
        # Short text-only answers already ARE the complete deliverables. Hand
        # them directly to the judge instead of spending tool turns reopening
        # copies of the same replies and unchanged source trees.
        concise=(mode=='parallel' and all(not rv.files and not rv.checks and len(rv.final_text or '')<=6000 for rv in pool.values()))
        if concise:
            answers={anon:pool[label].final_text.strip() for anon,label in id_map.items()}
            if len(set(answers.values()))==1:
                anon=next(iter(answers))
                why='Completed candidates gave identical answers.'
            else:
                question=task_text if len(task_text)<=12000 else task_text[:4000]+'\n[Earlier context shortened]\n'+task_text[-8000:]
                judge_profile=st['selector_profile'] or st['improver_profile']
                judge_cfg=cfg|{'_model_attempts':1,'_model_wait_budget':5,'_h2_stage_timeout':60,
                    'profiles':[p|{'max_tokens':min(int(p.get('max_tokens',cfg.get('max_tokens',4096))),4096)}
                                if p['id']==judge_profile else p for p in cfg['profiles']]}
                await emit({'type':'status','agent':'h2','message':'Comparing completed answers in one short review'})
                message,_=await _idle_completion(judge_cfg,judge_profile,[
                    {'role':'system','content':'Compare anonymous answers to the user request. Judge correctness, relevance, and unsupported claims. Return only JSON with choice (one candidate ID) and why (a short explanation).'},
                    {'role':'user','content':json.dumps({'request':question,'candidates':answers},ensure_ascii=False)}])
                reply=str(message.get('content') or '').strip()
                match=re.search(r'\{.*\}',reply,re.S)
                choice=json.loads(match.group() if match else reply)
                anon=choice['choice'];why=str(choice.get('why',''))[:2000]
                if anon not in id_map:raise ValueError('Judge returned an unknown candidate ID')
            sel.update(ok=True,chosen_id=anon,chosen_label=id_map[anon],why=why,compact=True)
            (root/'selection.json').write_text(json.dumps(sel,indent=2),encoding='utf-8')
            return sel
        select_cfg=cfg
        if mode=='parallel':
            select_cfg=cfg|{'_model_attempts':1,'_model_wait_budget':5,
                            '_h2_max_rounds':8,'_h2_stage_timeout':60}
        reply,_=await _improver(select_cfg,mission,ctx,f'select.{mode}{k}',emit,
                                st['selector_profile'] or st['improver_profile'])
        m=_CHOICE.search(reply)
        if not m:raise ValueError('no ```choice block in the reply')
        anon=m.group(1).strip()
        if anon not in id_map:raise ValueError(f'chose {anon!r}, which is not one of {ids}')
        w=_WHY.search(reply)
        sel.update(ok=True,chosen_id=anon,chosen_label=id_map[anon],
                   why=(w.group(1).strip() if w else '')[:2000])
    except Exception as exc:
        sel.update(ok=False,error=f'Selection failed: {type(exc).__name__}: {exc}'[:400])
    try:
        (root/'selection.json').write_text(json.dumps(sel,indent=2,default=str),encoding='utf-8')
    except OSError:pass
    return sel

async def _reflect(cfg,task_text,sel,result,base_tree,bases,work,emit,st):
    """Distil one evidence-supported lesson (plus per-edit audit) from the adoption
    record. Never raises: a reflection failure loses the lesson, not the run."""
    try:
        chosen=sel.get('chosen_label')
        if not sel.get('ok') or not chosen or chosen not in result['rollouts']:
            return {}
        work=Path(work);mode=st['mode'];k=st['k']
        root=work/'reflection'/f'{mode}{k}';ctx=root/'context'
        evidence=context.build(
            ctx,task_text,rollouts=bases,source_dir=cfg.get('_h2_snapshot'),
            harness_dir=work/'rollouts'/chosen/'harness',
            pool=[(l,work/'rollouts'/l/'harness',rv)
                  for l,rv in result['rollouts'].items() if not l.startswith('base')],
            decisions={s.label:(s.notes or s.error) for s in result['stages']})
        surface.write_tree(base_tree,ctx/'base_harness')
        (ctx/'adoption.json').write_text(json.dumps(
            {'chosen_label':chosen,'candidate_ids':sel.get('id_map',{}),
             'reason':sel.get('why','')},indent=2)+'\n',encoding='utf-8')
        mission='\n\n'.join([
            prompts.experience(st['_domain']),
            '# WHAT HAPPENED\n\n'
            f'Harness {chosen} was adopted. The selection reasoning was:\n\n{sel.get("why","")}\n\n'
            'context/adoption.json maps any anonymous IDs in that reasoning to rollout '
            'labels. Compare context/harness/ with context/base_harness/ and the '
            'candidates in context/pool/. Read the decisions and execution contrasts '
            'before writing.\n\n'+evidence.layout])
        reply,_=await _improver(cfg,mission,ctx,f'reflect.{mode}{k}',emit,
                                st['improver_profile'])
    except Exception:
        return {}
    try:
        edits=_EDITS.search(reply)
        if edits:(ctx/'edits.md').write_text(edits.group(1).strip()+'\n',encoding='utf-8')
        if 'NO_ENTRY' in reply:return {}
        m=_EXP.search(reply)
        if not m:return {}
        out={}
        for line in m.group(1).strip().splitlines():
            if ':' in line:
                key,_,val=line.partition(':')
                if key.strip().lower() in ('cue','lesson','evidence','confidence'):
                    out[key.strip().lower()]=val.strip()
        if not all(out.get(f) for f in ('cue','lesson','evidence')):return {}
        if edits:out['edits']=edits.group(1).strip()
        return out
    except Exception:
        return {}

async def _idle_completion(cfg,profile,messages):
    wall=_stage_wall_seconds(cfg)
    async with watch_activity(cfg.get('_h2_idle_timeout',settings(cfg)['idle_timeout'])) as touch:
        async def on_delta(text):
            if text:touch()
        return await _wall_bounded(wall,completion(cfg|{'_h2_touch':touch},profile,messages,on_delta=on_delta))


async def classify_domain(cfg,task_text,profile):
    """One cheap no-tools call: a 1-3 word lowercase domain label, or 'general'."""
    if not settings(cfg).get('classify',True):return 'general'
    try:
        msg,_=await _idle_completion(cfg,profile,[
            {'role':'system','content':'You label tasks with a single short lowercase domain '
             'label of one to three words, such as "web frontend", "python backend", "windows '
             'automation", "data analysis", "devops", "documentation" or "research". Reply '
             'with the label only.'},
            {'role':'user','content':task_text[:4000]}])
        label=re.sub(r'[^a-z0-9 -]','',str(msg.get('content') or '').lower()).strip()[:40].strip(' -')
        return label or 'general'
    except Exception:
        return 'general'

async def run_task(cfg,task_text,emit,*,profile=None,control=None,history=None,goal=None,team=False):
    """Run a cycle while preserving user steering and cancellation."""
    if team:cfg=cfg|{'_team_manager_active':True}
    from ..store import is_scratch
    if is_scratch(cfg['workspace']):
        return 'Which project directory should I work in? Choose a folder in the workspace selector. The temporary New Project directory will stay empty.'
    if history:
        from .history_budget import trial_prompt
        previous=history[:-1] if history[-1].get('role')=='user' else history
        if previous:
            task_text,shortened=trial_prompt(cfg,profile,task_text,previous)
            if shortened:await emit({'type':'status','agent':'h2','message':'Long history shortened for the trials. Original chat preserved.'})
    cfg=cfg|{'_h2_goal':goal}
    if control:cfg=cfg|{'_h2_trial_control':_TrialControl(control)}
    task=asyncio.create_task(_run_task(cfg,task_text,emit,profile=profile,control=control))
    signal=None
    try:
        if control:
            signal=asyncio.create_task(control.changed.wait())
            while not task.done():
                done,_=await asyncio.wait([task,signal],return_when=asyncio.FIRST_COMPLETED)
                if task in done:break
                if control.pending():
                    task.cancel();await asyncio.gather(task,return_exceptions=True)
                    return 'The current Harness² cycle was interrupted to apply your updated instruction.'
                if control.compaction:
                    compacted=control.compaction;control.compaction=None
                    cut=compacted['cut']
                    if history is not None and history[:cut]==compacted['prefix']:
                        history[:cut]=[{'role':'user','content':'[Earlier conversation compacted]\n'+compacted['summary']}]
                        await emit({'type':'compaction','agent':'h2','message':'Conversation compacted for subsequent cycles.'})
                control.changed.clear();signal=asyncio.create_task(control.changed.wait())
        return await task
    finally:
        if signal:signal.cancel()
        if not task.done():task.cancel()
        await asyncio.gather(task,*([signal] if signal else []),return_exceptions=True)

async def _run_task(cfg,task_text,emit,*,profile=None,control=None):
    """One Harness² cycle over a real user task: base rollouts -> Propose-Probe-
    Compose -> blind selection -> reflect -> adopt into the domain library.

    Returns the chosen rollout's final text (plus an adoption footer). Never
    raises for method-level failures; a total failure returns an explanation.
    Snapshot/cap/conflict errors fail clearly rather than claiming adoption."""
    started=time.perf_counter()
    st=settings(cfg)
    cfg=cfg|{'_h2_idle_timeout':st['idle_timeout']}
    fallback_profile=profile or cfg['default_profile']
    manager=active_roster_manager(cfg)
    if manager:fallback_profile=manager['model_profile_id']
    jev_profile=jev_profile_id(cfg)
    # Interactive parallel trials are the alternatives the user asked to
    # compare, so they share one execution profile: the selected chat profile,
    # or the roster manager's profile when team execution is explicitly active.
    # Keep stage profiles configurable for the research modes, but never let a
    # stale solver_profile setting silently replace that execution profile.
    if st['mode']=='parallel':
        if not jev_profile:
            raise ValueError('Harness² requires a configured model profile named JEV for the decision maker. Add a JEV profile in Settings before starting this run.')
        st['solver_profile']=fallback_profile
        st['selector_profile']=jev_profile
    elif not st['solver_profile']:st['solver_profile']=fallback_profile
    for key in ('improver_profile','selector_profile'):
        if not st[key]:st[key]=fallback_profile
    # Domain classification must not delay the start of interactive trials.
    st['_domain']='general' if st['mode']=='parallel' else await classify_domain(cfg,task_text,st['improver_profile'])
    work=DATA/'harness2'/'runs'/f'{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}'
    work.mkdir(parents=True,exist_ok=True)
    cfg=cfg|{'_h2_run_id':work.name}
    await emit({'type':'status','agent':'h2','message':'Preparing a shared workspace snapshot for independent trials'})
    base_tree=configured_default_tree(cfg)
    lib=Library(root_for(st['mode']),st['_domain'])
    library_dir=lib.context_dir()
    k,mode=st['k'],st['mode']
    snapshot=work/'snapshot'
    manifest,_=await asyncio.to_thread(_seed_workspace,cfg['workspace'],snapshot)
    cfg=cfg|{'_h2_snapshot':str(snapshot),'_h2_manifest':manifest}
    from ..skill_runtime import DesktopOwnership
    cfg=cfg|{'_desktop_ownership':DesktopOwnership()}
    async def status(message):await emit({'type':'status','agent':'h2','message':message})
    await status(f'Harness²: mode={mode} k={k} domain={st["_domain"]!r}')
    if mode=='parallel':
        bases=[]
        result=await run_concurrent(cfg,task_text,k,base_tree=base_tree,work=work,emit=emit,st=st)
    else:
        await status(f'Base: {k} rollout'+('s' if k>1 else '')+' under the unmodified harness')
        bases=list((await _roll_many(cfg,task_text,[(f'base{i}',base_tree) for i in range(1,k+1)],
                                     work,emit,solver_profile=st['solver_profile'])).values())
        runner=run_parallel if mode=='agg' else run_sequential
        result=await runner(cfg,task_text,k,bases,base_tree=base_tree,library_dir=library_dir,
                            work=work,emit=emit,st=st)
    await status('Select: blind comparison of the final deliverables')
    sel=await _select(cfg,task_text,k,mode,result['finals'],result['rollouts'],work,emit,st)
    experience={};entry=None;applied=[];backups=None;chosen_rv=None;apply_error=''
    if sel.get('ok'):
        chosen=sel['chosen_label'];chosen_rv=result['rollouts'][chosen]
        if st['reflect'] and mode!='parallel':
            await status('Reflect: distilling an evidence-supported lesson')
            experience=await _reflect(cfg,task_text,sel,result,base_tree,bases,work,emit,st)
        elif st['reflect'] and mode=='parallel' and sel.get('why'):
            experience={'cue':'Interactive task: '+task_text[:200],
                        'lesson':sel['why'],
                        'evidence':f'Selected {chosen} from {len(result["finals"])} concurrent trials; execution evidence is in {work}.',
                        'confidence':'Selection evidence only; not a controlled causal claim.'}
        backups=work/'backups'
        try:
            # No cancellation point halfway through the multi-file commit.
            applied=apply_back(chosen_rv,Path(cfg['workspace']),backups)
            await status(f'Applied {len(applied)} file(s) from {chosen} to the workspace')
        except Exception as exc:
            apply_error=f'{type(exc).__name__}: {exc}'
            await status(f'Not applied: {apply_error}')
        if experience and not apply_error:
            try:
                entry=lib.add(slug(work.name),result['trees'][chosen],why=sel.get('why',''),
                              label=chosen,run_id=work.name,experience=experience)
            except Exception as exc:
                await status(f'Files applied, but the experience library could not be saved: {exc}')
    summary={
        'mode':mode,'k':k,'domain':st['_domain'],'task':task_text[:500],
        'wall_s':round(time.perf_counter()-started,3),
        'stages':[{'label':s.label,'dim':s.dim,'kept_base':s.kept_base,
                   'fell_back':s.fell_back,'notes':(s.notes or '')[:2000],'error':s.error}
                  for s in result['stages']],
        'finals':result['finals'],
        'selection':sel,'similarity':result['similarity'],'experience':experience,
        'library_entry':str(entry) if entry else None,
        'applied':applied,'apply_error':apply_error,
        'backups':str(backups) if backups and applied else None}
    (work/'summary.json').write_text(json.dumps(summary,indent=2,default=str),encoding='utf-8')
    await emit({'type':'harness2_done','agent':'h2','chosen':sel.get('chosen_label'),
                'adopted':bool(sel.get('ok') and not apply_error),'error':apply_error or sel.get('error',''),
                'mode':mode,'k':k,'domain':st['_domain'],'record':str(work),
                'applied':list(applied),'applied_count':len(applied),'apply_error':apply_error})
    if chosen_rv and not apply_error and chosen_rv.goal_complete:
        await emit({'type':'goal_done','agent':'h2','summary':chosen_rv.goal_complete})
    if not sel.get('ok') or chosen_rv is None:
        return (f'Harness² ran but nothing was adopted: '
                f'{sel.get("error") or "no candidate produced an artifact"}. '
                f'Run record: {work}')
    text=(chosen_rv.final_text or '').strip() or '(no final reply text; see the delivered files)'
    if apply_error:
        return (text+f'\n\n---\nHarness² selected `{chosen_rv.label}` but refused to apply it: '
                f'{apply_error}. Your workspace was not modified. Run record: {work}')
    return (text+'\n\n---\nHarness² adopted `'+chosen_rv.label+'` '
            f'(mode {mode}, k={k}, domain {st["_domain"]!r}). '
            f'Applied {len(applied)} file(s) to the workspace. Run record: {work}')
