import asyncio,json
from datetime import datetime,timezone
import httpx
from tools.file_crawler import Crawler,Store
from tools.file_crawler.discovery import jsonld_file_metadata,drive_preview_extension,drive_download

def test_jsonld_dates_are_bound_to_one_file_in_root_or_nested_objects():
    asset={'@type':'DataDownload','contentUrl':'https://example.com/file.pdf','uploadDate':'2026-10-20T12:00:00Z'}
    for value in [asset,{'@graph':[asset]},{'@type':'Dataset','distribution':[asset]}]:
        html='<script type="application/ld+json">'+json.dumps(value)+'</script>'
        assert jsonld_file_metadata(html,'https://example.com/file.pdf','upload_only')==('2026-10-20T12:00:00Z','upload')
        assert jsonld_file_metadata(html,'https://example.com/other.pdf','upload_only')==('','')
    page='<meta itemprop="dateCreated" content="2026-10-20"><a href="https://example.com/file.pdf">file</a>'
    assert jsonld_file_metadata(page,'https://example.com/file.pdf','upload_only')==('','')

def test_google_drive_host_is_exact():
    html='<meta property="og:title" content="public-disk.iso">'
    assert drive_preview_extension(html,'https://drive.google.com/file/d/id/view')=='.iso'
    assert drive_preview_extension(html,'https://drive.google.com.unrelated.example/file/d/id/view')==''
    url='https://drive.google.com.unrelated.example/file/d/id/view'
    assert drive_download(url)==url

def test_secrets_are_not_persisted_by_engine_and_local_days_use_timezone(tmp_path):
    store=Store(tmp_path/'state.sqlite3');store.set_config({'preserve':'setting'})
    crawler=Crawler(store,{'extensions':['pdf'],'brave_api_key':'fixture-secret','start_date':'2026-10-19','end_date':'2026-10-20','timezone':'America/New_York'})
    assert store.get_config()=={'preserve':'setting'}
    start,end=crawler._date_bounds()
    assert start==datetime(2026,10,19,4,tzinfo=timezone.utc)
    assert end.hour==3 and end.day==21

def test_http_body_limit_does_not_trust_range(tmp_path):
    class Stream(httpx.AsyncByteStream):
        def __init__(self):self.read=0
        async def __aiter__(self):
            for _ in range(100):self.read+=1;yield b'x'*100
    async def run():
        stream=Stream()
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request:httpx.Response(200,stream=stream))) as client:
            crawler=Crawler(Store(tmp_path/'state.sqlite3'),{'extensions':['pdf']})
            response=await crawler._bounded_get(client,'https://example.com/',limit=150)
            assert len(response.content)<=150
            assert stream.read<100
    asyncio.run(run())

def test_frontier_recovers_interrupted_work_and_revisits_completed_pages(tmp_path):
    path=tmp_path/'resume.sqlite3';store=Store(path)
    store.enqueue('https://example.com/catalog','test')
    assert len(store.next_links(1))==1
    store.close();store=Store(path)
    assert len(store.next_links(1))==1
    store.finish_link('https://example.com/catalog')
    store.enqueue('https://example.com/catalog','test')
    assert len(store.next_links(1))==1
