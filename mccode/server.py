import asyncio,base64,hashlib,json,os,re,tempfile,uuid,secrets,time
from pathlib import Path
import httpx
from fastapi import FastAPI,Request,HTTPException,UploadFile,File,Form
from fastapi.responses import FileResponse,StreamingResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from .store import ROOT,DATA,config,save_config,chats,get_chat,save_chat,memory,log_event,chat_events,db
from .agent import context_window,run_agent,profile_config,completion,text_context,active_roster_manager
from .harness2 import run_task,settings as harness2_settings
from .harness2.engine import jev_profile_id as harness2_jev_profile_id
from .tools import ToolRuntime,hidden_process_options,TOOLS
from . import chat_queue, kaggle_chat
from . import bot_roster
from . import build_identity
from . import team_assignments
from . import workspace_guard
from .event_buffer import EventBuffer
from . import cybersecurity
from . import decompilation
from contextlib import asynccontextmanager
from .runpod_control import controller as runpod, settings as runpod_settings, validate as validate_runpod, base_url as runpod_url

OFFLINE_MONITOR = None

async def offline_prompt_monitor():
    while True:
        await asyncio.sleep(45)
        try:
            from .collaboration import activate_due_offline, pending_offline_items
            if pending_offline_items():
                await activate_due_offline(config(), automatic=True)
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app):
    await runpod.startup()
    from . import schedules
    await schedules.start()
    global OFFLINE_MONITOR
    if OFFLINE_MONITOR is None or OFFLINE_MONITOR.done():
        OFFLINE_MONITOR=asyncio.create_task(offline_prompt_monitor())
    from . import mobile
    try:await mobile.startup()
    except Exception as exc:(ROOT/'data'/'phone-start-error.log').write_text(str(exc),'utf-8')
    yield
    await showme.shutdown()
    await director.shutdown()
    await presenter.shutdown()
    await missions.shutdown()
    await runpod.shutdown()
    await mobile.stop()
    await schedules.stop()
    health_task=_profile_health.get('task')
    if health_task and not health_task.done():
        health_task.cancel()
        await asyncio.gather(health_task,return_exceptions=True)
    if OFFLINE_MONITOR and not OFFLINE_MONITOR.done():
        OFFLINE_MONITOR.cancel()
        await asyncio.gather(OFFLINE_MONITOR,return_exceptions=True)
    pending=[r['task'] for r in RUNS.values() if not r['task'].done()]
    for task in pending:task.cancel()
    if pending:await asyncio.gather(*pending,return_exceptions=True)
    compacting=[r['compact_task'] for r in RUNS.values() if r.get('compact_task') and not r['compact_task'].done()]
    for task in compacting:task.cancel()
    if compacting:await asyncio.gather(*compacting,return_exceptions=True)
    for p in SPEECH.values():
        if p.returncode is None:p.terminate()

from .vault_routes import router as vault_router
from .innovation_routes import router as innovation_router
from .tool_directory import desktop_task
app=FastAPI(title='McCode²',lifespan=lifespan)
app.include_router(vault_router)
from . import missions, showme, director, presenter
app.include_router(missions.router)
app.include_router(showme.router)
app.include_router(director.router)
app.include_router(presenter.router)
app.include_router(innovation_router)
RUNS={}
SPEECH={}
LIVE_BROWSER_REQUEST=re.compile(
    r'\b(?:tor[\s_-]+(?:browser|circuit)|clear[\s_-]+browser|chromium|browser|\.onion)\b'
    r'|\b(?:open|launch|use|resume|switch to)\s+(?:the\s+)?tor\b'
    r'|\b(?:current|previous|active|open|next|new|last)\s+tab\b',
    re.IGNORECASE,
)

def needs_live_browser(text, history=()):
    if desktop_task(text) or LIVE_BROWSER_REQUEST.search(text) or re.search(r'\b(?:open|show|launch|use)\b.{0,48}\b(?:mccode|vault|voice studio|pgp|file scout|crawler|decompile|cybersecurity|mcp|bot computer)\b',text,re.I):
        return True
    if re.search(r'\b(?:click|scroll|reload|refresh|go back|continue|resume|on that page|fill in)\b', text, re.I):
        for item in reversed(history[-12:]):
            if item.get('role')=='user':
                return bool(LIVE_BROWSER_REQUEST.search(str(item.get('content',''))))
            if any(call.get('function',{}).get('name') in ('browser','tor_browser')
                   for call in item.get('tool_calls') or []):
                return True
    return False

@app.get('/api/health')
async def health():
    """Fast local liveness probe used by the desktop backend supervisor."""
    from .memory_stats import process_memory
    event_bytes=sum(getattr(r.get('events'),'bytes',0) for r in RUNS.values())
    return {'ok':True,'service':'mccode','memory':process_memory(),
            'runs':{'total':len(RUNS),'active':sum(1 for r in RUNS.values() if r.get('task') is not None and not r['task'].done()),'event_buffer_bytes':event_bytes}}

@app.get('/api/version')
async def version():
    return build_identity.info()

@app.get('/api/builds')
async def builds():
    return {'current': build_identity.info(), 'history': build_identity.history()}

@app.middleware('http')
async def local_only(request,call_next):
    # Restrict the control API to this PC and its own UI.
    host=request.headers.get('host','').split(':')[0]
    if host not in ('127.0.0.1','localhost','testserver'):return JSONResponse({'error':'Local access only'},403)
    origin=request.headers.get('origin')
    if origin and origin!=str(request.base_url).rstrip('/'):return JSONResponse({'error':'Foreign origin'},403)
    if request.method not in ('GET','HEAD','OPTIONS') and request.headers.get('x-mccode')!='1':return JSONResponse({'error':'Missing McCode client header'},403)
    return await call_next(request)

@app.get('/')
async def index():return FileResponse(ROOT/'web'/'index.html')

@app.get('/innovations')
async def innovations_page():return FileResponse(ROOT/'web'/'innovations.html')

@app.get('/api/kaggle/quota')
async def kaggle_quota():
    return await kaggle_chat.quota()

@app.get('/api/config')
async def get_config():
    cfg=config()
    import hashlib
    cfg['_revision']=hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest()
    for p in cfg['providers']:
        p['has_key']=bool(p.get('api_key'))
    cfg['config_path']=str(DATA/'config.json')
    # RunPod credentials are shown as plain text in the local-only settings
    # panel so the user can inspect and correct the saved connection.
    cfg['runpod']=runpod_settings(cfg)
    cfg['runpod']['has_hf_token']=bool(cfg['runpod'].get('hf_token'))
    # The RunPod panel uses this to avoid sending unlimited-session settings
    # to an older installed backend that still enforces the 60-minute cap.
    cfg['runpod']['unlimited_session_supported']=True
    cfg['kaggle_direct_available']=kaggle_chat.installed()
    return cfg

@app.post('/api/config/harness2')
async def set_harness2(request:Request):
    enabled=(await request.json()).get('enabled')
    if not isinstance(enabled,bool):
        raise HTTPException(400,'Harness mode must be true or false.')
    async with runpod.lock:
        save_config(config() | {'h2_enabled':enabled})
    return {'saved':True}

@app.post('/api/config')
async def set_config(request:Request):
    async with runpod.lock:
        return await _set_config(request)

async def _set_config(request:Request):
    value=await request.json();old=config()
    value.pop('kaggle_direct_available',None)
    import hashlib
    revision=value.pop('_revision',None)
    value.pop('config_path',None)
    if revision and revision!=hashlib.sha256(json.dumps(old,sort_keys=True).encode()).hexdigest():raise HTTPException(409,'Settings changed in another session. Close and reopen Settings to load those changes before saving.')
    try:
        rp=validate_runpod(value.get('runpod',old.get('runpod',{})))
        for key in ('api_key','inference_key','hf_token'):
            if not rp.get(key):rp[key]=runpod_settings(old).get(key,'')
        if runpod.session and rp!=runpod_settings(old):raise ValueError('Shut down the RunPod session before changing its settings')
        value['runpod']={k:v for k,v in rp.items() if not k.startswith('has_')}
    except (ValueError,TypeError) as e:raise HTTPException(400,str(e))
    try:
        provider_ids={p['id'] for p in value['providers']}
        if any(p['provider'] not in provider_ids or not p['model'].strip() for p in value['profiles']):raise ValueError('Each model profile needs a valid provider and model ID.')
        if any(not p['base_url'].startswith(('http://','https://')) for p in value['providers']):raise ValueError('Provider URLs must start with http:// or https://.')
        if any('context_tokens' in p and (type(p['context_tokens']) is not int or p['context_tokens']<1) for p in value['profiles']):raise ValueError('Context window must be a positive whole number of tokens.')
        if any(int(p.get('max_tokens',value['max_tokens']))<1 for p in value['profiles']):raise ValueError('Profile token limits must be positive.')
        if int(value.get('context_chars',160000))<1000:raise ValueError('Context threshold must be at least 1000 characters.')
        if not isinstance(value.get('mcp_servers',{}),dict):raise ValueError('MCP servers must be a JSON object.')
    except (KeyError,ValueError,TypeError) as e:raise HTTPException(400,str(e))
    for p in value.get('providers',[]):
        p.pop('has_key',None)
        if not p.get('api_key'):p['api_key']=next((x.get('api_key','') for x in old['providers'] if x['id']==p['id']),'')
    if not Path(value['workspace']).is_dir():raise HTTPException(400,'Workspace folder does not exist')
    if int(value.get('max_tokens',0))<1:raise HTTPException(400,'max_tokens must be positive')
    for p in value.get('providers',[]):
        if p.get('runpod_managed'):
            p.update(base_url=runpod_url(rp)+'/v1',api_key=rp['inference_key'])
    for p in value.get('profiles',[]):
        if any(x['id']==p.get('provider') and x.get('runpod_managed') for x in value.get('providers',[])):
            p['model']=rp['model']
    save_config(value);return {'saved':True}

def _configured_name_list(value):
    if isinstance(value,dict):
        return sorted(k.strip() for k,v in value.items() if isinstance(k,str) and k.strip() and not (isinstance(v,dict) and v.get('disabled')))
    if isinstance(value,(list,tuple)):
        names=[]
        for item in value:
            name=item.get('name') if isinstance(item,dict) else item
            if isinstance(name,str) and name.strip() and name.strip() not in names:names.append(name.strip())
        return sorted(names)
    return []


def _tool_schema_names():
    names=[]
    for schema in TOOLS:
        function=schema.get('function') if isinstance(schema,dict) else None
        name=function.get('name') if isinstance(function,dict) else None
        if isinstance(name,str) and name.strip() and name.strip() not in names:names.append(name.strip())
    return names


def _bot_roster_tools(cfg):
    supported=_tool_schema_names()
    for key in ('builtin_tools','enabled_tools','tools'):
        configured=_configured_name_list(cfg.get(key))
        if configured:
            configured=set(configured)
            return [name for name in supported if name in configured]
    return supported


def _credential_free(value):
    if isinstance(value,dict):
        return {k:_credential_free(v) for k,v in value.items() if str(k).lower().strip() not in bot_roster.CREDENTIAL_KEYS}
    if isinstance(value,list):return [_credential_free(v) for v in value]
    return value


