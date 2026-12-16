"""Local File Scout dashboard and continuous crawler lifecycle."""
import asyncio,contextlib,json,os,secrets
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import date,timedelta
import httpx
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import HTMLResponse,JSONResponse,Response,RedirectResponse
from .storage import Store
from .engine import Crawler,validate_config
from .sheets import SheetsSink
from .site_archive import Archive

ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get('MCCODE_CRAWLER_DATA',str(ROOT.parents[1]/'data'/'file-crawler')))

def defaults():
    return {'timezone':'America/New_York','terms':[],'file_name':'','web_text':'','extensions':['pdf','iso'],'start_date':str(date.today()),
            'end_date':str(date.today()),'date_policy':'upload_only','seeds':[],
            'repeat_seconds':300,'concurrency':2,'max_pages_per_cycle':200,
            'search_provider':'bing','spreadsheet_url':'','worksheet':'Crawler results','credentials_path':'',
            'google_account':'user@example.invalid','oauth_client_path':'data/google-client.json'}

def blank_settings():
    config=defaults()
    for key,value in config.items():
        if key=='timezone':continue
        config[key]=[] if isinstance(value,list) else ''
    return config

class Manager:
    def __init__(self,data=DATA,shared_data=None,initial_config=None,instance_id='main'):
        data.mkdir(parents=True,exist_ok=True);self.data=data;self.store=Store(data/'crawl.sqlite3')
        self.shared_data=Path(shared_data or data);self.instance_id=instance_id;self.persist_runtime=instance_id=='main'
        self.profile_path=self.shared_data/'saved-settings.json'
        self.archive=Archive()
        stored=self.store.get_config()
        if initial_config is None and self.persist_runtime:
            if not self.profile_path.exists():self.save_profile(defaults()|stored)
            if not stored.get('resume_on_launch'):
                try:stored=json.loads(self.profile_path.read_text('utf-8'))
                except (OSError,ValueError):pass
        self.config=defaults()|(stored if initial_config is None else initial_config);self.crawler=None;self.task=None;self.stop_event=asyncio.Event()
        self.sink=None;self.sync_task=None;self.events=[];self.sheets_status={'state':'not configured'};self.sync_lock=asyncio.Lock()
    def persist(self):
        if self.persist_runtime:self.store.set_config(self.config)
    def save_profile(self,config=None):
        value={k:v for k,v in (config or self.config).items() if k not in ('brave_api_key','google_search_api_key','resume_on_launch','rolling_24h','allow_local_fixture')}
        temporary=self.profile_path.with_suffix('.tmp');temporary.write_text(json.dumps(value,indent=2),'utf-8');temporary.replace(self.profile_path)
    def event(self,message):
        from datetime import datetime,timezone
        self.events.append({'time':datetime.now(timezone.utc).isoformat(),'message':str(message)[:500]});self.events=self.events[-100:]
    def private_key(self,google=False):
        p=self.shared_data/('google-search-key.dpapi' if google else 'search-key.dpapi')
        if not p.exists():return os.environ.get('SERPER_API_KEY' if google else 'BRAVE_SEARCH_API_KEY','')
        import win32crypt
        return win32crypt.CryptUnprotectData(p.read_bytes(),None,None,None,0)[1].decode()
    def save(self,config):
        config=dict(config);key=config.pop('brave_api_key',None)
        google_key=config.pop('google_search_api_key',None)
        if google_key:
            import win32crypt
            (self.shared_data/'google-search-key.dpapi').write_bytes(win32crypt.CryptProtectData(str(google_key).encode(),'File Scout Google search key',None,None,None,0))
        if key:
            import win32crypt
            (self.shared_data/'search-key.dpapi').write_bytes(win32crypt.CryptProtectData(str(key).encode(),'File Scout search key',None,None,None,0))
        self.config=defaults()|config;self.persist();self.sink=None
    async def start(self,config=None):
        if self.task and not self.task.done():raise ValueError('The crawler is already running. Stop it before changing the scan.')
        settings=defaults()|(config if config is not None else self.config)
        settings['brave_api_key']=settings.get('brave_api_key') or self.private_key()
        settings['google_search_api_key']=settings.get('google_search_api_key') or self.private_key(google=True)
        normalized=validate_config(settings)
        self.save(settings|normalized|{'resume_on_launch':True})
        active=self.config|{'brave_api_key':self.private_key(),'google_search_api_key':self.private_key(google=True)}
        self.stop_event=asyncio.Event();self.crawler=Crawler(self.store,active)
        self.task=asyncio.create_task(self._run());self.event('Continuous crawl started. Results are saved locally before Sheets synchronization.')
    async def _run(self):
        try:await self.crawler.run(self.stop_event)
        except asyncio.CancelledError:raise
        except Exception as exc:
            # Do not echo provider exceptions that might include authenticated URLs.
            self.event('Crawler stopped after '+type(exc).__name__+'. Check the scan settings and restart.')
        finally:
            self.config['resume_on_launch']=False;self.persist()
    async def stop(self):
        self.config['resume_on_launch']=False;self.persist();self.stop_event.set()
        if self.task and not self.task.done():
            try:await asyncio.wait_for(asyncio.shield(self.task),4)
            except asyncio.TimeoutError:
                self.task.cancel()
                with contextlib.suppress(asyncio.CancelledError):await self.task
        self.event('Crawl stopped. Saved results and pending Sheets updates are retained.')
    async def sync(self):
        while True:
            try:
                if self.config.get('spreadsheet_url') and self.config.get('credentials_path'):
                    async with self.sync_lock:
                        if self.sink is None:self.sink=SheetsSink(self.config,self.data/'sheets-outbox.sqlite3')
                        result=await self.sink.flush(self.store.results(limit=1000000));self.sheets_status=dict(self.sink.status)|{'last_flush':result}
                else:self.sheets_status={'state':'not configured','message':'Add a Sheet URL and Google credential JSON path to enable live append.'}
            except asyncio.CancelledError:raise
            except Exception as exc:self.sheets_status={'state':'error','message':'Sheets synchronization failed ('+type(exc).__name__+'). Local results are retained.'}
            await asyncio.sleep(5)
    def snapshot(self):
        status=dict(self.crawler.status) if self.crawler else {}
        status['running']=bool(self.task and not self.task.done())
        return {'instance_id':self.instance_id,'instance_label':'Crawler 1 · saved settings' if self.instance_id=='main' else 'Crawler '+self.instance_id[:6],
                'config':{k:v for k,v in self.config.items() if k not in ('brave_api_key','google_search_api_key')},'status':status,
                'sheets':self.sheets_status,'results':self.store.results(limit=200),'events':self.events[-15:],
                'has_search_key':bool((self.shared_data/'search-key.dpapi').exists() or os.environ.get('BRAVE_SEARCH_API_KEY')),
                'has_google_search_key':bool((self.shared_data/'google-search-key.dpapi').exists() or os.environ.get('SERPER_API_KEY'))}

