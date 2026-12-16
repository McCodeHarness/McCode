import asyncio,sys
from pathlib import Path
from mccode.mcp_client import MCPTools

def test_real_stdio_mcp():
    async def work():
        async with MCPTools({'test':{'command':sys.executable,'args':[str(Path(__file__).parent/'mcp_fixture.py')]}}) as mcp:
            assert len(mcp.tools)==1
            result=await mcp.call(mcp.tools[0]['function']['name'],{'a':19,'b':23})
            assert '42' in str(result)
    asyncio.run(work())

def test_real_http_mcp():
    import subprocess,socket,time,httpx
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    proc=subprocess.Popen([sys.executable,str(Path(__file__).parent/'mcp_fixture.py'),str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        url=f'http://127.0.0.1:{port}/mcp'
        for _ in range(50):
            try:httpx.get(url,timeout=.2);break
            except httpx.HTTPError:time.sleep(.1)
        async def work():
            async with MCPTools({'test':{'url':url}}) as mcp:
                result=await mcp.call(mcp.tools[0]['function']['name'],{'a':30,'b':12})
                assert '42' in str(result)
        asyncio.run(work())
    finally:proc.terminate();proc.wait(timeout=10)
