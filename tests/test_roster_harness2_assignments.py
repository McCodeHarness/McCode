import asyncio
import json
import sqlite3
from contextlib import contextmanager

import pytest

import mccode.agent as agent_mod
from mccode import bot_roster
from mccode.agent import run_agent
from mccode.tools import TOOLS


def _conn_with_roster():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    bot_roster.init_schema(conn)
    bot_roster.create_bot(
        conn, 'Manager', 'manager-model', role='coordinator',
        instructions='Delegate bounded work.', is_manager=True)
    return conn


@contextmanager
def _db_context(conn):
    yield conn


def _install_roster_db(monkeypatch, conn):
    monkeypatch.setattr('mccode.store.db', lambda: _db_context(conn))


def _base_cfg(workspace):
    return {
        'h2_enabled': True,
        'workspace': str(workspace),
        'providers': [{'id': 'provider', 'base_url': 'https://example.test', 'api_key': ''}],
        'profiles': [
            {'id': 'manager-model', 'provider': 'provider', 'model': 'manager', 'max_tokens': 512},
            {'id': 'worker-model', 'provider': 'provider', 'model': 'worker', 'max_tokens': 512},
            {'id': 'jev', 'provider': 'provider', 'model': 'judge', 'max_tokens': 512},
        ],
        'default_profile': 'manager-model',
        'max_tokens': 512,
        'mcp_servers': {},
        '_todos': [],
        '_harness': {'tree': {'skills/computer-use/SKILL.md': 'description: computer use\nUse the computer carefully.'}},
        'harness2': {'mode': 'parallel', 'k': 2, 'reflect': False, 'classify': False},
    }


def _message(text, calls=None):
    msg = {'role': 'assistant', 'content': text}
    if calls:
        msg['tool_calls'] = calls
    return msg, {}


def _call(call_id, tool, arguments):
    return {'id': call_id, 'type': 'function',
            'function': {'name': tool, 'arguments': json.dumps(arguments)}}


def _patch_common_runtime(monkeypatch):
    monkeypatch.setattr(agent_mod, 'memory', lambda: {})
    monkeypatch.setattr('mccode.backups.snapshot', lambda *args, **kwargs: None)


def _add_researcher(conn):
    return bot_roster.create_bot(
        conn, 'Researcher', 'worker-model', role='research specialist',
        instructions='Inspect only what the manager assigns.',
        allowed_builtin_tools=['read_file'], allowed_mcp_servers=['allowed-server'])


def test_subagent_schema_exposes_explicit_structured_harness2_argument():
    schema = next(item for item in TOOLS if item['function']['name'] == 'subagent')
    harness = schema['function']['parameters']['properties'].get('harness2')

    assert harness is not None
    assert harness['type'] == 'object'
    assert 'enabled' in harness['properties']
    assert 'k' in harness['properties']


