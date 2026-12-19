"""Agent access to the same local File Scout service used by the desktop UI."""
import asyncio
import csv
import io
import subprocess
import httpx
from .store import ROOT

BASE='http://127.0.0.1:5127'
ALLOWED={'file_name','extensions','web_text','terms','seeds','start_date','end_date','date_policy','repeat_seconds','max_pages_per_cycle','concurrency','search_provider'}
_lock=asyncio.Lock()

def start_worker():
    from .tools import python_executable,hidden_process_options
    directory=ROOT/'data';directory.mkdir(exist_ok=True)
    with (directory/'file-scout.stdout.log').open('ab') as out,(directory/'file-scout.stderr.log').open('ab') as err:
        subprocess.Popen([python_executable(('httpx','fastapi','uvicorn','websockets','playwright','bs4')),'-m','tools.file_crawler.server'],cwd=str(ROOT),stdin=subprocess.DEVNULL,stdout=out,stderr=err,**hidden_process_options())

async def ensure_service(client):
    try:
        response=await client.get(BASE+'/api/state');response.raise_for_status();return response.json()
    except httpx.ConnectError:pass
    async with _lock:
        try:
            response=await client.get(BASE+'/api/state');response.raise_for_status();return response.json()
        except httpx.ConnectError:pass
        await asyncio.to_thread(start_worker)
        for _ in range(40):
            await asyncio.sleep(.25)
            try:
                response=await client.get(BASE+'/api/state');response.raise_for_status();return response.json()
            except httpx.ConnectError:pass
        raise RuntimeError('File Scout did not start. Check data/file-scout.stderr.log.')

async def open_desktop_crawler(url):
    """Ask the running native McCode window to display one specific bot."""
    from . import desktop_state
    return await desktop_state.command('open_crawler',url=url)

def desktop_is_available():
    from . import desktop_state
    return desktop_state.available()

async def run(args):
    action=args['action']
    if action not in {'status','start','stop','results','configure','create','list','save','archive_start','archive_status','archive_stop'}:raise ValueError('Unknown crawler action')
    async with httpx.AsyncClient(timeout=15,trust_env=False) as client:
        state=await ensure_service(client)
        if action=='list':
            response=await client.get(BASE+'/api/instances');response.raise_for_status();return {'instances':response.json()}
        if action=='create':
            if not desktop_is_available():
                raise RuntimeError('Open the native McCode desktop window before creating a crawler bot.')
            response=await client.post(BASE+'/api/instances',json={},headers={'X-File-Scout':'1'});response.raise_for_status();state=response.json()
        ident=state.get('instance_id','main') if action=='create' else args.get('instance_id') or state.get('instance_id','main')
        import re
        if not re.fullmatch(r'main|[a-f0-9]{12}',ident):raise ValueError('Invalid crawler instance ID')
        base=BASE if ident=='main' else BASE+'/bots/'+ident
        if action.startswith('archive_'):
            if action=='archive_status':
                response=await client.get(base+'/api/archive')
            else:
                payload={key:args[key] for key in ('url','folder','limit','media') if key in args}
                response=await client.post(base+'/api/archive/'+action[8:],json=payload,headers={'X-File-Scout':'1'})
            if response.is_error:raise ValueError(response.json().get('detail','Archive request failed'))
            return response.json()
        if action!='create' and ident!='main':
            response=await client.get(base+'/api/state');response.raise_for_status();state=response.json()
        if action in {'start','configure','stop','save'}:
            updates=args.get('settings') or {}
            if not isinstance(updates,dict) or set(updates)-ALLOWED:raise ValueError('Unsupported crawler settings')
            payload={} if action=='stop' else state['config']|updates
            route={'start':'start','configure':'settings','stop':'stop','save':'settings/save'}[action]
            response=await client.post(base+'/api/'+route,json=payload,headers={'X-File-Scout':'1'})
            if response.is_error:
                raise ValueError(str(response.json().get('detail','Crawler request failed')))
            state=response.json()
        limit=max(1,min(200,int(args.get('limit',25))))
        # Never return credential paths or API keys to the model as tool output.
        config={k:v for k,v in state['config'].items() if k in ALLOWED or k=='spreadsheet_url'}
        result={'instance_id':ident,'dashboard_url':BASE+'/bots/'+ident+'/','status':state.get('status',{}),'sheets':state.get('sheets',{}),'settings':config,'returned_results':min(limit,len(state.get('results',[])))}
        if action=='create':
            # This is a one-shot desktop command.  Waiting for its acknowledgement
            # means a later poll cannot re-open the same crawler window.
            await open_desktop_crawler(result['dashboard_url'])
            result['desktop_window_opened']=True
        if action=='results':result['results']=state.get('results',[])[:limit]
        if not any(config.get(k) for k in ('terms','file_name','extensions','web_text','seeds')):result['message']='All search fields are blank. Supply a filter or starting URL to discover new pages.'
        return result
