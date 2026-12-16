from fastapi.testclient import TestClient

from mccode import server


class FakeProcess:
    def __init__(self, returncode, stdout=b'', stderr=b''):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr

    async def communicate(self):
        return self.stdout, self.stderr


def install_fake_cleanup(tmp_path, monkeypatch, fake):
    root = tmp_path / 'mccode'
    scripts = root / 'scripts'
    scripts.mkdir(parents=True)
    (scripts / 'kill_process_families.ps1').write_text('# fixture', encoding='utf-8')
    monkeypatch.setattr(server, 'ROOT', root)

    async def spawn(*args, **kwargs):
        assert str(scripts / 'kill_process_families.ps1') in args
        assert kwargs['stdout'] is not None and kwargs['stderr'] is not None
        return fake

    monkeypatch.setattr(server.asyncio, 'create_subprocess_exec', spawn)


def test_process_cleanup_returns_complete_result(tmp_path, monkeypatch):
    summary = b'Stopped: node=3; remaining at check: none; failed attempts=0'
    install_fake_cleanup(tmp_path, monkeypatch, FakeProcess(0, summary))

    response = TestClient(server.app).post(
        '/api/maintenance/kill-orphans', headers={'X-McCode': '1'}, json={})

    assert response.status_code == 200
    assert response.json() == {'ok': True, 'result': summary.decode()}


def test_process_cleanup_reports_partial_result_without_http_failure(tmp_path, monkeypatch):
    summary = b'Stopped: node=3; remaining at check: python=2; failed attempts=2'
    install_fake_cleanup(tmp_path, monkeypatch, FakeProcess(1, summary))

    response = TestClient(server.app).post(
        '/api/maintenance/kill-orphans', headers={'X-McCode': '1'}, json={})

    assert response.status_code == 200
    assert response.json() == {
        'ok': False,
        'partial': True,
        'result': summary.decode(),
    }


def test_process_cleanup_uses_stderr_when_command_has_no_summary(tmp_path, monkeypatch):
    install_fake_cleanup(tmp_path, monkeypatch,
                         FakeProcess(1, stderr=b'Access is denied'))

    response = TestClient(server.app).post(
        '/api/maintenance/kill-orphans', headers={'X-McCode': '1'}, json={})

    assert response.status_code == 200
    assert response.json()['partial'] is True
    assert response.json()['result'] == 'Access is denied'
