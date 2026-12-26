import asyncio
import time

import pytest

from mccode import desktop_state


@pytest.fixture(autouse=True)
def clean_desktop_state():
    desktop_state.COMMANDS.clear()
    desktop_state.RESULTS.clear()
    desktop_state.STATE.update(connected=False, last_seen=0)
    yield
    desktop_state.COMMANDS.clear()
    desktop_state.RESULTS.clear()
    desktop_state.STATE.update(connected=False, last_seen=0)


def test_pending_commands_are_expired_and_count_bounded():
    now = time.time()
    desktop_state.COMMANDS.extend({'id': 'old-' + str(number), 'created': now - 3600} for number in range(20))
    desktop_state.COMMANDS.extend({'id': 'new-' + str(number), 'created': now} for number in range(250))

    pending = desktop_state.pending_commands()

    assert len(pending) == desktop_state.MAX_PENDING
    assert pending[0]['id'] == 'new-50'
    assert pending[-1]['id'] == 'new-249'
    assert not any(item['id'].startswith('old-') for item in pending)
    assert not desktop_state.COMMANDS


def test_results_are_expired_and_count_bounded():
    now = time.time()
    desktop_state.RESULTS.update({'old-' + str(number): {'id': 'old-' + str(number), 'received': now - 3600} for number in range(20)})
    desktop_state.RESULTS.update({'new-' + str(number): {'id': 'new-' + str(number), 'received': now} for number in range(250)})

    desktop_state.complete('latest', {'id': 'latest', 'ok': True})

    assert len(desktop_state.RESULTS) <= desktop_state.MAX_RESULTS
    assert not any(key.startswith('old-') for key in desktop_state.RESULTS)
    assert 'latest' in desktop_state.RESULTS


def test_completed_command_removes_pending_entry_and_result():
    desktop_state.STATE.update(connected=True, last_seen=time.time())

    async def run():
        task = asyncio.create_task(desktop_state.command('screenshot'))
        await asyncio.sleep(.05)
        assert len(desktop_state.COMMANDS) == 1
        command_id = desktop_state.COMMANDS[0]['id']
        desktop_state.complete(command_id, {'id': command_id, 'image': 'data'})
        result = await task
        return command_id, result

    command_id, result = asyncio.run(run())

    assert result['id'] == command_id
    assert result['image'] == 'data'
    assert 'received' not in result
    assert not desktop_state.COMMANDS
    assert not desktop_state.RESULTS
