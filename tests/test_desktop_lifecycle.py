import ast
import time
from pathlib import Path

import uvicorn
from fastapi.testclient import TestClient

from mccode import app_entry, desktop_state, server


def test_frozen_entry_point_uses_absolute_imports():
    source = Path(app_entry.__file__).read_text(encoding='utf-8')
    tree = ast.parse(source)
    relative_imports = [node.module or '' for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level]
    assert relative_imports == []


def test_heartbeat_expiration_uses_startup_grace_until_first_heartbeat():
    assert not desktop_state.heartbeat_expired(20, 0, 0, startup_grace=45, heartbeat_timeout=15)
    assert desktop_state.heartbeat_expired(45, 0, 0, startup_grace=45, heartbeat_timeout=15)
    assert not desktop_state.heartbeat_expired(20, 0, 10, startup_grace=45, heartbeat_timeout=15)
    assert desktop_state.heartbeat_expired(25, 0, 10, startup_grace=45, heartbeat_timeout=15)


def test_shutdown_endpoint_requests_packaged_server_shutdown():
    class FakeServer:
        should_exit = False

    fake = FakeServer()
    desktop_state.attach_server(fake)
    try:
        response = TestClient(server.app).post('/api/desktop/shutdown', headers={'X-McCode': '1'})
        assert response.status_code == 200
        assert response.json() == {'accepted': True}
        assert fake.mccode_shutdown_requested.is_set()
    finally:
        desktop_state.detach_server(fake)


def test_heartbeat_watchdog_exits_server_after_shutdown_request():
    class FakeServer:
        should_exit = False

    fake = FakeServer()
    watchdog = desktop_state.DesktopHeartbeatWatchdog(
        fake, startup_grace=60, heartbeat_timeout=60, interval=.005,
        force_after=60, exit_fn=lambda code: None)
    try:
        watchdog.start()
        fake.mccode_shutdown_requested.set()
        watchdog.thread.join(2)
        assert fake.should_exit is True
        assert not watchdog.thread.is_alive()
    finally:
        desktop_state.detach_server(fake)


def test_heartbeat_watchdog_expires_when_desktop_heartbeat_stops():
    class FakeServer:
        should_exit = False

    fake = FakeServer()
    old_seen = desktop_state.STATE.get('last_seen', 0)
    desktop_state.STATE['last_seen'] = time.time() - 60
    watchdog = desktop_state.DesktopHeartbeatWatchdog(
        fake, startup_grace=600, heartbeat_timeout=.01, interval=.005,
        force_after=60, exit_fn=lambda code: None)
    try:
        watchdog.start()
        watchdog.thread.join(2)
        assert fake.should_exit is True
        assert not watchdog.thread.is_alive()
    finally:
        desktop_state.STATE['last_seen'] = old_seen
        desktop_state.detach_server(fake)


def test_packaged_server_uses_uvicorn_server_with_desktop_watchdog(monkeypatch):
    created = []

    class FakeConfig:
        def __init__(self, app, **kwargs):
            self.app = app
            self.kwargs = kwargs

    class FakeServer:
        def __init__(self, config):
            self.config = config
            self.should_exit = False
            self.ran = False
            created.append(self)

        def run(self):
            self.ran = True

    started = []
    detached = []
    monkeypatch.setattr(uvicorn, 'Config', FakeConfig)
    monkeypatch.setattr(uvicorn, 'Server', FakeServer)
    monkeypatch.setattr(desktop_state, 'start_watchdog', lambda server: started.append(server))
    monkeypatch.setattr(desktop_state, 'detach_server', lambda server: detached.append(server))

    app_entry.serve()

    assert len(created) == 1
    assert created[0].ran is True
    assert created[0].config.kwargs['host'] == '127.0.0.1'
    assert created[0].config.kwargs['port'] == 5123
    assert started == created
    assert detached == created
