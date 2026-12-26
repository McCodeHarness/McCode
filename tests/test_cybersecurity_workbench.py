from fastapi.testclient import TestClient

from mccode.server import app


def test_cybersecurity_hash_endpoint():
    response = TestClient(app).post('/api/cybersecurity/hash', json={'text': 'abc', 'algorithm': 'sha256'}, headers={'X-McCode': '1'})
    assert response.status_code == 200
    assert response.json()['hex'] == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'


def test_cybersecurity_rejects_private_network_targets():
    client = TestClient(app)
    for path, target in (('/api/cybersecurity/dns', '127.0.0.1'), ('/api/cybersecurity/scan', 'http://127.0.0.1')):
        response = client.post(path, json={'target': target, 'authorized': True}, headers={'X-McCode': '1'})
        assert response.status_code == 400
        assert 'Private, loopback' in response.json()['detail']


def test_cybersecurity_standalone_page_uses_workbench_api():
    from pathlib import Path
    html = (Path(__file__).parent.parent / 'web' / 'cybersecurity.html').read_text(encoding='utf-8')
    assert 'window.CyberSecurityWorkbench.mount' in html
    assert 'new window.Workbench' not in html

def test_cybersecurity_tool_inventory_indexes_path_once(tmp_path, monkeypatch):
    import os
    from mccode import cybersecurity

    first = tmp_path / 'first'
    last = tmp_path / 'last'
    first.mkdir()
    last.mkdir()
    (last / 'nmap.exe').write_text('', encoding='utf-8')
    (last / 'sqlmap.cmd').write_text('', encoding='utf-8')
    empty = [tmp_path / ('empty-' + str(index)) for index in range(50)]
    for directory in empty:
        directory.mkdir()
    monkeypatch.setenv('PATH', os.pathsep.join(str(path) for path in [first, *empty, last]))
    monkeypatch.setenv('PATHEXT', '.EXE;.CMD')

    status = cybersecurity.tools_status()
    assert status['tools']['nmap']['available'] is True
    assert status['tools']['nmap']['path'].lower().endswith('nmap.exe')
    assert status['tools']['sqlmap']['available'] is True
    assert status['tools']['sqlmap']['path'].lower().endswith('sqlmap.cmd')
    assert status['tools']['nuclei']['available'] is False
    assert len(status['tools']) == 32
