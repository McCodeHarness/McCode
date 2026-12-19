import asyncio
import json
import sqlite3
from contextlib import contextmanager

import pytest

import mccode.agent as agent_mod
from mccode import bot_roster
from mccode.agent import mcp_catalog_result, mcp_schema_result, run_agent
from mccode.tools import ToolRuntime


def _conn_with_roster(manager=True):
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    bot_roster.init_schema(conn)
    if manager:
        bot_roster.create_bot(
            conn, 'Manager', 'manager-model', role='coordinator',
            instructions='Delegate bounded work.', is_manager=True)
    return conn


@contextmanager
def _db_context(conn):
    yield conn


def _install_roster_db(monkeypatch, conn):
    monkeypatch.setattr('mccode.store.db', lambda: _db_context(conn))


def _base_cfg():
    return {
        'workspace': '.',
        'providers': [{'id': 'provider', 'base_url': 'https://example.test', 'api_key': ''}],
        'profiles': [
            {'id': 'manager-model', 'provider': 'provider', 'model': 'manager', 'max_tokens': 512},
            {'id': 'worker-model', 'provider': 'provider', 'model': 'worker', 'max_tokens': 512},
            {'id': 'other-model', 'provider': 'provider', 'model': 'other', 'max_tokens': 512},
        ],
        'default_profile': 'manager-model',
        'max_tokens': 512,
        'mcp_servers': {},
        '_todos': [],
        '_harness': {'tree': {'skills/computer-use/SKILL.md': 'description: computer use\nUse the computer carefully.'}},
    }


def _message(text, calls=None):
    msg = {'role': 'assistant', 'content': text}
    if calls:
        msg['tool_calls'] = calls
    return msg, {}


def _call(call_id, tool, arguments):
    return {'id': call_id, 'type': 'function',
            'function': {'name': tool, 'arguments': json.dumps(arguments)}}


def _tool_names(schemas):
    return {schema['function']['name'] for schema in (schemas or [])}


def _patch_common_runtime(monkeypatch):
    monkeypatch.setattr(agent_mod, 'memory', lambda: {})
    monkeypatch.setattr('mccode.backups.snapshot', lambda *args, **kwargs: None)


def _install_private_solver(monkeypatch):
    """Install a deterministic external-CLI solver through the generic private hook."""
    import types
    from mccode import private_solver

    solver = types.SimpleNamespace(
        PROFILE='private-cli-profile',
        PROVIDER='private-cli-provider',
    )

    def selected(cfg, profile):
        return (profile or cfg.get('default_profile')) == solver.PROFILE

    def add_profile(cfg):
        if not any(item['id'] == solver.PROVIDER for item in cfg['providers']):
            cfg['providers'].append({'id': solver.PROVIDER, 'name': 'Private CLI', 'base_url': 'http://127.0.0.1:5123', 'api_key': ''})
        if not any(item['id'] == solver.PROFILE for item in cfg['profiles']):
            cfg['profiles'].append({'id': solver.PROFILE, 'provider': solver.PROVIDER, 'model': 'private-cli', 'max_tokens': 512})
        return cfg

    def manager_cli_error():
        return ('The private CLI profile cannot invoke McCode roster delegation. '
                'Configure a McCode API model profile for the manager.')

    def worker_visibility_note():
        return ' (not delegable: private CLI bypasses McCode tool dispatch, so roster restrictions cannot be enforced)'

    async def solve(workspace, prompt, **kwargs):
        return 'private solver answer'

    async def run(cfg, history, emit, name):
        if isinstance(cfg.get('_roster_manager'), dict) and not cfg.get('_roster_delegation_disabled'):
            raise ValueError(manager_cli_error())
        if isinstance(cfg.get('_roster_bot'), dict):
            bot = cfg['_roster_bot'].get('name') or 'unnamed'
            raise ValueError(f"Roster worker {bot!r} cannot use the private CLI profile; restrictions cannot be enforced. Failing closed.")
        prompt = chr(10).join(str(m.get('content', '')) for m in history if m.get('role') in ('user', 'assistant'))
        result = await solver.solve(cfg['workspace'], prompt)
        history.append({'role': 'assistant', 'content': result})
        return result

    solver.selected = selected
    solver.add_profile = add_profile
    solver.manager_cli_error = manager_cli_error
    solver.worker_visibility_note = worker_visibility_note
    solver.solve = solve
    solver.run = run
    monkeypatch.setattr(private_solver, 'module', lambda: solver)
    return solver


