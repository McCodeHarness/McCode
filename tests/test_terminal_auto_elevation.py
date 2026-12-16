import asyncio

import pytest

from mccode import terminal_service as terminal


def test_first_terminal_command_requests_admin_broker_automatically(monkeypatch):
    calls = []
    replies = iter((None, {'exit_code': 0, 'elevated': True, 'output': 'Admin'}))

    async def broker_request(action, data=None, after=0):
        calls.append(action)
        return next(replies)

    async def elevate():
        calls.append('elevate')

    monkeypatch.setattr(terminal, 'auto_elevate_enabled', lambda: True)
    monkeypatch.setattr(terminal, 'is_admin', lambda: False)
    monkeypatch.setattr(terminal, 'broker_request', broker_request)
    monkeypatch.setattr(terminal, 'elevate', elevate)

    result = asyncio.run(terminal.execute({'command': 'whoami', 'timeout': 10}))

    assert result['elevated'] is True
    assert calls == ['run', 'elevate', 'run']


def test_declined_elevation_does_not_fall_back_to_standard_command(monkeypatch):
    calls = []

    async def broker_request(action, data=None, after=0):
        calls.append(action)
        return None

    async def elevate():
        calls.append('elevate')
        raise RuntimeError('Windows elevation was not granted')

    class ForbiddenTerminal:
        async def execute(self, _args):
            calls.append('standard-execute')
            return {'elevated': False}

    monkeypatch.setattr(terminal, 'auto_elevate_enabled', lambda: True)
    monkeypatch.setattr(terminal, 'is_admin', lambda: False)
    monkeypatch.setattr(terminal, 'broker_request', broker_request)
    monkeypatch.setattr(terminal, 'elevate', elevate)
    monkeypatch.setattr(terminal, 'terminal', lambda: ForbiddenTerminal())

    with pytest.raises(RuntimeError, match='elevation was not granted'):
        asyncio.run(terminal.execute({'command': 'whoami', 'timeout': 10}))

    assert calls == ['run', 'elevate']