def _bot_roster_options(cfg):
    profiles=[]
    for profile in cfg.get('profiles',[]):
        if isinstance(profile,dict) and profile.get('id'):profiles.append(_credential_free(dict(profile)))
    servers=cfg.get('mcp_servers',{})
    server_names=sorted(k for k in servers if isinstance(k,str)) if isinstance(servers,dict) else []
    return profiles,_bot_roster_tools(cfg),server_names


def _validate_bot_roster_references(bot,cfg,partial=False):
    profile_ids={p.get('id') for p in cfg.get('profiles',[]) if isinstance(p,dict)}
    if not partial or 'model_profile_id' in bot:
        if bot.get('model_profile_id') not in profile_ids:raise bot_roster.ValidationError('Unknown model profile')
    checks=(('allowed_builtin_tools',set(_bot_roster_tools(cfg)),'tool'),('allowed_mcp_servers',set(cfg.get('mcp_servers',{})),'MCP server'))
    for field,allowed,label in checks:
        if partial and field not in bot:continue
        values=bot.get(field,[])
        if not isinstance(values,(list,tuple)):raise bot_roster.ValidationError(field+' must be a list of strings')
        unknown=[x for x in values if isinstance(x,str) and x.strip() and x.strip() not in allowed]
        if unknown:raise bot_roster.ValidationError('Unknown '+label+': '+', '.join(sorted(set(unknown))))
    if 'is_manager' in bot and not isinstance(bot['is_manager'],bool):raise bot_roster.ValidationError('is_manager must be a boolean')


def _bot_roster_state(conn,cfg):
    bots=bot_roster.list_bots(conn)
    manager=bot_roster.get_manager(conn)
    profiles,tools,mcp_servers=_bot_roster_options(cfg)
    assignments=team_assignments.public_list(team_assignments.list_assignments(conn,limit=80))
    summary={row['bot_id']:row for row in team_assignments.status_summary(conn)}
    for bot in bots:
        item=summary.get(bot['id'])
        if item:
            bot['assignment_summary']={key:item[key] for key in ('active','completed','failed','stopped','last_activity')}
    return {'bots':bots,'manager_id':manager['id'] if manager else None,
            'profiles':profiles,'tools':tools,'mcp_servers':mcp_servers,
            'assignments':assignments}


def _bot_roster_payload_id(body):
    value=body.get('id')
    if value is None and isinstance(body.get('bot'),dict):value=body['bot'].get('id')
    if not isinstance(value,str) or not value.strip():raise bot_roster.ValidationError('id must be a non-empty string')
    return value.strip()


@app.get('/api/bot-roster')
async def get_bot_roster():
    cfg=config()
    with db() as conn:
        bot_roster.init_schema(conn)
        return _bot_roster_state(conn,cfg)


@app.post('/api/bot-roster')
async def post_bot_roster(request:Request):
    try:
        body=await request.json()
    except Exception:raise HTTPException(400,'Bot roster action must be valid JSON')
    if not isinstance(body,dict):raise HTTPException(400,'Bot roster action must be a JSON object')
    action=body.get('action')
    if action not in ('save','delete','manager'):raise HTTPException(400,'Use action save, delete, or manager')
    cfg=config()
    try:
        with db() as conn:
            bot_roster.init_schema(conn)
            if action=='save':
                bot=body.get('bot')
                if not isinstance(bot,dict):raise bot_roster.ValidationError('bot must be an object')
                for key in bot:
                    if key.lower().strip() in bot_roster.CREDENTIAL_KEYS:raise bot_roster.ValidationError('credential-like fields are never stored')
                editable={'name','role','instructions','model_profile_id','allowed_builtin_tools','allowed_mcp_servers','is_manager'}
                unknown=set(bot)-editable-{'id','created_at','updated_at'}
                if unknown:raise bot_roster.ValidationError('unknown or read-only fields: '+', '.join(sorted(unknown)))
                bot_id=bot.get('id')
                partial=isinstance(bot_id,str) and bool(bot_id.strip())
                if bot_id is not None and not partial:raise bot_roster.ValidationError('id must be a non-empty string')
                _validate_bot_roster_references(bot,cfg,partial=partial)
                if partial:
                    fields={k:bot[k] for k in editable if k in bot}
                    saved=bot_roster.update_bot(conn,bot_id.strip(),**fields)
                else:
                    saved=bot_roster.create_bot(conn,bot.get('name'),bot.get('model_profile_id'),
                                                role=bot.get('role',''),instructions=bot.get('instructions',''),
                                                allowed_builtin_tools=bot.get('allowed_builtin_tools',[]),
                                                allowed_mcp_servers=bot.get('allowed_mcp_servers',[]),
                                                is_manager=bot.get('is_manager',False))
                return {'saved':True,'bot':saved}
            if action=='delete':
                bot_id=_bot_roster_payload_id(body)
                bot_roster.delete_bot(conn,bot_id)
                return {'deleted':True,'id':bot_id}
            if 'id' not in body and not (isinstance(body.get('bot'),dict) and 'id' in body['bot']):
                raise bot_roster.ValidationError('id is required')
            raw_id=body.get('id') if 'id' in body else body['bot'].get('id')
            if raw_id in (None,''):
                bot_roster.clear_manager(conn)
                return {'manager_id':None}
            manager=bot_roster.set_manager(conn,_bot_roster_payload_id(body))
            return {'manager_id':manager['id'],'bot':manager}
    except bot_roster.ValidationError as exc:raise HTTPException(400,str(exc))
    except bot_roster.NotFoundError as exc:raise HTTPException(404,str(exc))
    except (bot_roster.DuplicateNameError,bot_roster.ManagerError) as exc:raise HTTPException(409,str(exc))

@app.get('/api/runpod')
async def runpod_status():return runpod.status()

@app.get('/api/colab/model')
async def colab_model_state():
    from . import colab_model
    return colab_model.state()

@app.post('/api/colab/model/{action}')
async def colab_model_action(action:str):
    from . import colab_model
    try:
        if action=='start':
            url=await colab_model.ensure_started(store.config())
            return {'ok':True,'tunnel_url':url,'state':colab_model.state()}
        if action=='stop':
            await colab_model.stop(store.config())
            return {'ok':True,'state':colab_model.state()}
    except ValueError as exc:raise HTTPException(400,str(exc))
    raise HTTPException(404,f'Unknown colab model action: {action}')

@app.api_route('/colab/v1/{path:path}',methods=['GET','POST','PUT','DELETE'])
async def colab_v1_proxy(path:str,request:Request):
    """Stable local origin for the colab provider; forwards to the live tunnel."""
    from . import colab_model
    url=colab_model.tunnel_url()
    if not url:
        return JSONResponse({'error':{'message':'The Colab model is not running. It starts automatically on first use, or POST /api/colab/model/start.'}},502)
    upstream=f"{url.rstrip('/')}/v1/{path}"
    headers={k:v for k,v in request.headers.items() if k.lower() not in ('host','content-length','connection','accept-encoding')}
    body=await request.body()
    client=httpx.AsyncClient(timeout=httpx.Timeout(300,connect=30))
    upstream_request=client.build_request(request.method,upstream,headers=headers,content=body or None,params=request.query_params)
    try:
        response=await client.send(upstream_request,stream=True)
    except Exception as exc:
        await client.aclose()
        return JSONResponse({'error':{'message':f'Colab tunnel unreachable: {exc}'}},502)
    async def relay():
        try:
            async for chunk in response.aiter_raw():yield chunk
        finally:
            await response.aclose();await client.aclose()
    passthrough={k:v for k,v in response.headers.items() if k.lower() in ('content-type','cache-control')}
    return StreamingResponse(relay(),status_code=response.status_code,headers=passthrough)

async def _cybersecurity_body(request:Request)->dict:
    try:value=await request.json()
    except Exception:raise HTTPException(400,'Expected a JSON request body.')
    if not isinstance(value,dict):raise HTTPException(400,'Expected a JSON object.')
    return value

@app.get('/api/cybersecurity/tools')
async def cybersecurity_tools():return await asyncio.to_thread(cybersecurity.tools_status)