def test_named_harness2_assignment_runs_cycle_with_worker_identity_restrictions_and_attributed_events(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    captured = {}
    completion_profiles = []

    async def fake_run_task(cfg, task_text, emit, *, profile=None, control=None, history=None, goal=None, team=False):
        captured['cfg'] = dict(cfg)
        captured['task_text'] = task_text
        captured['profile'] = profile
        await emit({'type': 'status', 'agent': 'h2', 'message': 'Running independent trials',
                    'roster_bot': 'Spoofed', 'manager': 'Wrong', 'assignment': 'wrong-assignment'})
        await emit({'type': 'harness2_done', 'agent': 'h2', 'chosen': 'trial1', 'adopted': True,
                    'error': '', 'mode': 'parallel', 'k': 2, 'domain': 'general',
                    'record': 'run-record', 'applied': ['src/x.py'], 'applied_count': 1,
                    'apply_error': ''})
        return 'selected worker answer\n\n---\nHarness² adopted `trial1` and applied 1 file(s)'

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        completion_profiles.append(profile)
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-h2', 'subagent', {
                'name': 'Researcher', 'task': 'inspect and patch the assigned code',
                'harness2': {'enabled': True, 'k': 2}})])
        return _message('manager finished')

    monkeypatch.setattr(engine, 'run_task', fake_run_task)
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    result = asyncio.run(run_agent(_base_cfg(tmp_path), [{'role': 'user', 'content': 'coordinate'}], emit,
                                   profile='manager-model', team=True))

    assert result == 'manager finished'
    assert captured['profile'] == 'worker-model'
    assert captured['task_text'] == 'inspect and patch the assigned code'
    assert captured['cfg']['harness2']['k'] == 2
    assert captured['cfg']['_roster_bot']['name'] == 'Researcher'
    assert captured['cfg']['_roster_allowed_builtin_tools'] == frozenset({'read_file'})
    assert captured['cfg']['_roster_allowed_mcp_servers'] == frozenset({'allowed-server'})
    assert 'research specialist' in captured['cfg']['_roster_assignment_prompt']
    assert 'Inspect only what the manager assigns.' in captured['cfg']['_roster_assignment_prompt']
    assert completion_profiles == ['manager-model', 'manager-model']

    starts = [e for e in events if e.get('type') == 'agent_start']
    assert len(starts) == 1
    assert starts[0]['roster_bot'] == 'Researcher'
    assert starts[0]['manager'] == 'Manager'
    assert starts[0]['profile'] == 'worker-model'
    assert starts[0]['harness2'] is True
    child = starts[0]['child']

    attributed = [e for e in events if e.get('type') == 'status' and e.get('message') == 'Running independent trials']
    assert attributed and attributed[0]['roster_bot'] == 'Researcher'
    assert attributed[0]['manager'] == 'Manager'
    assert attributed[0]['assignment'] == child
    done_events = [e for e in events if e.get('type') == 'harness2_done']
    assert done_events and done_events[0]['roster_bot'] == 'Researcher'
    assert done_events[0]['assignment'] == child

    dones = [e for e in events if e.get('type') == 'agent_done']
    assert dones and dones[-1]['state'] == 'completed'
    assert dones[-1]['roster_bot'] == 'Researcher'
    assert dones[-1]['manager'] == 'Manager'
    assert 'selected worker answer' in dones[-1]['result']
    assert 'Selected trial `trial1`' in dones[-1]['result']
    assert 'Applied files: src/x.py' in dones[-1]['result']
    assert 'adopted' not in dones[-1]['result'].lower()


@pytest.mark.parametrize('disabled', [False, True])
def test_named_assignment_without_harness2_remains_direct_and_does_not_start_a_cycle(monkeypatch, tmp_path, disabled):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    async def forbidden_run_task(*args, **kwargs):
        raise AssertionError('ordinary named assignment started a Harness² cycle')

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if profile == 'worker-model':
            return _message('direct worker answer')
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-direct', 'subagent', {
                'name': 'Researcher', 'task': 'inspect the assigned code',
                'harness2': {'enabled': disabled}})])
        return _message('manager finished')

    monkeypatch.setattr(engine, 'run_task', forbidden_run_task)
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    result = asyncio.run(run_agent(_base_cfg(tmp_path) | {'h2_enabled': not disabled}, [{'role': 'user', 'content': 'coordinate'}], emit,
                                   profile='manager-model', team=True))

    assert result == 'manager finished'
    starts = [e for e in events if e.get('type') == 'agent_start']
    assert len(starts) == 1
    assert starts[0]['roster_bot'] == 'Researcher'
    assert not starts[0].get('harness2')
    dones = [e for e in events if e.get('type') == 'agent_done']
    assert dones[-1]['result'] == 'direct worker answer'
    assert dones[-1]['roster_bot'] == 'Researcher'
    assert dones[-1]['manager'] == 'Manager'


def test_harness2_assignment_is_rejected_inside_an_existing_trial(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    run_task_calls = []

    async def fake_run_task(*args, **kwargs):
        run_task_calls.append((args, kwargs))
        return 'nested cycle should never start'

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-nested-h2', 'subagent', {
                'name': 'Researcher', 'task': 'inspect', 'harness2': {'enabled': True}})])
        return _message('manager finished after nested refusal')

    monkeypatch.setattr(engine, 'run_task', fake_run_task)
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg(tmp_path) | {'workspace': 'trial-workspace', '_h2_trial': True,
                                 '_h2_source_workspace': str(tmp_path)}
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'coordinate'}], emit,
                                   profile='manager-model', team=True))

    assert result == 'manager finished after nested refusal'
    assert run_task_calls == []
    assert not [e for e in events if e.get('type') == 'agent_start']
    results = [e for e in events if e.get('type') == 'tool_result' and e.get('id') == 'delegate-nested-h2']
    assert results and 'nested harness²' in str(results[0]['result']).lower()


