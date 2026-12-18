import asyncio
from unittest.mock import Mock, AsyncMock
import pytest
from mccode import bot_runtime, bot_setup


def test_status_is_passive_and_start_provisions_once(monkeypatch, tmp_path):
    monkeypatch.setattr(bot_runtime, 'root', lambda: tmp_path)
    monkeypatch.setattr(bot_runtime, '_ssh_executable', lambda: 'ssh')
    monkeypatch.setattr(bot_runtime, '_running', AsyncMock(return_value=True))
    monkeypatch.setattr(bot_runtime, '_ssh', AsyncMock(return_value=(0, '', '')))
    monkeypatch.setattr(bot_runtime, '_images', AsyncMock(return_value='{}'))
    def populate(root):
        for path in ['computer.qcow2', 'guest-key', 'seed.iso', 'qemu/qemu-system-x86_64.exe', 'qemu/qemu-img.exe']:
            (root / path).parent.mkdir(exist_ok=True)
            (root / path).touch()
    setup = Mock(side_effect=populate)
    monkeypatch.setattr(bot_setup, 'ensure', setup)
    assert asyncio.run(bot_runtime.status())['state'] == 'unprovisioned'
    setup.assert_not_called()
    for _ in range(2):
        assert asyncio.run(bot_runtime.start())['state'] == 'running'
    setup.assert_called_once_with(tmp_path)


def test_incomplete_guest_is_preserved(monkeypatch, tmp_path):
    disk = tmp_path / 'computer.qcow2'
    disk.write_bytes(b'existing snapshots')
    create = Mock()
    monkeypatch.setattr(bot_setup, '_create', create)
    with pytest.raises(RuntimeError, match='Incomplete'):
        bot_setup.ensure(tmp_path)
    create.assert_not_called()
    assert disk.read_bytes() == b'existing snapshots'


def test_failed_provision_does_not_leave_partial_guest(monkeypatch, tmp_path):
    monkeypatch.setattr(bot_setup.sys, 'platform', 'win32')
    monkeypatch.setenv('SystemRoot', str(tmp_path))
    monkeypatch.setattr(bot_setup.shutil, 'which', lambda *_: 'ssh-keygen.exe')
    monkeypatch.setattr(bot_setup.shutil, 'disk_usage', lambda *_: Mock(free=10**11))
    def fail(stage, temp, keygen):
        (stage / 'guest-key').touch()
        raise RuntimeError('download failed')
    monkeypatch.setattr(bot_setup, '_create', fail)
    with pytest.raises(RuntimeError, match='download failed'):
        bot_setup.ensure(tmp_path / 'bot-runtime')
    assert not list(tmp_path.iterdir())
