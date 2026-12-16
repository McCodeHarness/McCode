"""Forward visible assistant/tool activity without exposing provider reasoning."""
import asyncio
from contextlib import asynccontextmanager

VISIBLE={'delta','message','status','tool_start','tool_result','tool_progress',
         'files_changed','agent_start','agent_done','provider_error','fallback'}

ACTIVITY={'delta','message','tool_start','tool_result','usage','files_changed','compaction'}


@asynccontextmanager
async def watch_activity(seconds):
    """Cancel only after an uninterrupted interval without progress."""
    loop=asyncio.get_running_loop()
    try:
        async with asyncio.timeout(seconds) as timer:
            def touch():
                if not timer.expired():
                    timer.reschedule(loop.time()+seconds)
            yield touch
    except TimeoutError:
        if timer.expired():
            raise TimeoutError(f'No progress for {seconds:g} seconds.') from None
        raise


def mark_activity(event,touch):
    if event.get('type') in ACTIVITY or event.get('activity') is True:
        touch()

async def forward(cfg,label,event,emit):
    if not emit or event.get('type') not in VISIBLE:return
    origin=event.get('agent') or f'h2:{label}'
    if origin=='McCode':origin=f'h2:{label}'
    origin=origin.removeprefix('h2:')
    run=cfg.get('_h2_run_id') or 'trial'
    visible=event|{'agent':f'h2:{run}:{origin}'}
    if cfg.get('_browser_session'):visible['chat_id']=cfg['_browser_session']
    await emit(visible)
