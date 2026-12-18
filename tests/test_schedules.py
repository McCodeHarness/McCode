import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
from mccode import schedules,store,server
from test_agent import configured

def test_cron_timezone_and_pause_persist(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    job=schedules.add({'prompt':'Task','type':'cron','cron':'0 9 * * mon-fri','timezone':'America/New_York','enabled':False})
    tr=schedules.trigger(job)
    next_run=tr.get_next_fire_time(None,datetime(2026,10,12,8,0,tzinfo=ZoneInfo('America/New_York')))
    assert next_run.hour==9 and str(next_run.tzinfo)=='America/New_York'
    assert schedules.listing()[0]['enabled'] is False
    schedules.remove(job['id']);assert schedules.listing()==[]

def test_scheduled_task_creates_chat_and_records_completion(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path);store.save_config(configured(tmp_path)|{'h2_enabled':True})
    async def fake(cfg,task_text,emit,*,profile=None,history=None,control=None,goal=None):
        return 'Scheduled task complete'
    monkeypatch.setattr(server,'run_task',fake)
    job=schedules.add({'prompt':'Scheduled test','type':'interval','seconds':60,'profile':'worker','workspace':str(tmp_path)})
    asyncio.run(schedules.fire(job['id']))
    result=schedules.listing()[0]
    assert result['last_status']=='completed' and result['last_chat']
    assert store.get_chat(result['last_chat'])['messages'][-1]['content']=='Scheduled task complete'

def test_completed_once_job_is_not_replayed_after_restart(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    job=schedules.add({'prompt':'Run exactly once','type':'once','run_at':'2099-01-01T09:00:00','timezone':'America/New_York'})
    with schedules.connection() as c:
        c.execute('UPDATE schedules SET last_run=?,last_status=? WHERE id=?',('2099-01-01T09:00:00','completed',job['id']))
    async def restart():
        await schedules.start()
        try:assert schedules.SCHEDULER.get_job(job['id']) is None
        finally:await schedules.stop()
    asyncio.run(restart())
