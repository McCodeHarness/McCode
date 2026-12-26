"""Focused API integration tests for /api/bot-roster."""

import asyncio
import importlib
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path


def _module(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    parent_name, _, attribute = name.rpartition(".")
    parent = sys.modules.get(parent_name)
    if parent is not None:
        setattr(parent, attribute, module)
    return module


_MISSING = object()


def _snapshot_mccode_imports():
    modules = {
        name: sys.modules.get(name, _MISSING)
        for name in list(sys.modules)
        if name == "mccode" or name.startswith("mccode.")
    }
    package = sys.modules.get("mccode")
    package_attrs = dict(vars(package)) if package is not None else None
    return modules, package_attrs


def _clear_mccode_imports():
    for name in list(sys.modules):
        if name == "mccode" or name.startswith("mccode."):
            sys.modules.pop(name, None)


def _restore_mccode_imports(snapshot):
    modules, package_attrs = snapshot
    _clear_mccode_imports()
    for name, module in modules.items():
        if module is not _MISSING:
            sys.modules[name] = module
    package = sys.modules.get("mccode")
    if package is not None and package_attrs is not None:
        vars(package).clear()
        vars(package).update(package_attrs)


def _install_import_stubs():
    importlib.import_module("mccode")

    async def async_none(*args, **kwargs):
        return None

    _module(
        "mccode.agent",
        run_agent=async_none,
        profile_config=lambda cfg, profile=None: ({}, {}),
        context_window=lambda cfg, profile, provider: 128000,
        completion=async_none,
        text_context=lambda *args, **kwargs: "",
        active_roster_manager=lambda cfg: None,
    )
    harness2 = _module("mccode.harness2", run_task=async_none, settings=lambda cfg: {"mode": "parallel"})
    harness2.__path__ = []
    _module("mccode.harness2.engine", jev_profile_id=lambda cfg: None)

    _module("mccode.private_solver", add_profile=lambda cfg: cfg, selected=lambda cfg, profile: False, module=lambda: None)
    _module("mccode.chat_queue", listing=lambda chat_id: [])
    _module("mccode.workspace_guard")
    _module("mccode.cybersecurity", tools_status=lambda: {}, scan_origin=async_none)
    _module(
        "mccode.decompilation",
        installation=lambda: {},
        list_binaries=lambda *args: [],
        start_analysis=lambda *args: {},
        launch_apk_tool=lambda: {},
        status=lambda job_id: {},
    )

    class RunpodController:
        def __init__(self):
            self.lock = asyncio.Lock()
            self.session = None
            self.phase_error = ""
            self.phase = ""

        async def startup(self):
            pass

        async def shutdown(self):
            pass

    _module(
        "mccode.runpod_control",
        controller=RunpodController(),
        settings=lambda cfg=None: (cfg or {}).get("runpod", {}),
        validate=lambda value: value,
        base_url=lambda cfg: "http://runpod.invalid",
    )


class BotRosterApiTests(unittest.TestCase):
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
                "providers": [{
                    "id": "provider-1",
                    "name": "Provider One",
                    "base_url": "http://provider.invalid",
                    "api_key": "provider-secret",
                }],
                "default_profile": "profile-1",
                "profiles": [{
                    "id": "profile-1",
                    "name": "Profile One",
                    "provider": "provider-1",
                    "model": "model-one",
                    "max_tokens": 1024,
                }],
                "mcp_servers": {
                    "github": {"command": "github-mcp", "env": {"TOKEN": "mcp-secret"}},
                },
                "workspace": str(cls.root),
                "max_tokens": 1024,
                "context_chars": 10000,
            }), "utf-8")

            os.environ["MCCODE_ROOT"] = str(cls.root)
            _clear_mccode_imports()
            _install_import_stubs()
            cls.store = importlib.import_module("mccode.store")
            cls.server = importlib.import_module("mccode.server")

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
                try:
                    snapshot = getattr(cls, "_import_snapshot", None)
                    cls._import_snapshot = None
                    if snapshot is not None:
                        _restore_mccode_imports(snapshot)
                finally:
                    tmp = getattr(cls, "_tmp", None)
                    cls._tmp = None
                    if tmp is not None:
                        tmp.cleanup()

    def post(self, payload):
        return self.client.post("/api/bot-roster", json=payload, headers={"x-mccode": "1"})

    def test_get_returns_roster_and_sanitized_options(self):
        response = self.client.get("/api/bot-roster")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertIn("bots", data)
        self.assertIn("manager_id", data)
        self.assertIn("profiles", data)
        self.assertIn("tools", data)
        self.assertIn("mcp_servers", data)
        self.assertEqual(data["profiles"][0]["id"], "profile-1")
        self.assertIn("github", data["mcp_servers"])
        self.assertNotIn("provider-secret", response.text)
        self.assertNotIn("mcp-secret", response.text)
        encoded = json.dumps(data).lower()
        self.assertNotIn('"api_key"', encoded)
        self.assertNotIn('"token"', encoded)
        self.assertNotIn('"password"', encoded)
        self.assertNotIn('"secret"', encoded)

    def test_save_get_manager_and_delete_flow(self):
        save = self.post({"action": "save", "bot": {
            "name": "Roster Test Bot",
            "role": "tester",
            "instructions": "test the roster",
            "model_profile_id": "profile-1",
            "allowed_builtin_tools": ["read_file"],
            "allowed_mcp_servers": ["github"],
        }})
        self.assertEqual(save.status_code, 200, save.text)
        bot = save.json()["bot"]
        self.assertEqual(bot["name"], "Roster Test Bot")

        data = self.client.get("/api/bot-roster").json()
        self.assertIn(bot["id"], [b["id"] for b in data["bots"]])

        manager = self.post({"action": "manager", "id": bot["id"]})
        self.assertEqual(manager.status_code, 200, manager.text)
        self.assertEqual(self.client.get("/api/bot-roster").json()["manager_id"], bot["id"])

        delete = self.post({"action": "delete", "id": bot["id"]})
        self.assertEqual(delete.status_code, 409, delete.text)

        cleared = self.post({"action": "manager", "id": None})
        self.assertEqual(cleared.status_code, 200, cleared.text)
        delete = self.post({"action": "delete", "id": bot["id"]})
        self.assertEqual(delete.status_code, 200, delete.text)
        self.assertNotIn(bot["id"], [b["id"] for b in self.client.get("/api/bot-roster").json()["bots"]])

    def test_save_rejects_unknown_profile_tool_and_mcp(self):
        base = {
            "name": "Invalid Bot",
            "model_profile_id": "profile-1",
            "allowed_builtin_tools": [],
            "allowed_mcp_servers": [],
        }
        for field, value in (
            ("model_profile_id", "missing-profile"),
            ("allowed_builtin_tools", ["definitely-not-configured"]),
            ("allowed_mcp_servers", ["missing-mcp"]),
        ):
            bot = dict(base)
            bot[field] = value
            response = self.post({"action": "save", "bot": bot})
            self.assertEqual(response.status_code, 400, (field, response.text))

    def test_real_schema_tool_names_are_accepted_and_aliases_rejected(self):
        accepted = self.post({"action": "save", "bot": {
            "name": "Schema Tool Names Bot",
            "model_profile_id": "profile-1",
            "allowed_builtin_tools": ["read_file", "computer", "bot_computer"],
            "allowed_mcp_servers": [],
        }})
        self.assertEqual(accepted.status_code, 200, accepted.text)
        bot_id = accepted.json()["bot"]["id"]
        self.assertEqual(accepted.json()["bot"]["allowed_builtin_tools"], ["read_file", "computer", "bot_computer"])
        delete = self.post({"action": "delete", "id": bot_id})
        self.assertEqual(delete.status_code, 200, delete.text)

        for alias in ("read", "write", "edit", "exec", "process", "grep", "glob", "ls", "search", "webfetch"):
            response = self.post({"action": "save", "bot": {
                "name": "Alias Rejection Bot",
                "model_profile_id": "profile-1",
                "allowed_builtin_tools": [alias],
                "allowed_mcp_servers": [],
            }})
            self.assertEqual(response.status_code, 400, (alias, response.text))

    def test_configured_tools_are_included_only_when_supported(self):
        configured = {"builtin_tools": ["computer", "definitely-not-configured", "read_file"]}
        self.assertEqual(self.server._bot_roster_tools(configured), ["read_file", "computer"])

    def test_bad_action_and_missing_ids_are_4xx(self):
        self.assertEqual(self.post({"action": "bogus"}).status_code, 400)
        self.assertEqual(self.post({"action": "delete"}).status_code, 400)
        self.assertEqual(self.post({"action": "delete", "id": "0" * 32}).status_code, 404)
        self.assertEqual(self.post({"action": "manager", "id": "0" * 32}).status_code, 404)