def test_top_level_harness_trial_manager_delegates_to_named_roster_bot_in_trial_workspace(monkeypatch):
    conn = _conn_with_roster()
    bot_roster.create_bot(
        conn, 'Researcher', 'worker-model', role='research specialist',
        instructions='Inspect only what the manager assigns.',
        allowed_builtin_tools=['read_file'], allowed_mcp_servers=[])
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    completion_calls = []
    owners = {}
    workspaces = {}

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        completion_calls.append({'profile': profile, 'messages': list(messages), 'tools': tools})
        owners.setdefault(profile, cfg.get('_desktop_ownership'))
        workspaces.setdefault(profile, cfg.get('workspace'))
        if profile == 'worker-model':
            system_text = '\n'.join(str(m.get('content', '')) for m in messages if m.get('role') == 'system')
            assert 'Delegated by: Manager' in system_text
            assert 'research specialist' in system_text
            assert 'Inspect only what the manager assigns.' in system_text
            assert _tool_names(tools) == {'read_file', 'tool_instructions'}
            return _message('worker finished')
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-1', 'subagent', {'name': 'Researcher', 'task': 'inspect the assigned code'})])
        return _message('manager finished')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg() | {'workspace': 'trial-workspace', '_h2_trial': True, '_h2_source_workspace': 'source-workspace'}
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'coordinate this'}], emit, profile='other-model', team=True))

    assert result == 'manager finished'
    manager_system = str(completion_calls[0]['messages'][0]['content'])
    assert 'Persistent roster manager identity' in manager_system
    assert "'Manager'" in manager_system
    assert 'Persistent roster bots visible to this manager' in manager_system
    assert '"Researcher"' in manager_system
    assert 'research specialist' in manager_system
    assert workspaces['manager-model'] == 'trial-workspace'
    assert workspaces['worker-model'] == 'trial-workspace'
    assert owners['manager-model'] is owners['worker-model']
    starts = [e for e in events if e.get('type') == 'agent_start']
    dones = [e for e in events if e.get('type') == 'agent_done']
    assert len(starts) == 1
    assert starts[0]['profile'] == 'worker-model'
    assert starts[0]['manager'] == 'Manager'
    assert starts[0]['child'].startswith('Researcher-')
    assert dones and dones[-1]['state'] == 'completed'
    assert dones[-1]['result'] == 'worker finished'


def test_roster_builtin_allowlist_limits_schema_and_dispatch():
    runtime = ToolRuntime(
        {'workspace': '.', '_roster_allowed_builtin_tools': frozenset({'read_file'})},
        None, None)

    assert _tool_names(runtime.schemas()) == {'read_file'}
    with pytest.raises(ValueError, match='not allowed'):
        asyncio.run(runtime.run('write_file', {'path': 'x.txt', 'content': 'x'}))


def test_mcp_catalog_and_schema_are_filtered_to_roster_allowed_servers():
    class FakeMCP:
        servers = {'allowed-server': {}, 'denied-server': {}}
        sessions = {'allowed-server': object()}
        errors = []
        routes = {
            'mcp_0_0': (object(), 'allowed_tool'),
            'mcp_1_0': (object(), 'denied_tool'),
        }
        names = {'mcp_0_0': 'allowed-server', 'mcp_1_0': 'denied-server'}
        tools = [
            {'type': 'function', 'function': {'name': 'mcp_0_0', 'description': 'allowed', 'parameters': {'type': 'object'}}},
            {'type': 'function', 'function': {'name': 'mcp_1_0', 'description': 'denied', 'parameters': {'type': 'object'}}},
        ]

    catalog = mcp_catalog_result(FakeMCP, {}, allowed_servers={'allowed-server'})
    assert {row['server'] for row in catalog['servers']} == {'allowed-server'}
    assert {row['tool'] for row in catalog['tools']} == {'allowed_tool'}

    schemas = mcp_schema_result(FakeMCP, {'tools': ['allowed_tool', 'denied_tool']}, allowed_servers={'allowed-server'})
    assert _tool_names(schemas['tools']) == {'mcp_0_0'}


