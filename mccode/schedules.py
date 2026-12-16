import asyncio,json,uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.date import DateTrigger
from . import store

SCHEDULER=None

def connection():
    c=store.db();c.execute('CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY,payload TEXT,last_run TEXT,last_chat TEXT,last_status TEXT)');return c

def trigger(data):
    tz=ZoneInfo(data.get('timezone','America/New_York'));kind=data.get('type','cron')
    if kind=='cron':return CronTrigger.from_crontab(data['cron'],timezone=tz)
    if kind=='interval':
        seconds=int(data['seconds'])
        if seconds<1:raise ValueError('Interval must be at least one second')
        return IntervalTrigger(seconds=seconds,timezone=tz)
    if kind=='once':return DateTrigger(run_date=data['run_at'],timezone=tz)
    if kind in ('when_limits_reset','when_ready'):
        poll=max(5,int(data.get('seconds') or 30))
        return IntervalTrigger(seconds=poll,timezone=tz)
    raise ValueError('Schedule type must be cron, interval, once, or when_limits_reset')

def listing():
    with connection() as c:
        result=[]
        for row in c.execute('SELECT * FROM schedules'):
            data=json.loads(row['payload']);job=SCHEDULER.get_job(row['id']) if SCHEDULER else None
            result.append(data|{'last_run':row['last_run'],'last_chat':row['last_chat'],'last_status':row['last_status'],'next_run':job.next_run_time.isoformat() if job and job.next_run_time else None})
        return result

def add(data):
    data=dict(data);data['id']=data.get('id') or uuid.uuid4().hex
    if not data.get('prompt','').strip():raise ValueError('Scheduled task needs instructions')
    data.setdefault('name',data['prompt'][:50]);data.setdefault('enabled',True);data.setdefault('timezone','America/New_York')
    tr=trigger(data)
    with connection() as c:c.execute('INSERT INTO schedules(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(data['id'],json.dumps(data)))
    if SCHEDULER:
        SCHEDULER.add_job(fire,tr,id=data['id'],args=[data['id']],replace_existing=True,coalesce=True,max_instances=1,misfire_grace_time=300)
        if not data['enabled']:SCHEDULER.pause_job(data['id'])
    return data

def remove(id):
    if SCHEDULER and SCHEDULER.get_job(id):SCHEDULER.remove_job(id)
    with connection() as c:c.execute('DELETE FROM schedules WHERE id=?',(id,))

_RATE_LIMIT_TERMS=('429','rate limit','rate_limit','quota','too many requests','cooldown','exhausted','usage limit','limits reset')

async def fire(id):
    with connection() as c:
        row=c.execute('SELECT payload FROM schedules WHERE id=?',(id,)).fetchone()
    if not row:return
    data=json.loads(row['payload'])
    tz=ZoneInfo(data.get('timezone','America/New_York'))
    is_limit_wait=data.get('type') in ('when_limits_reset','when_ready')
    if is_limit_wait:
        if data.get('run_at'):
            try:
                target=datetime.fromisoformat(str(data['run_at']).replace('Z','+00:00'))
                if target.tzinfo is None:target=target.replace(tzinfo=tz)
                if datetime.now(tz)<target:
                    with connection() as c:c.execute('UPDATE schedules SET last_status=? WHERE id=?',('waiting until '+str(data['run_at']),id))
                    return
            except Exception:pass
        from .model_pacing import profile_cooldown_remaining
        rem=profile_cooldown_remaining(store.config(),data.get('profile') or None)
        if rem>0:
            with connection() as c:c.execute('UPDATE schedules SET last_status=? WHERE id=?',(f'waiting for rate-limit cooldown ({int(rem)+1}s remaining)',id))
            return
    from .server import launch_run,RUNS
    try:
        req={'message':data['prompt'],'profile':data.get('profile') or None,'workspace':data.get('workspace') or None}
        if data.get('chat_id'):req['chat_id']=data['chat_id']
        if data.get('goal'):req['goal']=True
        result=await launch_run(req)
        with connection() as c:c.execute('UPDATE schedules SET last_run=?,last_chat=?,last_status=? WHERE id=?',(datetime.now(tz).isoformat(),result['chat_id'],'running',id))
        run=RUNS[result['run_id']];await run['task']
        errors=[str(e.get('message','')) for e in run['events'] if e.get('type') in ('error','provider_error')]
        status='failed' if any(e['type']=='error' for e in run['events']) else 'stopped' if any(e['type']=='stopped' for e in run['events']) else 'completed'
        if is_limit_wait and status=='failed' and any(any(t in err.lower() for t in _RATE_LIMIT_TERMS) for err in errors):
            with connection() as c:c.execute('UPDATE schedules SET last_status=? WHERE id=?',('waiting for limits to reset (last attempt rate-limited)',id))
            return
        if is_limit_wait and status=='completed':
            data['enabled']=False
            if SCHEDULER and SCHEDULER.get_job(id):SCHEDULER.remove_job(id)
            with connection() as c:c.execute('UPDATE schedules SET payload=?,last_status=? WHERE id=?',(json.dumps(data),'completed',id))
            return
        with connection() as c:c.execute('UPDATE schedules SET last_status=? WHERE id=?',(status,id))
    except Exception as e:
        msg=str(e)
        if is_limit_wait and any(t in msg.lower() for t in _RATE_LIMIT_TERMS):
            with connection() as c:c.execute('UPDATE schedules SET last_status=? WHERE id=?',('waiting for limits to reset: '+msg[:160],id))
            return
        with connection() as c:c.execute('UPDATE schedules SET last_status=? WHERE id=?',('failed: '+msg,id))

async def start():
    global SCHEDULER
    SCHEDULER=AsyncIOScheduler(timezone='America/New_York');SCHEDULER.start()
    for data in listing():
        # A completed date or limit-reset job must not run again when the service restarts.
        if data.get('type')=='once' and data.get('last_run'):continue
        if data.get('type') in ('when_limits_reset','when_ready') and data.get('last_status')=='completed':continue
        try:add({k:v for k,v in data.items() if k not in ('last_run','last_chat','last_status','next_run')})
        except Exception as exc:
            with connection() as c:c.execute('UPDATE schedules SET last_status=? WHERE id=?',('failed to load: '+str(exc),data['id']))

async def stop():
    global SCHEDULER
    if SCHEDULER:SCHEDULER.shutdown(wait=False);SCHEDULER=None

async def tool(a):
    if a['action']=='list':return listing()
    if a['action']=='create':return add(a['schedule'])
    if a['action']=='remove':remove(a['id']);return {'removed':True}
    if a['action']=='run_now':asyncio.create_task(fire(a['id']));return {'started':True}
    if a['action'] in ('pause','resume'):
        existing=next((x for x in listing() if x['id']==a['id']),None)
        if not existing:raise ValueError('Schedule not found')
        return add(existing|{'enabled':a['action']=='resume'})
    raise ValueError('Unknown schedule action')