def test_harness2_assignment_cycle_error_is_attributed_and_not_reported_as_applied(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    async def fake_run_task(cfg, task_text, emit, *, profile=None, control=None, history=None, goal=None, team=False):
        await emit({'type': 'harness2_done', 'agent': 'h2', 'chosen': 'trial2', 'adopted': False,
                    'error': 'Apply conflict: src/x.py changed since task snapshot; nothing applied',
                    'mode': 'parallel', 'k': 2, 'domain': 'general', 'record': 'run-record',
                    'applied': [], 'applied_count': 0,
                    'apply_error': 'Apply conflict: src/x.py changed since task snapshot; nothing applied'})
        return 'conflicting candidate text\n\n---\nHarness² selected `trial2` but refused to apply it'

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-conflict', 'subagent', {
                'name': 'Researcher', 'task': 'patch src/x.py', 'harness2': {'enabled': True}})])
        return _message('manager finished')

    monkeypatch.setattr(engine, 'run_task', fake_run_task)
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    result = asyncio.run(run_agent(_base_cfg(tmp_path), [{'role': 'user', 'content': 'coordinate'}], emit,
                                   profile='manager-model', team=True))

    assert result == 'manager finished'
    dones = [e for e in events if e.get('type') == 'agent_done']
    assert dones and dones[-1]['state'] == 'failed'
    assert 'Apply conflict' in dones[-1]['result']
    assert 'not applied' in dones[-1]['result'].lower() or 'refused' in dones[-1]['result'].lower()
    assert 'adopted' not in dones[-1]['result'].lower()


def test_harness2_assignment_selection_failure_does_not_use_adoption_language(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    async def fake_run_task(cfg, task_text, emit, *, profile=None, control=None, history=None, goal=None, team=False):
        await emit({'type': 'harness2_done', 'agent': 'h2', 'chosen': None, 'adopted': False,
                    'error': 'Selection failed: no choice block', 'mode': 'parallel', 'k': 2,
                    'domain': 'general', 'record': 'run-record', 'applied': [], 'applied_count': 0,
                    'apply_error': ''})
        return 'Harness² ran but nothing was adopted: Selection failed: no choice block. Run record: run-record'

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-selection-failure', 'subagent', {
                'name': 'Researcher', 'task': 'patch src/x.py', 'harness2': {'enabled': True}})])
        return _message('manager finished')

    monkeypatch.setattr(engine, 'run_task', fake_run_task)
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    result = asyncio.run(run_agent(_base_cfg(tmp_path), [{'role': 'user', 'content': 'coordinate'}], emit,
                                   profile='manager-model', team=True))

    assert result == 'manager finished'
    dones = [e for e in events if e.get('type') == 'agent_done']
    assert dones and dones[-1]['state'] == 'failed'
    assert 'Selection failed' in dones[-1]['result']
    assert 'adopted' not in dones[-1]['result'].lower()
    assert 'Applied files:' not in dones[-1]['result']


def test_harness2_assignment_engine_exception_is_a_named_failure(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)

    async def fake_run_task(cfg, task_text, emit, *, profile=None, control=None, history=None, goal=None, team=False):
        raise RuntimeError('snapshot exploded')

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-engine-error', 'subagent', {
                'name': 'Researcher', 'task': 'patch src/x.py', 'harness2': {'enabled': True}})])
        return _message('manager finished')

    monkeypatch.setattr(engine, 'run_task', fake_run_task)
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    result = asyncio.run(run_agent(_base_cfg(tmp_path), [{'role': 'user', 'content': 'coordinate'}], emit,
                                   profile='manager-model', team=True))

    assert result == 'manager finished'
    dones = [e for e in events if e.get('type') == 'agent_done']
    assert dones and dones[-1]['state'] == 'failed'
    assert dones[-1]['roster_bot'] == 'Researcher'
    assert 'Harness² assignment for Researcher failed' in dones[-1]['result']
    assert 'snapshot exploded' in dones[-1]['result']
    assert 'adopted' not in dones[-1]['result'].lower()


