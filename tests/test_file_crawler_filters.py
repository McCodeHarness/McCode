import asyncio
import httpx
from tools.file_crawler import Crawler, Store, validate_config


def test_optional_search_fields():
    assert validate_config({'extensions': []})['extensions'] == []
    for fields in ({'file_name':'report'}, {'web_text':'needle'}, {'extensions':['pdf']}, {'file_name':'report','web_text':'needle','extensions':['pdf']}):
        c = Crawler(Store(':memory:'), fields)
        assert c._queries()


def test_filename_matching():
    c = Crawler(Store(':memory:'), {'file_name':'report*.PDF'})
    assert c._file_matches('https://example.com/report%202026.pdf')
    assert not c._file_matches('https://example.com/other.pdf')
    c = Crawler(Store(':memory:'), {'file_name':'report'})
    assert c._file_matches('https://example.com/download', {'content-disposition':'attachment; filename="REPORT.zip"'})


def visit(config, html):
    async def run():
        store = Store(':memory:')
        c = Crawler(store, {'allow_local_fixture':True, **config})
        def handle(r):
            return httpx.Response(200, headers={'content-type':'text/html'}, text=html if r.url.path != '/robots.txt' else '')
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            await c._visit(client, {'url':'http://127.0.0.1/page','search_term':'','depth':0}, asyncio.Event())
        return store.results()
    return asyncio.run(run())


def test_source_text_only_matches_comments_and_scripts():
    rows = visit({'web_text':'SecretMarker','extensions':[]}, '<script>const x="SECRETMARKER";</script>')
    assert len(rows) == 1 and rows[0]['file_url'].endswith('/page')
    assert not visit({'web_text':'absent'}, '<!-- SecretMarker -->')


def test_combined_filters_require_matching_source_and_filename_and_type():
    html = '<!-- NEEDLE --><a href="/report.pdf">report</a><a href="/other.pdf">other</a><a href="/report.zip">zip</a>'
    rows = visit({'web_text':'needle','file_name':'report','extensions':['pdf']}, html)
    assert len(rows) == 1 and rows[0]['file_url'].endswith('/report.pdf')
    assert not visit({'web_text':'absent','file_name':'report','extensions':['pdf']}, html)


def test_dates_still_apply_to_web_pages():
    assert not visit({'web_text':'needle','start_date':'2026-01-01','end_date':'2026-12-31'}, '<!-- needle -->')
    assert visit({'web_text':'needle','start_date':'2026-01-01','end_date':'2026-12-31'}, '<meta itemprop="dateCreated" content="2026-10-20"><!-- needle -->')
