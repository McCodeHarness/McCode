import asyncio,time,uuid

STATE={'connected':False,'active_target':'','url':'','tabs':[],'last_seen':0}
COMMANDS=[]
RESULTS={}

def available():return time.time()-STATE['last_seen']<5

async def command(action,**args):
    if not available():raise RuntimeError('Open McCode using its desktop shortcut to use the embedded browser.')
    id=uuid.uuid4().hex;COMMANDS.append({'id':id,'action':action,**args})
    for _ in range(100):
        if id in RESULTS:
            result=RESULTS.pop(id)
            if result.get('error'):raise RuntimeError(result['error'])
            return result
        await asyncio.sleep(.1)
    raise TimeoutError('Desktop browser did not respond')