def test_mcp_gateway_dispatch_denies_a_tool_from_a_disallowed_roster_server(monkeypatch):
    _patch_common_runtime(monkeypatch)
    calls = []

    class FakeSession:
        async def call_tool(self, tool, arguments):
            calls.append((tool, arguments))
            return type('Result', (), {'model_dump': lambda self, mode='json': {'ok': True}})()

    class FakeMCP:
        def __init__(self, servers, wanted=None):
            self.servers = servers
            self.sessions = {'allowed-server': FakeSession()}
            self.errors = []
            self.routes = {'mcp_9_0': (FakeSession(), 'denied_tool')}
            self.names = {'mcp_9_0': 'denied-server'}
            self.tools = [{'type': 'function', 'function': {'name': 'mcp_9_0', 'description': 'denied', 'parameters': {'type': 'object'}}}]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def call(self, alias, arguments):
            calls.append((alias, arguments))
            return {'ok': True}

    monkeypatch.setattr(agent_mod, 'MCPTools', FakeMCP)

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            assert 'mcp_9_0' not in _tool_names(tools)
            return _message('', [_call('mcp-denied', 'mcp_call', {'tool': 'denied_tool', 'arguments': {}})])
        return _message('finished without invoking denied MCP tool')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg() | {
        'mcp_servers': {'allowed-server': {'command': 'python'}, 'denied-server': {'command': 'python'}},
        '_roster_allowed_builtin_tools': frozenset(),
        '_roster_allowed_mcp_servers': frozenset({'allowed-server'}),
    }
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'try MCP'}], emit, profile='manager-model'))

    assert result == 'finished without invoking denied MCP tool'
    assert calls == []
    denied_results = [e for e in events if e.get('type') == 'tool_result' and e.get('id') == 'mcp-denied']
    assert denied_results and 'not allowed' in str(denied_results[0]['result']).lower()


def test_roster_child_cannot_recursively_delegate_to_another_roster_bot(monkeypatch):
    conn = _conn_with_roster()
    bot_roster.create_bot(
        conn, 'Worker', 'worker-model', role='worker',
 
        instructions='Do delegated work.', allowed_builtin_tools=['subagent'], allowed_mcp_servers=[])
    bot_roster.create_bot(
        conn, 'Other', 'other-model', role='other',
        instructions='Other work.', allowed_builtin_tools=['read_file'], allowed_mcp_servers=[])
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        tool_messages = [m for m in messages if m.get('role') == 'tool']
        if profile == 'worker-model':
            if not tool_messages:
                assert 'subagent' in _tool_names(tools)
                return _message('', [_call('nested-delegate', 'subagent', {'name': 'Other', 'task': 'recursive escalation'})])
            return _message('worker finished after nested denial')
        if not tool_messages:
            return _message('', [_call('delegate-1', 'subagent', {'name': 'Worker', 'task': 'bounded worker task'})])
        return _message('manager finished')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg() | {'workspace': 'trial-workspace', '_h2_trial': True}
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'coordinate'}], emit, profile='other-model', team=True))

    assert result == 'manager finished'
    starts = [e for e in events if e.get('type') == 'agent_start']
    assert len(starts) == 1
    assert starts[0]['child'].startswith('Worker-')
    nested_results = [e for e in events if e.get('type') == 'tool_result' and e.get('id') == 'nested-delegate']
    assert nested_results and 'error' in nested_results[0]['result']


def test_harness_task_does_not_disable_roster_delegation_for_trials(monkeypatch):
    import mccode.harness2.engine as engine

    captured = {}

    async def fake_run_task(cfg, task_text, emit, *, profile=None, control=None):
        captured['cfg'] = cfg
        return 'cycle finished'

    monkeypatch.setattr(engine, '_run_task', fake_run_task)

    async def emit(event):
        pass

    result = asyncio.run(engine.run_task(_base_cfg(), 'solve the task', emit, profile='other-model', team=True))

    assert result == 'cycle finished'
    assert '_roster_delegation_disabled' not in captured['cfg']
    assert captured['cfg']['_team_manager_active'] is True


