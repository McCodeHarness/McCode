"""Explicit, bounded paid sessions for the user's managed RunPod Pod.

Starting is always a user action. After the configured Pod exhausts capacity
retries, McCode may create one catalog-listed Community replacement within the
saved cap. Durable intent records prevent duplicate or untracked deployments.
"""
import asyncio
import base64
import hashlib
import json
import math
import os
import re
import secrets
import time
import zlib
from contextlib import asynccontextmanager
import httpx
from .store import DATA, ROOT, config, save_config

DEFAULTS = dict(pod_id='', api_key='', inference_key='', hf_token='', model='prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1',
                context_tokens=131072,max_tokens=8192,idle_minutes=10, max_minutes=0, max_hourly_usd=0.99, watchdog_installed=False)
VLLM_IMAGE = 'vllm/vllm-openai@sha256:6ee133356d49ed24cee03dd0cda3d3980279a11c107ce3e752c89e76540f41c9'
CAPACITY_RETRY_DELAYS=(10,10,10,10,10,10,10,10,10,10,10)
CAPACITY_REPLACEMENT_SCAN_SECONDS=30
REPLACEMENT_CLOUD='COMMUNITY'
REPLACEMENT_MIN_VRAM_GB=96
# RunPod control-plane operations can queue behind host placement or Pod
# configuration propagation. Keep them alive long enough to return a result.
RUNPOD_API_TIMEOUT=httpx.Timeout(180.0,connect=30.0)
RUNPOD_CONFIG_TIMEOUT=httpx.Timeout(300.0,connect=30.0)

def settings(cfg=None):
    return DEFAULTS | (config() if cfg is None else cfg).get('runpod', {})

def validate(value):
    v = DEFAULTS | {k:v for k,v in value.items() if k in DEFAULTS}
    if v['pod_id'] and not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', v['pod_id']):
        raise ValueError('Invalid RunPod Pod ID')
    # A zero session limit means no absolute cutoff; the renewable Pod
    # watchdog and idle auto-shutdown remain in force. Keep price safeguards.
    for key, low, high in [('idle_minutes',1,480), ('max_hourly_usd',0.01,2.49)]:
        number = float(v[key])
        if not low <= number <= high:raise ValueError(f'{key} must be between {low} and {high}')
        v[key] = number
    raw_max=v.get('max_minutes')
    maximum=0.0 if raw_max in (None,'') else float(raw_max)
    if not math.isfinite(maximum) or maximum<0 or (0<maximum<5) or maximum>5_256_000:
        raise ValueError('max_minutes must be 0 (unlimited) or between 5 and 5256000')
    v['max_minutes']=maximum
    if not isinstance(v['watchdog_installed'], bool):raise ValueError('watchdog_installed must be true or false')
    if not str(v['model']).strip():raise ValueError('A served model ID is required')
    if not isinstance(v['hf_token'],str):raise ValueError('Hugging Face token must be text')
    return v

def session_deadline(v, started_at):
    minutes=float(v.get('max_minutes') or 0)
    return float(started_at)+minutes*60 if minutes else None

def merged_deadline(current, remote):
    if remote is None:return current
    remote=float(remote)
    return remote if current is None else min(float(current),remote)

def preflight_model_resources(v,pod,gpu_catalog):
    """Block the known gated BF16 target when access or VRAM cannot work."""
    if v['model']!='prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1':return
    issues=[]
    if not (v.get('hf_token') or os.environ.get('HF_TOKEN') or os.environ.get('HUGGING_FACE_HUB_TOKEN')):
        issues.append('the gated repository needs accepted access terms and a Hugging Face read token')
    gpu=pod.get('gpu') or {}
    gpu_id=str(gpu.get('id') or '')
    rows=gpu_catalog.get('gpus',[]) if isinstance(gpu_catalog,dict) else gpu_catalog
    match=next((item for item in rows if item.get('id')==gpu_id),None)
    try:vram_gb=float(match.get('memory') or 0) if match else 0
    except (TypeError,ValueError):vram_gb=0
    if not match:
        issues.append('RunPod could not verify VRAM for the assigned GPU from its GPU catalog')
    elif vram_gb<96:
        issues.append(f'its 62.2 GB BF16 weights plus the requested 131k context require a GPU with at least 96 GB VRAM; RunPod catalog reports {vram_gb:g} GB VRAM for this Pod')
    if issues:raise ValueError('Paid startup blocked: '+'; '.join(issues)+'.')

def replacement_candidates(gpu_catalog, hourly_cap):
    """Return only live-listed Community GPU/data-center pairs inside the cap."""
    rows=gpu_catalog.get('gpus',[]) if isinstance(gpu_catalog,dict) else gpu_catalog
    if not isinstance(rows,(list,tuple)):return []
    availability_rank={'HIGH':0,'MEDIUM':1,'LOW':2}
    preferred=('US-NC-1','US-NC-2','US-NE-1','US-PA-1','US-MD-1','US-GA-2',
               'US-IL-1','US-MO-1','US-MO-2','US-CO-1','US-TX-3','US-TX-4',
               'US-WA-1','US-WA-2','US-CA-2','CA-MTL-1','CA-MTL-2','CA-MTL-3',
               'CA-MTL-4','EU-CZ-1','EU-NL-1','EU-RO-1','EUR-IS-1','EUR-IS-2')
    dc_rank={dc:index for index,dc in enumerate(preferred)}
    candidates=[]
    for gpu in rows:
        if not isinstance(gpu,dict):continue
        raw_memory=gpu.get('memory')
        price_data=gpu.get('price')
        raw_price=price_data.get('community') if isinstance(price_data,dict) else None
        try:
            memory=float(raw_memory)
            price=float(raw_price)
        except (TypeError,ValueError):
            continue
        if (isinstance(raw_memory,bool) or isinstance(raw_price,bool)
                or not math.isfinite(memory) or not math.isfinite(price)
                or not isinstance(gpu.get('id'),str) or not gpu['id']
                or gpu.get('community') is not True
                or memory<REPLACEMENT_MIN_VRAM_GB or not 0<price<=float(hourly_cap)):
            continue
        for dc in gpu.get('dataCenters') or []:
            availability=str(dc.get('availability') or '').upper()
            dc_id=str(dc.get('id') or '')
            if dc_id and availability in availability_rank:
                candidates.append((price,availability_rank[availability],dc_rank.get(dc_id,len(dc_rank)),str(gpu['id']),dc_id))
    return [(gpu_id,dc_id,price) for price,_,__,gpu_id,dc_id in sorted(set(candidates))]

def retryable_replacement_error(detail):
    text=str(detail or '').lower()
    return any(term in text for term in (
        'no 96 gb community gpu location within the authorized hourly cap',
        'rejected all listed gpu locations', 'rejected all ',
        'no capacity at ', 'temporarily unavailable', 'timed out',
        'timeout', 'connection reset', 'connection refused', 'network is unreachable',
        'http 429', 'http 500', 'http 502', 'http 503', 'http 504'))

def validate_replacement_pod(pod, *, pod_id, pod_name, gpu_id, gpu_memory_gb, hourly_cap):
    """Validate RunPod's authoritative created-Pod details before adopting it.

    ``pod.gpu.memory`` is host RAM in the Pod API, so VRAM is validated using
    the catalog row that selected ``gpu_id`` and identity by exact GPU type.
    """
    issues=[]
    if not isinstance(pod,dict):
        raise ValueError('RunPod did not return replacement Pod details')
    if pod.get('id')!=pod_id:issues.append('Pod ID does not match the create response')
    if pod.get('name')!=pod_name:issues.append('Pod name does not match the unique replacement intent')
    if pod.get('image')!=VLLM_IMAGE:issues.append('container image does not match the pinned vLLM image')
    if str(pod.get('cloud') or '').upper()!=REPLACEMENT_CLOUD:
        issues.append('cloud is not the authorized Community tier')
    gpu=pod.get('gpu') or {}
    if not isinstance(gpu,dict):gpu={}
    if gpu.get('id')!=gpu_id:issues.append('GPU type does not match the catalog selection')
    gpu_count=gpu.get('count')
    if isinstance(gpu_count,bool) or not isinstance(gpu_count,int) or gpu_count!=1:
        issues.append('GPU count is not one')
    try:memory=float(gpu_memory_gb)
    except (TypeError,ValueError):memory=0
    if not math.isfinite(memory) or memory<REPLACEMENT_MIN_VRAM_GB:
        issues.append('selected catalog GPU does not provide at least 96 GB VRAM')
    raw_cost=pod.get('cost')
    try:cost=float(raw_cost) if isinstance(raw_cost,(int,float)) and not isinstance(raw_cost,bool) else float('nan')
    except (TypeError,ValueError):cost=float('nan')
    if not math.isfinite(cost) or cost<=0:
        issues.append('RunPod did not return a valid authoritative hourly cost')
    elif cost>float(hourly_cap):
        issues.append(f'authoritative hourly cost USD {cost:.4f} exceeds the authorized cap USD {float(hourly_cap):.2f}')
    if issues:raise ValueError('; '.join(issues))
    return cost

