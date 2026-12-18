"""Offline check for the Windows distribution. Does not bind a port or load live credentials."""
from pathlib import Path
import json, os, tempfile, traceback

root = Path(__file__).resolve().parent
log = root / "package-check.txt"
try:
    with tempfile.TemporaryDirectory() as temp:
        os.environ["MCCODE_ROOT"] = temp
        (Path(temp) / "web").mkdir()
        from mccode import desktop, server, vault, store, tor_browser, first_use, voicestudio, desktop_privacy
        assert callable(first_use.ensure_ollama) and callable(voicestudio._ensure_installed)
        assert callable(desktop_privacy.ClipboardDialog.offer_gpg)
        from mccode import bot_setup, bot_runtime
        assert callable(bot_setup.ensure) and not bot_runtime.configured()
        assert callable(tor_browser.install_browser) and callable(desktop.TorPanel.bootstrap_finished)
        from tools.file_crawler import server as crawler
        from fastapi.testclient import TestClient
        assert (root / "web/index.html").is_file()
        assert TestClient(server.app).get("/api/health").status_code == 200
        cfg = store.config()
        assert len(cfg["profiles"]) == 64 and len(cfg["providers"]) == 30
        assert not vault.path().exists()
        assert desktop.QWebEngineView and crawler.create_app
        log.write_text("OK: desktop, web, server, vault, 64 profiles, 30 providers, File Scout.")
except Exception:
    log.write_text(traceback.format_exc(), encoding="utf8")
    raise
