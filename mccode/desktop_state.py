import asyncio,os,threading,time,uuid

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

_ACTIVE_SERVER=None

def heartbeat_expired(now,started,last_seen,startup_grace=45.0,heartbeat_timeout=15.0):
    if last_seen:
        return now-last_seen>=heartbeat_timeout
    return now-started>=startup_grace

def attach_server(server):
    global _ACTIVE_SERVER
    server.mccode_shutdown_requested=threading.Event()
    _ACTIVE_SERVER=server
    return server

def detach_server(server):
    global _ACTIVE_SERVER
    if _ACTIVE_SERVER is server:_ACTIVE_SERVER=None

def request_shutdown():
    server=_ACTIVE_SERVER
    event=getattr(server,'mccode_shutdown_requested',None) if server is not None else None
    if event is None:return {'accepted':False,'reason':'Desktop shutdown supervision is not active'}
    event.set()
    return {'accepted':True}

class DesktopHeartbeatWatchdog:
    def __init__(self,server,startup_grace=45.0,heartbeat_timeout=15.0,interval=1.0,force_after=5.0,time_fn=time.time,sleep_fn=time.sleep,exit_fn=os._exit):
        self.server=server
        self.startup_grace=startup_grace
        self.heartbeat_timeout=heartbeat_timeout
        self.interval=interval
        self.force_after=force_after
        self.time=time_fn
        self.sleep=sleep_fn
        self.exit_fn=exit_fn
        self.started=self.time()
        self.shutdown_started=False
        self.thread=None
    def start(self):
        attach_server(self.server)
        self.thread=threading.Thread(target=self.run,name='McCodeDesktopHeartbeat',daemon=True)
        self.thread.start()
        return self
    def due(self):
        event=getattr(self.server,'mccode_shutdown_requested',None)
        if event is not None and event.is_set():return True
        return heartbeat_expired(self.time(),self.started,STATE.get('last_seen') or 0,self.startup_grace,self.heartbeat_timeout)
    def run(self):
        while not getattr(self.server,'should_exit',False):
            if self.due():
                self.initiate_shutdown()
                return
            self.sleep(self.interval)
    def initiate_shutdown(self):
        if self.shutdown_started:return
        self.shutdown_started=True
        self.server.should_exit=True
        threading.Thread(target=self.force_if_needed,name='McCodeDesktopShutdownForce',daemon=True).start()
    def force_if_needed(self):
        self.sleep(self.force_after)
        self.exit_fn(0)

def start_watchdog(server,**kwargs):
    return DesktopHeartbeatWatchdog(server,**kwargs).start()
