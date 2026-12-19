import asyncio
import base64
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from tools.file_crawler import site_archive as archive
from tools.file_crawler.browser_archive import (TorArchiveClient, archive_browser_kind, is_onion_url,
                                                 remote_value_to_python, unpack_fetch_result)
from tools.file_crawler.server import create_app


class FakeBrowserClient:
    def __init__(self):
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def fetch(self, url, cap):
        path = urlsplit(url).path
        self.calls.append(path)
        if path == "/robots.txt":
            return 200, {"content-type": "text/plain"}, b"User-agent: *\nDisallow: /private\n", "", False
        if path == "/":
            return 200, {"content-type": "text/html"}, b"""<title>Sample</title><h1>Home</h1><script>excluded</script>
                <form>excluded</form><a href="/about?utm_source=ad#info">About</a>
                <a href="/private">Private</a><a href="/redirect">Elsewhere</a>
                <a href="https://other.com/">Other</a><img src="/logo.png">""", "", False
        if path == "/redirect":
            return 200, {"content-type": "text/html"}, b"", "http://127.0.0.1/", True
        if path == "/logo.png":
            return 200, {"content-type": "image/png"}, b"img", "", False
        return 200, {"content-type": "text/plain"}, b"About us", "", False


def test_public_archive_uses_integrated_chromium_route(tmp_path, monkeypatch):
    client = FakeBrowserClient()
    opened = []

    async def resolve(host):
        assert host == "example.org"
        return "93.184.216.34"

    async def open_client(seed):
        opened.append((seed, archive.archive_browser_kind(seed)))
        return client

    monkeypatch.setattr(archive, "resolve", resolve)
    monkeypatch.setattr(archive, "open_archive_client", open_client)
    monkeypatch.setattr(archive, "DELAY", 0)

    async def run():
        a = archive.Archive()
        a.start({"folder": str(tmp_path), "url": "https://example.org/", "media": True})
        await a.task
        assert opened == [("https://example.org/", "chromium")]
        assert a.status["browser"] == "chromium"
        assert a.status["state"] == "Complete"
        assert a.status["saved"] == 3
        assert a.status["skipped"] == 2
        root = Path(a.status["output"])
        items = [json.loads(row) for row in (root / "manifest.jsonl").read_text().splitlines()]
        assert items[0]["headings"] == ["Home"]
        assert "excluded" not in (root / items[0]["file"]).read_text()
        assert (root / items[-1]["file"]).read_bytes() == b"img"
        assert client.calls == ["/robots.txt", "/", "/about", "/redirect", "/logo.png"]

    asyncio.run(run())


def test_onion_archive_skips_local_dns_and_uses_tor_route(tmp_path, monkeypatch):
    client = FakeBrowserClient()
    opened = []
    resolved = []
    onion = "http://" + "a" * 56 + ".onion/"

    async def resolve(host):
        resolved.append(host)
        return "93.184.216.34"

    async def open_client(seed):
        opened.append((seed, archive.archive_browser_kind(seed)))
        return client

    monkeypatch.setattr(archive, "resolve", resolve)
    monkeypatch.setattr(archive, "open_archive_client", open_client)
    monkeypatch.setattr(archive, "DELAY", 0)

    async def run():
        a = archive.Archive()
        a.start({"folder": str(tmp_path), "url": onion, "media": False, "limit": 1})
        await a.task
        assert opened == [(onion, "tor")]
        assert resolved == []
        assert a.status["browser"] == "tor"

    asyncio.run(run())


def test_tor_archive_network_error_falls_back_to_visible_navigation():
    client = TorArchiveClient("http://" + "a" * 56 + ".onion/")
    client.socket = object()
    client.context = "archive-tab"
    navigations = []
    evaluations = []

    async def request(method, params, timeout=30):
        assert method == "browsingContext.navigate"
        navigations.append(params["url"])
        return {}

    async def evaluate(expression, timeout=35):
        evaluations.append(expression)
        if "mccodeArchiveFetch" in expression:
            return {"error": "NetworkError when attempting to fetch resource."}
        return {"status": 200, "headers": {"content-type": "text/html"},
                "body": base64.b64encode(b"<title>Onion</title>").decode(),
                "finalUrl": navigations[-1], "redirected": False}

    client._request = request
    client.evaluate = evaluate
    url = "http://" + "a" * 56 + ".onion/robots.txt"
    status, headers, body, final_url, redirected = asyncio.run(client.fetch(url, 1024))
    assert (status, headers["content-type"], body, final_url, redirected) == (
        200, "text/html", b"<title>Onion</title>", url, False)
    assert client.navigation_fallback is True
    assert navigations == [url]
    assert "mccodeArchiveFetch" in evaluations[0]
    assert "mccodeArchiveNavigationPayload" in evaluations[1]


def test_browser_result_deserialization():
    remote = {"type": "object", "value": [
        ["status", {"type": "number", "value": 200}],
        ["headers", {"type": "object", "value": [["content-type", {"type": "string", "value": "text/html"}]]}],
        ["body", {"type": "string", "value": base64.b64encode(b"hello").decode()}],
        ["finalUrl", {"type": "string", "value": "https://example.org/"}],
        ["redirected", {"type": "boolean", "value": False}],
    ]}
    result = remote_value_to_python(remote)
    assert unpack_fetch_result(result) == (200, {"content-type": "text/html"}, b"hello", "https://example.org/", False)


def test_site_archive_local_controls(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:5127") as c:
        assert "Website archive" in c.get("/").text
        assert "Tor Browser for .onion" in c.get("/").text
        assert c.post("/api/archive/start", json={}).status_code == 403
        headers = {"X-File-Scout": "1"}
        bad = {"url": "https://example.org/", "folder": "relative"}
        assert c.post("/bots/main/api/archive/start", json=bad, headers=headers).status_code == 400
        assert not c.get("/api/archive").json()["running"]
    for value in ("file:///c:/tmp", "https://a:b@example.org", "http://example.org:8080"):
        assert not archive.clean(value)
    assert archive.clean("http://" + "a" * 56 + ".onion/")
    assert is_onion_url("http://" + "a" * 56 + ".onion/")
    assert archive_browser_kind("https://example.org/") == "chromium"
    assert archive_browser_kind("http://" + "a" * 56 + ".onion/") == "tor"
    with pytest.raises(ValueError):
        asyncio.run(archive.resolve("127.0.0.1"))
