import asyncio,time,uuid

STATE={'connected':False,'active_target':'','url':'','tabs':[],'last_seen':0}
COMMANDS=[]
RESULTS={}
COMMAND_TTL=30
RESULT_TTL=30
MAX_PENDING=200
MAX_RESULTS=200

def available():return time.time()-STATE['last_seen']<5

def _prune():
    now=time.time()
    COMMANDS[:]=[item for item in COMMANDS if now-item.get('created',now)<=COMMAND_TTL][-MAX_PENDING:]
    stale=[key for key,item in RESULTS.items() if now-item.get('received',now)>RESULT_TTL]
    for key in stale:RESULTS.pop(key,None)
    if len(RESULTS)>MAX_RESULTS:
        for key,_ in sorted(RESULTS.items(),key=lambda pair:pair[1].get('received',0))[:len(RESULTS)-MAX_RESULTS]:
            RESULTS.pop(key,None)

def pending_commands():
    _prune()
    commands=list(COMMANDS);COMMANDS.clear()
    return commands

def complete(id,payload):
    _prune()
    item=dict(payload)
    item['received']=time.time()
    RESULTS[id]=item
    _prune()

def _drop_command(id):
    COMMANDS[:]=[item for item in COMMANDS if item.get('id')!=id]

async def command(action,**args):
    if not available():raise RuntimeError('Open McCode using its desktop shortcut to use the embedded browser.')
    _prune()
    id=uuid.uuid4().hex;COMMANDS.append({'id':id,'action':action,'created':time.time(),**args})
    try:
        for _ in range(100):
            if id in RESULTS:
                result=RESULTS.pop(id)
                result.pop('received',None)
                if result.get('error'):raise RuntimeError(result['error'])
                return result
            await asyncio.sleep(.1)
        raise TimeoutError('Desktop browser did not respond')
    finally:
        _drop_command(id)
