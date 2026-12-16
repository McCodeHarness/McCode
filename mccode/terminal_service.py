"""Shared captured PowerShell session, optionally hosted by an elevated local broker."""
import asyncio,base64,contextlib,ctypes,hmac,json,os,secrets,socket,subprocess,sys,time,uuid
from pathlib import Path
import httpx
from . import store

def is_admin():
    return os.name=='nt' and bool(ctypes.windll.shell32.IsUserAnAdmin())

def auto_elevate_enabled():return os.name=='nt'

def hidden():return {'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}

def windows_shell(shell):
    """Resolve Windows shells independently of inherited PATH/ComSpec."""
    relative={'cmd':('cmd.exe',),'powershell':('WindowsPowerShell','v1.0','powershell.exe')}
    if shell not in relative:raise ValueError('shell must be powershell or cmd')
    root=Path(os.environ.get('SystemRoot') or os.environ.get('WINDIR') or r'C:\Windows')
    path=root.joinpath('System32',*relative[shell])
    if not path.is_file():raise RuntimeError(f'Windows {shell} executable is missing: {path}')
    return str(path)

class Terminal:
    def __init__(self):
        self.session_id=uuid.uuid4().hex;self.events=[];self.seq=0;self.process=None
        self.lock=asyncio.Lock();self.reader=None;self.done=None;self.current=None;self.cwd=str(store.ROOT);self.loop=None
        self.marker='MCCODE_'+secrets.token_hex(12)+':';self.background_tasks=set()
    def event(self,type,**values):
        self.seq+=1;self.events.append({'id':self.seq,'type':type,**values})
        self.events=self.events[-1200:]
    def state(self,after=0):
        return {'session_id':self.session_id,'elevated':is_admin(),'broker_ready':True,'busy':self.current is not None,'shell_alive':self.process is not None and self.process.returncode is None,'cwd':self.cwd,'events':[e for e in self.events if e['id']>after],'next':self.seq}
    async def start(self):
        if self.process and self.process.returncode is None:return
        script=r'''
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$env:ComSpec='MC_CMD_PATH'
$ErrorActionPreference='Stop'
function McPacket($value) { [Console]::WriteLine('MARKER'+[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($value|ConvertTo-Json -Compress -Depth 8)))); [Console]::Out.Flush() }
while($null -ne ($line=[Console]::ReadLine())) {
 try {
  $mc=ConvertFrom-Json $line
  if($mc.cwd){Set-Location -LiteralPath $mc.cwd}
  $ErrorActionPreference='Continue'
  $global:LASTEXITCODE=0
  if($mc.shell -eq 'cmd') { & $env:ComSpec /d /s /c $mc.command *>&1 | ForEach-Object { McPacket @{type='output';text=($_|Out-String -Width 200)} } }
  else { . ([ScriptBlock]::Create($mc.command)) *>&1 | ForEach-Object { McPacket @{type='output';text=($_|Out-String -Width 200)} } }
  $mcExit=if($null -eq $LASTEXITCODE){0}else{$LASTEXITCODE}
 } catch { McPacket @{type='output';text=($_|Out-String -Width 200)}; $mcExit=1 }
 McPacket @{type='done';exit_code=$mcExit;cwd=(Get-Location).Path}
}
'''.replace('MARKER',self.marker)
        script=script.replace('MC_CMD_PATH',windows_shell('cmd').replace("'","''"))
        encoded=base64.b64encode(script.encode('utf-16le')).decode()
        self.process=await asyncio.create_subprocess_exec(windows_shell('powershell'),'-NoLogo','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-EncodedCommand',encoded,cwd=self.cwd,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT,limit=1024*1024,**hidden())
        self.reader=asyncio.create_task(self.read(self.process));self.loop=asyncio.get_running_loop()
        self.event('status',text='Administrator PowerShell ready' if is_admin() else 'PowerShell ready',elevated=is_admin())
    async def read(self,process):
        try:
            while True:
                line=await process.stdout.readline()
                if not line:break
                text=line.decode('utf-8','replace')
                if self.marker not in text:
                    if text.strip():self.event('output',text=text[-60000:])
                    continue
                try:packet=json.loads(base64.b64decode(text.split(self.marker,1)[1]).decode('utf-8'))
                except (ValueError,UnicodeError):continue
                if packet['type']=='output':
                    value=str(packet.get('text',''))[-60000:];self.event('output',text=value)
                    if self.current is not None:self.current['output']=(self.current['output']+value)[-60000:]
                elif packet['type']=='done':
                    self.cwd=packet.get('cwd',self.cwd)
                    if self.done and not self.done.done():self.done.set_result(packet)
        finally:
            if self.done and not self.done.done():self.done.set_exception(RuntimeError('Terminal ended before command completed.'))
    async def execute(self,a):
        command=a.get('command','');shell=a.get('shell','powershell');timeout=float(a.get('timeout',120))
        if not command.strip():raise ValueError('Command is empty')
        if shell not in ('powershell','cmd'):raise ValueError('shell must be powershell or cmd')
        if not 0<timeout<=600:raise ValueError('timeout is in seconds; maximum 600')
        cwd=str(Path(a.get('cwd') or self.cwd).resolve())
        if not Path(cwd).is_dir():raise ValueError('Working directory does not exist')
        if a.get('background'):return await self.background(command,shell,cwd)
        async with self.lock:
            if self.process and self.loop is not asyncio.get_running_loop():await self.kill()
            if not self.process or self.process.returncode is not None:self.cwd=cwd
            await self.start();self.current={'output':''};self.done=asyncio.get_running_loop().create_future()
            from .file_changes import FileChanges
            watcher=FileChanges(cwd).start()
            self.event('command',command=command,cwd=cwd,shell=shell,elevated=is_admin())
            try:
                self.process.stdin.write((json.dumps({'command':command,'shell':shell,'cwd':cwd})+'\n').encode('utf-8'));await self.process.stdin.drain()
                packet=await asyncio.wait_for(asyncio.shield(self.done),timeout)
                modified=await asyncio.to_thread(watcher.stop)
                result={'exit_code':packet['exit_code'],'output':self.current['output'],'cwd':self.cwd,'elevated':is_admin(),'modified_files':modified}
                if modified:self.event('files_changed',modified_files=modified,chat_id=a.get('chat_id'))
                self.event('exit',exit_code=result['exit_code'],cwd=self.cwd)
                return result
            except asyncio.TimeoutError:
                await self.kill();raise TimeoutError(f'Command exceeded {timeout:g} seconds; terminal was stopped.')
            except asyncio.CancelledError:
                await self.kill();raise
            finally:
                await asyncio.to_thread(watcher.stop)
                self.current=None
                if self.done and self.done.done():
                    with contextlib.suppress(BaseException):self.done.exception()
                self.done=None
    async def kill(self):
        process=self.process
        if process and process.returncode is None:
            killer=await asyncio.create_subprocess_exec('taskkill','/PID',str(process.pid),'/T','/F',stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL,**hidden());await killer.wait()
            with contextlib.suppress(Exception):await asyncio.wait_for(process.wait(),5)
        if self.reader:
            with contextlib.suppress(BaseException):await asyncio.wait_for(self.reader,3)
        self.process=None;self.reader=None;self.loop=None;self.event('status',text='Terminal stopped')
    async def relaunch(self):
        await self.kill()
        async with self.lock:await self.start()
        return self.state()
    async def background(self,command,shell,cwd):
        log=store.DATA/('process-'+secrets.token_hex(6)+'.log')
        args=[windows_shell('cmd'),'/d','/s','/c',command] if shell=='cmd' else [windows_shell('powershell'),'-NoProfile','-NonInteractive','-Command',command]
        with log.open('wb') as out:
            p=subprocess.Popen(args,cwd=cwd,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP)
        self.event('command',command=command,cwd=cwd,shell=shell,elevated=is_admin())
        self.event('output',text=f'Background process {p.pid}; log: {log}\n')
        task=asyncio.create_task(self.follow_background(p,log));self.background_tasks.add(task);task.add_done_callback(self.background_tasks.discard)
        return {'started':True,'pid':p.pid,'log':str(log),'elevated':is_admin(),'message':'Running in background. Verify its health and log separately.'}
    async def follow_background(self,process,log):
        position=0
        while True:
            with log.open('rb') as source:
                source.seek(position);content=source.read(60000);position=source.tell()
            if content:self.event('output',text=content.decode('utf-8','replace'),pid=process.pid)
            if process.poll() is not None and not content:break
            await asyncio.sleep(.5)

_terminal=None
def terminal():
    global _terminal
    if _terminal is None:_terminal=Terminal()
    return _terminal

def metadata_path():return store.DATA/'terminal-broker'/'connection.json'
def metadata():
    try:return json.loads(metadata_path().read_text('utf-8'))
    except (OSError,ValueError):return None
async def broker_request(action,data=None,after=0):
    meta=metadata()
    if not meta:return None
    async with httpx.AsyncClient(timeout=650 if action=='run' else 8,trust_env=False) as c:
        url=f"http://127.0.0.1:{int(meta['port'])}/{action}"
        headers={'Authorization':'Bearer '+meta['token']}
        try:r=await c.get(url,params={'after':after},headers=headers) if data is None else await c.post(url,json=data,headers=headers)
        except httpx.ConnectError:return None
        if r.is_error:raise RuntimeError(r.json().get('detail','Elevated terminal request failed'))
        return r.json()
async def state(after=0):
    remote=await broker_request('state',after=after)
    return remote if remote is not None else terminal().state(after)
async def execute(a):
    timeout=float(a.get('timeout',120))
    if not 0<timeout<=600:raise ValueError('timeout is in SECONDS, not milliseconds (maximum 600). Use background=true for persistent jobs.')
    remote=await broker_request('run',a)
    if remote is not None:return remote
    if auto_elevate_enabled() and not is_admin():
        await elevate()
        remote=await broker_request('run',a)
        if remote is None:raise RuntimeError('Administrator terminal did not respond after Windows granted elevation.')
        return remote
    return await terminal().execute(a)
async def relaunch():
    remote=await broker_request('relaunch',{})
    return remote if remote is not None else await terminal().relaunch()
async def stop():
    remote=await broker_request('stop',{})
    if remote is not None:return remote
    await terminal().kill();return terminal().state()

async def elevate():
    if is_admin():await terminal().start();return terminal().state()
    ready=await broker_request('state')
    if ready is not None:return ready
    path=metadata_path();path.parent.mkdir(parents=True,exist_ok=True)
    identity=os.environ.get('USERDOMAIN','')+'\\'+os.environ['USERNAME']
    acl=await asyncio.create_subprocess_exec('icacls',str(path.parent),'/inheritance:r','/grant:r',identity+':(OI)(CI)F','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F',stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.PIPE,**hidden())
    _,error=await acl.communicate()
    if acl.returncode:raise RuntimeError('Cannot protect terminal broker folder: '+error.decode('utf-8','replace'))
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    path.write_text(json.dumps({'port':port,'token':secrets.token_urlsafe(32)}),'utf-8')
    from .tools import python_executable
    exe=python_executable()
    args=['-m','mccode.terminal_service','--broker',str(path)]
    quote=lambda s:"'"+str(s).replace("'","''")+"'"
    # ArgumentList is one correctly Windows-quoted command line; no user commands enter it.
    command='Start-Process -FilePath '+quote(exe)+' -ArgumentList '+quote(subprocess.list2cmdline(args))+' -WorkingDirectory '+quote(store.ROOT)+' -Verb RunAs -WindowStyle Hidden -ErrorAction Stop'
    encoded=base64.b64encode(command.encode('utf-16le')).decode()
    launcher=await asyncio.create_subprocess_exec(windows_shell('powershell'),'-NoProfile','-NonInteractive','-EncodedCommand',encoded,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.PIPE,**hidden())
    try:
        for _ in range(90):
            ready=await broker_request('state')
            if ready is not None:
                await terminal().kill();return ready
            if launcher.returncode not in (None,0):raise RuntimeError('Windows did not grant elevation. The terminal remains Standard.')
            await asyncio.sleep(.5)
        raise RuntimeError('Administrator terminal did not start. Complete the Windows UAC prompt if it is open.')
    finally:
        if launcher.returncode is not None:await launcher.communicate()

def broker_main(path):
    import uvicorn
    from fastapi import FastAPI,Request,HTTPException
    from fastapi.responses import JSONResponse
    if not is_admin():raise RuntimeError('Terminal broker requires Windows administrator elevation')
    meta=json.loads(Path(path).read_text('utf-8'));app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    @app.middleware('http')
    async def auth(request,call_next):
        if request.headers.get('origin') or request.headers.get('host')!=f"127.0.0.1:{meta['port']}" or not hmac.compare_digest(request.headers.get('authorization',''),'Bearer '+meta['token']):return JSONResponse({'detail':'Unauthorized'},401)
        return await call_next(request)
    @app.get('/state')
    async def get_state(after:int=0):return terminal().state(after)
    @app.post('/run')
    async def run(request:Request):
        try:return await terminal().execute(await request.json())
        except Exception as exc:raise HTTPException(400,str(exc))
    @app.post('/stop')
    async def kill():await terminal().kill();return terminal().state()
    @app.post('/relaunch')
    async def restart():return await terminal().relaunch()
    uvicorn.run(app,host='127.0.0.1',port=int(meta['port']),log_level='warning',loop='asyncio')

if __name__=='__main__':broker_main(sys.argv[sys.argv.index('--broker')+1])
