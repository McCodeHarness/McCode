import asyncio,gzip,zlib
import httpx,pytest
from tools.file_crawler import Crawler,Store

@pytest.mark.parametrize('encoding,compress',[('gzip',gzip.compress),('deflate',zlib.compress)])
def test_bounded_get_decodes_compressed_html_once(encoding,compress):
    html=b'<html><a href="/report.pdf">report</a></html>'
    async def run():
        def handle(request):
            return httpx.Response(200,headers={'Content-Type':'text/html','Content-Encoding':encoding,'Content-Length':str(len(compress(html)))},stream=httpx.ByteStream(compress(html)))
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            crawler=Crawler(Store(':memory:'),{})
            response=await crawler._bounded_get(client,'https://example.com/')
            assert response.content==html
            assert 'content-encoding' not in response.headers
            response=await crawler._bounded_get(client,'https://example.com/',limit=12)
            assert response.content==html[:12]
    asyncio.run(run())
