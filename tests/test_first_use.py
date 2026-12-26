import asyncio
import hashlib
import io
import zipfile
from unittest.mock import AsyncMock, Mock

import pytest
from mccode import first_use as setup, voicestudio, server


def test_bad_digest_blocks_installer(monkeypatch, tmp_path):
    response = io.BytesIO(b'bad')
    response.status = 200
    response.geturl = lambda: 'https://example.org/setup'
    monkeypatch.setattr(setup.urllib.request, 'urlopen', lambda *a, **kw: response)
    monkeypatch.setattr(setup, '_root', lambda: tmp_path)
    monkeypatch.setattr(setup, 'GPG', (response.geturl(), 3, hashlib.sha256(b'abc').hexdigest()))
    run = Mock()
    monkeypatch.setattr(setup.subprocess, 'run', run)
    with pytest.raises(RuntimeError, match='SHA-256'):
        setup.install('GnuPG')
    run.assert_not_called()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('name,args', [('GnuPG', []), ('VoiceStudio', ['/S'])])
def test_setup_modes(monkeypatch, tmp_path, name, args):
    monkeypatch.setattr(setup, '_root', lambda: tmp_path)
    monkeypatch.setattr(setup, 'download', Mock())
    run = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(setup.subprocess, 'run', run)
    setup.install(name)
    assert run.call_args.args[0][1:] == args


def test_ollama_bundle(monkeypatch, tmp_path):
    def bundle(spec, path):
        assert spec == setup.OLLAMA
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('ollama.exe', b'stub')
    monkeypatch.setattr(setup, '_root', lambda: tmp_path)
    monkeypatch.setattr(setup, 'download', bundle)
    assert setup._portable().read_bytes() == b'stub'
    with pytest.raises(RuntimeError):
        setup._portable()


def test_ollama_reuses_service(monkeypatch):
    monkeypatch.setattr(setup, '_running', lambda: True)
    start = Mock()
    monkeypatch.setattr(setup, '_start', start)
    asyncio.run(setup.ensure_ollama())
    start.assert_not_called()


def test_read_only_ping_and_explicit_test(monkeypatch):
    provider = dict(id='ollama-local', base_url='http://127.0.0.1:11434/v1')
    monkeypatch.setattr(server, 'config', dict)
    monkeypatch.setattr(server, 'profile_config', lambda *_: ({}, provider))
    monkeypatch.setattr(server, 'completion', AsyncMock())
    ensure = AsyncMock()
    monkeypatch.setattr(setup, 'ensure_ollama', ensure)
    assert asyncio.run(server.ping('local'))['ok']
    ensure.assert_not_awaited()
    assert asyncio.run(server.test_selected_profile('local'))['ok']
    ensure.assert_awaited_once()
    provider['base_url'] = 'https://remote.example/v1'
    assert asyncio.run(server.test_selected_profile('remote'))['ok']
    ensure.assert_awaited_once()


def test_voice_default_only(monkeypatch, tmp_path):
    install = Mock()
    monkeypatch.setattr(setup, 'install', install)
    path = tmp_path / 'VoiceStudio.exe'
    monkeypatch.setattr(voicestudio, 'DEFAULT_EXE', str(path))
    voicestudio._ensure_installed({'voicestudio': {'url': 'https://remote.example'}})
    voicestudio._ensure_installed({'voicestudio': {'exe': str(path)}})
    install.assert_not_called()
    voicestudio._ensure_installed({})
    path.touch()
    voicestudio._ensure_installed({})
    install.assert_called_once_with('VoiceStudio')