def _run_roster_integration_subprocess():
    return subprocess.run(
        [sys.executable, "-m", "tests.test_bot_roster_api"],
        cwd=Path(__file__).resolve().parents[1],
        env=os.environ.copy(),
        text=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
    )


def _subprocess_failure_output(result):
    return (
        f"exit code {result.returncode}\n"
        f"--- stdout ---\n{result.stdout}\n"
        f"--- stderr ---\n{result.stderr}"
    )


def test_bot_roster_api_integration_in_isolated_subprocess():
    result = _run_roster_integration_subprocess()
    assert result.returncode == 0, _subprocess_failure_output(result)
    assert "Ran 6 tests" in result.stderr, _subprocess_failure_output(result)


def test_preimported_store_server_identities_and_data_survive_roster_subprocess():
    store = importlib.import_module("mccode.store")
    server = importlib.import_module("mccode.server")
    package = sys.modules.get("mccode")
    assert package is not None
    before = (store, server, store.DATA, server.DATA)

    result = _run_roster_integration_subprocess()

    assert result.returncode == 0, _subprocess_failure_output(result)
    assert sys.modules.get("mccode.store") is before[0]
    assert sys.modules.get("mccode.server") is before[1]
    assert getattr(package, "store", None) is before[0]
    assert getattr(package, "server", None) is before[1]
    assert sys.modules["mccode.store"].DATA == before[2]
    assert sys.modules["mccode.server"].DATA == before[3]


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BotRosterApiTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
