import asyncio

from mccode.event_buffer import EventBuffer
from mccode import server
from test_team_activation import synthetic, payload, start_and_finish


def test_delta_eviction_preserves_control_events_and_absolute_sequence():
    events = EventBuffer(max_events=1000, max_bytes=1200)
    events.append({'type': 'status', 'message': 'important control event'})
    for number in range(100):
        events.append({'type': 'delta', 'id': 'reply', 'content': 'x' * 20, 'n': number})
    events.append({'type': 'message', 'id': 'reply', 'content': 'complete answer'})
    events.append({'type': 'done'})

    assert events.count('delta') == 100
    assert events.dropped_delta > 0
    kinds = [event['type'] for event in events]
    assert 'status' in kinds
    assert 'message' in kinds
    assert kinds[-1] == 'done'
    sequences = [sequence for sequence, _ in events.items_from(0)]
    assert sequences == sorted(sequences)
    assert len(events) < 103
    assert events.bytes <= 1200
    assert events.next_index == 103


def test_finish_drops_streaming_tokens_but_keeps_run_outcome_events():
    events = EventBuffer(max_events=1000, max_bytes=100000)
    events.append({'type': 'status', 'message': 'started'})
    events.append({'type': 'delta', 'id': 'reply', 'content': 'partial'})
    events.append({'type': 'message', 'id': 'reply', 'content': 'full answer'})
    events.append({'type': 'done'})

    events.finish()

    assert events.finished
    assert events.count('delta') == 1
    assert [event['type'] for event in events] == ['status', 'message', 'done']
    assert events[-1]['type'] == 'done'


def test_completed_run_releases_resident_conversation_copy(synthetic):
    result = start_and_finish(payload(synthetic, message='release memory after completion'))
    run = server.RUNS[result['run_id']]

    assert run['task'].done()
    assert 'messages' not in run
    assert run['events'].finished
    assert run['events'][-1]['type'] == 'done'


def test_chat_activity_restore_is_count_and_payload_bounded(tmp_path, monkeypatch):
    from mccode import store
    monkeypatch.setattr(store, 'DATA', tmp_path)
    for number in range(305):
        store.log_event('busy-chat', 'run', {'type': 'status', 'message': 'event-' + str(number)})

    restored = store.chat_events('busy-chat')

    assert len(restored) == 300
    assert restored[0]['message'] == 'event-5'
    assert restored[-1]['message'] == 'event-304'
    assert len(store.chat_events('busy-chat', limit=None)) == 305


def test_historic_event_ui_copy_truncates_large_payload_without_mutating_record():
    original = {'type': 'tool_result', 'result': 'x' * 9000, 'nested': {'output': 'y' * 9000}}
    bounded = server._event_for_ui(original)

    assert len(original['result']) == 9000
    assert len(original['nested']['output']) == 9000
    assert len(bounded['result']) < 8300
    assert 'historic event truncated' in bounded['result']
    assert len(bounded['nested']['output']) < 8300


def test_late_event_after_completion_does_not_overwrite_saved_chat(synthetic):
    result = start_and_finish(payload(synthetic, message='keep the saved conversation intact'))
    run = server.RUNS[result['run_id']]
    before = server.get_chat(result['chat_id'])['messages']

    async def late_event():
        await run['emit']({'type': 'status', 'message': 'late background compaction update'})

    asyncio.run(late_event())
    after = server.get_chat(result['chat_id'])['messages']

    assert after == before
    assert after and after[-1]['role'] == 'user'


def test_health_reports_memory_and_bounded_run_backlog_metrics():
    info = asyncio.run(server.health())

    assert info['ok'] is True
    assert isinstance(info['memory'], dict)
    import os
    if os.name == 'nt':assert info['memory']['working_set_bytes'] > 0
    assert {'total', 'active', 'event_buffer_bytes'} <= set(info['runs'])
    assert isinstance(info['runs']['event_buffer_bytes'], int)


def test_phone_polling_preserves_sparse_absolute_event_ids(monkeypatch):
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from mccode import mobile

    backlog = EventBuffer(max_events=1000, max_bytes=700)
    backlog.append({'type': 'status', 'message': 'start'})
    for number in range(80):
        backlog.append({'type': 'delta', 'id': 'reply', 'content': 'x' * 20, 'n': number})
    backlog.append({'type': 'done'})
    server.RUNS['sparse-phone-test'] = {'events': backlog, 'task': SimpleNamespace(done=lambda: True)}
    monkeypatch.setattr(mobile, 'settings', lambda: {'enabled': True, 'token': 'synthetic-token', 'devices': {}})
    client = TestClient(mobile.create_app())
    client.cookies.set('mccode_phone', 'synthetic-token')
    try:
        response = client.get('/phone/events/sparse-phone-test?after=0')
    finally:
        server.RUNS.pop('sparse-phone-test', None)

    assert response.status_code == 200
    rows = response.json()['events']
    assert rows
    assert rows[-1]['data']['type'] == 'done'
    assert rows[-1]['id'] == backlog.next_index - 1
    assert [row['id'] for row in rows] == sorted(row['id'] for row in rows)
    assert response.json()['done'] is True


def test_bulky_tool_payloads_are_bounded_in_memory_without_mutating_durable_event():
    original = {'type': 'tool_result', 'result': {'output': 'x' * 9000, 'modified_files': ['project/file.py']}}
    events = EventBuffer(max_events=1000, max_bytes=100000)

    events.append(original)

    stored = events[-1]
    assert len(original['result']['output']) == 9000
    assert len(stored['result']['output']) < 4300
    assert 'full event remains in the activity log' in stored['result']['output']
    assert stored['result']['modified_files'] == ['project/file.py']


def test_finish_bounds_completed_non_delta_history_and_recomputes_bytes():
    events = EventBuffer(max_events=5000, max_bytes=1000000)
    events.max_finished_events = 120
    for number in range(200):
        events.append({'type': 'status', 'message': 'step-' + str(number), 'n': number})
    events.append({'type': 'message', 'id': 'reply', 'content': 'complete answer'})
    events.append({'type': 'done'})

    before = events.bytes
    events.finish()

    assert len(events) == 120
    assert events.bytes <= before
    assert events.bytes == sum(__import__('mccode.event_buffer', fromlist=['event_size']).event_size(event) for event in events)
    assert events[-2]['type'] == 'message'
    assert events[-1]['type'] == 'done'
    assert events.items_from(0)[0][0] == events.base
