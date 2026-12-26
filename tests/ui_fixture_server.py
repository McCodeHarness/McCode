"""Isolated deterministic UI QA server; never reads or writes production settings."""
import asyncio,tempfile
from pathlib import Path
import uvicorn
from mccode import store,agent

store.DATA=Path(tempfile.mkdtemp(prefix='mccode-ui-qa-'))
store.save_config(store.DEFAULT|{'workspace':str(store.DATA),'providers':[{'id':'fixture','name':'UI test fixture','base_url':'http://fixture','api_key':''}],'profiles':[{'id':'fixture','name':'Deterministic UI test','provider':'fixture','model':'fixture'}],'default_profile':'fixture'})

async def completion(cfg,profile,messages,tools=None,on_delta=None):
    text=next(m['content'] for m in reversed(messages) if m['role']=='user')
    await asyncio.sleep(8 if 'slow' in text.lower() else 1)
    result='Verified fixture response: '+text
    if on_delta:
        for part in result.split(' '):await on_delta(part+' ');await asyncio.sleep(.04)
    return {'role':'assistant','content':result},{}

agent.completion=completion
async def serve():
    from mccode import mobile
    from mccode.server import app
    mobile.save({'enabled':False,'token':'fixture-pairing-token','public_url':'http://127.0.0.1:5126/McCode/'})
    gateway=mobile.GatewayServer(uvicorn.Config(mobile.create_app('http://127.0.0.1:5125'),host='127.0.0.1',port=5126,loop='asyncio',lifespan='off'))
    backend=mobile.GatewayServer(uvicorn.Config(app,host='127.0.0.1',port=5125,loop='asyncio'))
    await asyncio.gather(backend.serve(),gateway.serve())

if __name__=='__main__':asyncio.run(serve())
