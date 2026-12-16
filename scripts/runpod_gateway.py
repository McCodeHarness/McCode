"""Run INSIDE the Pod, ahead of vLLM bound to 127.0.0.1:8001.

Expose only port 8000. Requires fastapi, uvicorn, httpx and environment:
RUNPOD_POD_ID, RUNPOD_API_KEY (pods read/write), MCCODE_INFERENCE_KEY.
No lease after boot: stop after 5 min. Lost heartbeat: stop after 90 s,
the bounded renewal window each inference and heartbeat re-grants.
McCode may grant an unlimited session. The renewable watchdog lease and idle
shutdown remain the safeguards; there is no fixed absolute session deadline.
Stopping is retried until the control plane reports EXITED. API outages can
delay shutdown; no software watchdog can guarantee a billing ceiling.
"""
import asyncio
import hashlib
import json
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

POD_ID = os.environ['RUNPOD_POD_ID']
CONTROL_KEY = os.environ['RUNPOD_API_KEY']
INFERENCE_KEY = os.environ['MCCODE_INFERENCE_KEY']
MODEL_ID = os.environ.get('MODEL_ID','prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1')
GATEWAY_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
if len(INFERENCE_KEY) < 24:raise RuntimeError('Use an inference key of at least 24 characters')
boot = time.monotonic()
deadline = None
lease_until = boot + 300
stopping = False
last_inference_at = 0.0
active_inferences = 0

async def stop_pod():
    async with httpx.AsyncClient(timeout=20) as c:
        url = 'https://api.runpod.io/v2/pods/' + POD_ID
        headers = {'Authorization':'Bearer '+CONTROL_KEY}
        r = await c.get(url,headers=headers)
        r.raise_for_status()
        if r.json().get('status') != 'EXITED':
            r = await c.post(url+'/action',headers=headers,json={'action':'stop'})
            r.raise_for_status()
            r = await c.get(url,headers=headers)
            r.raise_for_status()
        return r.json().get('status') == 'EXITED'

async def supervise():
    global stopping
    while True:
        now = time.monotonic()
        # A lost McCode heartbeat must not terminate a request already being
        # served to an external OpenAI-compatible client. Let active streams
        # finish, but never cross the absolute session deadline.
        hard_expired = deadline is not None and now >= deadline
        lease_expired = now >= lease_until and active_inferences == 0
        if stopping or hard_expired or lease_expired:
            stopping = True
            try:await stop_pod()
            except Exception:print('Pod stop unconfirmed; retrying control API.',flush=True)
        await asyncio.sleep(10)

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(supervise())
    yield
    task.cancel()
    await asyncio.gather(task,return_exceptions=True)

app = FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)

def authorize(request):
    if not secrets.compare_digest(request.headers.get('authorization',''),'Bearer '+INFERENCE_KEY):
        raise HTTPException(401,'Invalid inference key')
    if stopping:raise HTTPException(503,'Pod is shutting down')

@app.post('/mccode/lease')
async def lease(request:Request):
    global deadline, lease_until
    authorize(request)
    now = time.monotonic()
    if now >= lease_until or (deadline is not None and now>=deadline):raise HTTPException(409,'Lease expired; shutdown pending')
    value = await request.json()
    requested = value.get('deadline')
    if requested is None:
        deadline=None
    else:
        try:remaining=float(requested)-time.time()
        except (TypeError,ValueError):raise HTTPException(400,'Invalid session deadline')
        if not 0 < remaining <= 10*365*24*3600:raise HTTPException(400,'Invalid session deadline')
        requested_deadline=now+remaining
        deadline=requested_deadline if deadline is None else min(deadline,requested_deadline)
    lease_until = now+90
    served_model=''
    ready=False
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r=await c.get('http://127.0.0.1:8001/v1/models')
            if r.is_success:
                models=r.json().get('data',[])
                if models:
                    served_model=models[0].get('id','')
                    ready=served_model==MODEL_ID
    except Exception:pass
    return {'watchdog':True,'pod_id':POD_ID,'model':served_model or MODEL_ID,
            'gateway_sha256':GATEWAY_SHA256,
            'last_inference_at':last_inference_at,'active_requests':active_inferences,
            'deadline':time.time()+deadline-time.monotonic() if deadline is not None else None,'ready':ready and served_model==MODEL_ID}

