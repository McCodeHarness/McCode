"""Paired phone gateway: mirrors the desktop UI; all work stays on the PC."""
import asyncio,contextlib,hmac,json,os,re,secrets,shutil,socket,time
from pathlib import Path
import httpx,uvicorn
from urllib.parse import urlsplit
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import HTMLResponse,JSONResponse,Response,StreamingResponse
from starlette.background import BackgroundTask
from . import store
from .tools import hidden_process_options

PORT=5124
_server=None
_task=None
_remote=None
_reader=None
_remote_url=None
_remote_state='off'

def settings():
    path=store.DATA/'mobile.json'
    if path.exists():return json.loads(path.read_text('utf-8'))
    value={'enabled':False,'token':secrets.token_urlsafe(32),'remote_enabled':False}
    path.write_text(json.dumps(value,indent=2),'utf-8');return value

def save(value):
    path=store.DATA/'mobile.json';tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,indent=2),'utf-8');tmp.replace(path)

def devices():
    now=time.time()
    entries=settings().get('devices',{})
    return {'host':socket.gethostname(),'devices':[
        {'id':key,'name':item['name'],'last_seen':item['last_seen'],
         'recent':now-item['last_seen']<90}
        for key,item in sorted(entries.items(),key=lambda pair:pair[1]['last_seen'],reverse=True)
    ]}

def forget_device(device_id):
    cfg=settings()
    if not cfg.get('devices',{}).pop(device_id,None):return False
    save(cfg)
    return True

def info():
    cfg=settings();addresses={'127.0.0.1'}
    try:addresses.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:pass
    urls=[f'http://{ip}:{PORT}' for ip in sorted(addresses) if ':' not in ip and not ip.startswith('169.254.')]
    state=_remote_state
    if cfg.get('public_url'):
        state='IIS route configured' if (store.DATA/'iis-installed.json').exists() and json.loads((store.DATA/'iis-installed.json').read_text('utf-8-sig')).get('ok') else 'IIS route setup pending'
    return {'enabled':bool(_task and not _task.done()),'url':f'http://127.0.0.1:{PORT}','lan_urls':urls,'token':cfg['token'],'remote_url':cfg.get('public_url') or _remote_url,'remote_state':state}

PAIR='''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pair McCode²</title><style>body{background:#130d18;color:#f5eff8;font:17px system-ui;margin:12vh auto;padding:24px;max-width:460px}h1{color:#e4a8e0}input,button{box-sizing:border-box;width:100%;padding:15px;margin:10px 0;border-radius:10px;border:1px solid #674477;background:#211629;color:inherit}input:focus{outline:2px solid #c36ac2;outline-offset:2px}button{background:#8A2580;color:#fff7ff;border-color:#a9479f}p{line-height:1.5}</style></head><body><h1>McCode²</h1><p>Your workspace runs on your computer. Enter the pairing code shown under Phone companion on the PC.</p><form><input id="deviceName" type="text" maxlength="80" placeholder="Device name (optional)" aria-label="Device name"><input id="token" type="password" autocomplete="off" placeholder="Pairing code" aria-label="Pairing code" required><button>Connect to my PC</button></form><p id="error" role="alert"></p><script>const input=document.querySelector('#token');if(location.hash){input.value=decodeURIComponent(location.hash.slice(1));history.replaceState(null,'',location.pathname)}document.querySelector('form').onsubmit=async e=>{e.preventDefault();try{const r=await fetch('pair',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:input.value.trim(),name:document.querySelector('#deviceName').value.trim()})});if(!r.ok)throw Error('Pairing code did not match');location.replace('./')}catch(err){document.querySelector('#error').textContent=err.message}};</script></body></html>'''