def test_restricted_harness_selector_or_proposer_cannot_delegate(monkeypatch):
    conn = _conn_with_roster()
    bot_roster.create_bot(
        conn, 'Researcher', 'worker-model', role='research specialist',
        instructions='Inspect only what the manager assigns.',
        allowed_builtin_tools=['read_file'], allowed_mcp_servers=[])
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            assert 'subagent' not in _tool_names(tools)
            return _message('', [_call('restricted-delegate', 'subagent', {'name': 'Researcher', 'task': 'escape the evidence session'})])
        return _message('restricted session finished')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg() | {'workspace': '.', '_h2_restricted': {'writable': []}}
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'choose a candidate'}], emit,
                                 profile='manager-model', depth=1, name='h2:select.test'))

    assert result == 'restricted session finished'
    assert not [e for e in events if e.get('type') == 'agent_start']
    results = [e for e in events if e.get('type') == 'tool_result' and e.get('id') == 'restricted-delegate']
    assert results and 'unavailable' in str(results[0]['result']).lower()


def test_ordinary_unnamed_subagent_still_works_inside_a_harness_trial(monkeypatch):
    _patch_common_runtime(monkeypatch)
    child_cfgs = []

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if messages[-1].get('content') == 'inspect one bounded detail':
            child_cfgs.append(dict(cfg))
            return _message('unnamed child finished')
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('plain-subagent', 'subagent', {'task': 'inspect one bounded detail'})])
        return _message('manager finished')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg() | {'workspace': 'trial-workspace', '_h2_trial': True}
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'coordinate'}], emit, profile='manager-model'))

    assert result == 'manager finished'
    assert len(child_cfgs) == 1
    assert child_cfgs[0]['workspace'] == 'trial-workspace'
    assert child_cfgs[0]['_roster_delegation_disabled'] is True
    assert '_roster_allowed_builtin_tools' not in child_cfgs[0]
    starts = [e for e in events if e.get('type') == 'agent_start']
    assert len(starts) == 1
    assert 'roster_bot' not in starts[0]


def test_named_subagent_fails_closed_when_roster_store_is_unreadable(monkeypatch):
    _patch_common_runtime(monkeypatch)

    def broken_db():
        raise RuntimeError('roster database locked')

    monkeypatch.setattr('mccode.store.db', broken_db)

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-unreadable', 'subagent', {'name': 'Researcher', 'task': 'inspect'})])
        return _message('manager finished')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    manager = {'id': 'manager-id', 'name': 'Manager', 'role': 'coordinator',
               'instructions': 'Delegate bounded work.', 'model_profile_id': 'manager-model',
               'is_manager': True}
    cfg = _base_cfg() | {'_team_manager_active': True, '_roster_manager': manager}
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'coordinate'}], emit, profile='manager-model'))

    assert result == 'manager finished'
    assert not [e for e in events if e.get('type') == 'agent_start']
    results = [e for e in events if e.get('type') == 'tool_result' and e.get('id') == 'delegate-unreadable']
    assert results and 'roster' in str(results[0]['result']).lower()
    assert 'unavailable' in str(results[0]['result']).lower() or 'locked' in str(results[0]['result']).lower()

def test_explicit_team_activation_uses_manager_profile_and_identity(monkeypatch):
    conn = _conn_with_roster()
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    calls = []

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        calls.append({'profile': profile, 'messages': list(messages)})
        return _message('manager-led answer')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg() | {'team_enabled': True}
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'lead the team'}], emit,
                                 profile='other-model'))

    assert result == 'manager-led answer'
    assert calls[0]['profile'] == 'manager-model'
    system = str(calls[0]['messages'][0]['content'])
    assert 'You are running as model profile "manager-model"' in system
    assert 'Persistent roster manager identity' in system
    assert "'Manager'" in system
    assert 'coordinator' in system
    assert 'Delegate bounded work.' in system


def test_ordinary_chat_keeps_selected_profile_and_has_no_manager_identity(monkeypatch):
    conn = _conn_with_roster()
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    calls = []

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        calls.append({'profile': profile, 'messages': list(messages)})
        return _message('ordinary answer')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)

    async def emit(event):
        pass

    result = asyncio.run(run_agent(_base_cfg(), [{'role': 'user', 'content': 'ordinary chat'}], emit,
                                 profile='other-model'))

    assert result == 'ordinary answer'
    assert calls[0]['profile'] == 'other-model'
    system = str(calls[0]['messages'][0]['content'])
    assert 'You are running as model profile "other-model"' in system
    assert 'Persistent roster manager identity' not in system
    assert 'Delegate bounded work.' not in system


