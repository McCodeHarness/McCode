"""Focused tests for GET /api/profiles/health (hourly-cached model polling)."""

import asyncio
import importlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_bot_roster_api import (  # noqa: E402
    _clear_mccode_imports,
    _install_import_stubs,
    _snapshot_mccode_imports,
)


def reset_profile_health(server):
    server._profile_health.update(checked_at=0.0, results={}, sweep_total=0, sweep_done=0, task=None, sweep_error='')


class ProfileHealthTests(unittest.TestCase):
    __test__ = False

    @classmethod
    def setUpClass(cls):
        cls.client = None
        cls._tmp = None
        cls._old_root = os.environ.get("MCCODE_ROOT")
        cls._import_snapshot = _snapshot_mccode_imports()
        try:
            cls._tmp = tempfile.TemporaryDirectory(dir=".")
            cls.root = Path(cls._tmp.name).resolve()
            (cls.root / "data").mkdir()
            (cls.root / "web").mkdir()
            (cls.root / "data" / "config.json").write_text(json.dumps({
                "providers": [{"id": "provider-1", "base_url": "http://provider.invalid"}],
                "default_profile": "profile-1",
                "profiles": [
                    {"id": "profile-1", "name": "One", "provider": "provider-1", "model": "m1", "max_tokens": 64},
                    {"id": "profile-2", "name": "Two", "provider": "provider-1", "model": "m2", "max_tokens": 64},
                    {"id": "profile-3", "name": "Bad", "provider": "provider-1", "model": "m3", "max_tokens": 64},
                ],
                "workspace": str(cls.root),
                "max_tokens": 1024,
                "context_chars": 10000,
            }), "utf-8")

            os.environ["MCCODE_ROOT"] = str(cls.root)
            _clear_mccode_imports()
            _install_import_stubs()
            cls.store = importlib.import_module("mccode.store")
            cls.server = importlib.import_module("mccode.server")

            calls = []

            async def fake_probe(cfg, profile_id):
                calls.append(profile_id)
                if profile_id == "profile-3":
                    raise RuntimeError("provider exploded")
                return {"ok": True}

            cls.calls = calls
            cls.server._probe_profile = fake_probe
            reset_profile_health(cls.server)

            from fastapi.testclient import TestClient
            cls.client = TestClient(cls.server.app)
        except BaseException:
            try:
                cls._cleanup()
            except BaseException:
                pass
            raise

    @classmethod
    def tearDownClass(cls):
        cls._cleanup()

    @classmethod
    def _cleanup(cls):
        client = getattr(cls, "client", None)
        cls.client = None
        try:
            if client is not None:
                client.close()
        finally:
            try:
                if cls._old_root is None:
                    os.environ.pop("MCCODE_ROOT", None)
                else:
                    os.environ["MCCODE_ROOT"] = cls._old_root
            finally:
                _clear_mccode_imports()
                modules, package_attrs = cls._import_snapshot
                for name, module in modules.items():
                    if module is not None:
                        sys.modules[name] = module
                if package_attrs is not None and "mccode" in sys.modules:
                    vars(sys.modules["mccode"]).clear()
                    vars(sys.modules["mccode"]).update(package_attrs)
            if cls._tmp is not None:
                try:
                    cls._tmp.cleanup()
                except BaseException:
                    pass

    def setUp(self):
        self.calls.clear()
        reset_profile_health(self.server)

    def complete_health(self, response=None):
        body = response.json() if response is not None else self.client.get("/api/profiles/health").json()
        deadline = time.time() + 10
        while body.get("pending"):
            self.assertLess(time.time(), deadline, body)
            time.sleep(0.02)
            body = self.client.get("/api/profiles/health").json()
        return body

    def test_reports_ok_and_failures_per_profile(self):
        response = self.client.get("/api/profiles/health")
        self.assertEqual(response.status_code, 200)
        body = self.complete_health(response)
        profiles = body["profiles"]
        self.assertEqual(sorted(profiles), ["profile-1", "profile-2", "profile-3"])
        self.assertTrue(profiles["profile-1"]["ok"])
        self.assertTrue(profiles["profile-2"]["ok"])
        self.assertFalse(profiles["profile-3"]["ok"])
        self.assertIn("provider exploded", profiles["profile-3"]["error"])
        self.assertEqual(sorted(self.calls), ["profile-1", "profile-2", "profile-3"])

    def test_results_cached_for_one_hour(self):
        first = self.complete_health(self.client.get("/api/profiles/health"))
        self.calls.clear()
        second = self.client.get("/api/profiles/health").json()
        self.assertTrue(second["cached"])
        self.assertEqual(second["checked_at"], first["checked_at"])
        self.assertEqual(second["pending"], 0)
        self.assertEqual(self.calls, [])
        self.assertEqual(second["profiles"], first["profiles"])

    def test_force_bypasses_cache_and_expired_cache_reprobes(self):
        self.complete_health(self.client.get("/api/profiles/health"))
        forced = self.complete_health(self.client.get("/api/profiles/health?force=true"))
        self.assertEqual(sorted(self.calls), ["profile-1", "profile-1", "profile-2", "profile-2", "profile-3", "profile-3"])
        self.assertEqual(sorted(forced["profiles"]), ["profile-1", "profile-2", "profile-3"])

        self.calls.clear()
        self.server._profile_health["checked_at"] = time.time() - self.server.PROFILE_HEALTH_TTL - 1
        reprobe = self.complete_health(self.client.get("/api/profiles/health"))
        self.assertEqual(sorted(reprobe["profiles"]), ["profile-1", "profile-2", "profile-3"])
        self.assertEqual(sorted(self.calls), ["profile-1", "profile-2", "profile-3"])


