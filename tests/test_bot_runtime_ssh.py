import asyncio
import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent


@pytest.fixture()
def runtime(monkeypatch):
    package_name = 'bot_runtime_test_package'
    package = types.ModuleType(package_name)
    package.__path__ = []
    store = types.ModuleType(package_name + '.store')
    store.DATA = ROOT
    monkeypatch.setitem(sys.modules, package_name, package)
    monkeypatch.setitem(sys.modules, package_name + '.store', store)

    spec = importlib.util.spec_from_file_location(
        package_name + '.bot_runtime', ROOT.parent / 'mccode' / 'bot_runtime.py'
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def test_windows_native_system32_openssh_is_preferred(runtime, monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.sys, 'platform', 'win32')
    system_root = tmp_path / 'Windows'
    native = system_root / 'System32' / 'OpenSSH' / 'ssh.exe'
    native.parent.mkdir(parents=True)
    native.write_text('')
    monkeypatch.setenv('SystemRoot', str(system_root))
    monkeypatch.setattr(
        runtime.shutil,
        'which',
        lambda name: {
            'ssh.exe': r'C:\msys64\usr\bin\ssh.exe',
            'ssh': '/usr/bin/ssh',
        }.get(name),
    )

    assert runtime._ssh_executable() == str(native)


def test_windows_falls_back_to_path_when_native_is_missing(runtime, monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.sys, 'platform', 'win32')
    monkeypatch.setenv('SystemRoot', str(tmp_path / 'Windows'))
    monkeypatch.setattr(
        runtime.shutil,
        'which',
        lambda name: r'C:\Tools\OpenSSH\ssh.exe' if name == 'ssh.exe' else None,
    )

    assert runtime._ssh_executable() == r'C:\Tools\OpenSSH\ssh.exe'


def test_non_windows_falls_back_to_generic_ssh(runtime, monkeypatch):
    monkeypatch.setattr(runtime.sys, 'platform', 'linux')
    monkeypatch.setattr(
        runtime.shutil,
        'which',
        lambda name: '/usr/bin/ssh' if name == 'ssh' else None,
    )

    assert runtime._ssh_executable() == '/usr/bin/ssh'


def test_ssh_invocation_uses_shared_resolver(runtime, monkeypatch):
    monkeypatch.setattr(runtime, '_ssh_executable', lambda: 'resolved-ssh.exe')
    captured = {}

    async def fake_exec(exe, *args, timeout=120):
        captured['exe'] = exe
        captured['args'] = args
        return 0, '', ''

    monkeypatch.setattr(runtime, '_exec', fake_exec)

    assert asyncio.run(runtime._ssh('true', workspace=False)) == (0, '', '')
    assert captured['exe'] == 'resolved-ssh.exe'
    assert captured['args'][:2] == ('-F', 'NUL')


def test_start_availability_check_uses_shared_resolver(runtime, monkeypatch):
    monkeypatch.setattr(runtime, 'configured', lambda: True)

    async def already_running():
        return True

    async def unexpected_ssh(*args, **kwargs):
        raise AssertionError('start bypassed the shared SSH resolver')

    monkeypatch.setattr(runtime, '_running', already_running)
    monkeypatch.setattr(runtime, '_ssh', unexpected_ssh)
    monkeypatch.setattr(runtime.shutil, 'which', lambda name: 'path-ssh.exe')
    monkeypatch.setattr(runtime, '_ssh_executable', lambda: None)
    installs=[]
    monkeypatch.setattr(runtime, '_install_client', lambda: installs.append(True))

    with pytest.raises(RuntimeError, match='OpenSSH client is unavailable'):
        asyncio.run(runtime.start())
    assert installs==[True]