@app.api_route('/v1/{path:path}',methods=['POST','GET'])
async def inference(path:str,request:Request):
    global lease_until, last_inference_at, active_inferences
    authorize(request)
    now=time.monotonic()
    if path not in ('chat/completions','models'):raise HTTPException(404,'Unsupported inference route')
    # Model discovery is a background/readiness operation in OpenAI clients.
    # Keep it authenticated and proxy it, but do not let polling renew paid
    # compute or count as user activity. Only actual generations hold a lease.
    if path == 'models':
        if deadline is not None and now>=deadline:raise HTTPException(503,'Session expired')
        async with httpx.AsyncClient(timeout=httpx.Timeout(30,connect=10)) as client:
            try:
                response=await client.get('http://127.0.0.1:8001/v1/models')
                return Response(content=response.content,status_code=response.status_code,
                    media_type=response.headers.get('content-type','application/json'))
            except (httpx.ConnectError,httpx.TimeoutException) as exc:
                raise HTTPException(503,'Model API is not ready; retry shortly.') from exc
    return await completion(path,request,now)

async def completion(path:str,request:Request,now:float):
    global lease_until, last_inference_at, active_inferences
    if now>=lease_until or (deadline is not None and now>=deadline):raise HTTPException(503,'Session expired')
    # Reserve an active slot while connecting, but only count the request as
    # activity once the model API accepts it. Failed retries must not keep a
    # paid Pod alive or reset the last-successful-inference timestamp.
    active_inferences+=1
    client = httpx.AsyncClient(timeout=httpx.Timeout(180,connect=10))
    try:
        req = client.build_request(request.method,'http://127.0.0.1:8001/v1/'+path,
                                   content=await request.body(),headers={'Content-Type':'application/json'})
        response = await client.send(req,stream=True)
    except (httpx.ConnectError,httpx.TimeoutException) as exc:
        await client.aclose()
        active_inferences=max(0,active_inferences-1)
        raise HTTPException(503,'Model API is not ready; retry shortly.') from exc
    except BaseException:
        await client.aclose()
        active_inferences=max(0,active_inferences-1)
        raise
    lease_until=now+90
    last_inference_at=time.time()
    async def stream():
        global active_inferences, last_inference_at, lease_until
        try:
            content_type=response.headers.get('content-type','')
            if 'text/event-stream' in content_type:
                tool_choices=set()
                async for line in response.aiter_lines():
                    if line.startswith('data:'):
                        data=line[5:].strip()
                        if data and data!='[DONE]':
                            try:chunk=json.loads(data)
                            except (ValueError,TypeError):chunk=None
                            if isinstance(chunk,dict):
                                changed=False
                                for pos,choice in enumerate(chunk.get('choices') or []):
                                    index=choice.get('index',pos)
                                    delta=choice.get('delta') or {}
                                    if delta.get('tool_calls'):tool_choices.add(index)
                                    if index in tool_choices and choice.get('finish_reason')=='stop':
                                        choice['finish_reason']='tool_calls';changed=True
                                if changed:line='data: '+json.dumps(chunk,separators=(',',':'))
                    yield (line+'\n').encode('utf-8')
            elif 'application/json' in content_type:
                body=await response.aread()
                try:result=json.loads(body)
                except (ValueError,TypeError):result=None
                if isinstance(result,dict):
                    changed=False
                    for choice in result.get('choices') or []:
                        message=choice.get('message') or {}
                        if message.get('tool_calls') and choice.get('finish_reason')=='stop':
                            choice['finish_reason']='tool_calls';changed=True
                    if changed:body=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode('utf-8')
                yield body
            else:
                async for chunk in response.aiter_bytes():yield chunk
        finally:
            await response.aclose()
            await client.aclose()
            active_inferences=max(0,active_inferences-1)
            last_inference_at=time.time()
            # If a long request outlived the lease, allow one bounded window
            # for McCode to renew it after the response completes.
            lease_until=time.monotonic()+90
    return StreamingResponse(stream(),status_code=response.status_code,
                             media_type=response.headers.get('content-type','application/json'))

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app,host='0.0.0.0',port=8000)
