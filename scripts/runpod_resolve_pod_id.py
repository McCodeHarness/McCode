"""Resolve the container's new Pod ID by its unique name before starting vLLM."""
import os
import re
import sys

import httpx


def main():
    name=sys.argv[1] if len(sys.argv)>1 else os.environ.get('RUNPOD_POD_NAME','')
    key=os.environ.get('RUNPOD_API_KEY','')
    if not name or not key:
        raise SystemExit('RunPod Pod identity lookup needs its unique name and control key.')
    try:
        response=httpx.get('https://api.runpod.io/v2/pods',
                           headers={'Authorization':'Bearer '+key},timeout=15)
        response.raise_for_status()
        rows=response.json().get('pods',[])
    except Exception:
        raise SystemExit('RunPod Pod identity lookup failed; model startup is paused.')
    matches=[str(p.get('id') or '') for p in rows if p.get('name')==name]
    matches=[pod_id for pod_id in matches if re.fullmatch(r'[A-Za-z0-9_-]{1,80}',pod_id)]
    if len(matches)!=1:
        raise SystemExit('RunPod Pod identity lookup did not find exactly one matching Pod.')
    print(matches[0])


if __name__=='__main__':
    main()