def create_app(data=DATA,manager=None,enable_instances=True):
    manager=manager or Manager(Path(data))
    bots={'main':manager}
    primary_opened=False
    from .google_connect import GoogleConnect
    google=GoogleConnect(manager)
    @asynccontextmanager
    async def lifespan(app):
        for bot in bots.values():bot.sync_task=asyncio.create_task(bot.sync())
        if manager.config.get('resume_on_launch'):
            try:await manager.start()
            except ValueError:manager.event('Saved scan settings need review before resuming.')
        yield
        for bot in bots.values():
            await bot.archive.stop()
            resume=bool(bot.task and not bot.task.done())
            await bot.stop()
            if resume:bot.config['resume_on_launch']=True;bot.persist()
            if bot.sync_task:
                bot.sync_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):await bot.sync_task
    app=FastAPI(title='McCode File Scout',lifespan=lifespan);app.state.manager=manager
    @app.get('/api/health')
    async def health():
        # Keep desktop launch probes independent of the database snapshot and
        # crawler results, which can be expensive while a large store opens.
        return {'ok':True,'service':'file-scout'}
    @app.middleware('http')
    async def local_only(request,call_next):
        host=request.headers.get('host','').split(':')[0]
        if host not in ('localhost','127.0.0.1'):return JSONResponse({'error':'Local requests only'},403)
        if request.method=='POST' and request.headers.get('x-file-scout')!='1':return JSONResponse({'error':'Missing application header'},403)
        origin=request.headers.get('origin')
        if origin and origin not in ('http://'+request.headers.get('host',''),):return JSONResponse({'error':'Origin mismatch'},403)
        return await call_next(request)
    @app.get('/',response_class=HTMLResponse)
    async def home():
        if enable_instances:return RedirectResponse('/new',status_code=303)
        return HTMLResponse((ROOT/'index.html').read_text('utf-8'))
    @app.get('/api/state')
    async def state(request:Request):
        nonlocal primary_opened
        # A dashboard left open from the single-bot version is already bot 1.
        # Health checks and agent API calls must not consume the first window.
        origin=f'{request.url.scheme}://{request.url.netloc}'
        if enable_instances and request.headers.get('referer','').rstrip('/')==origin:primary_opened=True
        return manager.snapshot()
    @app.get('/api/dork-reference')
    async def dork_reference():
        path=ROOT.parents[1]/'dork_syntax.md'
        if not path.is_file():raise HTTPException(404,'Dork syntax reference not found')
        return Response(path.read_text('utf-8'),media_type='text/plain; charset=utf-8')
    @app.get('/api/archive')
    async def archive_status():
        return manager.archive.status
    @app.post('/api/archive/start')
    async def archive_start(config:dict):
        try:
            manager.archive.start(config)
        except (ValueError,TypeError) as exc:
            raise HTTPException(400,str(exc))
        except OSError:
            raise HTTPException(400,'Cannot create archive. Check the local folder and write permissions.')
        return manager.archive.status
    @app.post('/api/archive/stop')
    async def archive_stop():
        await manager.archive.stop()
        return manager.archive.status
    @app.post('/api/start')
    async def start(request:Request):
        try:await manager.start(await request.json());return manager.snapshot()
        except (ValueError,TypeError) as exc:raise HTTPException(400,str(exc))
    @app.post('/api/stop')
    async def stop():await manager.stop();return manager.snapshot()
    @app.post('/api/sheets/purge')
    async def purge_sheets():
        async with manager.sync_lock:
            try:
                sink=SheetsSink(manager.config,manager.data/'sheets-outbox.sqlite3')
                manager.sheets_status=sink.purge(manager.store.results(limit=1000000))
                manager.sink=sink
            except ValueError as exc:raise HTTPException(400,str(exc))
            manager.event('Pending Sheets sync purged for the current destination. Local results and remote rows retained.')
        return manager.snapshot()
    @app.post('/api/results/purge')
    async def purge_results():
        async with manager.sync_lock:
            rows=manager.store.results(limit=1000000)
            if manager.config.get('spreadsheet_url'):
                sink=SheetsSink(manager.config,manager.data/'sheets-outbox.sqlite3')
                manager.sheets_status=sink.purge(rows);manager.sink=sink
            count=manager.store.purge_results()
            if manager.crawler:manager.crawler.status['files_found']=0
            manager.event(f'Purged {count} local discovered matches and their pending sync. Existing Google Sheet rows retained.')
            return manager.snapshot()|{'purged_matches':count}
    @app.post('/api/settings')
    async def settings(request:Request):
        if manager.task and not manager.task.done():raise HTTPException(409,'Stop the crawler before changing its settings.')
        data=await request.json();manager.save(defaults()|data);return manager.snapshot()
    @app.post('/api/settings/save')
    async def save_settings(request:Request):
        if manager.task and not manager.task.done():raise HTTPException(409,'Stop this crawler before saving its settings.')
        manager.save(defaults()|await request.json());manager.save_profile()
        manager.event('The single shared saved-settings profile was replaced with this bot’s settings.')
        return manager.snapshot()
    @app.post('/api/google/connect')
    async def connect(request:Request):
        if manager.task and not manager.task.done():raise HTTPException(409,'Stop the crawler before connecting a Google account.')
        try:return google.begin(f'{request.url.scheme}://{request.url.netloc}'+request.scope.get('root_path',''))
        except (ValueError,OSError):raise HTTPException(400,'Google OAuth setup failed. Check the desktop client JSON path and account email.')
    @app.get('/oauth/callback',response_class=HTMLResponse)
    async def callback(request:Request,code:str='',state:str='',error:str=''):
        if error or not code:return '<h2>Google authorization was not completed.</h2><p>Return to File Scout and try again.</p>'
        try:
            await google.finish(code,state)
            return RedirectResponse(request.scope.get('root_path','')+'/?google=connected',status_code=303)
        except ValueError as exc:
            import html
            return '<h2>Connection needs attention</h2><p>'+html.escape(str(exc))+'</p><a href="/">Return to File Scout</a>'
        except Exception:return '<h2>Google connection failed.</h2><p>No crawler results were lost. Return to File Scout and retry the connection.</p>'
    @app.get('/api/export.csv')
    async def export():
        import csv,io
        output=io.StringIO();writer=csv.writer(output)
        writer.writerow(['search term','hosting site URL','date uploaded','link to file for download'])
        for item in manager.store.results(limit=1000000):
            values=[str(item.get(k,'')) for k in ('search_term','hosting_site_url','date_uploaded','file_url')]
            writer.writerow(["'"+v if v[:1] in ('=','+','-','@') else v for v in values])
        return Response(output.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="file-scout-results.csv"'})
    if enable_instances:
        app.state.bots=bots
        app.mount('/bots/main',create_app(data,manager=manager,enable_instances=False))
        # Keep previous bot URLs/results reachable after a service restart.
        # Only the shared profile is reusable; secondary forms reopen blank.
        instance_root=Path(data)/'instances'
        if instance_root.exists():
            import re
            for folder in instance_root.iterdir():
                if not folder.is_dir() or not re.fullmatch('[a-f0-9]{12}',folder.name):continue
                bot=Manager(folder,shared_data=Path(data),initial_config=blank_settings(),instance_id=folder.name)
                bots[folder.name]=bot
                app.mount('/bots/'+folder.name,create_app(data,manager=bot,enable_instances=False))
        def create_bot():
            nonlocal primary_opened
            if not primary_opened:
                primary_opened=True
                return manager
            ident=secrets.token_hex(6)
            bot=Manager(Path(data)/'instances'/ident,shared_data=Path(data),initial_config=blank_settings(),instance_id=ident)
            bots[ident]=bot
            app.mount('/bots/'+ident,create_app(data,manager=bot,enable_instances=False))
            bot.sync_task=asyncio.create_task(bot.sync())
            return bot
        @app.get('/new')
        async def new_window():return RedirectResponse('/bots/'+create_bot().instance_id+'/',status_code=303)
        @app.get('/api/instances')
        async def list_instances():return [{'instance_id':b.instance_id,'dashboard_url':'/bots/'+b.instance_id+'/','running':bool(b.task and not b.task.done())} for b in bots.values()]
        @app.post('/api/instances')
        async def new_instance():
            bot=create_bot();return bot.snapshot()|{'dashboard_url':'/bots/'+bot.instance_id+'/'}
    return app

def main():
    import uvicorn
    uvicorn.run(create_app(),host='127.0.0.1',port=int(os.environ.get('MCCODE_CRAWLER_PORT','5127')),access_log=False)
if __name__=='__main__':main()
