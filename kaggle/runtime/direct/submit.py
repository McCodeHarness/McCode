"""Kaggle client for one explicitly selected message. Worker owns the idle clock."""
import base64,contextlib,json,os,pathlib,queue,secrets,sys,tempfile,threading,time
ROOT=pathlib.Path(__file__).resolve().parent
if (ROOT.parent/'deps').is_dir(): sys.path.insert(0,str(ROOT.parent/'deps'))
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
SLUG='YOUR_KAGGLE_USER/qwen4-warm-35b'
INBOX=json.loads((ROOT/'inbox.json').read_text(encoding='utf-8-sig'))
FINISHED={'COMPLETE','ERROR','FAILED','CANCELLED','CANCELED','TIMED_OUT'}
def notify(**obj):
    print(json.dumps(obj),file=sys.__stdout__,flush=True)

def state(api):
    return str(api.kernels_status(SLUG).status).split('.')[-1].upper()

def session(api):
    s=state(api)
    if s in FINISHED:
        quota=api.quota_view().gpu_quota
        if (quota.total_time_allowed-quota.time_used-quota.time_reserved).total_seconds()<1200:
            raise RuntimeError('Less than 20 minutes of GPU quota available. No new session started.')
        notify(status='Starting Qwen4 on two Kaggle T4s. Cold starts can take several minutes.')
        result=api.kernels_push(str(ROOT/'warm'),acc='NvidiaTeslaT4')
        if not result or result.error:raise RuntimeError('Kaggle refused to start a session. Check quota and account access.')
        return SLUG+'/'+str(int(result.version_number))
    if s not in ('RUNNING','QUEUED','PENDING','INITIALIZING','STARTING','NEW'):
        raise RuntimeError('Kaggle session state unavailable. No duplicate job started.')
    notify(status='Connecting to the existing Kaggle session…')
    return SLUG

def encode(sid,pub,rid,text):
    key=X25519PrivateKey.generate()
    raw=key.exchange(X25519PublicKey.from_public_bytes(bytes.fromhex(pub)))
    aes=AESGCM(HKDF(algorithm=hashes.SHA256(),length=32,salt=bytes.fromhex(sid),info=bytes.fromhex(rid)).derive(raw))
    iv=secrets.token_bytes(12)
    pk=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex()
    return aes,dict(session=sid,id=rid,pub=pk,data=base64.b64encode(iv+aes.encrypt(iv,text.encode(),b'question')).decode())

def publish(api,packet):
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td)
        (d/'dataset-metadata.json').write_text(json.dumps(INBOX))
        (d/'packet.bin').write_text(json.dumps(packet))
        result=api.dataset_create_version(td,'Encrypted request',quiet=True,convert_to_csv=False)
        if result.error:raise RuntimeError('Kaggle could not deliver the encrypted request.')

def receive(api,ref,q,stop):
    while not stop.is_set():
        try:
            for event in api.kernels_logs_stream(ref):
                if stop.is_set():return
                for line in event.get('data','').splitlines():
                    if line.startswith('Q4V1 '):q.put(line.split())
        except Exception:pass
        if stop.wait(4):return

