import asyncio
import sys
import types
from pathlib import Path

from tools.file_crawler.sheets import HEADERS, SheetsSink, _dpapi_json


class Response:
    def __init__(self, code, data=None): self.status_code, self.data = code, data or {}
    def json(self): return self.data


def result(term="term", url="https://host.test/file"):
    return {"id": "1", "search_term": term, "hosting_site_url": "https://host.test", "date_uploaded": "today",
            "file_url": url, "date_source": "page", "found_at": "now"}


class FakeSheets:
    def __init__(self, rows=None, wrong_header=False, append_timeout=False):
        self.tabs = {"Crawler results"}; self.rows = rows or []; self.calls = []; self.wrong_header = wrong_header; self.append_timeout = append_timeout
    async def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if method == "GET" and "fields=sheets.properties" in url: return Response(200, {"sheets": [{"properties": {"title": x}} for x in self.tabs]})
        if method == "POST" and url.endswith(":batchUpdate"):
            self.tabs.add(kwargs["json"]["requests"][0]["addSheet"]["properties"]["title"]); return Response(200,{})
        if method == "GET" and "A1%3AD1" in url:
            return Response(200, {"values": [["bad"]] if self.wrong_header else ([HEADERS] if self.rows else [])})
        if method == "PUT": return Response(200,{})
        if method == "GET" and "A%3AD" in url: return Response(200, {"values": [HEADERS] + self.rows})
        if method == "POST" and ":append" in url:
            self.rows.extend(kwargs["json"]["values"])
            return Response(599,{}) if self.append_timeout else Response(200,{"updates": {"updatedRows": len(kwargs["json"]["values"])}})
        raise AssertionError((method, url))


def sink(tmp_path, fake, url="https://docs.google.com/spreadsheets/d/abcdefghijk123/edit"):
    s = SheetsSink({"spreadsheet_url": url, "credentials_path": "unused"}, tmp_path / "journal.sqlite")
    s._build_session = lambda: object()
    async def request(_session, method, request_url, **kwargs):
        return await fake.request(method, request_url, **kwargs)
    s._request = request
    return s


def test_initializes_header_and_appends_raw(tmp_path):
    fake = FakeSheets(); status = asyncio.run(sink(tmp_path, fake).flush([result()]))
    assert status["sent"] == 1 and fake.rows[0][3] == "https://host.test/file"
    append = next(call for call in fake.calls if ":append" in call[1])
    assert append[2]["params"]["valueInputOption"] == "RAW"
    assert any(call[0] == "PUT" and call[2]["json"]["values"] == [HEADERS] for call in fake.calls)


def test_repeated_flush_deduplicates(tmp_path):
    fake = FakeSheets(); s = sink(tmp_path, fake)
    asyncio.run(s.flush([result()])); asyncio.run(s.flush([result()]))
    assert len(fake.rows) == 1


def test_ambiguous_append_reconciles_before_retry(tmp_path):
    fake = FakeSheets(append_timeout=True); s = sink(tmp_path, fake)
    assert asyncio.run(s.flush([result()]))["queued"] == 1
    fake.append_timeout = False
    status = asyncio.run(s.flush([result()]))
    assert status["queued"] == 0 and len(fake.rows) == 1


def test_rejects_nonmatching_header(tmp_path):
    status = asyncio.run(sink(tmp_path, FakeSheets(wrong_header=True)).flush([result()]))
    assert "nonmatching header" in status["error"]


def test_target_change_has_independent_outbox(tmp_path):
    fake_a, fake_b = FakeSheets(append_timeout=True), FakeSheets()
    a = sink(tmp_path, fake_a); asyncio.run(a.flush([result()]))
    b = sink(tmp_path, fake_b, "anotherSheetID123")
    status = asyncio.run(b.flush([result()]))
    assert status["queued"] == 0 and len(fake_b.rows) == 1
    assert a._count("abcdefghijk123\0Crawler results") == 1


def test_dpapi_token_helper_uses_windows_decryption(tmp_path, monkeypatch):
    token = tmp_path / "google-token.dpapi"; token.write_bytes(b"encrypted")
    module = types.SimpleNamespace(CryptUnprotectData=lambda *_: (None, b'{"type":"authorized_user"}'))
    monkeypatch.setitem(sys.modules, "win32crypt", module)
    assert _dpapi_json(token) == {"type": "authorized_user"}


def test_status_has_ui_state_and_clear_400_action(tmp_path):
    fake = FakeSheets()
    async def rejected(_session, method, request_url, **kwargs):
        if method == "GET" and "fields=sheets.properties" in request_url: return Response(400)
        return await fake.request(method, request_url, **kwargs)
    s = sink(tmp_path, fake); s._request = rejected
    status = asyncio.run(s.flush([result()]))
    assert status["state"] == "error" and "Check the Sheet URL" in status["message"]