def test_ordinary_named_subagent_matching_roster_name_uses_existing_agent_outside_team(monkeypatch):
    conn = _conn_with_roster()
    bot_roster.create_bot(
        conn, 'Researcher', 'worker-model', role='research specialist',
        instructions='Inspect only what the manager assigns.',
        allowed_builtin_tools=['read_file'], allowed_mcp_servers=[])
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    def forbidden_roster_lookup(cfg):
        raise AssertionError('ordinary chat consulted the persistent roster')

    monkeypatch.setattr(agent_mod, '_load_roster_state', forbidden_roster_lookup)
    child_calls = []

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if messages[-1].get('content') == 'inspect ordinary detail':
            child_calls.append({'profile': profile, 'messages': list(messages), 'tools': tools})
            system_text = '\n'.join(str(m.get('content', '')) for m in messages if m.get('role') == 'system')
            assert 'ordinary harness researcher' in system_text
            assert 'Inspect only what the manager assigns.' not in system_text
            assert 'write_file' in _tool_names(tools)
            return _message('ordinary child finished')
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('ordinary-named', 'subagent', {'name': 'Researcher', 'task': 'inspect ordinary detail'})])
        return _message('ordinary chat finished')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg()
    cfg['_harness']['tree']['sub_agents/Researcher/AGENT.md'] = (
        'description: ordinary harness researcher\nYou are the ordinary harness researcher.')
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'ordinary chat'}], emit,
                                 profile='other-model'))

    assert result == 'ordinary chat finished'
    assert len(child_calls) == 1
    assert child_calls[0]['profile'] == 'other-model'
    starts = [e for e in events if e.get('type') == 'agent_start']
    assert len(starts) == 1
    assert 'roster_bot' not in starts[0]
    assert starts[0]['profile'] == 'other-model'


def test_team_manager_prompt_enumerates_current_roster_bots_and_roles(monkeypatch):
    conn = _conn_with_roster()
    bot_roster.create_bot(
        conn, 'Researcher', 'worker-model', role='research specialist',
        instructions='Inspect only what the manager assigns.',
        allowed_builtin_tools=['read_file'], allowed_mcp_servers=[])
    bot_roster.create_bot(
        conn, 'Verifier', 'other-model', role='verification specialist',
        instructions='Check implementation claims.',
        allowed_builtin_tools=['read_file', 'terminal'], allowed_mcp_servers=[])
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    calls = []

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        calls.append({'profile': profile, 'messages': list(messages)})
        return _message('manager-led answer')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)

    async def emit(event):
        pass

    result = asyncio.run(run_agent(_base_cfg(), [{'role': 'user', 'content': 'lead the team'}], emit,
                                 profile='other-model', team=True))

    assert result == 'manager-led answer'
    system = str(calls[0]['messages'][0]['content'])
    assert 'Persistent roster bots visible to this manager' in system
    assert '- "Researcher" — role: research specialist' in system
    assert '- "Verifier" — role: verification specialist' in system
    assert 'use the exact quoted name' in system