def run(api,text,thread=''):
    if not isinstance(text,str) or not text.strip() or len(text.encode())>14000:
        raise RuntimeError('Enter a text message of up to 14,000 UTF-8 bytes.')
    if api.config_values.get(api.CONFIG_NAME_USER)!='YOUR_KAGGLE_USER':
        raise RuntimeError('Sign in to the Kaggle account that owns this notebook.')
    if not any(d.ref==INBOX['id'] and d.is_private for d in api.dataset_list(mine=True,search='Qwen4 Inbox')):
        raise RuntimeError('Cannot confirm private inbox. No message sent.')
    ref=session(api)
    q=queue.Queue()
    stop=threading.Event()
    threading.Thread(target=receive,args=(api,ref,q,stop),daemon=True).start()
    start=check=time.monotonic()
    rid=secrets.token_hex(16)
    active=None
    parts={}
    accepted=False
    sent=0
    packet=None
    ending=False
    try:
        while time.monotonic()-start<1800:
            now=time.monotonic()
            if now-check>20:
                check=now
                try:s=str(api.kernels_status(ref).status).split('.')[-1].upper()
                except Exception:s='CONNECTING'
                if s in FINISHED:
                    if ending:break
                    ending=True
                elapsed=int(now-start)
                phase='Generating' if accepted else 'Delivering' if packet else 'Loading Qwen4'
                notify(status=f'{phase} · {elapsed//60}m {elapsed%60:02d}s · auto-stop after 10 idle minutes')
                if sent and not accepted and now-sent>100:
                    raise RuntimeError('Kaggle did not acknowledge the message. No automatic resubmission.')
            try:fields=q.get(timeout=2)
            except queue.Empty:continue
            if len(fields)<3:continue
            _,kind,sid,*data=fields
            if kind=='ready' and not packet:
                if len(data)!=2 or int(data[1])<=time.time()+4:continue
                box,packet=encode(sid,data[0],rid,text)
                packet['thread']=thread
                active=sid
                publish(api,packet)
                sent=time.monotonic()
                notify(status='Encrypted message sent to Qwen4 · waiting for reply')
            elif kind=='accepted' and sid==active and data==[rid] and not accepted:
                accepted=True
                notify(status='Qwen4 is generating your reply…')
            elif kind=='reply' and sid==active and len(data)==4 and data[0]==rid:
                i,total=int(data[1]),int(data[2])
                if not 0<=i<total<=1024:continue
                parts[i]=data[3]
                if len(parts)==total:
                    raw=base64.b64decode(''.join(parts[j] for j in range(total)))
                    obj=json.loads(box.decrypt(raw[:12],raw[12:],b'answer'))
                    if obj.get('error'):raise RuntimeError(obj['error'])
                    return obj['answer']
        raise RuntimeError('Kaggle session ended or did not respond. No automatic restart.')
    finally:stop.set()

def quota_status(api):
    """Read account information only. Never sign in interactively or start a job."""
    response=api.quota_view()
    gpu=response.gpu_quota
    total=int(gpu.total_time_allowed.total_seconds())
    used=int(gpu.time_used.total_seconds())
    reserved=int(gpu.time_reserved.total_seconds())
    info=dict(total=total,used=used,reserved=reserved,remaining=max(0,total-used-reserved),
              resets=response.quota_refresh_time.strftime('%Y-%m-%dT%H:%M:%SZ'),
              checked=int(time.time()),state='unknown')
    try:s=state(api)
    except Exception:return info
    info['state']='off' if s in FINISHED else s.lower()
    if s!='RUNNING':return info
    def read():
        try:
            for event in api.kernels_logs_stream(SLUG):
                for line in event.get('data','').splitlines():
                    parts=line.split()
                    if parts[:2]==['Q4V1','ready'] and len(parts)==5:
                        info.update(state='idle',idle_until=int(parts[-1]))
                    elif parts[:2]==['Q4V1','accepted']:info.update(state='generating',idle_until=None)
                    elif parts[:2]==['Q4V1','stopped']:info.update(state='stopping',idle_until=None)
        except Exception:pass
    reader=threading.Thread(target=read,daemon=True)
    reader.start()
    reader.join(2.5)
    return info.copy()

if __name__=='__main__':
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from kaggle import api
            if sys.argv[1:]==['--quota']:
                notify(**quota_status(api))
                sys.exit(0)
            if not api.config_values.get(api.CONFIG_NAME_TOKEN) and not api.config_values.get(api.CONFIG_NAME_KEY):
                notify(status='Sign in to Kaggle in your browser to use Qwen4.')
                api.auth_login_cli()
                api.authenticate()
            request=json.load(sys.stdin)
            result=run(api,request['text'],request.get('thread',''))
        notify(answer=result)
    except SystemExit as e:
        if e.code:notify(error='Kaggle sign-in was not completed.')
    except Exception as e:
        notify(error=str(e)[:240] if type(e)==RuntimeError else 'Kaggle connection failed ('+type(e).__name__+'). Check sign-in and notebook status.')