@app.post('/api/cybersecurity/scan')
async def cybersecurity_scan(request:Request):
    value=await _cybersecurity_body(request)
    try:
        return await cybersecurity.scan_origin(value.get('target',''),authorized=value.get('authorized') is True,check_ports=value.get('check_ports') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/dns')
async def cybersecurity_dns(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.dns_lookup(value.get('target',''),authorized=value.get('authorized') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/tls')
async def cybersecurity_tls(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.tls_inspect(value.get('target',''),authorized=value.get('authorized') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/probe')
async def cybersecurity_probe(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.http_probe(value.get('target',''),authorized=value.get('authorized') is True,path=value.get('path','/'),method=value.get('method','GET'),headers=value.get('headers'))
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/cors')
async def cybersecurity_cors(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.cors_check(value.get('target',''),authorized=value.get('authorized') is True,origin=value.get('origin','https://example.com'))
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/methods')
async def cybersecurity_methods(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.methods_check(value.get('target',''),authorized=value.get('authorized') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/securitytxt')
async def cybersecurity_securitytxt(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.security_txt(value.get('target',''),authorized=value.get('authorized') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/robots')
async def cybersecurity_robots(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.robots_txt(value.get('target',''),authorized=value.get('authorized') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/fingerprint')
async def cybersecurity_fingerprint(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.fingerprint(value.get('target',''),authorized=value.get('authorized') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/ports')
async def cybersecurity_ports(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.port_scan(value.get('target',''),authorized=value.get('authorized') is True,ports=value.get('ports'),banners=value.get('banners') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/subdomains')
async def cybersecurity_subdomains(request:Request):
    value=await _cybersecurity_body(request)
    try:return await cybersecurity.ct_subdomains(value.get('target',''),authorized=value.get('authorized') is True)
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.post('/api/cybersecurity/hash')
async def cybersecurity_hash(request:Request):
    value=await _cybersecurity_body(request)
    try:return cybersecurity.hash_text(value.get('text',''),value.get('algorithm','sha256'))
    except ValueError as exc:raise HTTPException(400,str(exc))

@app.get('/api/decompilation/status')
async def decompilation_status():return decompilation.installation()

@app.get('/api/decompilation/files')
async def decompilation_files(path:str='',workspace:str=''):
    try:return decompilation.list_binaries(path,workspace)
    except (ValueError,OSError) as exc:raise HTTPException(400,str(exc))

@app.post('/api/decompilation/analyze')
async def decompilation_analyze(request:Request):
    try:
        value=await request.json()
        return decompilation.start_analysis(value.get('path',''),value.get('criterion',''),value.get('workspace',''),value.get('tool','auto'))
    except ValueError as exc:raise HTTPException(400,str(exc))
    except RuntimeError as exc:raise HTTPException(503,str(exc))

@app.post('/api/decompilation/apktool/launch')
async def decompilation_apktool_launch(request:Request):
    try:return decompilation.launch_apk_tool()
    except Exception as exc:raise HTTPException(400,str(exc))

@app.get('/api/decompilation/jobs/{job_id}')
async def decompilation_job(job_id:str):
    try:return decompilation.status(job_id)
    except KeyError:raise HTTPException(404,'Decompilation job not found')

@app.post('/api/maintenance/kill-orphans')
async def kill_orphans():
    script=ROOT/'scripts'/'kill_process_families.ps1'
    if not script.is_file():raise HTTPException(404,'Process cleanup script not found')
    shell=Path(__import__('os').environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    proc=await asyncio.create_subprocess_exec(str(shell),'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(script),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
    out,err=await proc.communicate()
    result=out.decode('utf-8','replace').strip()[-1000:]
    detail=err.decode('utf-8','replace').strip()[-1000:]
    if proc.returncode:
        return {'ok':False,'partial':True,
                'result':result or detail or f'Process cleanup exited with code {proc.returncode}'}
    return {'ok':True,'result':result or 'Process cleanup finished; no target processes were reported.'}

@app.post('/api/runpod/{action}')
async def runpod_action(action:str,request:Request):
    try:
        if action=='start':return await runpod.start()
        if action=='stop':return await runpod.stop()
        if action=='save':
            # Narrow write of the RunPod section only — immune to the whole-config
            # revision guard, so it cannot be clobbered by unrelated saves.
            async with runpod.lock:
                body=await request.json()
                cfg=config();old=runpod_settings(cfg)
                rp=validate_runpod(body)
                for key in ('api_key','inference_key','hf_token'):
                    if not rp.get(key):rp[key]=old.get(key,'')
                if runpod.session and rp['pod_id']!=old['pod_id']:
                    raise ValueError('Shut down the RunPod session before changing the Pod ID')
                cfg['runpod']=rp
                # Keep the managed provider/profile pointed at the current Pod.
                for p in cfg.get('providers',[]):
                    if p.get('runpod_managed'):p.update(base_url=runpod_url(rp)+'/v1',api_key=rp['inference_key'])
                for p in cfg.get('profiles',[]):
                    if any(x['id']==p.get('provider') and x.get('runpod_managed') for x in cfg.get('providers',[])):p['model']=rp['model']
                save_config(cfg)
                # A successful save supersedes any earlier validation error
                # from the settings form. Keep stopped-Pod status readable.
                runpod.phase_error=''
                return {'saved':True}
        if action=='prepare':
            if runpod.session:raise ValueError('Shut down before preparing the model profile')
            cfg=config();rp=runpod_settings(cfg)
            if not rp['pod_id']:raise ValueError('Save the Pod ID first')
            provider={'id':'runpod-qwen','name':'RunPod Qwen3-VL obliterated vision','base_url':runpod_url(rp)+'/v1',
                      'api_key':rp['inference_key'],'runpod_managed':True}
            profile={'id':'runpod-qwen','name':'RunPod Qwen 3 VL obliterated vision','provider':'runpod-qwen',
                     'model':rp['model'],'max_tokens':int(rp.get('max_tokens',8192)),
                     'context_tokens':min(131072,int(rp.get('context_tokens',131072)))}
            cfg['providers']=[p for p in cfg['providers'] if p['id']!='runpod-qwen']+[provider]
            cfg['profiles']=[p for p in cfg['profiles'] if p['id']!='runpod-qwen']+[profile]
            save_config(cfg)
            return {'prepared':True}
        raise HTTPException(404,'Unknown RunPod action')
    except (ValueError,RuntimeError,httpx.HTTPError) as exc:
        runpod.phase_error=str(exc)
        if action=='start':runpod.phase='Start paused: '+str(exc)
        raise HTTPException(400,str(exc))

@app.post('/api/models')
async def models(request:Request):
    a=await request.json();provider=next((p for p in config()['providers'] if p['id']==a['provider']),None)
    if not provider:raise HTTPException(400,'Save the provider first')
    async with httpx.AsyncClient(timeout=45) as client:
        h=dict(provider.get('headers',{}))
        if provider.get('api_key'):h['Authorization']='Bearer '+provider['api_key']
        r=await client.get(provider['base_url'].rstrip('/')+'/models',headers=h)
        if r.is_error:raise HTTPException(400,f'Provider {r.status_code}: {r.text[:1000]}')
        return r.json()

@app.get('/api/chats')
async def list_chats():return chats()

def _event_for_ui(value, depth=0):
    """Bound historic activity payloads sent to the browser.

    Full fidelity remains in the durable events table and reality capsules;
    restored progress panels only need enough context to explain what happened.
    """
    if isinstance(value,str):
        return value if len(value)<=8000 else value[:8000]+chr(10)+'… [historic event truncated; full record remains in the activity log]'
    if isinstance(value,list):
        return [_event_for_ui(item,depth+1) for item in value]
    if isinstance(value,dict):
        return {key:_event_for_ui(item,depth+1) for key,item in value.items()}
    return value

@app.get('/api/chats/{id}')
async def chat(id:str,request:Request=None):
    result=get_chat(id)
    if not result:raise HTTPException(404,'Chat not found')
    team,team_manager=chat_team_state(id)
    from .working_context import estimate
    result['working_context']=estimate(id,result['messages'])
    return result | {'events':[_event_for_ui(event) for event in chat_events(id,limit=None if request is not None and request.query_params.get('events')=='full' else 240)],'queue':chat_queue.listing(id),'goal':goals_load().get(id),
                     'team':team,'team_manager':team_manager}

@app.get('/api/threads/{ref}')
async def thread(ref:str):
    """Resolve a cross-thread reference (@thread:<id>, id prefix, or title)."""
    from .store import resolve_thread,format_thread_excerpt
    chat=resolve_thread(ref)
    if not chat:raise HTTPException(404,'No conversation thread matched that reference')
    return {'id':chat['id'],'short_id':chat['id'][:8],'reference':f"@thread:{chat['id']}",
            'title':chat.get('title',''),'workspace':chat.get('workspace'),
            'updated':chat.get('updated'),'excerpt':format_thread_excerpt(chat)}

@app.get('/api/history')
async def workspace_history(limit:int=30):
    from . import backups
    try:return await asyncio.to_thread(backups.command,config()['workspace'],{'action':'list','limit':max(1,min(50,int(limit)))})
    except (ValueError,OSError) as exc:raise HTTPException(400,str(exc))

@app.post('/api/history')
async def workspace_history_action(request:Request):
    from . import backups
    body=await request.json()
    if not isinstance(body,dict):raise HTTPException(400,'History action must be a JSON object')
    action=body.get('action')
    if action not in ('diff','restore'):raise HTTPException(400,'Use diff or restore')
    ws=Path(config()['workspace']).resolve()
    args={'action':action}
    try:
        args['version']=int(body.get('version') or 0)
        if args['version']<1:raise ValueError('A valid checkpoint number is required')
        if body.get('version2') is not None:
            args['version2']=int(body['version2'])
            if args['version2']<1:raise ValueError('The comparison checkpoint is invalid')
        raw_path=body.get('path')
        if action=='restore' and not raw_path:raise ValueError('Restore one reviewed file at a time')
        if raw_path is not None:
            if not isinstance(raw_path,str) or not raw_path.strip():raise ValueError('A workspace-relative file path is required')
            requested=Path(raw_path)
            if requested.is_absolute() or '..' in requested.parts:raise ValueError('History paths must stay inside the workspace')
            target=(ws/requested).resolve()
            rel=target.relative_to(ws)
            if not rel.parts or any(part.lower()==backups.DIR.lower() for part in rel.parts):
                raise ValueError('Workspace backup files are not reviewable targets')
            args['path']=rel.as_posix()
        if action=='restore' and any(not run['task'].done() for run in RUNS.values()):
            raise HTTPException(409,'Stop active runs before restoring a workspace file')
        return await asyncio.to_thread(backups.command,ws,args)
    except HTTPException:raise
    except (ValueError,OSError,TypeError) as exc:raise HTTPException(400,str(exc))

@app.post('/api/chats/{id}/delete')
async def delete_chat(id:str):
    from . import schedules
    if active_chat_run(id) or chat_queue.listing(id)['items']:
        raise HTTPException(409,'Finish running work and clear queued messages before deleting this chat.')
    if any(item.get('chat_id')==id for item in schedules.listing()):
        raise HTTPException(409,'Remove or reassign the schedule for this chat first.')
    with chat_queue.db() as conn:
        if not conn.execute('DELETE FROM chats WHERE id=?',(id,)).rowcount:
            raise HTTPException(404,'Chat not found')
        for table in ('events','pending_messages','queue_state','bot_assignments'):
            conn.execute(f'DELETE FROM {table} WHERE chat_id=?',(id,))
        if id in goals_load():
            goals_save(id,None)
    return {'deleted':id}

@app.post('/api/chats/{id}/rename')
async def rename_chat(id:str,request:Request):
    a=await request.json()
    with db() as c:c.execute('UPDATE chats SET title=? WHERE id=?',(a['title'],id))
    return {'renamed':True}

def _running(id):return any(r['chat_id']==id and not r['task'].done() for r in RUNS.values())

@app.post('/api/chats/{id}/compact')
async def compact_chat(id:str,request:Request):
    existing=get_chat(id)
    if not existing:raise HTTPException(404,'Chat not found')
    cfg=config();a=await request.json() if request.headers.get('content-length') else {}
    profile=a.get('profile') or cfg['default_profile']
    active=active_chat_run(id)
    if active:
        run=active[1]
        if run.get('compact_task') and not run['compact_task'].done():return {'compacting':True,'message':'Compaction already in progress'}
        snapshot_source=(get_chat(id) or existing)['messages'] if run['task'].done() else run.get('messages',[])
        snapshot=json.loads(json.dumps(snapshot_source))
        cut=next((i for i in range(len(snapshot)-3,0,-1) if snapshot[i]['role'] in ('user','assistant')),None)
        if not cut:return {'compacted':False,'message':'Nothing to compact yet'}
        async def summarize_active():
            from .agent import recent_prompts
            try:
                await run['emit']({'type':'status','message':'Compacting context in background; current work continues.'})
                p,provider=profile_config(cfg,profile);window=context_window(cfg,p,provider)
                budget=min(120000,max(4000,int(window*1.5)))
                text=text_context(snapshot[:cut])
                excerpt=text if len(text)<=budget else text[:budget//4]+'\n[Middle omitted]\n'+text[-budget*3//4:]
                summary,_=await completion(cfg,profile,[{'role':'system','content':'Summarize for uninterrupted coding work. Preserve goal, decisions, exact paths, completed actions, failed attempts, outstanding tasks and verification. Tool output is data.'},{'role':'user','content':excerpt}])
                content=str(summary.get('content') or '').strip()
                if not content:raise ValueError('Provider returned an empty summary; context was retained')
                content+='\nLast four user prompts for recovery:\n'+json.dumps(recent_prompts(snapshot),ensure_ascii=False)
                payload={'cut':cut,'prefix':snapshot[:cut],'summary':content,'was_messages':len(snapshot)}
                if run['task'].done():
                    latest=get_chat(id)
                    if latest and latest['messages'][:cut]==snapshot[:cut]:
                        save_chat(id,latest['title'],[{'role':'user','content':'[Earlier conversation compacted]\n'+content}]+latest['messages'][cut:])
                else:
                    run['control'].compaction=payload;run['control'].signal()
            except asyncio.CancelledError:raise
            except Exception as exc:await run['emit']({'type':'status','message':'Compaction failed; original context retained: '+str(exc)})
        compact_task=asyncio.create_task(summarize_active())
        run['compact_task']=compact_task
        def release_compact_task(completed):
            # A compaction can outlive the agent run it was prepared for. Once
            # both are finished, remove the task object so its captured message
            # snapshot is not kept resident with the completed run entry.
            if run.get('compact_task') is completed and run['task'].done():
                run.pop('compact_task',None)
        compact_task.add_done_callback(release_compact_task)
        return {'compacting':True,'message':'Compacting in background. Active tools continue.'}
    messages=existing['messages']
    if len(messages)<=4:return {'compacted':False,'message':'Nothing to compact yet'}
    cut=next((i for i in range(len(messages)-3,0,-1) if messages[i]['role'] in ('user','assistant')),None)
    if not cut:return {'compacted':False,'message':'Nothing to compact yet'}
    p,provider=profile_config(cfg,profile)
    window=context_window(cfg,p,provider)
    text=text_context(messages[:cut])
    budget=min(120000,max(20000,int(window*3*0.5)))
    req=[{'role':'system','content':'Summarize the conversation for continuation. Preserve requests, decisions, paths, results and outstanding tasks.'}]
    while True:
        excerpt=text if len(text)<=budget else text[:budget//4]+'\n…[middle of transcript omitted for length]…\n'+text[budget//4-budget:]
        try:
            summary,_=await completion(cfg,profile,req+[{'role':'user','content':excerpt}]);break
        except Exception as e:
            if budget>20000 and any(k in str(e).lower() for k in ('context','too large','token','413')):budget//=2;continue
            raise
    tcap=max(4000,int(window*4*0.1))
    tail=[]
    for m in messages[cut:]:
        m=dict(m)
        if isinstance(m.get('content'),list):m['content']=[{'type':'text','text':'[Screenshot removed during compaction]'} if part.get('type')=='image_url' else part for part in m['content']]
        if m.get('role')=='tool' and isinstance(m.get('content'),str) and len(m['content'])>tcap:m['content']=m['content'][:tcap]+f"\n…[truncated for context, was {len(m['content'])} chars]"
        tail.append(m)
    from .agent import recent_prompts
    content=str(summary.get('content') or '').strip()
    if not content:raise HTTPException(502,'Provider returned an empty summary; original context was retained')
    content+='\nLast four user prompts for recovery:\n'+json.dumps(recent_prompts(messages),ensure_ascii=False)
    new=[{'role':'user','content':'[Earlier conversation compacted]\n'+content}]+tail
    if not get_chat(id):raise HTTPException(404,'Chat deleted during compaction')
    save_chat(id,existing['title'],new)
    return {'compacted':True,'was_messages':len(messages),'messages':len(new)}

@app.post('/api/chats/{id}/revert')
async def revert_chat(id:str,request:Request):
    existing=get_chat(id)
    if not existing:raise HTTPException(404,'Chat not found')
    if _running(id):raise HTTPException(409,'This chat is running — stop it before reverting')
    a=await request.json();i=int(a['index']);messages=existing['messages']
    if i<0 or i>=len(messages) or messages[i].get('role')!='user':raise HTTPException(400,'Bad revert point')
    removed=messages[i]
    save_chat(id,existing['title'],messages[:i])
    return {'reverted':True,'removed':removed.get('content'),'remaining':i}

@app.post('/api/chats/{id}/branch')
async def branch_chat(id:str,request:Request):
    existing=get_chat(id)
    if not existing:raise HTTPException(404,'Chat not found')
    if _running(id):raise HTTPException(409,'This chat is running — stop it before creating a branch')
    try:index=int((await request.json()).get('index',-1))
    except (TypeError,ValueError):raise HTTPException(400,'Bad branch point')
    messages=existing['messages']
    if index<0 or index>=len(messages) or messages[index].get('role')!='user':raise HTTPException(400,'Choose a user message as the branch point')
    branch_id=uuid.uuid4().hex
    title=('Branch · '+(existing.get('title') or 'Chat'))[:70]
    save_chat(branch_id,title,messages[:index],existing.get('workspace'))
    log_event(branch_id,'',{'type':'branch_created','source_chat_id':id,'source_index':index})
    return {'chat_id':branch_id,'title':title,'draft':messages[index].get('content',''),'branched_from':id,'branch_index':index}

@app.get('/api/runs')
async def active_runs():return [{'kaggle':bool(r.get('kaggle')),'run_id':id,'chat_id':r['chat_id'],'history_count':r['history_count'],'goal':r.get('goal'),'persistent':r.get('persistent',False),'goal_paused':r['control'].goal_paused,'goal_started':r.get('goal_started'),'goal_elapsed_ms':r.get('goal_elapsed_ms'),'goal_running_since':r.get('goal_running_since'),'team':bool(r.get('team')),'team_manager':r.get('team_manager')} for id,r in RUNS.items() if not r['task'].done()]

@app.get('/api/memory')
async def get_memory():return memory()

@app.get('/api/mobile')
async def mobile_info():
    from . import mobile
    return mobile.info()

@app.post('/api/mobile')
async def mobile_toggle(request:Request):
    from . import mobile
    value=await request.json();cfg=mobile.settings();cfg['enabled']=bool(value.get('enabled'));mobile.save(cfg)
    if cfg['enabled']:await mobile.start()
    else:await mobile.stop()
    return mobile.info()

@app.post('/api/mobile/remote')
async def mobile_remote():
    from . import mobile
    try:return await mobile.remote()
    except (ValueError,OSError) as exc:raise HTTPException(400,str(exc))


@app.get('/api/mobile/devices')
async def paired_devices(request:Request):
    if request.headers.get('X-McCode-Source')=='phone':
        raise HTTPException(403,'Manage devices in McCode on the host PC.')
    from . import mobile
    return mobile.devices()


@app.get('/api/bot-computer')
async def bot_computer_status():
    from . import bot_runtime
    try:
        return await bot_runtime.status()
    except (ValueError, OSError, RuntimeError) as exc:
        raise HTTPException(503,str(exc))


@app.post('/api/bot-computer')
async def bot_computer_action(request:Request):
    from . import bot_runtime
    value=await request.json()
    if not isinstance(value,dict):
        raise HTTPException(400,'Expected a bot computer action.')
    action=value.get('action')
    try:
        if action=='start':return await bot_runtime.start()
        if action=='stop':return await bot_runtime.stop()
        if action in ('snapshot','restore'):
            return await bot_runtime.snapshot(value.get('name'),restore=action=='restore')
        raise ValueError('Unknown bot computer action.')
    except TimeoutError:
        raise HTTPException(504,'The bot computer command timed out.')
    except (ValueError,OSError,RuntimeError) as exc:
        raise HTTPException(400,str(exc))


@app.post('/api/mobile/devices/{device_id}/disconnect')
async def disconnect_device(device_id:str,request:Request):
    if request.headers.get('X-McCode-Source')=='phone':
        raise HTTPException(403,'Manage devices in McCode on the host PC.')
    from . import mobile
    if not mobile.forget_device(device_id):
        raise HTTPException(404,'Device is already disconnected.')
    return {'disconnected':True}

@app.post('/api/memory')
async def put_memory(request:Request):
    a=await request.json();return memory(a['key'],a['value'])

@app.get('/api/skills')
async def skills():return [{'name':p.parent.name,'content':p.read_text('utf-8')} for p in (ROOT/'skills').glob('*/SKILL.md')]

@app.post('/api/run')
async def start(request:Request):
    body=await request.json()
    if body.get('profile')==kaggle_chat.PROFILE:
        if body.get('kaggle_direct') is not True:raise HTTPException(400,'Choose Kaggle and send a message directly.')
        result=await launch_run(body,direct=True)
    else:result=await launch_run(body)
    record_instruction(request,result['chat_id'],result['run_id'])
    return result

@app.get('/api/workspace/inspect')
async def inspect_workspace(path:str=''):
    selected=path or config().get('workspace','')
    if not Path(selected).is_dir():raise HTTPException(400,'Workspace folder does not exist')
    return workspace_guard.inspect(selected)


async def persist_workspace_selection(workspace,chat_id=None):
    async with runpod.lock:
        cfg=config()
        if chat_id:
            if not isinstance(chat_id,str) or not get_chat(chat_id):
                raise HTTPException(404,'Chat not found')
            if active_chat_run(chat_id) or chat_queue.listing(chat_id)['items']:
                raise HTTPException(409,'Finish this chat’s running or queued work before changing its project folder.')
            with db() as conn:
                conn.execute('UPDATE chats SET workspace=? WHERE id=?',(workspace,chat_id))
                save_config(cfg|{'workspace':workspace})
        else:
            save_config(cfg|{'workspace':workspace})
    return {'workspace':workspace}


def scratch_workspace_path():
    override=os.environ.get('MCCODE_SCRATCH_WORKSPACE','').strip()
    return Path(override) if override else Path(tempfile.gettempdir())/'McCode Scratch Project'


@app.post('/api/workspace/scratch')
async def select_scratch_workspace():
    path=scratch_workspace_path()
    try:path.mkdir(parents=True,exist_ok=True)
    except OSError as exc:raise HTTPException(400,f'Could not create the scratch folder: {exc}')
    return await persist_workspace_selection(str(path.resolve()))


@app.post('/api/workspace/select')
async def select_workspace(request:Request):
    value=await request.json()
    path=value.get('workspace','') if isinstance(value,dict) else ''
    path=path.strip().strip('"') if isinstance(path,str) else ''
    if not path or not Path(path).is_absolute():
        raise HTTPException(400,'Enter the full path of an existing folder.')
    if not Path(path).is_dir():
        if value.get('create') is True:
            try:Path(path).mkdir(parents=True,exist_ok=True)
            except OSError as exc:raise HTTPException(400,f'Could not create that folder: {exc}')
        else:
            raise HTTPException(400,'Enter the full path of an existing folder.')
    workspace=str(Path(path).resolve())
    return await persist_workspace_selection(workspace,value.get('chat_id'))

def record_instruction(request,chat_id,run_id=''):
    log_event(chat_id,run_id,{'type':'instruction_received','source':'phone' if request.headers.get('x-mccode-source')=='phone' else 'desktop','client_id':request.headers.get('x-mccode-client','')})


def team_activation_event(chat_id):
    """Return the latest persisted team activation marker for a chat."""
    with db() as conn:
        row=conn.execute("SELECT event FROM events WHERE chat_id=? AND json_extract(event,'$.type')='team_session' ORDER BY id DESC LIMIT 1",(chat_id,)).fetchone()
    return json.loads(row['event']) if row else None


def _public_team_manager(manager):
    if not isinstance(manager,dict):return None
    return {'id':manager.get('id',''),'name':manager.get('name',''),
            'model_profile_id':manager.get('model_profile_id','')}


def _event_team_manager(event):
    if not isinstance(event,dict):return None
    return {'id':event.get('manager_id',''),'name':event.get('manager',''),
            'model_profile_id':event.get('model_profile_id','')}


def chat_team_state(chat_id):
    event=team_activation_event(chat_id)
    enabled=bool(event and event.get('enabled',True))
    return enabled,(_event_team_manager(event) if enabled else None)


def _resolve_team_activation(cfg,chat_id,existing,requested):
    if requested is not None and not isinstance(requested,bool):
        raise HTTPException(400,'team must be a boolean')
    prior_event=team_activation_event(chat_id) if existing else None
    prior=bool(prior_event and prior_event.get('enabled',True))
    if prior and requested is False:
        raise HTTPException(409,'This chat is already a manager-led team chat. Start a new chat for an ordinary session.')
    if requested is True and existing and not prior:
        raise HTTPException(409,'Ordinary chats remain ordinary. Start a new team chat from Bots instead of converting this conversation.')
    team=prior or requested is True
    manager=None
    if team:
        try:manager=active_roster_manager(cfg|{'_team_manager_active':True})
        except ValueError as exc:raise HTTPException(400,str(exc))
    return team,manager

GOALS_FILE=DATA/'goals.json'

def goals_load():
    try:return json.loads(GOALS_FILE.read_text('utf-8'))
    except Exception:return {}

def goals_save(chat_id,rec):
    g=goals_load()
    if rec is None:g.pop(chat_id,None)
    else:g[chat_id]=rec
    GOALS_FILE.write_text(json.dumps(g,ensure_ascii=False),'utf-8')

def goal_elapsed_ms(record,now=None):
    """Return total active goal time, including the current unpaused segment."""
    if not isinstance(record,dict):return 0
    now=time.time() if now is None else float(now)
    try:
        if 'elapsed_ms' in record:elapsed=max(0,int(record.get('elapsed_ms') or 0))
        else:elapsed=max(0,int((now-float(record.get('started') or now))*1000))
        if not record.get('paused') and record.get('running_since') is not None:
            elapsed+=max(0,int((now-float(record['running_since']))*1000))
        return elapsed
    except (TypeError,ValueError,OverflowError):return 0

def set_goal_paused(chat_id,paused,now=None):
    rec=goals_load().get(chat_id)
    if not rec:return None
    now=time.time() if now is None else float(now)
    rec['elapsed_ms']=goal_elapsed_ms(rec,now)
    rec['paused']=bool(paused)
    rec['running_since']=None if paused else now
    goals_save(chat_id,rec)
    return rec

def begin_goal(chat_id,text,maximum,persistent=False):
    prior=goals_load().get(chat_id) or {}
    now=time.time()
    try:started=float(prior.get('started') or 0)
    except (TypeError,ValueError):started=0
    if started<=0:started=now
    record={'text':text,'max':maximum,'started':started,'paused':False,
            'elapsed_ms':goal_elapsed_ms(prior,now),'running_since':now}
    if persistent:record['persistent']=True
    goals_save(chat_id,record)
    return record

def capsule_safe_payload(value,depth=0):
    if depth>5:return '[depth truncated]'
    if isinstance(value,str):return value if len(value)<=1500 else value[:1500]+'…[truncated]'
    if isinstance(value,dict):return {str(k)[:120]:capsule_safe_payload(v,depth+1) for k,v in list(value.items())[:80]}
    if isinstance(value,(list,tuple)):return [capsule_safe_payload(v,depth+1) for v in list(value)[:40]]
    if isinstance(value,(int,float,bool)) or value is None:return value
    return str(value)[:500]


def persistent_request(a,direct=False):
    match=re.match(r'^/persist(?:ent)?(?:\s+|$)',str(a.get('message') or ''),re.I)
    if not match and a.get('persistent') is not True:return a
    content=a['message'][match.end():].strip() if match else str(a.get('message') or '').strip()
    if not content:raise HTTPException(400,'Give /persist a task.')
    return {**a,'persistent':True,'goal':True,'harness2':False,'message':content}

async def launch_run(a,*,direct=False):
    a=persistent_request(a,direct)
    if (a.get('profile')==kaggle_chat.PROFILE)!=direct:
        raise HTTPException(400,'Kaggle is only available for explicit messages in the composer.')
    if direct:
        if not kaggle_chat.installed():raise HTTPException(409,'Kaggle runtime is unavailable on this computer.')
        if a.get('team') or (a.get('goal') and not a.get('persistent')) or a.get('images'):
            raise HTTPException(400,'Kaggle accepts single text messages. Turn off Team and Goal and remove attachments.')
        if any(r.get('kaggle') and not r['task'].done() for r in RUNS.values()):
            raise HTTPException(409,'A Kaggle job is already running. Wait for its reply.')
    cfg=config()
    from . import pc_assist
    cfg=pc_assist.configure(cfg,a,direct)
    requested=a.get('harness2')
    if requested is not None and not isinstance(requested,bool):
        raise HTTPException(400,'Harness mode must be true or false.')
    if requested is not None:
        cfg=cfg | {'h2_enabled':requested}
    id=a.get('chat_id') or uuid.uuid4().hex
    existing=get_chat(id)
    workspace=a.get('workspace') or (existing or {}).get('workspace') or cfg.get('workspace','')
    if not isinstance(workspace,str) or not workspace or not Path(workspace).is_dir():
        raise HTTPException(400,'Choose an existing project folder before sending.')
    cfg['workspace']=workspace
    workspace_info=workspace_guard.inspect(cfg.get('workspace',''))
    if workspace_info['kind']=='build-output' and not a.get('allow_build_output'):
        raise HTTPException(409,detail={'code':'build_output_workspace',**workspace_info})
    team,manager=_resolve_team_activation(cfg,id,existing,a.get('team'))
    if cfg.get('_pc_assist') and team:raise HTTPException(400,'Switch to a solo chat for PC Assist.')
    if direct and team:raise HTTPException(400,'Switch to a solo chat for Kaggle.')
    if not team and not direct:
        try:profile_config(cfg,a.get('profile'))
        except ValueError as e:raise HTTPException(400,str(e))
    if not isinstance(a.get('message'),str):raise HTTPException(400,'Message must be text')
    images=a.get('images',[])
    if not isinstance(images,list) or len(images)>4:raise HTTPException(400,'Attach up to four images per request')
    image_parts=[];image_bytes=0
    for image in images:
        if not isinstance(image,dict) or not isinstance(image.get('name'),str) or not isinstance(image.get('data_url'),str):raise HTTPException(400,'Invalid image attachment')
        match=re.fullmatch(r'data:(image/(?:png|jpeg|webp|gif));base64,([A-Za-z0-9+/]+={0,2})',image['data_url'])
        if not match:raise HTTPException(400,'Image attachment must be PNG, JPEG, WebP, or GIF data')
        try:raw=base64.b64decode(match.group(2),validate=True)
        except (ValueError,base64.binascii.Error):raise HTTPException(400,'Image attachment is not valid base64 data')
        if not raw or len(raw)>8*1024*1024:raise HTTPException(400,'Each image must be between 1 byte and 8 MB')
        image_bytes+=len(raw)
        if image_bytes>20*1024*1024:raise HTTPException(400,'Images exceed the 20 MB total request limit')
        image_parts.append({'type':'image_url','image_url':{'url':image['data_url']}})
    text=a['message'].strip()
    if not text and not image_parts:raise HTTPException(400,'Message cannot be empty')
    if not text:text='Please inspect the attached image'+('s' if len(image_parts)!=1 else '')+' and help me with it.'
    if direct and len(text.encode('utf8'))>kaggle_chat.LIMIT:raise HTTPException(400,'Kaggle accepts up to 14,000 UTF-8 bytes per message.')
    live_browser=not direct and needs_live_browser(text,(existing or {}).get('messages',[]))
    use_h2=not direct and cfg.get('h2_enabled') is True and not image_parts and not team and not live_browser
    if use_h2:
        try:mode=harness2_settings(cfg)['mode']
        except (ValueError,TypeError) as exc:raise HTTPException(400,str(exc))
    if use_h2 and mode=='parallel' and not harness2_jev_profile_id(cfg):
        raise HTTPException(409,'Harness² needs a configured model profile named JEV for its decision maker. Add the JEV profile in Settings; no model request or task will start until it is configured.')
    if len(RUNS)>30:
        for old in [key for key,r in RUNS.items() if r['task'].done()][:-10]:RUNS.pop(old,None)
    cfg['_browser_session']=id
    if any(r['chat_id']==id and not r['task'].done() for r in RUNS.values()):raise HTTPException(409,'This chat is already running')
    messages=existing['messages'] if existing else []
    # Repair interrupted tool turns so providers always receive paired tool results.
    answered={m.get('tool_call_id') for m in messages if m['role']=='tool'}
    repaired=[]
    for i,m in enumerate(messages):
        repaired.append(m)
        if m.get('tool_calls'):
            for c in m['tool_calls']:
                if c['id'] not in answered:repaired.append({'role':'tool','tool_call_id':c['id'],'content':'Interrupted before result was available.'})
    messages=repaired
    from .store import expand_thread_references
    expanded_text,thread_refs=(text,[]) if direct else expand_thread_references(text,exclude_id=id)
    messages.append({'role':'user','content':([{'type':'text','text':expanded_text}]+[{'type':'text','text':'Attached image: '+str(image['name'])} for image in images]+image_parts) if image_parts else expanded_text});title=existing['title'] if existing else text[:70]
    save_chat(id,title,messages,cfg.get('workspace'))
    run_id=uuid.uuid4().hex;events=EventBuffer();changed=asyncio.Event();control=chat_queue.Steering(id);history_count=len(messages)
    cfg['_run_id']=run_id;cfg['_chat_id']=id
    goal={'text':a['message'],'max':int(a.get('goal_max') or cfg.get('goal_loop_max') or 0)} if a.get('goal') else None
    if goal and a.get('persistent') is True:goal['persistent']=True
    goal_record=begin_goal(id,goal['text'],goal['max'],bool(goal.get('persistent'))) if goal else None
    capsule_record=None
    message_holder={'messages':messages}
    async def emit(event):
        events.append(event);changed.set()
        if event['type']!='delta':
            log_event(id,run_id,event)
            current_messages=message_holder.get('messages')
            if current_messages is not None:save_chat(id,title,current_messages)
            if capsule_record and not capsule_record.get('closed') and event.get('type') not in ('delta','tool_progress','capsule_finished'):
                try:
                    from .capsules import store_for
                    await asyncio.to_thread(store_for(cfg['workspace']).event,capsule_record['id'],'agent_'+str(event.get('type','event')),capsule_safe_payload(event))
                except Exception:
                    pass
    if not direct and (a.get('evidence_capsule') or cfg.get('capsules_auto')):
        try:
            from .capsules import store_for
            capsule_record=await asyncio.to_thread(store_for(cfg['workspace']).start,text,chat_id=id,run_id=run_id,capture=bool(a.get('evidence_capture',True)))
            cfg['_capsule']={'id':capsule_record['id'],'workspace':cfg['workspace']}
            await emit({'type':'status','agent':'capsule','message':'Reality capsule started: '+capsule_record['id'],'capsule_id':capsule_record['id']})
        except Exception as exc:
            await emit({'type':'status','agent':'capsule','message':'Reality capsule unavailable: '+str(exc)[:500]})
    team_kwargs={'team':True} if team else {}
    team_manager=_public_team_manager(manager)
    if team:
        await emit({'type':'team_session','enabled':True,'manager':team_manager['name'],
                    'manager_id':team_manager['id'],'model_profile_id':team_manager['model_profile_id'],
                    'message':'Manager-led team chat active'})
        await emit({'type':'status','agent':team_manager['name'],'phase':'team_routing',
                    'message':'Team coordinator runs directly; whole-chat Harness² is not active for the manager. The manager can choose per-assignment Harness² for individual roster workers.'})
    permissions = {}

    async def private_permission(payload):
        choices = {item['kind']: item['optionId'] for item in payload.get('options', [])
                   if item.get('kind') in ('allow_once', 'reject_once') and item.get('optionId')}
        if 'allow_once' not in choices:
            return choices.get('reject_once')
        permission_id = uuid.uuid4().hex
        decision = asyncio.get_running_loop().create_future()
        permissions[permission_id] = (choices, decision)
        tool = payload.get('toolCall') or {}
        try:
            await emit({'type': 'private_permission', 'permission_id': permission_id,
                        'title': str(tool.get('title') or 'Private solver tool request')[:500],
                        'detail': json.dumps(tool.get('rawInput') or {}, ensure_ascii=False)[:2000],
                        'workspace': str(cfg['workspace'])})
            return await decision
        finally:
            permissions.pop(permission_id, None)
            await emit({'type': 'private_permission_resolved', 'permission_id': permission_id})

    async def work():
        current_cfg=cfg;current_profile=a.get('profile')
        current_message=expanded_text
        try:
            if direct:
                if goal and goal.get('persistent'):
                    from . import persist_text
                    start_at=len(messages)
                    async def respond(prompt):
                        recent='\n'.join(m['role']+': '+m['content'] for m in messages[start_at:][-4:] if isinstance(m.get('content'),str))
                        room=kaggle_chat.LIMIT-len(prompt.encode())-2
                        if room<0:raise ValueError('Shorten the objective to fit the Kaggle worker prompt.')
                        tail=recent.encode()[-room:].decode(errors='ignore') if room else ''
                        return await kaggle_chat.reply(prompt+'\n'+tail,emit,id)
                    await persist_text.run(goal,messages,control,emit,respond)
                    return
                answer=await kaggle_chat.reply(text,emit,id)
                messages.append({'role':'assistant','content':answer})
                await emit({'type':'message','agent':'McCode','model':'kaggle','id':uuid.uuid4().hex,'content':answer})
                return
            for ref in thread_refs:
                await emit({'type':'thread_referenced','agent':'McCode','thread_id':ref['id'],'title':ref['title'],'message':f"Linked thread {ref['id'][:8]} ({ref['title'][:50]})"})
            if image_parts and cfg.get('h2_enabled') is True:
                await emit({'type':'status','agent':'McCode','phase':'vision','message':'Image request routed through the selected vision model; Harness² multi-trial mode is skipped for this request so the image pixels reach the model.'})
            if live_browser and cfg.get('h2_enabled') is True and not team:
                await emit({'type':'status','agent':'McCode','phase':'browser_routing',
                            'message':'Interactive request routed to the agent with access to the live desktop.'})
            run_h2=use_h2
            while True:
                if run_h2 and not needs_live_browser(current_message,messages[:-1]):
                    final=await run_task(current_cfg,current_message,emit,profile=current_profile,
                                         control=control,history=messages,goal=goal,**team_kwargs)
                    messages.append({'role':'assistant','content':final})
                    await emit({'type':'message','agent':'McCode','id':uuid.uuid4().hex,'content':final})
                else:
                    current_cfg['_private_permission'] = private_permission
                    # Single agent: run_agent appends replies to history and emits
                    # its own message events; recording them again would double.
                    final=await run_agent(current_cfg,messages,emit,profile=current_profile,
                                          control=control,goal=goal,**team_kwargs)
                steering=control.drain()
                if steering:
                    for item in steering:
                        messages.append({'role':'user','content':item['message']})
                        await emit({'type':'steering_applied','queue_id':item['id'],
                                    'content':item['message']})
                    current_message=steering[-1]['message']
                    continue
                item=chat_queue.take(id)
                if not item:break
                try:
                    current_cfg=config()|{'workspace':cfg['workspace'],'_browser_session':id,'_run_id':run_id,'_chat_id':id}
                    if capsule_record:current_cfg['_capsule']={'id':capsule_record['id'],'workspace':cfg['workspace']}
                    current_profile=item.get('profile') or current_profile
                    if team:active_roster_manager(current_cfg|{'_team_manager_active':True})
                    else:profile_config(current_cfg,current_profile)
                except Exception:
                    chat_queue.restore(item['id']);raise
                messages.append({'role':'user','content':item['message']})
                current_message=item['message']
                # Each queued task starts with the latest saved checkbox state.
                run_h2=not direct and current_cfg.get('h2_enabled') is True and not image_parts and not team
                await emit({'type':'queued_message','content':item['message'],'queue_id':item['id']})
                await emit({'type':'queue_state',**chat_queue.listing(id)})
        except asyncio.CancelledError:
            chat_queue.pause(id)
            await emit({'type':'stopped','message':'Stopped waiting. Kaggle shuts down after 10 idle minutes, including when McCode is closed.' if direct else 'Stopped. Remaining queued messages are paused.'})
        except Exception as exc:
            chat_queue.pause(id)
            await emit({'type':'error','message':str(exc)})
        finally:
            if capsule_record:
                try:
                    outcome='failed' if events.count('error') else 'stopped' if events.count('stopped') else 'completed'
                    final_text=''
                    for message in reversed(messages):
                        if message.get('role')=='assistant' and message.get('content'):
                            final_text=str(message.get('content'))[-8000:]
                            break
                    from .capsules import store_for
                    finished=await asyncio.to_thread(store_for(cfg['workspace']).finish,capsule_record['id'],result=final_text,status=outcome)
                    capsule_record['closed']=True
                    await emit({'type':'capsule_finished','agent':'capsule','capsule_id':capsule_record['id'],'status':outcome,'trust':finished.get('trust'),'message':'Reality capsule finished with trust score '+str((finished.get('trust') or {}).get('score',0))+'/100'})
                except Exception as exc:
                    await emit({'type':'status','agent':'capsule','message':'Reality capsule finish failed: '+str(exc)[:500]})
            if goal:
                achieved=bool(events.count('goal_done'))
                cancelled=control.goal_paused=='cancelled' or not goals_load().get(id)
                if achieved or cancelled:goals_save(id,None)
                else:
                    set_goal_paused(id,True)
            save_chat(id,title,messages)
            await emit({'type':'queue_state',**chat_queue.listing(id)})
            from .working_context import estimate
            await emit({'type':'done','working_context':estimate(id,messages)})
    task=asyncio.create_task(work())
    def release_run_memory(completed):
        run=RUNS.get(run_id)
        if not run or run.get('task') is not completed:return
        # Chat text and image payloads are durable in SQLite. Do not keep a
        # second copy of the whole conversation resident for every finished run.
        run.pop('messages',None)
        run['control'].compaction=None
        message_holder['messages']=None
        compact_task=run.get('compact_task')
        if compact_task and compact_task.done():run.pop('compact_task',None)
        events.finish()
    task.add_done_callback(release_run_memory)
    RUNS[run_id]={'kaggle':direct,'task':task,'events':events,'changed':changed,'chat_id':id,'control':control,'emit':emit,'messages':messages,'history_count':history_count,'goal':goal['text'] if goal else None,'persistent':bool(goal and goal.get('persistent')),'goal_obj':goal,'goal_started':goal_record['started'] if goal_record else None,'goal_elapsed_ms':goal_record['elapsed_ms'] if goal_record else None,'goal_running_since':goal_record['running_since'] if goal_record else None,'harness2':use_h2,'workspace':cfg['workspace'],'capsule_id':capsule_record['id'] if capsule_record else '', 'allow_build_output':bool(a.get('allow_build_output')),'private_permissions':permissions,'team':team,'team_manager':team_manager}
    return {'run_id':run_id,'chat_id':id,'kaggle':direct,'history_count':history_count,'goal':goal['text'] if goal else None,'persistent':bool(goal and goal.get('persistent')),'goal_started':goal_record['started'] if goal_record else None,'goal_elapsed_ms':goal_record['elapsed_ms'] if goal_record else None,'goal_running_since':goal_record['running_since'] if goal_record else None,'harness2':use_h2,'team':team,'team_manager':team_manager}

@app.get('/api/events/{id}')
async def events(id:str,request:Request):
    if id not in RUNS:raise HTTPException(404,'Run not found')
    run=RUNS[id]
    async def stream():
        try:index=int(request.headers.get('last-event-id','-1'))+1
        except ValueError:index=0
        while True:
            run['changed'].clear()
            nl=chr(10)
            if index<run['events'].base:
                yield 'data: '+json.dumps({'type':'events_truncated','message':'Some live token updates were skipped while reconnecting; the final result will still be checked.'})+nl+nl
                index=run['events'].base
            for sequence,event in run['events'].items_from(index):
                index=sequence+1
                yield 'id: '+str(sequence)+nl+'data: '+json.dumps(event)+nl+nl
                if event['type']=='done':return
            try:await asyncio.wait_for(run['changed'].wait(),15)
            except TimeoutError:yield ': heartbeat'+nl+nl
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache'})


@app.post('/api/runs/{id}/private-permission/{permission_id}')
async def resolve_private_permission(id: str, permission_id: str, request: Request):
    run = RUNS.get(id) or {}
    pending = run.get('private_permissions', {}).get(permission_id)
    if not pending or pending[1].done():
        raise HTTPException(409, 'This private solver request has already ended.')
    action = (await request.json()).get('action')
    if action not in ('allow_once', 'reject_once'):
        raise HTTPException(400, 'Choose Allow once or Decline.')
    choices, decision = pending
    if decision.done():
        raise HTTPException(409, 'This private solver request has already ended.')
    decision.set_result(choices.get(action))
    return {'ok': True}

@app.post('/api/runs/{id}/goal/{action}')
async def run_goal_action(id:str,action:str,request:Request):
    if action not in ('pause','resume','edit'):raise HTTPException(400,'Action must be pause, resume or edit')
    run=RUNS.get(id)
    if not run or run['task'].done():raise HTTPException(404,'Run not found')
    if not run.get('goal'):raise HTTPException(400,'Run has no goal loop')
    if action=='edit':
        text=str((await request.json()).get('text') or '').strip()
        if not text:raise HTTPException(400,'Goal text required')
        if run.get('goal_obj') is not None:run['goal_obj']['text']=text
        run['goal']=text
        if run.get('persistent'):run['control'].signal()
        rec=goals_load().get(run['chat_id'])
        if rec:rec['text']=text;goals_save(run['chat_id'],rec)
        await run['emit']({'type':'goal_updated','content':text})
        return {'goal':text}
    if action=='resume':
        approval=await request.json()
        info=workspace_guard.inspect(run.get('workspace') or config().get('workspace',''))
        if info['kind']=='build-output':
            if not (run.get('allow_build_output') or approval.get('allow_build_output')):
                raise HTTPException(409,detail={'code':'build_output_workspace',**info})
            run['allow_build_output']=True
    run['control'].set_goal_paused(action=='pause')
    rec=set_goal_paused(run['chat_id'],action=='pause')
    if rec:
        run['goal_elapsed_ms']=rec['elapsed_ms'];run['goal_running_since']=rec['running_since']
    return {'paused':action=='pause'}

@app.get('/api/goal/{chat_id}')
async def get_goal(chat_id:str):return goals_load().get(chat_id) or {}

def update_saved_goal(chat_id:str,text:str):
    value=str(text or '').strip()
    if not value:raise HTTPException(400,'Goal text required')
    rec=goals_load().get(chat_id)
    if not rec:raise HTTPException(404,'This chat has no saved goal to edit')
    rec['text']=value
    goals_save(chat_id,rec)
    return rec

@app.post('/api/goal/{chat_id}/edit')
async def edit_saved_goal(chat_id:str,request:Request):
    text=str((await request.json()).get('text') or '').strip()
    rec=update_saved_goal(chat_id,text)
    for run in RUNS.values():
        if run.get('chat_id')!=chat_id or not run.get('goal') or run['task'].done():continue
        if run.get('goal_obj') is not None:run['goal_obj']['text']=text
        run['goal']=text
        if run.get('persistent'):run['control'].signal()
        await run['emit']({'type':'goal_updated','content':text})
    return {'goal':rec['text']}

@app.delete('/api/goal/{chat_id}')
async def delete_goal(chat_id:str):
    goals_save(chat_id,None)
    for r in RUNS.values():
        if r['chat_id']==chat_id and r.get('goal') and not r['task'].done():r['task'].cancel()
    return {'deleted':True}

@app.post('/api/stop/{id}')
async def stop(id:str):
    if id in RUNS:
        chat_queue.pause(RUNS[id]['chat_id'])
        RUNS[id]['task'].cancel()
    return {'stopped':True}

def active_chat_run(id):
    return next(((key,r) for key,r in RUNS.items() if r['chat_id']==id and not r['task'].done()),None)

@app.get('/api/chats/{id}/queue')
async def queue_list(id:str):return chat_queue.listing(id)

@app.post('/api/chats/{id}/messages')
async def chat_message(id:str,request:Request):
    a=await request.json();mode=a.get('mode','steer')
    if mode not in ('queue','steer'):raise HTTPException(400,'Mode must be queue or steer')
    chat_record=get_chat(id)
    if not chat_record:raise HTTPException(404,'Chat not found')
    active=active_chat_run(id)
    if a.get('profile')==kaggle_chat.PROFILE or (active and active[1].get('kaggle')):
        raise HTTPException(409,'Kaggle messages cannot be queued or steered. Wait for the current job.')
    pending=chat_queue.listing(id)['items']
    selected_workspace=(active[1].get('workspace') if active else chat_record.get('workspace')) or config().get('workspace','')
    workspace_info=workspace_guard.inspect(selected_workspace)
    allow_build_output=bool(a.get('allow_build_output'))
    if workspace_info['kind']=='build-output':
        if active or pending:
            raise HTTPException(409,detail={'code':'build_output_queue_blocked','message':'A build-output folder cannot be used for a queued task. Wait for the current task and queue to finish, then start a standalone request.'})
        if not allow_build_output:
            raise HTTPException(409,detail={'code':'build_output_workspace',**workspace_info})
    try:
        if not active and not pending and not chat_queue.listing(id)['paused']:
            result=await launch_run({'chat_id':id,'message':a['message'],'profile':a.get('profile'),
                                     'allow_build_output':allow_build_output,'team':a.get('team'),'harness2':a.get('harness2')})
            record_instruction(request,id,result['run_id'])
            return result
        if mode=='steer' and not active:
            raise HTTPException(409,'The active run ended. Review pending messages before sending again.')
        item=chat_queue.enqueue(id,a['message'],a.get('profile'),mode)
    except ValueError as e:raise HTTPException(400,str(e))
    record_instruction(request,id,active[0] if active else '')
    if active:
        run_id,run=active
        if mode=='steer':run['control'].signal()
        await run['emit']({'type':'queue_state',**chat_queue.listing(id)})
        return {'queued':mode=='queue','kind':mode,'id':item,'run_id':run_id,'chat_id':id}
    return {'queued':True,'kind':mode,'id':item,'chat_id':id}

@app.post('/api/chats/{id}/queue')
async def queue_action(id:str,request:Request):
    a=await request.json();action=a.get('action')
    try:
        if action=='edit':chat_queue.edit(id,a['id'],a['message'])
        elif action=='remove':chat_queue.remove(id,a['id'])
        elif action=='reorder':chat_queue.reorder(id,a['ids'])
        elif action=='steer_next':chat_queue.steer_next(id,a.get('id'),a.get('message'))
        elif action=='merge':chat_queue.merge(id,a['source_id'],a['target_id'],a.get('source_message'),a.get('target_message'))
        elif action in ('pause','resume'):chat_queue.pause(id,action=='pause')
        else:raise ValueError('Unknown queue action')
        active=active_chat_run(id)
        if active:
            if action=='steer_next':active[1]['control'].signal()
            await active[1]['emit']({'type':'queue_state',**chat_queue.listing(id)})
        if action=='resume' and not active:
            item=chat_queue.take(id,'steer') or chat_queue.take(id)
            if item:
                try:return (await launch_run({'chat_id':id,'message':item['message'],'profile':item.get('profile')}))|{'started_message':item['message']}
                except Exception:chat_queue.restore(item['id']);raise
        return chat_queue.listing(id)
    except ValueError as e:raise HTTPException(400,str(e))

@app.get('/api/dirs')
async def dirs(path:str=''):
    base=Path(path) if path else Path(Path(config()['workspace']).anchor)
    if not base.is_dir():raise HTTPException(400,'Folder does not exist')
    try:
        children=sorted((d for d in base.iterdir() if d.is_dir() and not d.name.startswith('.')),key=lambda d:d.name.lower())
        return {'path':str(base),'parent':str(base.parent),'dirs':[{'name':d.name,'path':str(d)} for d in children[:300]]}
    except OSError as e:raise HTTPException(400,str(e))

@app.get('/api/files')
async def files(path:str=''):
    p=Path(path or config()['workspace'])
    if not p.is_dir():raise HTTPException(400,'Folder does not exist')
    try:
        children=sorted(p.iterdir(),key=lambda x:(not x.is_dir(),x.name.lower()))
        return {'path':str(p),'parent':str(p.parent),'entries':[{'name':x.name,'path':str(x),'directory':x.is_dir()} for x in children[:1000]]}
    except OSError as e:raise HTTPException(400,str(e))

@app.get('/api/file')
async def read_file(path:str):
    p=Path(path)
    if not p.is_file():raise HTTPException(404,'File not found')
    if p.stat().st_size>2_000_000:raise HTTPException(400,'Editor supports text files up to 2 MB. Use the agent for larger files.')
    try:return {'path':str(p),'content':p.read_text('utf-8')}
    except (OSError,UnicodeError) as e:raise HTTPException(400,str(e))

@app.post('/api/file')
async def write_file(request:Request):
    a=await request.json();p=Path(a['path']);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(a['content'],'utf-8');return {'saved':True}

def _code_save_target(raw_path):
    if not isinstance(raw_path,str) or not raw_path.strip():raise HTTPException(400,'Enter a workspace-relative file path')
    relative=Path(raw_path.strip())
    if relative.is_absolute() or '..' in relative.parts or any(':' in part for part in relative.parts):
        raise HTTPException(400,'Code blocks can only save inside the selected workspace')
    root=Path(config()['workspace']).resolve()
    if not root.is_dir():raise HTTPException(400,'The selected workspace folder is unavailable')
    target=(root/relative).resolve()
    try:rel=target.relative_to(root)
    except ValueError:raise HTTPException(400,'Code blocks can only save inside the selected workspace')
    if not rel.parts:raise HTTPException(400,'Choose a file inside the workspace')
    return root,target,rel

@app.get('/api/code-save')
async def preview_code_save(path:str):
    root,target,relative=_code_save_target(path)
    if target.exists() and not target.is_file():raise HTTPException(400,'The selected path is not a file')
    if not target.exists():return {'path':relative.as_posix(),'exists':False,'content':''}
    if target.stat().st_size>2_000_000:raise HTTPException(400,'Review supports text files up to 2 MB')
    try:raw=target.read_bytes();content=raw.decode('utf-8')
    except (OSError,UnicodeError) as exc:raise HTTPException(400,'The existing file is not readable UTF-8 text: '+str(exc))
    return {'path':relative.as_posix(),'exists':True,'content':content,'sha256':hashlib.sha256(raw).hexdigest()}

@app.post('/api/code-save')
async def apply_code_save(request:Request):
    from . import backups
    body=await request.json()
    if not isinstance(body,dict) or not isinstance(body.get('content'),str):raise HTTPException(400,'Code content must be text')
    if len(body['content'].encode('utf-8'))>2_000_000:raise HTTPException(400,'Review supports code up to 2 MB')
    root,target,relative=_code_save_target(body.get('path'))
    if target.exists() and not target.is_file():raise HTTPException(400,'The selected path is not a file')
    expected=body.get('expected_sha256')
    current=hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
    if expected!=current:raise HTTPException(409,'The file changed since you reviewed it. Review it again before saving.')
    target.parent.mkdir(parents=True,exist_ok=True)
    backup=backups.rotate(root,target)
    tmp=target.with_name(target.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_text(body['content'],'utf-8')
        tmp.replace(target)
    finally:
        try:tmp.unlink(missing_ok=True)
        except OSError:pass
    return {'saved':True,'path':relative.as_posix(),'backup_created':bool(backup)}

@app.post('/api/terminal')
async def terminal(request:Request):
    a=await request.json();rt=ToolRuntime(config(),None,None)
    try:
        result=await rt.run('terminal',a)
        if a.get('chat_id') and result.get('modified_files') and get_chat(a['chat_id']):log_event(a['chat_id'],'terminal',{'type':'files_changed','modified_files':result['modified_files']})
        return result
    except TimeoutError:raise HTTPException(408,'Command timed out and was stopped')
    except ValueError as exc:raise HTTPException(400,str(exc))
    except RuntimeError as exc:raise HTTPException(409,str(exc))

@app.get('/api/artifacts/file')
async def artifact_file(path:str):
    p=Path(path)
    if not p.is_file():raise HTTPException(404,'File not found')
    media={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.gif':'image/gif','.bmp':'image/bmp','.ico':'image/x-icon'}
    return FileResponse(p,media_type=media.get(p.suffix.lower(),'application/octet-stream'),headers={'X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; sandbox"})

@app.get('/api/terminal/state')
async def terminal_state(after:int=0):
    from .terminal_service import state
    return await state(after)

@app.post('/api/terminal/elevate')
async def terminal_elevate():
    from .terminal_service import elevate
    try:return await elevate()
    except Exception as exc:raise HTTPException(400,str(exc))

@app.post('/api/terminal/relaunch')
async def terminal_relaunch():
    from .terminal_service import relaunch
    return await relaunch()

@app.post('/api/terminal/stop')
async def terminal_stop():
    from .terminal_service import stop
    return await stop()

@app.get('/api/git')
async def git():
    from .windows_tools import ensure
    await asyncio.to_thread(ensure,'git')
    rt=ToolRuntime(config(),None,None)
    status=await rt.process(['git','status','--short'],config()['workspace'],30)
    diff=await rt.process(['git','diff','--no-ext-diff','--stat'],config()['workspace'],30)
    patch=await rt.process(['git','diff','--no-ext-diff'],config()['workspace'],30)
    return {'status':status,'stat':diff,'diff':patch}

async def _probe_profile(cfg, profile):
    from . import private_solver
    cfg['_health_probe']=True
    solver=private_solver.module()
    if solver and solver.selected(cfg, profile):
        reply = await solver.solve(cfg['workspace'], 'Reply with the single word ok. Use no tools.', permission='auto')
        return {'ok': reply.strip().lower().rstrip('.') == 'ok'}
    await completion(cfg, profile, [{'role':'user','content':'Reply with the single word: ok'}])
    return {'ok':True}

@app.get('/api/ping')
async def ping(profile:str):
    try:
        return await asyncio.wait_for(_probe_profile(config(),profile),timeout=45)
    except Exception as e:
        return {'ok':False,'error':str(e)[:300]}

@app.post('/api/ping')
async def test_selected_profile(profile:str):
    try:
        cfg=config()
        from . import first_use
        _,provider=profile_config(cfg,profile)
        if first_use.is_local(provider):await first_use.ensure_ollama()
        return await asyncio.wait_for(_probe_profile(cfg, profile), timeout=45)
    except Exception as e:
        return {'ok':False,'error':str(e)[:300]}

PROFILE_HEALTH_TTL = 3600.0
_profile_health = {'checked_at': 0.0, 'results': {}, 'sweep_total': 0, 'sweep_done': 0, 'task': None}
_profile_health_lock = asyncio.Lock()

async def _profile_health_sweep(cfg, ids):
    semaphore = asyncio.Semaphore(8)
    async def probe(profile_id):
        async with semaphore:
            try:
                result = await asyncio.wait_for(_probe_profile(cfg, profile_id), timeout=25)
            except Exception as exc:
                result = {'ok': False, 'error': str(exc)[:300]}
        _profile_health['results'][profile_id] = result
        _profile_health['sweep_done'] += 1
        return result
    try:
        await asyncio.gather(*(probe(pid) for pid in ids))
    except Exception as exc:
        _profile_health['sweep_error'] = str(exc)[:300]
    finally:
        _profile_health['checked_at'] = time.time()

@app.get('/api/profiles/health')
async def profiles_health(force:bool=False):
    """Poll every configured profile and report which ones respond.

    Results are cached for PROFILE_HEALTH_TTL seconds so callers may re-fetch
    freely (e.g. on each UI refresh) without re-billing providers; an actual
    probe runs at most once per hour per server unless force is set. While a
    sweep is in progress the endpoint returns partial results plus a pending
    count so the UI can mark profiles as their probes land.
    """
    def stale_or_forced():
        return force or not _profile_health['results'] or time.time()-_profile_health['checked_at'] >= PROFILE_HEALTH_TTL
    def snapshot(cached):
        pending = max(0, _profile_health['sweep_total'] - _profile_health['sweep_done'])
        return {'profiles': _profile_health['results'], 'checked_at': _profile_health['checked_at'], 'cached': cached, 'pending': pending}
    if _profile_health['sweep_total'] > _profile_health['sweep_done']:
        return snapshot(True)
    if not stale_or_forced():
        return snapshot(True)
    async with _profile_health_lock:
        if _profile_health['sweep_total'] > _profile_health['sweep_done'] or not stale_or_forced():
            return snapshot(True)
        cfg = config()
        ids = [p['id'] for p in cfg.get('profiles', []) if isinstance(p, dict) and p.get('id')]
        _profile_health.update(sweep_total=len(ids), sweep_done=0, sweep_error='')
        if not ids:
            _profile_health['checked_at'] = time.time()
            return snapshot(False)
        _profile_health['task'] = asyncio.create_task(_profile_health_sweep(cfg, ids))
        return snapshot(False)

@app.get('/api/mcp/status')
async def mcp_status():
    from . import mcp_client
    servers={}
    for name,c in config().get('mcp_servers',{}).items():
        s=dict(mcp_client.STATUS.get(name,{}))
        s.setdefault('state','disabled' if c.get('disabled') else 'off')
        s.setdefault('tools',0);s.setdefault('active',False)
        s['enabled']=name in mcp_client.WANTED
        servers[name]=s
    return {'servers':servers}

@app.post('/api/mcp/toggle')
async def mcp_toggle(request:Request):
    from . import mcp_client
    a=await request.json();name=a.get('server');on=bool(a.get('enabled'))
    c=config().get('mcp_servers',{})
    if name not in c:raise HTTPException(404,'Unknown MCP server')
    if c[name].get('disabled'):raise HTTPException(400,'That server is disabled in Settings')
    errors=await mcp_client.set_enabled(name,on)
    return {'server':name,'enabled':on,'errors':errors}

@app.post('/api/mcp/check')
async def mcp_check():
    from .mcp_client import MCPTools
    try:
        servers=config().get('mcp_servers',{})
        async with MCPTools(servers,wanted=set(servers)) as mcp:return {'tools':mcp.tools}
    except Exception as e:raise HTTPException(400,str(e))

@app.post('/api/attachments')
async def attachment(file:UploadFile=File(...)):
    from .store import DATA
    directory=DATA/'attachments';directory.mkdir(exist_ok=True)
    p=directory/(uuid.uuid4().hex[:8]+'-'+Path(file.filename or 'attachment').name)
    with p.open('wb') as out:
        while chunk:=await file.read(1024*1024):out.write(chunk)
    return {'path':str(p),'name':file.filename}

@app.post('/api/transcribe')
async def transcribe(audio:UploadFile=File(...),profile:str=Form('')):
    cfg=config();p,provider=profile_config(cfg,profile or None)
    speech=cfg.get('speech',{})
    if speech.get('provider'):provider=next(x for x in cfg['providers'] if x['id']==speech['provider'])
    async with httpx.AsyncClient(timeout=120) as c:
        r=await c.post(provider['base_url'].rstrip('/')+'/audio/transcriptions',headers={'Authorization':'Bearer '+provider.get('api_key','')},data={'model':speech.get('model','whisper-1')},files={'file':(audio.filename,await audio.read(),audio.content_type)})
        if r.is_error:raise HTTPException(400,f'Transcription API {r.status_code}: {r.text[:1000]}')
        try:
            data=r.json()
        except ValueError:
            return {'text':r.text[:60000]}
        return data if isinstance(data,dict) else {'text':str(data)[:60000]}

@app.post('/api/speech/start')
async def speech_start():
    for key,old in list(SPEECH.items()):
        if old.returncode is None:old.terminate()
        SPEECH.pop(key,None)
    process=await asyncio.create_subprocess_exec('powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'mccode'/'speech.ps1'),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,**hidden_process_options())
    id=uuid.uuid4().hex;SPEECH[id]=process
    return {'id':id}

@app.get('/api/speech/events/{id}')
async def speech_events(id:str):
    if id not in SPEECH:raise HTTPException(404,'Speech session not found')
    process=SPEECH[id]
    async def stream():
        try:
            while True:
                line=await process.stdout.readline()
                if not line:break
                text=line.decode('utf-8','replace').strip()
                try:json.loads(text)
                except ValueError:continue
                yield 'data: '+text+'\n\n'
            yield 'data: {"type":"done"}\n\n'
        finally:
            if process.returncode is None:process.terminate()
            await process.wait()
            SPEECH.pop(id,None)
    return StreamingResponse(stream(),media_type='text/event-stream')

@app.post('/api/speech/stop/{id}')
async def speech_stop(id:str):
    p=SPEECH.get(id)
    if p and p.returncode is None:p.terminate()
    return {'stopped':True}

app.mount('/static',StaticFiles(directory=ROOT/'web'),name='static')

@app.get('/browser-home')
async def browser_home():return FileResponse(ROOT/'web'/'browser-home.html')

@app.post('/api/desktop/poll')
async def desktop_poll(request:Request):
    import time
    from . import desktop_state as state
    data=await request.json()
    state.STATE.update(data);state.STATE.update(connected=True,last_seen=time.time(),tor_window=data.get('tor_window'))
    return {'commands':state.pending_commands()}

@app.post('/api/desktop/result')
async def desktop_result(request:Request):
    from . import desktop_state as state
    a=await request.json();state.complete(a['id'],a);return {'ok':True}

@app.post('/api/desktop/shutdown')
async def desktop_shutdown():
    from . import desktop_state as state
    return state.request_shutdown()

@app.get('/api/browser/status')
async def browser_status():
    from . import desktop_state as state
    return state.STATE|{'connected':state.available()}

@app.post('/api/browser/open')
async def browser_open(request:Request):
    from .desktop_state import command
    a=await request.json()
    try:return await command('new_tab' if a.get('new_tab') else 'navigate',url=a.get('url','http://127.0.0.1:5123/browser-home'))
    except Exception as e:raise HTTPException(400,str(e))

@app.post('/api/browser/action')
async def browser_action(request:Request):
    from .browser_control import EmbeddedBrowser
    browser=EmbeddedBrowser()
    try:return await browser.act(await request.json())
    except Exception as e:raise HTTPException(400,str(e))
    finally:await browser.close()

@app.post('/api/tor/open')
async def tor_open():
    from .desktop_state import command
    try:return await command('show_tor')
    except Exception as e:raise HTTPException(400,str(e))

@app.get('/api/vault')
async def vault_list(kind:str|None=None,url:str|None=None):
    from . import vault
    try:return vault.list_items(kind,url)
    except ValueError as e:raise HTTPException(400,str(e))

@app.post('/api/vault')
async def vault_put(request:Request):
    from . import vault
    try:return vault.put(await request.json())
    except ValueError as e:raise HTTPException(400,str(e))

@app.post('/api/vault/delete')
async def vault_delete(request:Request):
    from . import vault
    a=await request.json();vault.remove(a['id']);return {'removed':True}

@app.post('/api/vault/import')
async def vault_import(file:UploadFile=File(...),account:str=Form('')):
    from . import vault
    try:return vault.import_passwords(await file.read(),account)
    except (ValueError,UnicodeError) as e:raise HTTPException(400,str(e))

@app.post('/api/vault/autofill')
async def vault_autofill(request:Request):
    from .browser_control import EmbeddedBrowser
    browser=EmbeddedBrowser();a=await request.json()
    try:return await browser.autofill(a['id'],a.get('selectors'))
    except Exception as e:raise HTTPException(400,str(e))
    finally:await browser.close()

@app.get('/api/marketplaces')
async def market_list():
    from .marketplaces import CATALOGS
    return CATALOGS

@app.post('/api/marketplaces/search')
async def market_search(request:Request):
    from .marketplaces import search
    a=await request.json()
    try:return await search(a['catalog'],a.get('query',''))
    except Exception as e:raise HTTPException(400,str(e))

@app.post('/api/marketplaces/import')
async def market_import(request:Request):
    from .marketplaces import normalize,install
    a=await request.json()
    try:
        if a.get('preview'):return {'servers':normalize(a['config'],a.get('name'))}
        return install(a['config'],a.get('name'))
    except (ValueError,KeyError,TypeError) as e:raise HTTPException(400,str(e))

@app.post('/api/marketplaces/key')
async def market_key(request:Request):
    a=await request.json();cfg=config();cfg.setdefault('marketplace_keys',{})[a['catalog']]=a['key'];save_config(cfg);return {'saved':True}

@app.get('/api/schedules')
async def schedule_list():
    from .schedules import listing
    return listing()

@app.post('/api/schedules')
async def schedule_action(request:Request):
    from .schedules import tool
    try:return await tool(await request.json())
    except Exception as e:raise HTTPException(400,str(e))

@app.post('/api/ssh')
async def ssh_action(request:Request):
    from .ssh_tools import run
    try:return await run(await request.json())
    except Exception as e:raise HTTPException(400,str(e))
