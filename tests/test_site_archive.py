import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from tools.file_crawler import site_archive as archive
from tools.file_crawler.server import create_app


def test_public_archive(tmp_path, monkeypatch):
    calls = []
    async def resolve(host):
        assert host == "example.org"
        return "93.184.216.34"

    def respond(req):
        assert req.url.host == "93.184.216.34"
        assert req.headers["host"] == "example.org"
        assert req.extensions["sni_hostname"] == "example.org"
        assert "cookie" not in req.headers
        calls.append(req.url.path)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        if req.url.path == "/":
            return httpx.Response(200, headers={"Set-Cookie":"id=discard", "Content-Type":"text/html"},
                text="""<title>Sample</title><h1>Home</h1><script>excluded</script>
                <form>excluded</form><a href="/about?utm_source=ad#info">About</a>
                <a href="/private">Private</a><a href="/redirect">Elsewhere</a>
                <a href="https://other.com/">Other</a><img src="/logo.png">""")
        if req.url.path == "/redirect":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/"})
        if req.url.path == "/logo.png":
            return httpx.Response(200, content=b"img", headers={"content-type":"image/png"})
        return httpx.Response(200, text="About us")

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(archive.httpx, "AsyncClient", lambda **kwargs:client)
    monkeypatch.setattr(archive, "resolve", resolve)
    monkeypatch.setattr(archive, "DELAY", 0)
    async def run():
        a = archive.Archive()
        a.start({"folder":str(tmp_path),"url":"https://example.org/", "media":True})
        await a.task
        assert a.status["state"] == "Complete"
        assert a.status["saved"] == 3
        assert a.status["skipped"] == 2
        root = Path(a.status["output"])
        items = [json.loads(row) for row in (root/"manifest.jsonl").read_text().splitlines()]
        assert items[0]["headings"] == ["Home"]
        assert "excluded" not in (root/items[0]["file"]).read_text()
        assert (root/items[-1]["file"]).read_bytes() == b"img"
        assert calls == ["/robots.txt", "/", "/about", "/redirect", "/logo.png"]
    asyncio.run(run())


def test_site_archive_local_controls(tmp_path):
    with TestClient(create_app(tmp_path),base_url="http://127.0.0.1:5127") as c:
        assert "Website archive" in c.get("/").text
        assert c.post("/api/archive/start", json={}).status_code == 403
        headers = {"X-File-Scout":"1"}
        bad = {"url":"https://example.org/", "folder":"relative"}
        assert c.post("/bots/main/api/archive/start", json=bad, headers=headers).status_code == 400
        assert not c.get("/api/archive").json()["running"]
    for value in ("file:///c:/tmp", "https://a:b@example.org", "http://example.org:8080"):
        assert not archive.clean(value)
    with pytest.raises(ValueError):
        asyncio.run(archive.resolve("127.0.0.1"))
