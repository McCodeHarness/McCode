import asyncio
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import httpx

from tools.file_crawler import Crawler, Store, validate_config
from tools.file_crawler.discovery import date_in_range, file_extension
from tools.file_crawler.discovery import search_urls


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_HEAD(self): self.do_GET(head=True)
    def do_GET(self, head=False):
        if self.path == "/":
            body = b'<meta itemprop="dateCreated" content="2026-10-20"><a href="/ok.pdf" data-upload-date="2026-10-20">ok</a><a href="/jump">jump</a>'
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers()
            if not head: self.wfile.write(body)
        elif self.path == "/jump": self.send_response(302); self.send_header("Location", "/ok.pdf"); self.end_headers()
        elif self.path == "/ok.pdf": self.send_response(200); self.send_header("Content-Type", "application/pdf"); self.end_headers()
        elif self.path == "/old.pdf": self.send_response(200); self.send_header("Content-Type", "application/pdf"); self.end_headers()
        else: self.send_error(404)


@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fixture); thread = threading.Thread(target=srv.serve_forever, daemon=True); thread.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown(); thread.join()


def cfg(seed, **more):
    return {"seeds": [seed], "terms": [], "extensions": ["pdf"], "allow_local_fixture": True, "repeat_seconds": 60, **more}


def test_validate_config_and_dates():
    assert validate_config(cfg("http://x"))["extensions"] == [".pdf"]
    assert validate_config({"terms": [], "seeds": [], "extensions": ["iso"]})["extensions"] == [".iso"]
    assert date_in_range("2026-10-20", None, None)
    assert not date_in_range("", __import__('datetime').date(2026, 1, 1), None)
    assert validate_config({"extensions": []})["extensions"] == []


def test_same_calendar_date_means_rolling_last_24_hours():
    today = datetime.now(timezone.utc).date().isoformat()
    conf = validate_config({"terms": [], "seeds": [], "extensions": ["pdf"], "start_date": today, "end_date": today})
    crawler = Crawler(Store(":memory:"), conf)
    start, end = crawler._date_bounds()
    assert conf["rolling_24h"]
    assert date_in_range((datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(), start, end)
    assert not date_in_range((datetime.now(timezone.utc) - timedelta(hours=25)).isoformat(), start, end)


def test_filetype_content_disposition():
    assert file_extension("https://example.test/download", {"content-disposition": 'attachment; filename="disk.iso"'}) == ".iso"


def test_bing_rss_provider_fixture():
    async def run():
        xml = b'<?xml version="1.0"?><rss><channel><item><link>https://public.example/file.pdf</link></item></channel></rss>'
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=xml))) as client:
            assert await search_urls(client, "bing", "filetype:pdf", [".pdf"]) == ["https://public.example/file.pdf"]
    asyncio.run(run())


def test_crawl_redirect_dedup_and_restart(tmp_path, server):
    store = Store(tmp_path / "crawler.sqlite")
    crawler = Crawler(store, cfg(server, start_date="2026-10-19", end_date="2026-10-21"))
    asyncio.run(crawler.cycle(asyncio.Event()))
    rows = store.results(); assert len(rows) == 1 and rows[0]["file_url"].endswith("ok.pdf")
    assert crawler.status["pages_checked"] >= 2
    again = Crawler(store, cfg(server, start_date="2026-10-19", end_date="2026-10-21")); asyncio.run(again.cycle(asyncio.Event()))
    assert len(store.results()) == 1


def test_stop_is_responsive(tmp_path, server):
    async def run():
        stop = asyncio.Event(); crawler = Crawler(Store(tmp_path / "x.sqlite"), cfg(server, repeat_seconds=60)); task = asyncio.create_task(crawler.run(stop)); await asyncio.sleep(.05); stop.set(); await asyncio.wait_for(task, 1); assert not crawler.status["running"]
    asyncio.run(run())

