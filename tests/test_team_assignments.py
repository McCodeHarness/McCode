import asyncio
import json
import sqlite3
from contextlib import contextmanager

from mccode import bot_roster, team_assignments
from mccode.agent import run_agent


def _conn():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    bot_roster.init_schema(conn)
    team_assignments.init_schema(conn)
    return conn


@contextmanager
def _db_context(conn):
    yield conn


def test_assignment_ledger_records_lifecycle_and_roster_summary():
    conn = _conn()
    manager = bot_roster.create_bot(conn, 'Manager', 'manager-model', is_manager=True)
    worker = bot_roster.create_bot(conn, 'Researcher', 'worker-model')

    row = team_assignments.create(
        conn, 'assignment-1', 'chat-1', 'inspect the fixture',
        bot=worker, manager=manager, profile_id='worker-model',
        harness2=True, harness2_trials=2)

    assert row['status'] == 'running'
    assert row['harness2'] is True
    assert row['harness2_trials'] == 2
    assert team_assignments.stale_active(conn, chat_id='chat-1')[0]['id'] == 'assignment-1'

    assert team_assignments.finish(conn, 'assignment-1', 'completed', 'verified result')
    row = team_assignments.get(conn, 'assignment-1')
    assert row['status'] == 'completed'
    assert row['result'] == 'verified result'
    assert row['finished_at']
    assert team_assignments.stale_active(conn, chat_id='chat-1') == []

    summary = team_assignments.status_summary(conn)
    assert summary == [{
        'bot_id': worker['id'], 'bot_name': 'Researcher', 'active': 0,
        'completed': 1, 'failed': 0, 'stopped': 0,
        'last_activity': row['updated_at']
    }]


def test_roster_delegation_persists_assignment_state(monkeypatch):
    conn = _conn()
    manager = bot_roster.create_bot(
        conn, 'Manager', 'manager-model', role='coordinator', is_manager=True)
    worker = bot_roster.create_bot(
        conn, 'Researcher', 'worker-model', role='research specialist',
        allowed_builtin_tools=['read_file'])
    monkeypatch.setattr('mccode.store.db', lambda: _db_context(conn))
    monkeypatch.setattr('mccode.agent.memory', lambda: {})
    monkeypatch.setattr('mccode.backups.snapshot', lambda *args, **kwargs: None)
    calls = []

    def message(text, tool_calls=None):
        value = {'role': 'assistant', 'content': text}
        if tool_calls:
            value['tool_calls'] = tool_calls
        return value, {}

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        calls.append(profile)
        if profile == 'worker-model':
            return message('worker answer')
        if not any(item.get('role') == 'tool' for item in messages):
            return message('', [{
                'id': 'delegate-one', 'type': 'function',
                'function': {'name': 'subagent', 'arguments': json.dumps({
                    'name': 'Researcher', 'task': 'inspect delegated work'})}
            }])
        return message('manager report')

    monkeypatch.setattr('mccode.agent.completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = {
        'workspace': '.', '_browser_session': 'chat-ledger',
        'providers': [{'id': 'provider', 'base_url': 'https://example.test', 'api_key': ''}],
        'profiles': [
            {'id': 'manager-model', 'provider': 'provider', 'model': 'manager', 'max_tokens': 512},
            {'id': 'worker-model', 'provider': 'provider', 'model': 'worker', 'max_tokens': 512},
        ],
        'default_profile': 'manager-model', 'max_tokens': 512,
        'mcp_servers': {}, '_todos': [],
        '_harness': {'tree': {'skills/computer-use/SKILL.md': 'description: computer use\nUse the computer carefully.'}},
    }
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'delegate'}], emit, team=True))

    assert result == 'manager report'
    assert calls == ['manager-model', 'worker-model', 'manager-model']
    rows = team_assignments.list_assignments(conn, chat_id='chat-ledger')
    assert len(rows) == 1
    assert rows[0]['manager_id'] == manager['id']
    assert rows[0]['bot_id'] == worker['id']
    assert rows[0]['status'] == 'completed'
    assert rows[0]['result'] == 'worker answer'
    done = [event for event in events if event.get('type') == 'agent_done']
    assert done and done[0]['state'] == 'completed'