async def preflight_huggingface_access(v):
    """Verify gated model access before any billable Pod start request."""
    if v['model']!='prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1':return
    token=v.get('hf_token') or os.environ.get('HF_TOKEN') or os.environ.get('HUGGING_FACE_HUB_TOKEN')
    if not token:raise ValueError('Paid startup blocked: save a Hugging Face read token after accepting this repository’s access conditions.')
    url='https://huggingface.co/'+v['model']+'/resolve/main/config.json'
    try:
        async with httpx.AsyncClient(timeout=20,follow_redirects=False) as client:
            response=await client.head(url,headers={'Authorization':'Bearer '+token})
    except httpx.HTTPError as exc:
        raise ValueError('Paid startup paused: Hugging Face access could not be verified; no Pod start was requested. Check the connection and retry.') from exc
    if 200<=response.status_code<400:return
    code=str(response.headers.get('X-Error-Code',''))
    if code.lower()=='gatedrepo' or response.status_code==403:
        detail='accept the repository access conditions for the account that owns this token and confirm the token has read access'
    elif code.lower() in ('invalidtoken','invalidcredentials') or response.status_code==401:
        detail='the saved Hugging Face token is invalid or does not have read access'
    else:
        detail=f'Hugging Face returned HTTP {response.status_code}; no Pod start was requested'
    raise ValueError('Paid startup blocked: '+detail+'.')

def base_url(v):
    return f"https://{v['pod_id']}-8000.proxy.runpod.net"

def pod_template_has_watchdog(pod):
    """Verify that the Pod has the exact current gateway and model bootstrap."""
    env=pod.get('env') or {}
    try:
        if isinstance(env,list):env={item['key']:item.get('value','') for item in env if isinstance(item,dict)}
        files=json.loads(zlib.decompress(base64.b64decode(str(env.get('MCCODE_BOOTSTRAP','')))))
        entrypoint=pod.get('entrypoint') or []
        command=pod.get('cmd') or []
        if not isinstance(command,(list,tuple)):command=[str(command)]
        command=' '.join(map(str,command))
        v=settings()
        hf_token=v.get('hf_token') or os.environ.get('HF_TOKEN') or os.environ.get('HUGGING_FACE_HUB_TOKEN')
        hf_ok=(v['model']!='prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1'
               or bool(hf_token and env.get('HF_TOKEN')==hf_token))
        return (files.get('runpod_start.sh')==(ROOT/'scripts'/'runpod_start.sh').read_text('utf-8')
                and files.get('runpod_gateway.py')==(ROOT/'scripts'/'runpod_gateway.py').read_text('utf-8')
                and files.get('runpod_resolve_pod_id.py')==(ROOT/'scripts'/'runpod_resolve_pod_id.py').read_text('utf-8')
                and entrypoint==['/bin/bash','-lc']
                and env.get('MODEL_ID')==v.get('model') and hf_ok
                and env.get('RUNPOD_POD_ID')==pod.get('id')
                and int(env.get('MCCODE_MAX_MODEL_LEN') or 0)==int(v.get('context_tokens') or 0)
                and int(env.get('MCCODE_MAX_NUM_SEQS') or 0)==2
                and int(env.get('MCCODE_MAX_IMAGES') or 0)==4
                and env.get('MCCODE_TOOL_CALL_PARSER')=='qwen3_json'
                and len(command)>0 and 'MCCODE_BOOTSTRAP' in command and 'runpod_start.sh' in command
                and 'MCCODE_BOOTSTRAP' in str(pod.get('args') or '')
                and 'runpod_start.sh' in str(pod.get('args') or '')
                and set(pod.get('ports') or [])=={'8000/http'})
    except (OSError,ValueError,TypeError,KeyError,zlib.error):return False

