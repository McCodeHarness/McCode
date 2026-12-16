"""Bound initial deployment to the configured session and keep watchdog leased.

Run only for a Pod created during setup; normal use is owned by McCode GUI.
"""
import json,time,httpx
from pathlib import Path
from mccode.store import config

def main():
    cfg=config()['runpod'];pod=cfg['pod_id'];maximum=float(cfg.get('max_minutes') or 0);deadline=time.time()+maximum*60 if maximum else None
    status_path=Path('data/runpod-bootstrap-status.json')
    with httpx.Client(timeout=15) as c:
        while deadline is None or time.time()<deadline:
            state={'pod_id':pod,'deadline':deadline,'ready':False}
            try:
                r=c.post(f'https://{pod}-8000.proxy.runpod.net/mccode/lease',
                    headers={'Authorization':'Bearer '+cfg['inference_key']},json={'deadline':deadline})
                if r.is_success:state.update(r.json())
                else:state['http_status']=r.status_code
            except httpx.HTTPError:state['waiting']=True
            status_path.write_text(json.dumps(state),'utf-8')
            if Path('data/runpod-bootstrap-finished').exists():return
            time.sleep(15)
        url='https://api.runpod.io/v2/pods/'+pod
        while True:
            try:
                h={'Authorization':'Bearer '+cfg['api_key']}
                r=c.get(url,headers=h);r.raise_for_status()
                if r.json().get('status')=='EXITED':return
                r=c.post(url+'/action',headers=h,json={'action':'stop'});r.raise_for_status()
            except httpx.HTTPError:pass
            time.sleep(15)

if __name__=='__main__':main()
