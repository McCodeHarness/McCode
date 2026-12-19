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
    install = {
        'root': tmp_path / 'Desktop' / 'Tor Browser',
        'browser_dir': tmp_path / 'Desktop' / 'Tor Browser' / 'Browser',
        'firefox': tmp_path / 'Desktop' / 'Tor Browser' / 'Browser' / 'firefox.exe',
        'tor': tmp_path / 'Desktop' / 'Tor Browser' / 'Browser' / 'TorBrowser' / 'Tor' / 'tor.exe',
    }
    finds = iter([None, install])
    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: next(finds))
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
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(tor_browser.subprocess, 'run', run)

    result = tor_browser.install_browser({})

    assert result is install
    assert result['bootstrapped'] is True
    assert result['bootstrap_version'] == RELEASE['version']
    install_call = next(item[1] for item in calls if item[0] == 'install')
    assert ' /S /D=' in install_call
    assert str(tmp_path / 'Desktop' / 'Tor Browser') in install_call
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


@pytest.mark.skipif(os.name != 'nt', reason='Windows bootstrap')
def test_onion_archive_client_bootstraps_missing_tor_browser(monkeypatch):
    import asyncio
    from mccode import tor_browser
    from tools.file_crawler.browser_archive import TorArchiveClient

    install = {'firefox': 'firefox.exe'}
    calls = []

    class Socket:
        async def close(self):
            pass

    async def connect(self):
        self.socket = Socket()

    async def request(self, method, params, timeout=30):
        if method == 'browsingContext.create':
            return {'context': 'archive-tab'}
        if method == 'browsingContext.navigate':
            return {'url': self.seed}
        return {}

    monkeypatch.setattr(tor_browser, 'find_installation', lambda cfg: None)
    monkeypatch.setattr(tor_browser, 'install_browser', lambda cfg: calls.append('bootstrap') or install)
    monkeypatch.setattr(tor_browser, 'run', lambda cfg, args, **kwargs: {'browser_running': True})
    monkeypatch.setattr(tor_browser, 'check_tor_route', lambda *args: True)
    monkeypatch.setattr(TorArchiveClient, '_open_integrated_window', lambda self, value: asyncio.sleep(0))
    monkeypatch.setattr(TorArchiveClient, '_connect', connect)
    monkeypatch.setattr(TorArchiveClient, '_request', request)

    async def run():
        client = await TorArchiveClient('http://' + 'a' * 56 + '.onion/').open()
        try:
            assert client.context == 'archive-tab'
        finally:
            await client.close()

    asyncio.run(run())
    assert calls == ['bootstrap']