def create_app(upstream_url='http://127.0.0.1:5123'):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    def pair_html():
        prefix=urlsplit(settings().get('public_url','')).path.rstrip('/')
        return PAIR.replace("fetch('pair',","fetch("+json.dumps(prefix+'/pair')+",").replace("location.replace('./')","location.replace("+json.dumps(prefix+'/')+")")
    @app.middleware('http')
    async def paired(request,call_next):
        prefix=urlsplit(settings().get('public_url','')).path.rstrip('/')
        if prefix and (request.scope['path']==prefix or request.scope['path'].startswith(prefix+'/')):
            request.scope['path']=request.scope['path'][len(prefix):] or '/'
            request.scope['raw_path']=request.scope['path'].encode()
        if request.url.path=='/pair':return await call_next(request)
        supplied=request.cookies.get('mccode_phone','')
        authorization=request.headers.get('authorization','')
        if authorization.startswith('Bearer '):supplied=authorization[7:]
        cfg=settings()
        device=next((item for item in cfg.get('devices',{}).values()
                     if supplied and hmac.compare_digest(supplied,item['session'])),None)
        if not supplied or (not device and not hmac.compare_digest(supplied,cfg['token'])):
            if request.url.path=='/':return HTMLResponse(pair_html(),status_code=401)
            return JSONResponse({'detail':'Pair this phone with McCode first'},401)
        origin=request.headers.get('origin')
        public=urlsplit(settings().get('public_url',''))
        allowed={str(request.base_url).rstrip('/')}
        if public.netloc:allowed.add(public.scheme+'://'+public.netloc)
        if origin and origin.rstrip('/') not in allowed:
            return JSONResponse({'detail':'Foreign origin'},403)
        if device and time.time()-device['last_seen']>=30:
            device['last_seen']=time.time()
            save(cfg)
        result=await call_next(request)
        result.headers['Cache-Control']='no-store'
        result.headers['X-Content-Type-Options']='nosniff'
        return result

    @app.get('/pair')
    async def pair_page():return HTMLResponse(pair_html(),headers={'Cache-Control':'no-store'})

    @app.post('/pair')
    async def pair(request:Request):
        value=await request.json()
        if not isinstance(value,dict):raise HTTPException(400,'Expected pairing details')
        token=str(value.get('token') or '')
        cfg=settings()
        if not hmac.compare_digest(token,cfg['token']):raise HTTPException(401,'Pairing code did not match')
        name=str(value.get('name') or '').strip()[:80] or 'Paired browser'
        session=secrets.token_urlsafe(32)
        cfg.setdefault('devices',{})[secrets.token_hex(16)]={
            'name':name,'session':session,'last_seen':time.time()}
        save(cfg)
        response=JSONResponse({'paired':True})
        prefix=urlsplit(cfg.get('public_url','')).path.rstrip('/')
        response.set_cookie('mccode_phone',session,max_age=60*60*24*365,path=prefix or '/',httponly=True,secure=request.url.scheme=='https',samesite='strict')
        response.headers['Cache-Control']='no-store';return response

    @app.get('/phone/events/{id}')
    async def poll_events(id:str,after:int=-1):
        from .server import RUNS
        if id not in RUNS:raise HTTPException(404,'Run ended or server restarted')
        run=RUNS[id]
        available=[]
        for _ in range(20):
            available=run['events'].items_from(max(0,after+1))
            if available or run['task'].done():break
            await asyncio.sleep(.25)
        batch=available[:250]
        return {'events':[{'id':sequence,'data':event} for sequence,event in batch],
                'done':run['task'].done() and len(available)<=len(batch)}

    @app.api_route('/{path:path}',methods=['GET','POST','PUT','PATCH','DELETE','HEAD'])
    async def proxy(path:str,request:Request):
        if path=='':
            html=(store.ROOT/'web'/'index.html').read_text('utf-8')
            prefix=urlsplit(settings().get('public_url','')).path.rstrip('/')
            transport='<script>window.MCCODE_PHONE_PREFIX='+json.dumps(prefix)+';</script><script src="/static/phone-transport.js"></script>'
            html=re.sub(r'<script src="/static/app\.js(?:\?[^"]*)?"></script>',
                        lambda match:transport+match[0],html,count=1)
            if prefix:html=html.replace('src="/','src="'+prefix+'/').replace('href="/','href="'+prefix+'/')
            return HTMLResponse(html)
        headers={'X-McCode':'1','X-McCode-Source':'phone'}
        if request.headers.get('x-mccode-client'):headers['X-McCode-Client']=request.headers['x-mccode-client']
        for key in ('content-type','last-event-id'):
            if request.headers.get(key):headers[key]=request.headers[key]
        client=httpx.AsyncClient(timeout=httpx.Timeout(None,connect=10),follow_redirects=False)
        try:
            url=upstream_url.rstrip('/')+'/'+path
            if request.url.query:url+='?'+request.url.query
            upstream=await client.send(client.build_request(request.method,url,headers=headers,content=await request.body()),stream=True)
        except Exception:
            await client.aclose();raise HTTPException(502,'McCode desktop service is unavailable')
        async def close():await upstream.aclose();await client.aclose()
        if path in ('innovations','static/lab/cinema.html','static/lab/presenter.html','static/lab/gpu.html') and 'text/html' in upstream.headers.get('content-type',''):
            prefix=urlsplit(settings().get('public_url','')).path.rstrip('/')
            if prefix:
                try:
                    page=(await upstream.aread()).decode('utf-8')
                    page=page.replace('src="/static/','src="'+prefix+'/static/').replace('href="/static/','href="'+prefix+'/static/')
                    bridge='<script>window.MCCODE_PHONE_PREFIX='+json.dumps(prefix).replace('<',r'\u003c')+';</script><script src="'+prefix+'/static/phone-transport.js"></script>'
                    return HTMLResponse(page.replace('</head>',bridge+'</head>',1),status_code=upstream.status_code)
                finally:await close()
        return StreamingResponse(upstream.aiter_raw(),status_code=upstream.status_code,headers={k:v for k,v in upstream.headers.items() if k.lower() in ('content-type','content-disposition')},background=BackgroundTask(close))
    return app

