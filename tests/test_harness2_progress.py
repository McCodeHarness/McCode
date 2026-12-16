import asyncio

from mccode.harness2.progress import forward


def test_progress_preserves_activity_and_scopes_parallel_agents():
    events = []

    async def emit(event):
        events.append(event)

    async def work():
        cfg = {'_h2_run_id': 'run1', '_browser_session': 'chat1'}
        for kind in ('delta', 'message', 'tool_start', 'tool_result', 'status'):
            await forward(cfg, 'baseline', {'type': kind, 'agent': 'McCode', 'id': 'one'}, emit)
        await forward(cfg, 'candidate', {'type': 'message', 'agent': 'helper'}, emit)
        await forward(cfg, 'baseline', {'type': 'reasoning', 'content': 'private'}, emit)

    asyncio.run(work())
    assert len(events) == 6
    assert all(e['chat_id'] == 'chat1' for e in events)
    assert all(e['agent'] == 'h2:run1:baseline' for e in events[:5])
    assert events[-1]['agent'] == 'h2:run1:helper'
    assert events[0]['id'] == 'one'