def test_profile_health_integration_in_isolated_subprocess():
    import subprocess
    result = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "-v"],
        cwd=str(Path(__file__).resolve().parent.parent),
        capture_output=True, text=True, timeout=120,
        stdin=subprocess.DEVNULL,
    )
    output = (result.stdout or "") + (result.stderr or "")
    assert result.returncode == 0, output
    assert "Ran 3 tests" in output, output


def test_profile_health_sweep_starts_in_background_and_reports_pending(monkeypatch):
    from mccode import server
    reset_profile_health(server)
    monkeypatch.setattr(server, 'config', lambda: {'profiles': [{'id': 'slow-profile'}]})

    async def slow_probe(cfg, profile_id):
        await asyncio.Event().wait()
        return {'ok': True}

    monkeypatch.setattr(server, '_probe_profile', slow_probe)

    async def work():
        try:
            first = await asyncio.wait_for(server.profiles_health(), 1)
            assert first['pending'] == 1
            assert first['profiles'] == {}
            task = server._profile_health['task']
            assert task is not None and not task.done()
            second = await server.profiles_health()
            assert second['pending'] == 1 and second['cached'] is True
        finally:
            task = server._profile_health.get('task')
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(work())
    reset_profile_health(server)


def test_profile_health_completed_sweep_is_cached(monkeypatch):
    from mccode import server
    reset_profile_health(server)
    monkeypatch.setattr(server, 'config', lambda: {'profiles': [{'id': 'fast-profile'}]})

    async def fast_probe(cfg, profile_id):
        return {'ok': True, 'profile': profile_id}

    monkeypatch.setattr(server, '_probe_profile', fast_probe)

    async def work():
        first = await server.profiles_health()
        assert first['pending'] == 1
        task = server._profile_health['task']
        await task
        cached = await server.profiles_health()
        assert cached['pending'] == 0
        assert cached['cached'] is True
        assert cached['profiles']['fast-profile']['ok'] is True

    asyncio.run(work())
    reset_profile_health(server)


if __name__ == "__main__":
    unittest.main()
