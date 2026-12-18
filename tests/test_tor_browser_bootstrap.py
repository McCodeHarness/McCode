import json
import os
import subprocess
import types

import pytest

from mccode import tor_browser


RELEASE = {
    'version': '16.0.4',
    'binary': 'https://dist.torproject.org/torbrowser/16.0.4/tor-browser-windows-x86_64-portable-16.0.4.exe',
    'sig': 'https://dist.torproject.org/torbrowser/16.0.4/tor-browser-windows-x86_64-portable-16.0.4.exe.asc',
}


def test_release_download_accepts_only_tor_project_release_urls(monkeypatch):
    monkeypatch.setattr(tor_browser, '_fetch_bytes', lambda url: json.dumps(RELEASE).encode())
    assert tor_browser.release_download() == RELEASE

    hostile = dict(RELEASE, binary='https://example.invalid/torbrowser/16.0.4/tor-browser-windows-x86_64-portable-16.0.4.exe')
    monkeypatch.setattr(tor_browser, '_fetch_bytes', lambda url: json.dumps(hostile).encode())
    with pytest.raises(RuntimeError, match='unexpected Tor Browser download location'):
        tor_browser.release_download()

    mismatched = dict(RELEASE, binary=RELEASE['binary'].replace('16.0.4', '15.0.0'))
    monkeypatch.setattr(tor_browser, '_fetch_bytes', lambda url: json.dumps(mismatched).encode())
    with pytest.raises(RuntimeError, match='does not match'):
        tor_browser.release_download()


@pytest.mark.skipif(os.name != 'nt', reason='Windows bootstrap')
def test_install_browser_verifies_before_silent_install(monkeypatch, tmp_path):
    calls = []
    monkeypatch.delenv('MCCODE_TOR_BROWSER_PATH', raising=False)
    monkeypatch.setenv('PROGRAMFILES', str(tmp_path / 'Programs'))
    monkeypatch.setattr(tor_browser, 'release_download', lambda: dict(RELEASE))

    def download(url, destination):
        calls.append(('download', url))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b'installer-or-signature')
    monkeypatch.setattr(tor_browser, '_download_release_file', download)
    monkeypatch.setattr(tor_browser, '_verify_authenticode', lambda path: calls.append(('authenticode', path.name)))
    monkeypatch.setattr(tor_browser, '_verify_openpgp', lambda installer, signature, work: calls.append(('openpgp', installer.name, signature.name)) or True)
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'LocalAppData'))
    monkeypatch.setattr(tor_browser.Path, 'home', classmethod(lambda cls: tmp_path))

    def run(command, **kwargs):
        calls.append(('install', command))
        assert kwargs.get('creationflags') == getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        target = tor_browser.Path(command.split(' /D=', 1)[1]) / 'Browser'
        (target / 'TorBrowser/Tor').mkdir(parents=True)
        (target / 'firefox.exe').touch()
        (target / 'TorBrowser/Tor/tor.exe').touch()
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(tor_browser.subprocess, 'run', run)

    result = tor_browser.install_browser({})

    assert result['root'] == tmp_path / 'LocalAppData/McCodeHarness/Tor Browser'
    assert tor_browser.install_browser({})['firefox'] == result['firefox']
    assert sum(item[0] == 'install' for item in calls) == 1
    assert result['bootstrapped'] is True
    assert result['bootstrap_version'] == RELEASE['version']
    install_call = next(item[1] for item in calls if item[0] == 'install')
    assert ' /S /D=' in install_call
    assert not (tmp_path / 'Desktop').exists()
    assert [item[0] for item in calls].index('authenticode') < [item[0] for item in calls].index('install')
    assert [item[0] for item in calls].index('openpgp') < [item[0] for item in calls].index('install')


@pytest.mark.skipif(os.name != 'nt', reason='Windows bootstrap')
def test_launch_bootstraps_missing_tor_browser_before_starting(monkeypatch):
    install = {'firefox': 'firefox.exe'}
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: None)
    monkeypatch.setattr(tor_browser, 'install_browser', lambda cfg: install)
    monkeypatch.setattr(tor_browser, '_launch', lambda value: value is install)

    result = tor_browser.run({}, {'action': 'launch'})

    assert result['installed'] is True
    assert result['launched'] is True
    assert result['browser_running'] is True


