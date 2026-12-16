"""Explicit, text-only Kaggle delivery, separate from agent and background routing."""
import asyncio
import json
import os
import subprocess
from pathlib import Path
from .store import ROOT as APP_ROOT

PROFILE = 'kaggle-qwen4-35b-direct'
LABEL = 'Qwen4 35B · Kaggle T4 ×2'
ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'McCode' / 'kaggle-runtime'
PYTHON = ROOT / 'Scripts' / 'python.exe'
WORKER = ROOT / 'direct' / 'submit.py'
if not (PYTHON.is_file() and WORKER.is_file()):
    ROOT = APP_ROOT / 'kaggle' / 'runtime'
    PYTHON = APP_ROOT / '.venv' / 'Scripts' / 'python.exe'
    WORKER = ROOT / 'direct' / 'submit.py'
LIMIT = 14000

def installed():
    return all(p.is_file() for p in (PYTHON, WORKER, WORKER.parent / 'warm' / 'qwen.ipynb', WORKER.parent / 'inbox.json'))

_quota_lock=asyncio.Lock()
_last_quota=None

async def quota():
    """Cache the read-only GPU meter across McCode windows."""
    import time
    global _last_quota
    async with _quota_lock:
        if _last_quota and time.time()-_last_quota['checked']<15:
            return _last_quota
        if not installed():
            return {'error':'Kaggle runtime missing'}
        proc=await asyncio.create_subprocess_exec(
            str(PYTHON),'-I','-B','-X','utf8',str(WORKER),'--quota',cwd=str(ROOT),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            out,_=await asyncio.wait_for(proc.communicate(),18)
            data=json.loads(out)
            if 'remaining' not in data:
                return {'error':'Kaggle quota unavailable. Check sign-in.'}
            _last_quota=data
            return data
        except (ValueError,asyncio.TimeoutError):
            return {'error':'Could not refresh Kaggle quota'}
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()

import hmac
_salt=os.urandom(32)

async def reply(text, emit, chat_id=''):
    proc = await asyncio.create_subprocess_exec(
        str(PYTHON), '-I', '-B', '-X', 'utf8', str(WORKER), cwd=str(ROOT),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=512*1024,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        tag=hmac.digest(_salt,chat_id.encode('utf8'),'sha256').hex()
        proc.stdin.write(json.dumps({'text':text,'thread':tag}).encode('ascii'))
        await proc.stdin.drain()
        proc.stdin.close()
        async with asyncio.timeout(1900):
            async for line in proc.stdout:
                item=json.loads(line)
                if item.get('status'):
                    await emit({'type':'status','agent':'Kaggle','message':item['status']})
                elif item.get('error'):
                    raise RuntimeError(item['error'])
                elif isinstance(item.get('answer'),str) and item['answer'].strip():
                    return item['answer']
        raise RuntimeError('No reply from Kaggle. Check the private Qwen4 Warm 35B notebook.')
    finally:
        if proc.returncode is None:
            try:await asyncio.wait_for(proc.wait(),1)
            except asyncio.TimeoutError:
                if proc.returncode is None:proc.kill()
                await proc.wait()

