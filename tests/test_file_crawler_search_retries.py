import asyncio,httpx,pytest
from tools.file_crawler.discovery import search_urls

def test_serper_retries_temporary_failure(monkeypatch):
    from tools.file_crawler import discovery
    async def no_sleep(*args):pass
    monkeypatch.setattr(discovery.asyncio,'sleep',no_sleep)
    calls=[]
    def handle(request):
        calls.append(request)
        return httpx.Response(500 if len(calls)<3 else 200,json={'organic':[{'link':'https://example.com/'}]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await search_urls(client,'google_serper','fixture',[],google_search_api_key='fixture')
    assert asyncio.run(run())==['https://example.com/']
    assert len(calls)==3

def test_serper_error_is_actionable_after_bounded_retries(monkeypatch):
    from tools.file_crawler import discovery
    async def no_sleep(*args):pass
    monkeypatch.setattr(discovery.asyncio,'sleep',no_sleep)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(503))) as client:
            return await search_urls(client,'google_serper','fixture',[],google_search_api_key='fixture')
    with pytest.raises(RuntimeError,match='after 3 attempts'):
        asyncio.run(run())

def test_serper_network_error_does_not_raise_name_error(monkeypatch):
    from tools.file_crawler import discovery
    async def no_sleep(*args):pass
    monkeypatch.setattr(discovery.asyncio,'sleep',no_sleep)
    def fail(request):raise httpx.ConnectError('fixture offline',request=request)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
            return await search_urls(client,'google_serper','fixture',[],google_search_api_key='fixture')
    with pytest.raises(RuntimeError,match='temporarily unreachable'):
        asyncio.run(run())