def test_harness2_assignment_cancellation_emits_stopped_named_worker_completion(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    started = asyncio.Event()

    async def fake_run_task(cfg, task_text, emit, *, profile=None, control=None, history=None, goal=None, team=False):
        started.set()
        await asyncio.Event().wait()

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        if not any(m.get('role') == 'tool' for m in messages):
            return _message('', [_call('delegate-cancel', 'subagent', {
                'name': 'Researcher', 'task': 'long assignment', 'harness2': {'enabled': True}})])
        return _message('manager finished unexpectedly')

    monkeypatch.setattr(engine, 'run_task', fake_run_task)
    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    async def run():
        task = asyncio.create_task(run_agent(_base_cfg(tmp_path), [{'role': 'user', 'content': 'coordinate'}], emit,
                                             profile='manager-model', team=True))
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    dones = [e for e in events if e.get('type') == 'agent_done']
    assert dones and dones[-1]['state'] == 'stopped'
    assert dones[-1]['result'] == 'Stopped'


def test_rollout_preserves_roster_assignment_prompt_and_restrictions(monkeypatch, tmp_path):
    import mccode.harness2.rollout as rollout_mod

    source = tmp_path / 'source'
    source.mkdir()
    (source / 'x.txt').write_text('original', encoding='utf-8')
    snapshot = tmp_path / 'snapshot'
    manifest, _ = rollout_mod._seed_workspace(source, snapshot)
    captured = {}

    async def fake_run_agent(cfg, history, emit, profile=None, depth=0, name='McCode', **kwargs):
        captured['cfg'] = dict(cfg)
        captured['history'] = list(history)
        captured['profile'] = profile
        return 'rollout answer'

    async def emit(event):
        pass

    monkeypatch.setattr(rollout_mod, 'run_agent', fake_run_agent)
    cfg = _base_cfg(source) | {
        '_h2_snapshot': str(snapshot), '_h2_manifest': manifest,
        '_roster_bot': {'name': 'Researcher', 'model_profile_id': 'worker-model'},
        '_roster_allowed_builtin_tools': frozenset({'read_file'}),
        '_roster_allowed_mcp_servers': frozenset({'allowed-server'}),
        '_roster_assignment_prompt': 'Persistent roster bot assignment.\nRole: research specialist\nInstructions:\nInspect only what the manager assigns.',
    }

    rv = asyncio.run(rollout_mod.rollout(cfg, 'trial1', 'do the assignment', {}, tmp_path / 'work', emit,
                                         solver_profile='worker-model'))

    assert rv.ok
    assert captured['profile'] == 'worker-model'
    assert captured['cfg']['_roster_bot']['name'] == 'Researcher'
    assert captured['cfg']['_roster_allowed_builtin_tools'] == frozenset({'read_file'})
    assert captured['cfg']['_roster_allowed_mcp_servers'] == frozenset({'allowed-server'})
    assert captured['history'][0]['role'] == 'system'
    assert 'research specialist' in captured['history'][0]['content']
    assert 'Inspect only what the manager assigns.' in captured['history'][0]['content']
    assert captured['history'][-1] == {'role': 'user', 'content': 'do the assignment'}


def test_apply_back_conflict_from_parallel_workers_preserves_first_applied_file(tmp_path):
    from mccode.harness2.rollout import Rollout, apply_back

    real = tmp_path / 'real'
    trial1 = tmp_path / 'trial1'
    trial2 = tmp_path / 'trial2'
    for path in (real, trial1, trial2):
        path.mkdir()
    original = 'original contents'
    (real / 'shared.txt').write_text(original, encoding='utf-8')
    (trial1 / 'shared.txt').write_text('worker one edit', encoding='utf-8')
    (trial2 / 'shared.txt').write_text('worker two edit', encoding='utf-8')
    import hashlib
    manifest = {'shared.txt': hashlib.sha256(original.encode()).hexdigest()}
    rv1 = Rollout(label='trial1', workspace=trial1, files=['shared.txt'], manifest=manifest)
    rv2 = Rollout(label='trial2', workspace=trial2, files=['shared.txt'], manifest=manifest)

    assert apply_back(rv1, real, tmp_path / 'backup1') == ['shared.txt']
    with pytest.raises(ValueError, match='changed since task snapshot'):
        apply_back(rv2, real, tmp_path / 'backup2')
    assert (real / 'shared.txt').read_text(encoding='utf-8') == 'worker one edit'


def test_apply_back_allows_nonoverlapping_parallel_worker_files(tmp_path):
    from mccode.harness2.rollout import Rollout, apply_back

    real = tmp_path / 'real'
    trial1 = tmp_path / 'trial1'
    trial2 = tmp_path / 'trial2'
    for path in (real, trial1, trial2):
        path.mkdir()
    (trial1 / 'one.txt').write_text('one', encoding='utf-8')
    (trial2 / 'two.txt').write_text('two', encoding='utf-8')
    rv1 = Rollout(label='trial1', workspace=trial1, files=['one.txt'], manifest={})
    rv2 = Rollout(label='trial2', workspace=trial2, files=['two.txt'], manifest={})

    assert apply_back(rv1, real, tmp_path / 'backup1') == ['one.txt']
    assert apply_back(rv2, real, tmp_path / 'backup2') == ['two.txt']
    assert (real / 'one.txt').read_text(encoding='utf-8') == 'one'
    assert (real / 'two.txt').read_text(encoding='utf-8') == 'two'


def test_named_harness2_assignment_integrates_with_real_engine_using_fake_model(monkeypatch, tmp_path):
    import mccode.harness2.engine as engine

    conn = _conn_with_roster()
    _add_researcher(conn)
    _install_roster_db(monkeypatch, conn)
    _patch_common_runtime(monkeypatch)
    monkeypatch.setattr(engine, 'DATA', tmp_path / 'harness-data')
    monkeypatch.setattr(engine, 'default_tree', lambda: {
        'system_prompt.md': 'test harness system prompt',
        'skills/computer-use/SKILL.md': 'description: computer use\nUse the computer carefully.',
    })
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'notes.txt').write_text('source notes', encoding='utf-8')
    worker_calls = []

    async def fake_completion(cfg, profile, messages, tools=None, on_delta=None, on_error=None):
        tool_messages = [m for m in messages if m.get('role') == 'tool']
        if profile == 'worker-model':
            worker_calls.append({'cfg': dict(cfg), 'messages': list(messages), 'tools': tools})
            system_text = '\n'.join(str(m.get('content', '')) for m in messages if m.get('role') == 'system')
            assert 'Persistent roster bot assignment' in system_text
            assert 'research specialist' in system_text
            assert 'Inspect only what the manager assigns.' in system_text
            assert {schema['function']['name'] for schema in tools} == {'read_file', 'tool_instructions'}
            return _message('trial worker verified answer')
        if profile == 'manager-model' and not tool_messages:
            return _message('', [_call('delegate-real-h2', 'subagent', {
                'name': 'Researcher', 'task': 'inspect notes.txt and report the answer',
                'harness2': {'enabled': True, 'k': 1}})])
        return _message('manager finished')

    monkeypatch.setattr(agent_mod, 'completion', fake_completion)
    events = []

    async def emit(event):
        events.append(event)

    cfg = _base_cfg(workspace)
    cfg['harness2']['k'] = 1
    result = asyncio.run(run_agent(cfg, [{'role': 'user', 'content': 'coordinate'}], emit,
                                 profile='manager-model', team=True))

    assert result == 'manager finished'
    assert len(worker_calls) == 1
    assert worker_calls[0]['cfg']['_h2_trial'] is True
    assert worker_calls[0]['cfg']['_roster_bot']['name'] == 'Researcher'
    assert worker_calls[0]['cfg']['_roster_allowed_builtin_tools'] == frozenset({'read_file'})
    assert worker_calls[0]['cfg']['_roster_allowed_mcp_servers'] == frozenset({'allowed-server'})
    done_events = [e for e in events if e.get('type') == 'harness2_done']
    assert done_events and done_events[0]['chosen'] == 'trial1'
    assert done_events[0]['roster_bot'] == 'Researcher'
    agent_dones = [e for e in events if e.get('type') == 'agent_done']
    assert agent_dones[-1]['state'] == 'completed'
    assert 'trial worker verified answer' in agent_dones[-1]['result']
    assert 'Selected trial `trial1`' in agent_dones[-1]['result']
    assert 'Applied files: none (text-only deliverable)' in agent_dones[-1]['result']