class GatewayServer(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self):yield

async def start():
    global _server,_task
    if _task and not _task.done():return
    _server=GatewayServer(uvicorn.Config(create_app(),host='0.0.0.0',port=PORT,log_level='warning',lifespan='off',loop='asyncio'))
    async def serve():
        try:await _server.serve()
        except SystemExit as exc:raise RuntimeError('Phone companion listener did not start') from exc
    _task=asyncio.create_task(serve())
    for _ in range(50):
        if _server.started:return
        if _task.done():
            try:await _task
            except SystemExit as exc:raise RuntimeError('Phone companion listener did not start') from exc
            raise RuntimeError('Phone companion listener did not start')
        await asyncio.sleep(.1)
    raise RuntimeError('Phone companion listener timed out')

async def stop():
    global _task,_server,_remote,_reader,_remote_url,_remote_state
    if _remote and _remote.returncode is None:
        _remote.terminate();await _remote.wait()
    if _reader:
        _reader.cancel();await asyncio.gather(_reader,return_exceptions=True)
    _remote=None;_reader=None;_remote_url=None;_remote_state='off'
    if _server:_server.should_exit=True
    if _task:await asyncio.wait_for(_task,10)
    _task=None;_server=None

async def remote():
    global _remote,_reader,_remote_url,_remote_state
    await start()
    if settings().get('public_url'):return info()
    if _remote and _remote.returncode is None:return info()
    binary=shutil.which('cloudflared')
    fallback=Path(r'C:\Program Files (x86)\cloudflared\cloudflared.exe')
    if not binary and fallback.is_file():binary=str(fallback)
    if not binary:
        from .windows_tools import ensure
        binary=await asyncio.to_thread(ensure,'cloudflared')
    # Separate config: never reuse another project's tunnel/account configuration.
    isolated=store.DATA/'phone-tunnel.yml';isolated.write_text('{}\n','utf-8')
    _remote_url=None;_remote_state='starting'
    _remote=await asyncio.create_subprocess_exec(binary,'tunnel','--config',str(isolated),'--no-autoupdate','--url',f'http://127.0.0.1:{PORT}','--protocol','http2',stdin=asyncio.subprocess.DEVNULL,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT,**hidden_process_options())
    async def read():
        global _remote_url,_remote_state
        with (store.DATA/'phone-tunnel.log').open('w',encoding='utf-8') as log:
            while line:=await _remote.stdout.readline():
                text=line.decode('utf-8','replace');log.write(text);log.flush()
                match=re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',text)
                if match:_remote_url=match.group();_remote_state='connected'
        _remote_state='stopped'
    _reader=asyncio.create_task(read())
    cfg=settings();cfg.update(enabled=True,remote_enabled=True);save(cfg)
    return info()

async def startup():
    cfg=settings()
    if cfg.get('enabled'):
        await start()
        if cfg.get('remote_enabled'):await remote()
