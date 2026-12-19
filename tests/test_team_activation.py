import asyncio
import copy
import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from mccode import agent, chat_queue, mobile, private_solver, store
from mccode import server


class Harness:
    def __init__(self):
        self.agent_calls = []
        self.h2_calls = []
        self.on_agent = None
        self.on_h2 = None

    async def run_agent(self, cfg, history, emit, profile=None, **kwargs):
        call = {'cfg': dict(cfg), 'profile': profile, 'kwargs': dict(kwargs)}
        self.agent_calls.append(call)
        if self.on_agent:
            self.on_agent(cfg, len(self.agent_calls))
        return 'agent reply'

    async def run_task(self, cfg, task_text, emit, **kwargs):
        call = {'cfg': dict(cfg), 'task_text': task_text, 'kwargs': dict(kwargs)}
        self.h2_calls.append(call)
        if self.on_h2:
            self.on_h2(cfg, len(self.h2_calls))
        return 'harness reply'


def run_sync(coroutine):
    return asyncio.run(coroutine)


@pytest.fixture()
def synthetic(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    data.mkdir()
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    monkeypatch.setattr(store, 'DATA', data)
    manager = {
        'id': 'bot-manager',
        'name': 'Roster Manager',
        'role': 'Coordinates the team',
        'instructions': 'Delegate carefully.',
        'model_profile_id': 'manager-profile',
        'allowed_builtin_tools': [],
        'allowed_mcp_servers': [],
        'is_manager': True,
    }
    cfg = {
        'providers': [{'id': 'provider', 'name': 'Synthetic', 'base_url': 'https://provider.invalid', 'api_key': ''}],
        'profiles': [
            {'id': 'user-profile', 'name': 'User model', 'provider': 'provider', 'model': 'user-model', 'max_tokens': 128},
            {'id': 'manager-profile', 'name': 'Manager model', 'provider': 'provider', 'model': 'manager-model', 'max_tokens': 128},
            {'id': 'jev', 'name': 'JEV', 'provider': 'provider', 'model': 'judge-model', 'max_tokens': 128},
        ],
        'default_profile': 'user-profile',
        'workspace': str(workspace),
        'max_tokens': 128,
        'context_chars': 10000,
        'mcp_servers': {},
        'h2_enabled': False,
        '_roster_snapshot': {'bots': [manager], 'manager': manager},
    }
    monkeypatch.setattr(server, 'config', lambda: copy.deepcopy(cfg))
    harness = Harness()
    monkeypatch.setattr(server, 'run_agent', harness.run_agent)
    monkeypatch.setattr(server, 'run_task', harness.run_task)
    server.RUNS.clear()
    yield type('Synthetic', (), {'cfg': cfg, 'workspace': workspace, 'data': data, 'manager': manager, 'harness': harness})()
    server.RUNS.clear()


async def launch_and_finish(payload):
    result = await server.launch_run(payload)
    await server.RUNS[result['run_id']]['task']
    return result


def start_and_finish(payload):
    return run_sync(launch_and_finish(payload))


def payload(synthetic, **extra):
    value = {
        'chat_id': 'chat-under-test',
        'message': 'Build the feature',
        'profile': 'user-profile',
    }
    value.update(extra)
    return value


def test_team_activation_is_validated_recorded_and_passed_to_single_agent(synthetic):
    result = start_and_finish(payload(synthetic, team=True))

    assert result['team'] is True
    assert result['team_manager']['id'] == 'bot-manager'
    assert result['team_manager']['model_profile_id'] == 'manager-profile'
    assert synthetic.harness.agent_calls[0]['kwargs'].get('team') is True

    chat = run_sync(server.chat(result['chat_id']))
    assert chat['team'] is True
    assert chat['team_manager']['id'] == 'bot-manager'
    assert any(event.get('type') == 'team_session' and event.get('enabled') is True for event in chat['events'])


def test_ordinary_chat_does_not_activate_or_pass_team_keyword(synthetic):
    result = start_and_finish(payload(synthetic, team=False))

    assert result['team'] is False
    assert result['team_manager'] is None
    assert 'team' not in synthetic.harness.agent_calls[0]['kwargs']
    chat = run_sync(server.chat(result['chat_id']))
    assert chat['team'] is False
    assert not any(event.get('type') == 'team_session' for event in chat['events'])


def test_existing_ordinary_chat_cannot_be_converted_to_team(synthetic):
    first = start_and_finish(payload(synthetic, team=False))
    calls_before = len(synthetic.harness.agent_calls)

    with pytest.raises(HTTPException) as raised:
        run_sync(server.launch_run(payload(synthetic, chat_id=first['chat_id'], message='convert', team=True)))

    assert raised.value.status_code == 409
    assert 'Ordinary chats remain ordinary' in str(raised.value.detail)
    assert len(synthetic.harness.agent_calls) == calls_before


def test_existing_empty_chat_cannot_be_converted_to_team(synthetic):
    store.save_chat('chat-under-test', 'empty ordinary chat', [], str(synthetic.workspace))

    with pytest.raises(HTTPException) as raised:
        run_sync(server.launch_run(payload(synthetic, team=True)))

    assert raised.value.status_code == 409
    assert 'Ordinary chats remain ordinary' in str(raised.value.detail)
    assert not synthetic.harness.agent_calls


def test_team_mode_is_inferred_for_later_runs_in_same_chat(synthetic):
    synthetic.cfg['h2_enabled'] = True
    first = start_and_finish(payload(synthetic, team=True))

    second = start_and_finish(payload(synthetic, chat_id=first['chat_id'], message='continue the team chat'))

    assert second['team'] is True
    assert second['harness2'] is False
    assert all(call['kwargs'].get('team') is True for call in synthetic.harness.agent_calls)
    assert not synthetic.harness.h2_calls


def test_team_mode_survives_queued_turns_after_config_reload(synthetic):
    def enqueue(cfg, count):
        if count == 1:
            chat_queue.enqueue(cfg['_browser_session'], 'queued follow-up', 'user-profile', 'queue')

    synthetic.harness.on_agent = enqueue
    result = start_and_finish(payload(synthetic, team=True))

    assert len(synthetic.harness.agent_calls) == 2
    assert all(call['kwargs'].get('team') is True for call in synthetic.harness.agent_calls)
    assert any(event.get('type') == 'queued_message' for event in server.RUNS[result['run_id']]['events'])


def test_team_mode_survives_steering_turns(synthetic):
    def steer(cfg, count):
        if count == 1:
            chat_queue.enqueue(cfg['_browser_session'], 'steer toward the manager plan', 'user-profile', 'steer')

    synthetic.harness.on_agent = steer
    result = start_and_finish(payload(synthetic, team=True))

    assert len(synthetic.harness.agent_calls) == 2
    assert all(call['kwargs'].get('team') is True for call in synthetic.harness.agent_calls)
    assert any(event.get('type') == 'steering_applied' for event in server.RUNS[result['run_id']]['events'])


def test_team_chat_with_harness2_enabled_runs_manager_directly_and_reports_routing(synthetic):
    synthetic.cfg['h2_enabled'] = True

    result = start_and_finish(payload(synthetic, team=True))

    assert result['harness2'] is False
    assert not synthetic.harness.h2_calls
    assert len(synthetic.harness.agent_calls) == 1
    call = synthetic.harness.agent_calls[0]
    assert call['kwargs'].get('team') is True
    assert '_h2_trial' not in call['cfg']
    assert '_h2_assignment' not in call['cfg']

    events = server.RUNS[result['run_id']]['events']
    routing = [event for event in events if event.get('type') == 'status' and event.get('phase') == 'team_routing']
    assert routing, events
    assert routing[0]['agent'] == 'Roster Manager'
    assert 'runs directly' in routing[0]['message']
    assert 'per-assignment Harness²' in routing[0]['message']
    assert not any(event.get('agent') == 'h2' or event.get('type') == 'harness2_done' for event in events)


def test_ordinary_chat_with_harness2_enabled_still_uses_outer_harness2(synthetic):
    synthetic.cfg['h2_enabled'] = True

    result = start_and_finish(payload(synthetic, team=False))

    assert result['harness2'] is True
    assert len(synthetic.harness.h2_calls) == 1
    assert 'team' not in synthetic.harness.h2_calls[0]['kwargs']
    assert not synthetic.harness.agent_calls
    events = server.RUNS[result['run_id']]['events']
    assert not any(event.get('type') == 'team_session' or event.get('phase') == 'team_routing' for event in events)


def test_team_harness2_setting_does_not_capture_manager_or_queued_turns(synthetic):
    synthetic.cfg['h2_enabled'] = True

    def enqueue(cfg, count):
        if count == 1:
            chat_queue.enqueue(cfg['_browser_session'], 'queued team follow-up', 'user-profile', 'queue')

    synthetic.harness.on_agent = enqueue
    result = start_and_finish(payload(synthetic, team=True))

    assert result['harness2'] is False
    assert len(synthetic.harness.agent_calls) == 2
    assert not synthetic.harness.h2_calls
    assert all(call['kwargs'].get('team') is True for call in synthetic.harness.agent_calls)
    assert all('_h2_trial' not in call['cfg'] for call in synthetic.harness.agent_calls)
    assert any(event.get('type') == 'queued_message' for event in server.RUNS[result['run_id']]['events'])


def test_ordinary_harness2_semantics_survive_queued_turns(synthetic):
    synthetic.cfg['h2_enabled'] = True

    def enqueue(cfg, count):
        if count == 1:
            chat_queue.enqueue(cfg['_browser_session'], 'queued ordinary harness follow-up', 'user-profile', 'queue')

    synthetic.harness.on_h2 = enqueue
    result = start_and_finish(payload(synthetic, team=False))

    assert result['harness2'] is True
    assert len(synthetic.harness.h2_calls) == 2
    assert all('team' not in call['kwargs'] for call in synthetic.harness.h2_calls)
    assert not synthetic.harness.agent_calls


def test_team_direct_coordinator_does_not_require_outer_harness2_jev_but_ordinary_harness2_does(synthetic):
    synthetic.cfg['h2_enabled'] = True
    synthetic.cfg['profiles'] = [profile for profile in synthetic.cfg['profiles'] if profile['id'] != 'jev']

    result = start_and_finish(payload(synthetic, team=True, chat_id='team-without-jev'))

    assert result['harness2'] is False
    assert len(synthetic.harness.agent_calls) == 1
    assert not synthetic.harness.h2_calls

    with pytest.raises(HTTPException) as raised:
        run_sync(server.launch_run(payload(synthetic, team=False, chat_id='ordinary-without-jev')))

    assert raised.value.status_code == 409
    assert 'JEV' in str(raised.value.detail)


def test_server_launched_team_manager_can_choose_per_worker_harness2(synthetic, monkeypatch):
    import mccode.harness2.engine as engine

    synthetic.cfg['h2_enabled'] = True
    worker = {
        'id': 'bot-worker',
        'name': 'Researcher',
        'role': 'research specialist',
        'instructions': 'Inspect only what the manager assigns.',
        'model_profile_id': 'worker-profile',
        'allowed_builtin_tools': ['read_file'],
        'allowed_mcp_servers': ['allowed-server'],
        'is_manager': False,
    }
    synthetic.cfg['profiles'].append(
        {'id': 'worker-profile', 'name': 'Worker model', 'provider': 'provider', 'model': 'worker-model', 'max_tokens': 128})
    synthetic.cfg['_roster_snapshot']['bots'].append(worker)
    synthetic.cfg['_harness'] = {'tree': {'skills/computer-use/SKILL.md': 'description: computer use\nUse the computer carefully.'}}
    captured = {}

    def message(text, calls=None):
        value = {'role': 'assistant', 'content': text}
        if calls:
            value['tool_calls'] = calls
        return value, {}

    def call(call_id, tool, arguments):
        return {'id': call_id, 'type': 'function',
                'function': {'name': tool, 'arguments': json.dumps(arguments)}}

    async def fake_assignment_h2(cfg, task_text, emit, **kwargs):
        captured['cfg'] = dict(cfg)
        captured['task_text'] = task_text
        captured['kwargs'] = dict(kwargs)
        await emit({'type': 'harness2_done', 'agent': 'h2', 'chosen': 'trial1', 'adopted': True,
                    'error': '', 'mode': 'parallel', 'k': 2, 'domain': 'general', 'record': 'run-record',
                    'applied': ['src/x.py'], 'applied_count': 1, 'apply_error': ''})
        return 'worker answer\n\n---\nHarness² adopted `trial1` and applied 1 file(s)'

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if profile == 'manager-profile' and not any(item.get('role') == 'tool' for item in messages):
            return message('', [call('delegate-worker-h2', 'subagent', {
                'name': 'Researcher', 'task': 'inspect the assigned code',
                'harness2': {'enabled': True, 'k': 2}})])
        return message('manager completed after worker')

    monkeypatch.setattr(server, 'run_agent', agent.run_agent)
    monkeypatch.setattr(agent, 'completion', fake_completion)
    monkeypatch.setattr(agent, 'memory', lambda: {})
    monkeypatch.setattr('mccode.backups.snapshot', lambda *args, **kwargs: None)
    monkeypatch.setattr(engine, 'run_task', fake_assignment_h2)

    result = start_and_finish(payload(synthetic, team=True))

    assert result['harness2'] is False
    assert not synthetic.harness.h2_calls
    assert captured['task_text'] == 'inspect the assigned code'
    assert captured['kwargs']['profile'] == 'worker-profile'
    assert captured['cfg']['harness2']['k'] == 2
    assert captured['cfg']['_roster_bot']['name'] == 'Researcher'
    assert captured['cfg']['_roster_allowed_builtin_tools'] == frozenset({'read_file'})
    assert captured['cfg']['_roster_allowed_mcp_servers'] == frozenset({'allowed-server'})
    assert '_team_manager_active' not in captured['cfg']
    assert '_h2_trial' not in captured['cfg']

    events = server.RUNS[result['run_id']]['events']
    problem_events = [
        event for event in events
        if event.get('type') in {'error', 'stopped'} or event.get('state') == 'failed'
    ]
    assert not problem_events, events
    assert events[-1]['type'] == 'done'
    starts = [event for event in events if event.get('type') == 'agent_start']
    assert starts and starts[0]['roster_bot'] == 'Researcher'
    assert starts[0]['harness2'] is True
    harness_done = [event for event in events if event.get('type') == 'harness2_done']
    assert harness_done and harness_done[0]['roster_bot'] == 'Researcher'
    assert harness_done[0]['manager'] == 'Roster Manager'
    worker_done = [
        event for event in events
        if event.get('type') == 'agent_done' and event.get('roster_bot') == 'Researcher'
    ]
    assert worker_done and worker_done[0]['state'] == 'completed'
    assert any(event.get('type') == 'status' and event.get('phase') == 'team_routing' for event in events)


def test_team_activation_requires_a_designated_manager_before_chat_creation(synthetic):
    synthetic.cfg['_roster_snapshot'] = {'bots': [], 'manager': None}

    with pytest.raises(HTTPException) as raised:
        run_sync(server.launch_run(payload(synthetic, team=True)))

    assert raised.value.status_code == 400
    assert 'requires a designated roster manager' in str(raised.value.detail)
    assert server.get_chat('chat-under-test') is None
    assert not synthetic.harness.agent_calls
    assert not synthetic.harness.h2_calls


def test_team_activation_rejects_private_cli_manager_before_chat_creation(synthetic, monkeypatch):
    import types

    solver = types.SimpleNamespace(PROFILE='private-cli-profile')
    solver.manager_cli_error = lambda: ('The private CLI profile cannot manage the roster. '
                                        'Configure a McCode API model profile for the manager.')
    monkeypatch.setattr(private_solver, 'module', lambda: solver)
    manager = dict(synthetic.manager)
    manager['model_profile_id'] = solver.PROFILE
    synthetic.cfg['_roster_snapshot'] = {'bots': [manager], 'manager': manager}

    with pytest.raises(HTTPException) as raised:
        run_sync(server.launch_run(payload(synthetic, team=True)))

    assert raised.value.status_code == 400
    detail = str(raised.value.detail)
    assert 'private CLI' in detail
    assert 'Configure a McCode API model profile for the manager' in detail
    assert server.get_chat('chat-under-test') is None
    assert not synthetic.harness.agent_calls
    assert not synthetic.harness.h2_calls


def test_agent_team_true_uses_manager_profile_and_ordinary_agent_does_not(synthetic, monkeypatch):
    captured = []

    async def fake_inner(cfg, history, emit, profile=None, depth=0, name='McCode', control=None, goal=None):
        captured.append({'profile': profile, 'manager': cfg.get('_roster_manager')})
        return 'done'

    async def emit(event):
        return None

    monkeypatch.setattr(agent, '_run_agent', fake_inner)
    cfg = copy.deepcopy(synthetic.cfg)
    run_sync(agent.run_agent(cfg, [], emit, profile='user-profile', team=True))
    run_sync(agent.run_agent(copy.deepcopy(synthetic.cfg), [], emit, profile='user-profile'))

    assert captured[0]['profile'] == 'manager-profile'
    assert captured[0]['manager']['id'] == 'bot-manager'
    assert captured[1]['profile'] == 'user-profile'
    assert captured[1]['manager'] is None


def test_team_session_event_is_available_to_phone_polling_transport(synthetic, monkeypatch):
    result = start_and_finish(payload(synthetic, team=True))
    monkeypatch.setattr(mobile, 'settings', lambda: {'enabled': True, 'token': 'synthetic-token', 'devices': {}})
    client = TestClient(mobile.create_app())
    client.cookies.set('mccode_phone', 'synthetic-token')

    response = client.get('/phone/events/' + result['run_id'])

    assert response.status_code == 200
    events = [item['data'] for item in response.json()['events']]
    assert any(event.get('type') == 'team_session' and event.get('enabled') is True for event in events)


def test_team_flag_must_be_boolean(synthetic):
    with pytest.raises(HTTPException) as raised:
        run_sync(server.launch_run(payload(synthetic, team='yes')))

    assert raised.value.status_code == 400
    assert 'team must be a boolean' in str(raised.value.detail)
    assert server.get_chat('chat-under-test') is None