def test_detached_signature_is_small_but_installer_cannot_be(monkeypatch, tmp_path):
    import io
    class Response(io.BytesIO):
        status = 200
        def geturl(self):
            return RELEASE['sig']
    monkeypatch.setattr(tor_browser.urllib.request, 'urlopen', lambda *a, **k: Response(b'x' * 833))
    assert tor_browser._download_release_file(RELEASE['sig'], tmp_path/'browser.exe.asc') == 833
    with pytest.raises(RuntimeError, match='truncated'):
        tor_browser._download_release_file(RELEASE['binary'], tmp_path/'browser.exe')
    assert not (tmp_path/'browser.exe').exists()


@pytest.mark.skipif(os.name != 'nt', reason='Windows bootstrap')
def test_reject_untrusted_installer_and_leave_no_executable(monkeypatch, tmp_path):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: None)
    monkeypatch.setattr(tor_browser, 'release_download', lambda: dict(RELEASE))
    monkeypatch.setattr(tor_browser, '_download_release_file', lambda u,p: p.write_bytes(b'test'))
    def reject(path):
        raise RuntimeError('untrusted installer')
    monkeypatch.setattr(tor_browser, '_verify_authenticode', reject)
    monkeypatch.setattr(tor_browser.subprocess, 'run', lambda *a, **kw: pytest.fail('must not run'))
    with pytest.raises(RuntimeError, match='untrusted installer'):
        tor_browser.install_browser({})
    assert not list(tmp_path.rglob('*.exe'))


def test_status_never_bootstraps(monkeypatch):
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: None)
    monkeypatch.setattr(tor_browser, 'install_browser', lambda cfg: pytest.fail('unexpected installation'))
    assert not tor_browser.run({}, {'action':'status'})['installed']

def test_panel_retries_and_connects_after_install(monkeypatch):
    from mccode import desktop_privacy as ui
    from unittest.mock import Mock
    # Exercise panel logic without opening a window, network connection or browser.
    panel = Mock(starting=False, rehosting=False)
    panel.window_handle.return_value = None
    panel.ensure_embedded.side_effect = lambda: ui.TorPanel.ensure_embedded(panel)
    panel.bootstrap_finished.side_effect = lambda result, error: ui.TorPanel.bootstrap_finished(panel, result, error)
    pending = []
    monkeypatch.setattr(ui, 'run_in_background', lambda job, cb: pending.append((job, cb)))
    monkeypatch.setattr(ui, 'config', lambda: {})
    bundle = {'firefox': 'fixture'}
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: None)
    monkeypatch.setattr(tor_browser, 'install_browser', lambda cfg: bundle)
    panel.ensure_embedded()
    panel.ensure_embedded()
    assert len(pending) == 1
    pending.pop()[1](None, 'offline')
    panel.show_error.assert_called_once_with('offline', missing_install=True)
    assert not panel.starting
    panel.ensure_embedded()
    job, done = pending.pop()
    result = job()
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: bundle)
    done(result, '')
    panel.attach_timer.start.assert_called_once()
    assert len(pending) == 1 and pending[0][1] == panel.launch_finished


def test_agent_waits_for_bootstrap_before_showing_panel(monkeypatch):
    import asyncio
    from mccode import desktop_state, tools, tor_window
    calls = []
    async def show(action):
        calls.append(action)
    monkeypatch.setattr(desktop_state, 'available', lambda: True)
    monkeypatch.setattr(desktop_state, 'command', show)
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: None)
    monkeypatch.setattr(tor_browser, 'install_browser', lambda cfg: calls.append('install') or {'firefox':'fixture'})
    monkeypatch.setattr(tor_window, 'valid_embedded_window', lambda window, exe: exe == 'fixture')
    runtime = types.SimpleNamespace(cfg={})
    asyncio.run(tools.ToolRuntime._tor_action(runtime, {'action':'launch'}))
    assert calls == ['install', 'show_tor']