def test_harness_parallel_cycle_uses_manager_profile_for_solver_trials(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _install_roster_db(monkeypatch, conn)
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    monkeypatch.setattr(engine, 'DATA', tmp_path / 'data')

    def fake_seed(src, dst):
        from pathlib import Path
        Path(dst).mkdir(parents=True, exist_ok=True)
        return {}, ''

    class FakeLibrary:
        def __init__(self, *args, **kwargs):
            pass

        def context_dir(self):
            return tmp_path / 'library-context'

    captured = {}

    async def fake_run_concurrent(cfg, task_text, k, *, base_tree, work, emit, st):
        captured['solver_profile'] = st['solver_profile']
        captured['team_active'] = cfg.get('_team_manager_active')
        return {'mode': 'parallel', 'stages': [], 'trees': {}, 'rollouts': {}, 'finals': [], 'similarity': 0}

    async def fake_select(*args, **kwargs):
        return {'ok': False, 'error': 'stopped after solver-profile verification'}

    monkeypatch.setattr(engine, '_seed_workspace', fake_seed)
    monkeypatch.setattr(engine, 'Library', FakeLibrary)
    monkeypatch.setattr(engine, 'run_concurrent', fake_run_concurrent)
    monkeypatch.setattr(engine, '_select', fake_select)

    async def emit(event):
        pass

    cfg = _base_cfg() | {
        'workspace': str(workspace),
        'profiles': _base_cfg()['profiles'] + [
            {'id': 'jev', 'provider': 'provider', 'model': 'judge', 'max_tokens': 512}
        ],
        'harness2': {'mode': 'parallel', 'k': 1, 'reflect': False},
    }
    result = asyncio.run(engine.run_task(cfg, 'solve the task', emit, profile='other-model', team=True))

    assert 'nothing was adopted' in result
    assert captured['solver_profile'] == 'manager-model'
    assert captured['team_active'] is True

def test_team_activation_rejects_private_cli_manager_before_execution(monkeypatch, tmp_path):
    solver = _install_private_solver(monkeypatch)

    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    bot_roster.init_schema(conn)
    cfg = solver.add_profile(_base_cfg()) | {'workspace': str(tmp_path)}
    bot_roster.create_bot(
        conn, 'Manager', solver.PROFILE, role='coordinator',
        instructions='Delegate bounded work.', is_manager=True)
    _install_roster_db(monkeypatch, conn)
    solve_calls = []

    async def fake_solve(workspace, prompt, **kwargs):
        solve_calls.append(prompt)
        return 'private manager should never start'

    solver.solve = fake_solve

    async def emit(event):
        pass

    with pytest.raises(ValueError, match='cannot invoke McCode roster delegation'):
        asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'lead the team'}], emit,
                              profile='other-model', team=True))
    assert solve_calls == []


def test_private_cli_roster_worker_fails_closed_instead_of_bypassing_restrictions(monkeypatch, tmp_path):
    solver = _install_private_solver(monkeypatch)

    conn = _conn_with_roster()
    bot_roster.create_bot(
        conn, 'Researcher', solver.PROFILE, role='research specialist',
        instructions='Inspect only what the manager assigns.',
        allowed_builtin_tools=['read_file'], allowed_mcp_servers=[])
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    cfg = solver.add_profile(_base_cfg()) | {'workspace': str(tmp_path)}
    solve_calls = []

    async def fake_solve(workspace, prompt, **kwargs):
        solve_calls.append(prompt)
        return 'private worker should never start'

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('private-worker', 'subagent', {'name': 'Researcher', 'task': 'inspect'})])
        return _message('manager finished after closed failure')

    solver.solve = fake_solve
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'coordinate'}], emit,
                                 profile='other-model', team=True))

    assert result == 'manager finished after closed failure'
    assert solve_calls == []
    starts = [e for e in events if e.get('type') == 'agent_start']
    dones = [e for e in events if e.get('type') == 'agent_done']
    assert len(starts) == 1
    assert dones and dones[-1]['state'] == 'failed'
    results = [e for e in events if e.get('type') == 'tool_result' and e.get('id') == 'private-worker']
    assert results
    error = str(results[0]['result']).lower()
    assert 'cannot use the private cli profile' in error
    assert 'cannot be enforced' in error
    assert 'failing closed' in error


def test_ordinary_private_cli_chat_still_runs_outside_team_scope(monkeypatch, tmp_path):
    solver = _install_private_solver(monkeypatch)

    def broken_db():
        raise RuntimeError('ordinary private CLI chat must not consult the roster')

    monkeypatch.setattr('mccode.store.db', broken_db)
    cfg = solver.add_profile(_base_cfg()) | {'workspace': str(tmp_path)}
    prompts = []

    async def fake_solve(workspace, prompt, **kwargs):
        prompts.append(prompt)
        return 'ordinary private solver answer'

    solver.solve = fake_solve

    async def emit(event):
        pass

    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'ordinary private solver request'}], emit,
                                 profile=solver.PROFILE))

    assert result == 'ordinary private solver answer'
    assert len(prompts) == 1
    assert 'ordinary private solver request' in prompts[0]
    assert 'Persistent roster manager identity' not in prompts[0]