class RunPodController:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.session = None
        self.active = 0
        self.last_used = 0
        self.ready = False
        self.error = ''
        self.remote_status = 'Not checked'
        self.phase = 'Idle'
        self.phase_error = ''
        self.billing_snapshot = None
        self.billing_latest = None
        self.billing_checked_at = 0.0
        self.billing_error = ''
        self.watchdog_current = None
        self.remote_checked_at = 0.0
        self.task = None
        self.start_task = None
        self.path = DATA / 'runpod-session.json'
        self.last_error_path = DATA / 'runpod-last-error.json'
        self.replacement_path = DATA / 'runpod-replacement-intent.json'

    def persist(self):
        if self.session is not None:
            # Persist the idle timer source alongside the paid-session lease so
            # an application restart cannot silently grant a new idle window.
            self.session['last_used'] = self.last_used
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.session), 'utf-8')
        tmp.replace(self.path)

    def remember_start_error(self,detail):
        self.error=detail
        tmp=self.last_error_path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'error':detail,'time':time.time()}),'utf-8')
        tmp.replace(self.last_error_path)

    def clear_start_error(self):
        self.error=''
        try:self.last_error_path.unlink(missing_ok=True)
        except OSError:pass

    def save_pod_selection(self,v,pod_id):
        """Switch McCode's managed provider atomically after a verified replacement."""
        cfg=config()
        rp=cfg.setdefault('runpod',{})
        rp['pod_id']=pod_id
        rp['watchdog_installed']=True
        for provider in cfg.get('providers',[]):
            if provider.get('runpod_managed'):
                provider.update(base_url=base_url(rp)+'/v1',api_key=rp.get('inference_key',''))
        runpod_providers={p.get('id') for p in cfg.get('providers',[]) if p.get('runpod_managed')}
        for profile in cfg.get('profiles',[]):
            if profile.get('provider') in runpod_providers:
                profile['model']=rp.get('model',v['model'])
        save_config(cfg)

    def write_replacement_intent(self,**value):
        tmp=self.replacement_path.with_suffix('.tmp')
        tmp.write_text(json.dumps(value),'utf-8')
        tmp.replace(self.replacement_path)

    def clear_replacement_intent(self):
        try:self.replacement_path.unlink(missing_ok=True)
        except OSError:pass

    async def reconcile_replacement_intent(self):
        """Find and stop a Pod if the process was interrupted during create/identity handoff."""
        try:intent=json.loads(self.replacement_path.read_text('utf-8'))
        except FileNotFoundError:return True
        except (OSError,UnicodeError,json.JSONDecodeError,TypeError):
            self.remote_status='Unknown'
            self.error='RunPod replacement intent is unreadable; automatic creation is paused to prevent an untracked Pod.'
            self.phase='Replacement intent needs inspection'
            return False
        pod_id=str(intent.get('pod_id') or '')
        if not pod_id:
            name=str(intent.get('name') or '')
            if not name:
                self.remote_status='Unknown'
                self.error='RunPod replacement intent has no Pod name; automatic creation is paused.'
                self.phase='Replacement intent needs inspection'
                return False
            key=self.key()
            try:
                async with httpx.AsyncClient(timeout=RUNPOD_API_TIMEOUT,follow_redirects=False) as client:
                    rows=[]
                    for attempt in range(6):
                        response=await client.get('https://api.runpod.io/v2/pods',
                                                  headers={'Authorization':'Bearer '+key})
                        response.raise_for_status()
                        rows=response.json().get('pods',[])
                        matches=[pod for pod in rows if pod.get('name')==name]
                        if matches:break
                        if attempt<5:await asyncio.sleep(5)
            except Exception as exc:
                self.remote_status='Unknown'
                self.error='RunPod replacement result is unconfirmed; account lookup failed, so duplicate creation remains blocked: '+str(exc)
                self.phase='Checking for an untracked replacement Pod'
                return False
            if not matches:
                now=time.time()
                try:intent_time=float(intent.get('time') or 0)
                except (TypeError,ValueError):intent_time=0
                try:absence_rounds=max(0,int(intent.get('absence_rounds') or 0))+1
                except (TypeError,ValueError):absence_rounds=1
                try:first_absence=float(intent.get('first_absence_at') or now)
                except (TypeError,ValueError):first_absence=now
                intent.update(absence_rounds=absence_rounds,first_absence_at=first_absence)
                self.write_replacement_intent(**intent)
                old_pod_id=str(intent.get('old_pod_id') or '')
                old_enough=intent_time>0 and now-intent_time>=900
                repeated_absence=absence_rounds>=2 and now-first_absence>=60
                if old_enough and repeated_absence and old_pod_id==settings().get('pod_id'):
                    try:
                        old=await self.api('GET',old_pod_id,self.key())
                        self.remote_status=old.get('status','UNKNOWN') if old.get('id')==old_pod_id else 'Unknown'
                    except Exception:
                        self.remote_status='Unknown'
                    if self.remote_status=='EXITED':
                        self.clear_replacement_intent()
                        self.error=''
                        self.phase='No replacement Pod found after repeated account checks; the original Pod is confirmed EXITED.'
                        return True
                    self.error='The replacement is still unconfirmed and the original Pod is not confirmed EXITED; retry remains paused.'
                    self.phase='Replacement placement unconfirmed; waiting for safe recovery'
                    return False
                self.remote_status='Unknown'
                remaining=max(0,math.ceil(intent_time+900-now)) if intent_time>0 else 900
                self.error=(f'RunPod has not returned the pending replacement by name. Start is paused while McCode waits up to 15 minutes after the create request, repeats account checks, and confirms the original Pod is EXITED; this prevents duplicate paid Pods. '
                            f'About {remaining} seconds remain in the safety window.')
                self.phase='Waiting for RunPod to resolve the pending replacement'
                return False
            if len(matches)!=1:
                self.remote_status='Unknown'
                self.error='Multiple RunPod Pods match the pending replacement name; automatic cleanup is paused.'
                self.phase='Replacement identity is ambiguous'
                return False
            pod_id=str(matches[0].get('id') or '')
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',pod_id):
                self.remote_status='Unknown'
                self.error='RunPod returned an invalid Pod ID for the pending replacement; automatic cleanup is paused.'
                self.phase='Replacement identity is ambiguous'
                return False
            intent['pod_id']=pod_id
            self.write_replacement_intent(**intent)
        if self.session and self.session.get('pod_id')==pod_id:
            self.clear_replacement_intent()
            return True
        try:
            pod=await self.api('GET',pod_id,self.key())
            self.remote_status=pod.get('status','UNKNOWN')
            if self.remote_status!='EXITED':
                self.phase='Stopping an untracked replacement Pod and confirming EXITED'
                await self.api('POST',pod_id,self.key(),'stop')
                until=time.monotonic()+120
                while time.monotonic()<until:
                    await asyncio.sleep(5)
                    pod=await self.api('GET',pod_id,self.key())
                    self.remote_status=pod.get('status','UNKNOWN')
                    if self.remote_status=='EXITED':break
            if self.remote_status!='EXITED':
                self.error='Replacement Pod shutdown is unconfirmed; automatic retry is paused.'
                self.phase='Replacement shutdown unconfirmed'
                return False
            self.clear_replacement_intent()
            if self.session and self.session.get('pod_id')==pod_id:
                self.session=None
                self.persist()
            self.phase='Untracked replacement confirmed EXITED'
            return True
        except Exception as exc:
            self.remote_status='Unknown'
            self.error='Could not confirm replacement Pod shutdown; automatic retry is paused: '+str(exc)
            self.phase='Replacement shutdown unconfirmed'
            return False

    async def create_replacement_pod(self,v):
        """Place one verified Community Pod on a live-listed host after the original host is exhausted."""
        self.phase='Checking alternate Community GPU locations within the hourly cap'
        await preflight_huggingface_access(v)
        catalog=await self.gpu_catalog()
        candidates=replacement_candidates(catalog,v['max_hourly_usd'])
        if not candidates:
            return None,'RunPod lists no 96 GB Community GPU location within the authorized hourly cap.'
        files={name:(ROOT/'scripts'/name).read_text('utf-8') for name in
               ('runpod_start.sh','runpod_gateway.py','runpod_resolve_pod_id.py')}
        bootstrap=base64.b64encode(zlib.compress(
            json.dumps(files,separators=(',',':')).encode(),9)).decode()
        command = "python3 -c \"import os,json,base64,zlib,pathlib; p=pathlib.Path('/tmp/mccode'); p.mkdir(exist_ok=True); files=json.loads(zlib.decompress(base64.b64decode(os.environ['MCCODE_BOOTSTRAP']))); [(p/n).write_text(s) for n,s in files.items()]; os.execv('/bin/bash',['bash',str(p/'runpod_start.sh')])\""
        pod_name='mccode-qwen3vl-'+str(int(time.time()))+'-'+secrets.token_hex(3)
        env={'MCCODE_BOOTSTRAP':bootstrap,'RUNPOD_POD_ID':'__MCCODE_DISCOVER__',
             'RUNPOD_POD_NAME':pod_name,'RUNPOD_API_KEY':self.key(),
             'MCCODE_INFERENCE_KEY':v['inference_key'],'MODEL_ID':v['model'],
             'MCCODE_MAX_MODEL_LEN':str(int(v['context_tokens'])),'MCCODE_MAX_NUM_SEQS':'2',
             'MCCODE_MAX_IMAGES':'4','MCCODE_TOOL_CALL_PARSER':'qwen3_json'}
        hf_token=v.get('hf_token') or os.environ.get('HF_TOKEN') or os.environ.get('HUGGING_FACE_HUB_TOKEN')
        if hf_token:env['HF_TOKEN']=hf_token
        headers={'Authorization':'Bearer '+self.key()}
        async with httpx.AsyncClient(timeout=RUNPOD_CONFIG_TIMEOUT,follow_redirects=False) as client:
            for gpu_id,dc_id,price in candidates:
                if not self.session or self.session.get('stopping'):
                    return None,'Replacement deployment was cancelled before placement.'
                self.phase='Requesting '+gpu_id+' in '+dc_id+' at USD '+format(price,'.2f')+'/hour'
                self.session['replacement_create_pending']=True
                self.persist()
                intent={'name':pod_name,'old_pod_id':v['pod_id'],'gpu_id':gpu_id,
                        'data_center_id':dc_id,'hourly_usd':price,'time':time.time()}
                self.write_replacement_intent(**intent)
                body={'name':pod_name,'cloud':REPLACEMENT_CLOUD,
                      'gpu':{'id':gpu_id,'count':1},'dataCenterIds':[dc_id],
                      'image':VLLM_IMAGE,'disk':100,'ports':['8000/http'],
                      'entrypoint':['/bin/bash','-lc'],'cmd':[command],'env':env}
                try:
                    response=await client.post('https://api.runpod.io/v2/pods',headers=headers,json=body)
                except asyncio.CancelledError:
                    # Keep the durable name intent so startup recovery can find
                    # and stop a Pod whose create response was interrupted.
                    raise
                except httpx.HTTPError:
                    self.session.pop('replacement_create_pending',None)
                    self.persist()
                    self.error='RunPod replacement creation result is unconfirmed; checking by unique Pod name before any retry.'
                    self.phase='Replacement placement unconfirmed; preventing duplicate Pod creation'
                    intent['uncertain']=True
                    self.write_replacement_intent(**intent)
                    return None,self.error
                if response.status_code in (400,403):
                    try:detail=str(response.json().get('detail') or response.json().get('title') or '')[:350]
                    except (ValueError,TypeError):detail=''
                    is_capacity=any(term in detail.lower()
                        for term in ('no longer any instances','no instances available','not enough free gpu',
                                     'no available gpu','insufficient gpu','insufficient capacity',
                                     'no gpu capacity','out of capacity'))
                    if not is_capacity:
                        self.session.pop('replacement_create_pending',None)
                        self.persist();self.clear_replacement_intent()
                        return None,f'RunPod rejected the replacement request: HTTP {response.status_code}: {detail or "request rejected"}'
                    self.clear_replacement_intent()
                    self.session.pop('replacement_create_pending',None);self.persist()
                    self.phase='No capacity at '+dc_id+'; checking the next live-listed location'
                    continue
                if response.status_code in (402,422):
                    try:detail=str(response.json().get('detail') or response.json().get('title') or '')[:350]
                    except (ValueError,TypeError):detail=''
                    self.session.pop('replacement_create_pending',None);self.persist();self.clear_replacement_intent()
                    return None,f'RunPod replacement paused: HTTP {response.status_code}: {detail or "request rejected"}'
                if response.status_code!=201:
                    self.session.pop('replacement_create_pending',None);self.persist()
                    intent['uncertain']=True;self.write_replacement_intent(**intent)
                    return None,f'RunPod replacement result is unconfirmed (HTTP {response.status_code}); duplicate creation is paused.'
                try:pod=response.json()
                except (ValueError,TypeError):
                    self.session.pop('replacement_create_pending',None);self.persist()
                    intent['uncertain']=True;self.write_replacement_intent(**intent)
                    return None,'RunPod accepted a replacement but its Pod identity could not be read; duplicate creation is paused.'
                pod_id=str(pod.get('id') or '')
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',pod_id):
                    self.session.pop('replacement_create_pending',None);self.persist()
                    intent['uncertain']=True;self.write_replacement_intent(**intent)
                    return None,'RunPod accepted a replacement but returned an invalid Pod ID; duplicate creation is paused.'
                intent.update(pod_id=pod_id,status=pod.get('status'))
                self.write_replacement_intent(**intent)
                self.session['pod_id']=pod_id
                self.session['hourly_usd']=price
                self.session['compute_started']=time.time()
                self.session['replacement_create_pending']=True
                self.persist()
                catalog_rows=catalog.get('gpus',[]) if isinstance(catalog,dict) else catalog
                selected=next((gpu for gpu in catalog_rows if gpu.get('id')==gpu_id),{})
                gpu_memory=selected.get('memory')
                try:
                    actual_cost=validate_replacement_pod(
                        pod,pod_id=pod_id,pod_name=pod_name,gpu_id=gpu_id,
                        gpu_memory_gb=gpu_memory,hourly_cap=v['max_hourly_usd'])
                    self.session['hourly_usd']=actual_cost
                    self.persist()
                except ValueError as exc:
                    try:
                        returned_cost=float(pod.get('cost'))
                        if math.isfinite(returned_cost) and returned_cost>0:
                            self.session['hourly_usd']=returned_cost
                    except (TypeError,ValueError):pass
                    self.session['stopping']=True
                    self.session.pop('replacement_create_pending',None)
                    self.persist()
                    problem='Replacement Pod failed placement or spend-cap verification; requesting immediate shutdown: '+str(exc)
                    self.error=problem
                    self.phase='Replacement placement invalid; requesting shutdown'
                    try:
                        stopped=await client.post('https://api.runpod.io/v2/pods/'+pod_id+'/action',
                                                  headers=headers,json={'action':'stop'})
                        if stopped.is_error:problem+='; RunPod stop request returned HTTP '+str(stopped.status_code)
                    except httpx.HTTPError as stop_exc:problem+='; RunPod stop request is unconfirmed: '+str(stop_exc)
                    return None,problem
                self.phase='Installing and verifying the replacement Pod identity and watchdog'
                env['RUNPOD_POD_ID']=pod_id
                try:
                    patch=await client.patch('https://api.runpod.io/v2/pods/'+pod_id,headers=headers,json={'env':env})
                    if patch.is_error:
                        raise RuntimeError(f'RunPod environment update returned HTTP {patch.status_code}')
                    check=await client.get('https://api.runpod.io/v2/pods/'+pod_id,headers=headers)
                    check.raise_for_status()
                    verified=check.json()
                    actual_cost=validate_replacement_pod(
                        verified,pod_id=pod_id,pod_name=pod_name,gpu_id=gpu_id,
                        gpu_memory_gb=gpu_memory,hourly_cap=v['max_hourly_usd'])
                    self.session['hourly_usd']=actual_cost
                    if not pod_template_has_watchdog(verified):
                        raise RuntimeError('replacement Pod did not match its configured model/watchdog template')
                except Exception as exc:
                    self.session['stopping']=True
                    self.session.pop('replacement_create_pending',None)
                    self.persist()
                    try:
                        await client.post('https://api.runpod.io/v2/pods/'+pod_id+'/action',
                                          headers=headers,json={'action':'stop'})
                    except httpx.HTTPError:pass
                    return None,'Replacement Pod identity, price, model, or watchdog verification failed; stop requested and confirmation is pending: '+str(exc)
                self.save_pod_selection(v,pod_id)
                self.session.pop('replacement_create_pending',None)
                self.session['replacement_from_pod']=v['pod_id']
                self.session['pod_found_id']=pod_id
                self.persist()
                self.clear_replacement_intent()
                self.remote_status=verified.get('status','PROVISIONING')
                self.ready=False
                self.watchdog_current=None
                self.phase='Replacement Pod created with the current watchdog; waiting for model readiness'
                self.error=''
                return verified,''
        return None,f'RunPod rejected all {len(candidates)} listed GPU locations for the authorized Community tier.'

    async def api(self, method, pod_id, key, action=None):
        async with httpx.AsyncClient(timeout=RUNPOD_API_TIMEOUT, follow_redirects=False) as c:
            r = await c.request(method, 'https://api.runpod.io/v2/pods/' + pod_id + ('/action' if action else ''),
                                headers={'Authorization':'Bearer '+key}, **({'json':{'action':action}} if action else {}))
            if r.is_error:
                try:detail=str(r.json().get('detail') or r.json().get('title') or '')[:500]
                except (ValueError,AttributeError):detail=''
                if 'not enough free GPUs' in detail:
                    detail+=' Stopping releases the GPU; this host is now occupied. Use another available Pod or retry once capacity returns.'
                raise RuntimeError(f'RunPod control API HTTP {r.status_code}: {detail or "request failed; inspect the RunPod console"}')
            return r.json() if r.content else {}

    def key(self):
        return settings().get('api_key') or os.environ.get('RUNPOD_API_KEY','')

    @staticmethod
    def gateway_sha256():
        try:
            source=(ROOT/'scripts'/'runpod_gateway.py').read_text('utf-8').replace('\r\n','\n').encode('utf-8')
            return hashlib.sha256(source).hexdigest()
        except OSError:return ''

    @staticmethod
    def capacity_error(exc):
        detail=str(exc).lower()
        return any(marker in detail for marker in
                   ('not enough free gpu','no available gpu','insufficient gpu capacity','no gpu capacity',
                    'no longer any instances available'))

    async def pod_details(self,pod_id,key):
        async with httpx.AsyncClient(timeout=RUNPOD_API_TIMEOUT,follow_redirects=False) as c:
            r=await c.get('https://api.runpod.io/v2/pods/'+pod_id,headers={'Authorization':'Bearer '+key})
            if r.is_error:
                raise RuntimeError(f'Could not inspect Pod configuration: RunPod HTTP {r.status_code}')
            pod=r.json()
        if not pod or pod.get('id')!=pod_id:raise RuntimeError('RunPod did not return the configured Pod')
        # v2 reports ENTRYPOINT and CMD separately. GraphQL's legacy dockerArgs
        # field cannot prove which process Docker will actually execute.
        pod['imageName']=pod.get('image')
        return pod

    async def gpu_catalog(self):
        """Read RunPod's authoritative per-GPU VRAM catalog; pod.gpu.memory is system RAM."""
        async with httpx.AsyncClient(timeout=RUNPOD_API_TIMEOUT,follow_redirects=False) as c:
            r=await c.get('https://api.runpod.io/v2/catalog/gpus',
                params={'include':'AVAILABILITY','product':'POD'},
                headers={'Authorization':'Bearer '+self.key()})
            if r.is_error:raise RuntimeError(f'Could not verify RunPod GPU VRAM: HTTP {r.status_code}')
            return r.json()

    async def install_pod_service(self,v,pod):
        """Install current gateway/watchdog/model startup into the stopped Pod."""
        self.phase='Preparing McCode gateway and watchdog files'
        files={name:(ROOT/'scripts'/name).read_text('utf-8') for name in
               ('runpod_start.sh','runpod_gateway.py','runpod_resolve_pod_id.py')}
        bootstrap=base64.b64encode(zlib.compress(json.dumps(files,separators=(',',':')).encode(),9)).decode()
        pod_env=dict(pod.get('env') or {})
        pod_env.update({'MCCODE_BOOTSTRAP':bootstrap,'RUNPOD_POD_ID':v['pod_id'],
            'RUNPOD_POD_NAME':str(pod.get('name') or ''),
            'RUNPOD_API_KEY':self.key(),'MCCODE_INFERENCE_KEY':v['inference_key'],
            'MODEL_ID':v['model'],'MCCODE_MAX_MODEL_LEN':str(int(v['context_tokens'])),
            'MCCODE_MAX_NUM_SEQS':'2','MCCODE_MAX_IMAGES':'4','MCCODE_TOOL_CALL_PARSER':'qwen3_json'})
        hf_token=v.get('hf_token') or os.environ.get('HF_TOKEN') or os.environ.get('HUGGING_FACE_HUB_TOKEN')
        if hf_token:pod_env['HF_TOKEN']=hf_token
        command="python3 -c \"import os,json,base64,zlib,pathlib; p=pathlib.Path('/tmp/mccode'); p.mkdir(exist_ok=True); files=json.loads(zlib.decompress(base64.b64decode(os.environ['MCCODE_BOOTSTRAP']))); [(p/n).write_text(s) for n,s in files.items()]; os.execv('/bin/bash',['bash',str(p/'runpod_start.sh')])\""
        self.phase='Installing gateway, watchdog and Qwen startup on the stopped Pod'
        async with httpx.AsyncClient(timeout=RUNPOD_CONFIG_TIMEOUT,follow_redirects=False) as c:
            r=await c.patch('https://api.runpod.io/v2/pods/'+v['pod_id'],
                headers={'Authorization':'Bearer '+self.key()},
                json={'entrypoint':['/bin/bash','-lc'],'cmd':[command],'env':pod_env,'ports':['8000/http']})
            if r.is_error:
                try:detail=str(r.json().get('detail') or r.json().get('message') or '')[:400]
                except (ValueError,AttributeError):detail=''
                raise RuntimeError(f'Could not install Pod startup files: RunPod HTTP {r.status_code}: {detail or "configuration update failed"}')
            changed=r.json()
        if not changed or changed.get('id')!=v['pod_id']:raise RuntimeError('RunPod did not confirm the Pod configuration update')
        self.phase='Verifying installed gateway, watchdog, model and exposed port'
        updated=await self.pod_details(v['pod_id'],self.key())
        if (updated.get('imageName')!=pod.get('imageName')
                or updated.get('entrypoint')!=['/bin/bash','-lc']
                or updated.get('cmd')!=[command]
                or set(updated.get('ports') or [])!={'8000/http'}
                or not pod_template_has_watchdog(updated)):
            raise RuntimeError('RunPod did not verify the updated McCode gateway/watchdog configuration')
        cfg=config();cfg.setdefault('runpod',{})['watchdog_installed']=True;save_config(cfg)
        self.phase_error=''
        return updated

    def status(self):
        v = settings()
        s = self.session
        return dict(configured=bool(v['pod_id'] and self.key()), watchdog_installed=v['watchdog_installed'],
                    watchdog_current=self.watchdog_current,
                    session=bool(s), ready=self.ready, phase=self.phase,
                    remote_status=self.remote_status, error=self.phase_error or self.error, active_requests=self.active,
                    capacity_retry=bool(s and s.get('capacity_retry')),
                    deadline=s.get('deadline') if s else None, hourly_usd=s.get('hourly_usd') if s else None,
                    idle_deadline=(self.last_used+s.get('idle_seconds',0)) if s else None,
                    last_used=self.last_used if s else None,
                    idle_seconds=s.get('idle_seconds') if s else None,
                    stop_pending=bool(s and s.get('stopping')),
                    replacement_pending=bool((s and s.get('replacement_create_pending')) or self.replacement_path.exists()),
                    pod_found_id=str(s.get('pod_found_id') or '') if s else '',
                    next_retry_at=(s.get('next_retry_at') if s and s.get('capacity_retry') else None),
                    unmanaged_stop=bool(s and s.get('unmanaged_stop')),
                    estimate_at_authorized_cap=bool(s and s.get('estimate_at_authorized_cap')), model=v['model'],
                    base_url=base_url(v)+'/v1' if v['pod_id'] else '',
                    starting=bool(self.start_task and not self.start_task.done()),
                    estimated_compute_usd=round(max(0,time.time()-(s.get('compute_started') or time.time()))*s.get('hourly_usd',0)/3600,4) if s else 0,
                    billing_24h=self.billing_snapshot,billing_latest=self.billing_latest,
                    billing_checked_at=self.billing_checked_at or None,
                    billing_error=self.billing_error)

    async def refresh_billing(self, force=False):
        """Cache RunPod-reported GPU and disk charges for its last 24 hourly buckets."""
        now=time.time()
        if not force and now-self.billing_checked_at<300:return self.billing_snapshot
        v=settings()
        if not v['pod_id'] or not self.key():return self.billing_snapshot
        self.billing_checked_at=now
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r=await c.get('https://api.runpod.io/v2/billing/pods',
                              headers={'Authorization':'Bearer '+self.key()},
                              params={'podId':v['pod_id'],'bucketSize':'hour','lastN':24})
                r.raise_for_status();data=r.json()
            metadata=data.get('metadata') or {}
            totals=metadata.get('totals') or {}
            def amount(name):
                value=float(totals.get(name) or 0)
                if not math.isfinite(value) or value<0:raise ValueError('RunPod returned an invalid billing amount')
                return round(value,6)
            query=metadata.get('query') or {}
            records=data.get('records') or []
            latest=max(records,key=lambda item:str(item.get('endTime') or '')) if records else None
            latest_bucket=None
            if latest:
                def bucket_amount(name):
                    value=float(latest.get(name) or 0)
                    if not math.isfinite(value) or value<0:raise ValueError('RunPod returned an invalid hourly billing amount')
                    return round(value,6)
                latest_bucket=dict(start_time=latest.get('startTime'),end_time=latest.get('endTime'),
                    total_usd=bucket_amount('totalAmount'),
                    gpu_usd=bucket_amount('gpuAmount'),
                    disk_usd=bucket_amount('diskAmount'))
            self.billing_latest=latest_bucket
            self.billing_snapshot=dict(window='last_24_hours',currency='USD',
                                       total_usd=amount('totalAmount'),gpu_usd=amount('gpuAmount'),
                                       cpu_usd=amount('cpuAmount'),disk_usd=amount('diskAmount'),
                                       record_count=int(metadata.get('recordCount') or 0),
                                       start_time=query.get('startTime'),end_time=query.get('endTime'))
            self.billing_error=''
        except Exception as exc:
            self.billing_error='RunPod billing could not be refreshed: '+str(exc)
        return self.billing_snapshot

    async def start(self):
        async with self.lock:
            self.phase = 'Checking saved settings and session limits'
            self.phase_error=''
            if self.session:raise ValueError('A session or unresolved stop already exists. Shut down first.')
            if self.replacement_path.exists():
                if not await self.reconcile_replacement_intent() or self.replacement_path.exists():
                    raise ValueError(self.error or 'A previous replacement Pod result is unresolved; McCode will not create a duplicate.')
            self.clear_start_error()
            v = validate(settings())
            if not v['pod_id'] or not self.key():raise ValueError('Save a Pod ID and RunPod API key first')
            if not v['inference_key']:raise ValueError('Save the Pod gateway inference key first')
            self.phase = 'Checking RunPod Pod status and hourly price cap'
            p = await self.api('GET',v['pod_id'],self.key())
            if p.get('status') not in ('EXITED','RUNNING'):raise ValueError('Pod must be EXITED or have a verifiable running McCode gateway')
            price = p.get('cost')
            price_valid=(isinstance(price,(int,float)) and not isinstance(price,bool)
                         and math.isfinite(float(price)) and 0<float(price)<=v['max_hourly_usd'])
            replacement_only=p.get('status')=='EXITED' and not price_valid
            if not price_valid and not replacement_only:
                raise ValueError('Pod hourly cost is missing or exceeds your hourly price cap; a running Pod will not be adopted or started without a verified in-cap price')
            if not replacement_only and v['model']=='prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1':
                self.phase='Checking GPU VRAM and model memory requirements'
                preflight_model_resources(v,p,await self.gpu_catalog())
            now = time.time()
            deadline=session_deadline(v,now)
            lease=None
            running_verified=False
            if p['status']=='RUNNING':
                self.phase = 'Verifying the running Pod identity and watchdog lease'
                try:
                    lease=await self.probe(v,deadline)
                    self.watchdog_current=(lease.get('gateway_sha256')==self.gateway_sha256())
                    if lease.get('model')!=v['model']:raise ValueError('Running Pod serves a different model')
                    deadline=merged_deadline(deadline,lease.get('deadline'))
                except Exception:
                    # A newly created, correctly configured Pod can be RUNNING
                    # before its gateway port is reachable. Adopt its signed
                    # bootstrap and watchdog and wait; stopping it here would
                    # interrupt its first model download and waste paid startup.
                    try:candidate=await self.pod_details(v['pod_id'],self.key())
                    except Exception:candidate={}
                    if candidate.get('imageName')==VLLM_IMAGE and pod_template_has_watchdog(candidate):
                        pod=candidate
                        running_verified=True
                    else:
                        self.phase='Stopping the unverified Pod before automatic repair'
                        await self.api('POST',v['pod_id'],self.key(),'stop')
                        for _ in range(24):
                            await asyncio.sleep(5)
                            p=await self.api('GET',v['pod_id'],self.key())
                            if p.get('status')=='EXITED':break
                        if p.get('status')!='EXITED':raise RuntimeError('The unverified Pod has not confirmed EXITED; automatic repair and restart are paused')
                        lease=None
            if replacement_only:
                self.phase='Checking gated model access before searching for an in-cap GPU'
                await preflight_huggingface_access(v)
            elif not lease:
                await preflight_huggingface_access(v)
                self.phase='Inspecting Pod image, startup files and model settings'
                pod=await self.pod_details(v['pod_id'],self.key())
                if pod.get('imageName')!=VLLM_IMAGE:
                    raise ValueError('The configured Pod image is not the pinned, verified vLLM image; no paid start was requested')
                if not pod_template_has_watchdog(pod):
                    self.phase='Installing the current McCode gateway and watchdog before paid startup'
                    pod=await self.install_pod_service(v,pod)
                else:
                    self.phase='Verified current gateway, watchdog and model settings'
                    cfg=config();cfg.setdefault('runpod',{})['watchdog_installed']=True;save_config(cfg)
            self.session = dict(pod_id=v['pod_id'],started=now,compute_started=now if lease or running_verified else None,deadline=deadline,
                                idle_seconds=v['idle_minutes']*60,hourly_usd=float(price) if price_valid else 0.0,stopping=False,
                                ready_once=bool(lease and lease.get('ready')))
            if replacement_only:
                self.session.update(capacity_retry=True,replacement_only=True)
            self.session['deadline']=deadline
            self.last_used = now
            self.session['last_used']=now
            self.persist()  # Record intent BEFORE a request that might succeed and time out.
            self.error = (f'Configured Pod is ${float(price):.2f}/hour, above the ${v["max_hourly_usd"]:.2f} cap; searching only for a suitable Pod within the cap.'
                          if replacement_only and isinstance(price,(int,float)) and math.isfinite(float(price)) and float(price)>0
                          else 'Configured Pod has no verified in-cap hourly price; searching only for a suitable Pod within the cap.'
                          if replacement_only else '')
            self.ready=bool(lease and lease.get('ready'))
            self.remote_status = p.get('status','STARTING') if lease is None else ('RUNNING' if self.ready else 'Model loading')
            if lease is None and not running_verified:
                self.phase=('Searching for a model-compatible Pod within the hourly cap'
                            if replacement_only else 'Starting RunPod; waiting for capacity and Pod status')
                self.start_task=asyncio.create_task(self.request_start_with_capacity_retries(v))
            else:self.phase='Model API ready' if self.ready else 'Waiting for Pod watchdog and model API readiness'
            return self.status()

    async def request_start_with_capacity_retries(self,v):
        attempt=0
        last_replacement_scan=0.0
        while self.session and not self.session.get('stopping'):
            if self.session.pop('next_retry_at',None) is not None:self.persist()
            if self.session.get('deadline') is not None and time.time()>=float(self.session['deadline']):
                self.error='No eligible Pod became available before the authorized session limit; paid compute was not left running.'
                self.phase_error=self.error;self.phase='Start paused: capacity search reached its session limit'
                self.session['stopping']=True;self.persist();return
            attempt+=1
            replacement_only=bool(self.session.get('replacement_only'))
            if replacement_only:
                cap=float(v['max_hourly_usd'])
                self.remote_status='EXITED';self.ready=False
                self.phase=f'Searching for a suitable 96 GB Community Pod at or below ${cap:.2f}/hour (attempt {attempt})'
                try:
                    replacement,problem=await self.create_replacement_pod(v)
                except asyncio.CancelledError:return
                except Exception as exc:
                    replacement=None;problem='Alternative RunPod placement failed safely: '+str(exc)
                if replacement:
                    if self.session:
                        self.session.pop('capacity_retry',None);self.session.pop('replacement_only',None)
                    self.error='';self.phase_error=''
                    return
                if not self.session or self.session.get('stopping'):return
                if self.session.get('replacement_create_pending') or self.session.get('pod_id')!=v['pod_id']:
                    self.phase_error=problem;self.error=problem;self.phase='Replacement Pod needs confirmed shutdown'
                    return
                if not retryable_replacement_error(problem):
                    self.phase_error=problem;self.error=problem;self.phase='Start paused: '+problem
                    self.session['stopping']=True;self.persist();return
                delay=max(CAPACITY_RETRY_DELAYS)
                self.session['next_retry_at']=time.time()+delay
                self.error=(f'No suitable 96 GB Community Pod is currently available at or below ${cap:.2f}/hour. '
                            f'Rechecking in {delay} seconds; the configured over-cap Pod remains stopped.')
                self.phase=f'No in-cap capacity; retry {attempt+1} in {delay} seconds'
                self.persist()
                try:await asyncio.sleep(delay)
                except asyncio.CancelledError:return
                continue
            if not self.session or self.session.get('stopping'):return
            self.phase=f'Requesting RunPod to start the Pod (attempt {attempt}; retries continue within the session limit)'
            try:
                result=await self.api('POST',v['pod_id'],self.key(),'start')
                self.remote_status=result.get('status','STARTING')
                if self.session:self.session.pop('capacity_retry',None);self.persist()
                if self.remote_status!='EXITED' and self.session and self.session.get('compute_started') is None:
                    self.session['compute_started']=time.time();self.persist()
                if self.remote_status!='EXITED' and self.session:
                    self.session['pod_found_id']=v['pod_id'];self.persist()
                self.error=''
                self.phase='Waiting for Pod watchdog and model API readiness'
                return
            except asyncio.CancelledError:return
            except Exception as exc:
                if not self.capacity_error(exc):
                    self.phase_error=str(exc)
                    self.error=str(exc)
                    self.phase='Start paused: '+str(exc)
                    if self.session:self.session['stopping']=True;self.persist()
                    return
                if self.session:
                    self.session['capacity_retry']=True
                    self.persist()
                try:
                    remote=await self.api('GET',v['pod_id'],self.key())
                except Exception as inspect_error:
                    detail='RunPod returned a capacity error but Pod status could not be verified; start will not be retried to avoid duplicate paid starts: '+str(inspect_error)
                    self.phase_error=detail;self.error=detail;self.phase='Start paused: status verification failed'
                    if self.session:self.session['stopping']=True;self.persist()
                    return
                self.remote_status=remote.get('status','UNKNOWN')
                if self.remote_status!='EXITED':
                    if self.session and self.session.get('compute_started') is None:
                        self.session['compute_started']=time.time();self.persist()
                    if self.session:self.session.pop('capacity_retry',None);self.persist()
                    self.error='RunPod changed Pod state after the start response; waiting for readiness without sending another start.'
                    self.phase='Waiting for Pod watchdog and model API readiness'
                    return
                if self.session:
                    self.session['capacity_retry']=True
                    self.persist()
                if time.monotonic()-last_replacement_scan>=CAPACITY_REPLACEMENT_SCAN_SECONDS:
                    last_replacement_scan=time.monotonic()
                    self.phase='Original Pod host is full; checking live-listed Community locations within the cap'
                    try:
                        replacement,problem=await self.create_replacement_pod(v)
                    except asyncio.CancelledError:return
                    except Exception as exc:
                        replacement=None
                        problem='Alternative RunPod placement failed safely: '+str(exc)
                    if replacement:
                        if self.session:
                            self.session.pop('capacity_retry',None);self.persist()
                        self.error=''
                        return
                    # A created-but-unverified replacement remains tracked in
                    # the session so the shutdown supervisor can stop it.
                    if self.session and self.session.get('pod_id')!=v['pod_id']:
                        self.phase_error=problem
                        self.error=problem
                        self.phase='Replacement Pod needs confirmed shutdown'
                        return
                delay=CAPACITY_RETRY_DELAYS[min(attempt-1,len(CAPACITY_RETRY_DELAYS)-1)]
                self.session['next_retry_at']=time.time()+delay
                self.error=f'No GPU capacity. Retrying automatically in {delay} seconds; compute remains stopped while RunPod confirms EXITED.'
                self.phase=f'No GPU capacity; retry {attempt+1} in {delay} seconds'
                self.persist()
                await asyncio.sleep(delay)

    async def probe(self,v,deadline):
        async with httpx.AsyncClient(timeout=20) as c:
            r=await c.post(base_url(v)+'/mccode/lease',headers={'Authorization':'Bearer '+v['inference_key']},json={'deadline':deadline})
            r.raise_for_status();d=r.json()
            remote_deadline=d.get('deadline')
            deadline_valid=remote_deadline is None if deadline is None else (remote_deadline is not None and time.time()<float(remote_deadline)<=float(deadline)+1)
            if d.get('pod_id')!=v['pod_id'] or not d.get('watchdog') or not str(d.get('model') or '').strip() or not deadline_valid:
                raise ValueError('Pod watchdog identity/deadline verification failed')
            return d

    async def stop(self, reason='Shut down requested'):
        async with self.lock:
            if not self.session:
                if self.replacement_path.exists():
                    if not await self.reconcile_replacement_intent() or self.replacement_path.exists():
                        return self.status()
                v=settings()
                if not v['pod_id'] or not self.key():
                    self.error='Save the configured RunPod Pod ID and control API key before requesting shutdown.'
                    return self.status()
                # A lost or invalid local session record must not make a known,
                # potentially billable Pod impossible to stop. Persist a bounded
                # stop intent before the control-plane read so API failures and
                # app restarts keep shutdown visible and retryable.
                now=time.time()
                self.session=dict(pod_id=v['pod_id'],started=now,compute_started=now,
                    deadline=session_deadline(v,now),idle_seconds=v['idle_minutes']*60,
                    hourly_usd=v['max_hourly_usd'],stopping=True,ready_once=False,
                    unmanaged_stop=True,estimate_at_authorized_cap=True,stop_requested_at=now)
                self.last_used=now
                self.ready=False
                self.persist()
            self.ready = False
            self.session['stopping'] = True
            self.phase = 'Requesting Pod shutdown and waiting for EXITED confirmation'
            stopping_pod_id=self.session.get('pod_id')
            self.persist()
            if self.start_task and not self.start_task.done():
                if self.session.get('replacement_create_pending'):
                    # Do not cancel an in-flight create request: it may have
                    # succeeded remotely without returning its Pod ID. Let it
                    # resolve, then stop the tracked Pod below.
                    await asyncio.gather(asyncio.shield(self.start_task),return_exceptions=True)
                else:
                    self.start_task.cancel()
                    await asyncio.gather(self.start_task,return_exceptions=True)
            self.start_task=None
            try:
                p = await self.api('GET',self.session['pod_id'],self.key())
                if self.session.get('unmanaged_stop') and p.get('id')!=self.session['pod_id']:
                    raise RuntimeError('RunPod did not confirm the configured Pod identity; shutdown remains pending')
                self.remote_status = p.get('status','UNKNOWN')
                if self.session.get('unmanaged_stop'):
                    try:
                        observed_rate=p.get('cost')
                        if (not isinstance(observed_rate,bool) and isinstance(observed_rate,(int,float))
                                and math.isfinite(float(observed_rate)) and float(observed_rate)>0):
                            self.session['hourly_usd']=float(observed_rate)
                            self.session['estimate_at_authorized_cap']=False
                            self.persist()
                    except (TypeError,ValueError,OverflowError):pass
                if self.remote_status != 'EXITED':
                    await self.api('POST',self.session['pod_id'],self.key(),'stop')
                    stop_wait_until=time.monotonic()+120
                    while time.monotonic()<stop_wait_until:
                        await asyncio.sleep(5)
                        p=await self.api('GET',self.session['pod_id'],self.key())
                        self.remote_status=p.get('status','UNKNOWN')
                        if self.remote_status=='EXITED':break
                if self.remote_status == 'EXITED':
                    self.session = None
                    self.persist()
                    try:
                        pending=json.loads(self.replacement_path.read_text('utf-8'))
                        if pending.get('pod_id')==stopping_pod_id:self.clear_replacement_intent()
                    except (OSError,UnicodeError,json.JSONDecodeError,TypeError,AttributeError):pass
                    self.error = ''
                    self.phase = 'Stopped; RunPod confirmed EXITED'
                else:self.error = reason + ': waiting for RunPod to confirm EXITED; retrying.'
            except Exception as exc:self.error = reason + ': ' + str(exc)
            return self.status()

    async def tick(self):
        s = self.session
        if not s:return
        now = time.time()
        if s.get('stopping') or (s.get('deadline') is not None and now >= float(s['deadline'])):
            await self.stop('Session limit or idle shutdown')
            return
        if self.start_task and not self.start_task.done():return
        v=None
        try:
            v = settings()
            desired_deadline=session_deadline(v,float(s.get('started') or now))
            if s.get('deadline')!=desired_deadline:
                s['deadline']=desired_deadline
                self.persist()
            self.phase = 'Checking watchdog heartbeat and model API readiness'
            d=await self.probe(v,s.get('deadline'))
            self.watchdog_current=(d.get('gateway_sha256')==self.gateway_sha256())
            if d.get('model') != v['model']:
                raise ValueError('Pod model does not match McCode configuration')
            s['deadline']=merged_deadline(s.get('deadline'),d.get('deadline'))
            # The Pod gateway also sees authenticated clients using the API
            # directly. Mirror that activity so McCode's idle timer does not
            # shut down a session that is actively serving an external client.
            try:
                external_activity=float(d.get('last_inference_at') or 0)
                if external_activity>self.last_used:
                    self.last_used=external_activity
                    self.persist()
            except (TypeError,ValueError):
                pass
            try:
                remote_active=max(0,int(d.get('active_requests') or 0))
            except (TypeError,ValueError):
                remote_active=0
            self.ready = bool(d.get('ready'))
            if self.ready and s.pop('exit_restarts',None) is not None:pass
            if self.session is s:
                self.persist()
            if self.ready and not s.get('ready_once'):
                s['ready_once']=True
                self.last_used=now
                self.persist()
            self.remote_status = 'RUNNING' if self.ready else 'Model loading'
            self.phase = 'Model API ready' if self.ready else 'Watchdog is responding; waiting for the model to load'
            self.error = ''
        except Exception as exc:
            remote_active=0
            self.ready = False
            self.watchdog_current=None
            # A proxy probe that keeps failing can mean the Pod itself exited
            # during container startup (or was stopped outside McCode). Check
            # the real Pod status: an EXITED Pod is restarted through the normal
            # capacity-aware start flow instead of being polled forever.
            pod_state=None
            pod_for_status=s.get('pod_found_id') or s.get('pod_id')
            if pod_for_status:
                try:pod_state=(await self.api('GET',pod_for_status,self.key())).get('status')
                except Exception:pod_state=None
            if pod_state and pod_state!='RUNNING' and not (self.start_task and not self.start_task.done()):
                restarts=int(s.get('exit_restarts') or 0)
                if restarts>=3:
                    s['stopping']=True;self.persist()
                    self.phase='Start paused: Pod exited during startup repeatedly'
                    self.error=f'The Pod exited {restarts} times while waiting for the model gateway; no further automatic restarts. Stop and start again to retry.'
                else:
                    s['exit_restarts']=restarts+1;self.persist()
                    self.phase=f'Pod exited during startup; restarting (attempt {restarts+1} of 3)'
                    self.error=''
                    try:
                        v=v or settings()
                        self.start_task=asyncio.create_task(self.request_start_with_capacity_retries(v))
                    except Exception as start_exc:
                        self.phase='Start paused: '+str(start_exc);self.error=str(start_exc)
            else:
                self.phase = 'Waiting for the authenticated watchdog/model endpoint; retrying'
                self.error = 'Gateway/watchdog not ready. Compute may be billing; session limits remain active.'
        now=time.time()
        if (s.get('ready_once',self.ready) and not self.active and remote_active==0
                and now-self.last_used>=s['idle_seconds']):
            await self.stop('Session limit or idle shutdown')

    async def inspect_unmanaged_pod(self):
        """Show live Pod state when no McCode paid-session lease exists.

        This is read-only: a Pod observed running without a lease is never
        adopted, started, or stopped by this status refresh.
        """
        v=settings()
        if self.session or (self.start_task and not self.start_task.done()):return
        if not v.get('pod_id') or not self.key():
            self.remote_status='Not configured';self.phase='Idle';self.remote_checked_at=time.time();return
        try:
            pod=await self.api('GET',v['pod_id'],self.key())
            if pod.get('id')!=v['pod_id']:raise ValueError('RunPod returned a different Pod ID')
            self.remote_status=pod.get('status','UNKNOWN')
            self.phase=('Pod stopped' if self.remote_status=='EXITED' else
                        'Pod running without an active McCode session lease' if self.remote_status=='RUNNING' else
                        'RunPod Pod status: '+str(self.remote_status))
            self.ready=False;self.watchdog_current=None
            if self.error.startswith('RunPod status check failed:') or (self.remote_status!='EXITED' and self.error.startswith('No GPU capacity after')):
                self.error=''
        except Exception as exc:
            self.remote_status='Unknown';self.phase='RunPod status unavailable; no active McCode session'
            self.error='RunPod status check failed: '+str(exc)
        self.remote_checked_at=time.time()

    async def loop(self):
        while True:
            try:
                if self.replacement_path.exists():
                    resolved=await self.reconcile_replacement_intent()
                    if not resolved:
                        await asyncio.sleep(15)
                        continue
                if (self.session and self.session.get('capacity_retry') and not self.session.get('stopping')
                        and (self.start_task is None or self.start_task.done())):
                    self.start_task=asyncio.create_task(self.request_start_with_capacity_retries(validate(settings())))
                await self.tick()
                if not self.session and time.time()-self.remote_checked_at>=60:
                    await self.inspect_unmanaged_pod()
                await self.refresh_billing()
            except Exception as exc:self.error = 'RunPod supervisor: '+str(exc)
            await asyncio.sleep(15)

    async def startup(self):
        await self.refresh_billing(force=True)
        recovered_stop_confirmed=False
        invalid_session_record=False
        if self.path.exists():
            try:
                saved_session=json.loads(self.path.read_text('utf-8'))
                if saved_session is not None:
                    if not isinstance(saved_session,dict):raise ValueError('saved value is not an object')
                    saved_pod=str(saved_session.get('pod_id') or '')
                    raw_deadline=saved_session.get('deadline')
                    saved_deadline=None if raw_deadline is None else float(raw_deadline)
                    if (not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',saved_pod)
                            or (saved_deadline is not None and (not math.isfinite(saved_deadline) or saved_deadline<=0))):
                        raise ValueError('saved Pod ID or session deadline is invalid')
                self.session=saved_session
            except (OSError,UnicodeError,json.JSONDecodeError,TypeError,ValueError) as exc:
                # Keep the original intent file for inspection. Do not crash
                # McCode startup or infer a Pod to stop from corrupted data.
                self.session=None
                invalid_session_record=True
                self.phase='Saved RunPod session could not be read'
                self.error='Saved RunPod session record is invalid; it was preserved. Checking the configured Pod status without starting or stopping it.'
            if self.session and self.session.get('stopping'):
                self.phase='Recovering pending RunPod shutdown; checking remote EXITED state'
                await self.stop('Recovering pending shutdown')
                recovered_stop_confirmed=not self.session and self.remote_status=='EXITED'
            elif self.session:
                adopted = False
                v = settings()
                now = time.time()
                try:session_started=float(self.session.get('started') or now)
                except (TypeError,ValueError):session_started=now
                configured_deadline=session_deadline(v,session_started)
                self.session['deadline']=configured_deadline
                try:
                    saved_last_used=float(self.session.get('last_used') or 0)
                    if not math.isfinite(saved_last_used) or saved_last_used<=0:
                        # Older session records lacked this field. Start one
                        # bounded grace period at adoption, then persist it.
                        saved_last_used=now
                    self.last_used=min(saved_last_used,now)
                except (TypeError,ValueError):
                    self.last_used=now
                if v['pod_id'] == self.session.get('pod_id') and (self.session.get('deadline') is None or now < float(self.session['deadline'])):
                    if self.session.get('capacity_retry'):
                        try:
                            remote=await self.api('GET',v['pod_id'],self.key())
                            if remote.get('id')==v['pod_id'] and remote.get('status')=='EXITED':
                                self.remote_status='EXITED';self.ready=False;self.watchdog_current=None
                                self.phase='Recovering capacity search after RunPod confirmed EXITED'
                                self.error='';self.persist();adopted=True
                        except Exception:adopted=False
                    if not adopted:
                        try:
                            d = await self.probe(v,self.session.get('deadline'))
                            if d.get('model') != v['model']:
                                raise ValueError('Pod model does not match McCode configuration')
                            self.session['deadline'] = merged_deadline(self.session.get('deadline'),d.get('deadline'))
                            self.ready = bool(d.get('ready'))
                            self.session['ready_once']=bool(d.get('ready'))
                            self.remote_status = 'RUNNING' if self.ready else 'Model loading'
                            self.phase = 'Model API ready' if self.ready else 'Watchdog verified; waiting for model readiness'
                            self.persist()
                            self.error = ''
                            adopted = True
                        except Exception:
                            adopted = False
                if not adopted:
                    self.session['stopping'] = True
                    self.phase = 'Recovering interrupted session; confirming Pod shutdown'
                    await self.stop('Recovering interrupted session')
                    recovered_stop_confirmed=not self.session and self.remote_status=='EXITED'
        if not self.session:
            if self.replacement_path.exists():
                resolved=await self.reconcile_replacement_intent()
                if not resolved:
                    self.task = asyncio.create_task(self.loop())
                    return
            if not recovered_stop_confirmed:await self.inspect_unmanaged_pod()
            if invalid_session_record:
                self.error='Saved RunPod session record is invalid; it was preserved. The configured Pod status was checked read-only.'
            try:
                saved=json.loads(self.last_error_path.read_text('utf-8'))
                if (self.remote_status=='EXITED' and time.time()-float(saved.get('time') or 0)<86400
                        and str(saved.get('error') or '').startswith('No GPU capacity after')):
                    self.error=saved['error']
            except (OSError,ValueError,TypeError,AttributeError):pass
        self.task = asyncio.create_task(self.loop())

    async def shutdown(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)
        # Closing the UI must not stop a McCode-owned session: the Pod gateway's
        # watchdog is the enforcement (lost heartbeat stops the Pod after a
        # bounded grace window), and the persisted lease lets a relaunched or
        # upgraded McCode re-adopt the running Pod instead of paying a cold
        # model reload. A Pod that was merely observed without a lease is never
        # claimed or stopped here either.
        if self.session:self.persist()

    @asynccontextmanager
    async def request(self, provider):
        if not provider.get('runpod_managed'):
            yield
            return
        async with self.lock:
            deadline=self.session.get('deadline') if self.session else None
            if not self.session or self.session.get('stopping') or not self.ready or (deadline is not None and time.time()>=float(deadline)):
                raise RuntimeError('RunPod is off or not ready. Start it explicitly with the RunPod server control.')
            self.active += 1
            self.last_used = time.time()
            self.persist()
        try:yield
        finally:
            self.active -= 1
            self.last_used = time.time()
            self.persist()

controller = RunPodController()

