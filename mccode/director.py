"""Local Director: generation, per-shot replacement and frame-accurate masters."""
import asyncio
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid
import time
from fastapi import APIRouter, Request, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from . import cinema_runtime as engine

router=APIRouter(prefix='/api/director')
_running={}
_queue=asyncio.Lock()
_qualities={'draft':(384,224,16,8),'standard':(576,320,26,12),'fine':(832,480,36,16)}
_frames={'16:9':(1920,1080),'9:16':(1080,1920),'1:1':(1080,1080)}
_camera={'locked':'steady locked-off tripod shot','push':'gentle dolly in','pull':'smooth dolly backward',
         'orbit':'smooth shallow orbit around subject','handheld':'subtle natural handheld movement',
         'crane':'smooth rising crane shot','tracking':'sideways tracking shot','macro':'close focus macro, shallow depth of field'}
_grades={'natural':'null','amber':'colorbalance=rm=.055:bm=-.045','cool':'colorbalance=rs=-.035:bm=.04',
         'noir':'hue=s=0,eq=contrast=1.12','vivid':'eq=saturation=1.18:contrast=1.04'}
_ID=re.compile('[a-f0-9]{32}')
_SHOT=re.compile('[a-zA-Z0-9_-]{1,32}')


from .windows_tools import ensure as ensure_tool

def directory():
    p=engine.root().parent/'projects'
    p.mkdir(exist_ok=True,parents=True)
    return p


def binary(name):
    return shutil.which(name) or next((str(p) for p in (Path(os.environ.get('LOCALAPPDATA',''))/'Microsoft/WinGet/Packages').glob('Gyan.FFmpeg*/**/'+name+'.exe')),None)


def string(value,limit):
    if not isinstance(value,str) or '\0' in value or len(value)>limit:
        raise ValueError(f'Expected text up to {limit} characters.')
    return value.strip()


def validate(plan):
    if not isinstance(plan,dict):raise ValueError('Missing film plan.')
    for key,choices in [('quality',_qualities),('aspect',_frames),('grade',_grades),('fps',(24,30))]:
        if plan.get(key) not in choices:raise ValueError('Invalid '+key)
    shots=plan.get('shots')
    if not isinstance(shots,list) or not 1<=len(shots)<=20:raise ValueError('Use 1–20 shots.')
    data=dict(title=string(plan.get('title',''),128) or 'Untitled',bible=string(plan.get('bible',''),1200),
              quality=plan['quality'],grade=plan['grade'],fps=plan['fps'],aspect=plan['aspect'],shots=[])
    duration=0
    for s in shots:
        if not isinstance(s,dict):raise ValueError('Invalid shot.')
        key=string(s.get('id'),32)
        if not _SHOT.fullmatch(key) or any(item['id']==key for item in data['shots']):
            raise ValueError('Invalid or duplicate shot ID.')
        seconds=s.get('seconds')
        if type(seconds)!=int or not 1<=seconds<=6:raise ValueError('Each shot must be 1–6 seconds.')
        duration+=seconds
        if duration>60:raise ValueError('Director supports up to 60 seconds per film.')
        seed=s.get('seed')
        if type(seed)!=int or not 1<=seed<=2147483647:raise ValueError('Choose a positive 31-bit seed.')
        if s.get('camera') not in _camera or s.get('lens') not in ('24mm','35mm','50mm','85mm'):
            raise ValueError('Unsupported camera or lens.')
        prompt=string(s.get('prompt'),1800)
        if not prompt:raise ValueError('Give every shot a description.')
        source=string(s.get('source',''),75)
        if source:
            if not re.fullmatch('[0-9a-f]{32}/[A-Za-z0-9_-]{1,32}',source) or not (directory()/(source+'.avi')).is_file():
                raise ValueError('Selected source unavailable. Regenerate the shot.')
        data['shots'].append(dict(id=key,seconds=seconds,seed=seed,camera=s['camera'],lens=s['lens'],
                                  prompt=prompt,caption=string(s.get('caption',''),180),source=source))
    data['audio']=string(plan.get('audio',''),32)
    if data['audio'] and (not _ID.fullmatch(data['audio']) or not (directory()/(data['audio']+'.audio')).is_file()):
        raise ValueError('Upload the audio track again.')
    return data


def log(job,**fields):
    job.update(fields)
    dest=directory()/job['id']/'job.json'
    tmp=dest.with_suffix('.new')
    tmp.write_text(json.dumps(job,ensure_ascii=False),'utf8')
    tmp.replace(dest)


def dimensions(p,s):
    w,h,steps,fps=_qualities[p['quality']]
    if p['aspect']=='9:16':w,h=h,w
    if p['aspect']=='1:1':w=h=(int((w*h)**.5)//16)*16
    if s['seconds']>5:fps=min(fps,12)
    return w,h,steps,fps


def arguments(p,s):
    w,h,steps,fps=dimensions(p,s)
    prompt=', '.join(filter(None,['Photorealistic live action footage',s['prompt'],p['bible'],
          _camera[s['camera']],s['lens']+' lens','natural exposure, lifelike textures, physically plausible motion']))
    folder=engine.root()
    return [str(engine.executable()),'-M','vid_gen','--diffusion-model',str(folder/'wan.safetensors'),
            '--vae',str(folder/'vae.safetensors'),'--t5xxl',str(folder/'encoder.gguf'),'-p',prompt,
            '-n','animation, illustration, CGI, artificial skin, plastic, drawing, text, logo, noise, distortion, blurry, static, watermark',
            '--cfg-scale','6','--sampling-method','euler','--flow-shift','3','-W',str(w),'-H',str(h),
            '--video-frames',str(s['seconds']*fps+1),'--fps',str(fps),'--steps',str(steps),
            '-t',str(min(8,max(2,(os.cpu_count() or 6)//2))),'-s',str(s['seed']),'-o',s['id']+'.avi']


async def process(cmd,folder,output):
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)
    with (folder/'render.log').open('ab') as handle:
        proc=await asyncio.create_subprocess_exec(*cmd,cwd=folder,stdin=subprocess.DEVNULL,
             stdout=handle,stderr=subprocess.STDOUT,creationflags=flags)
        try:
            code=await proc.wait()
        except BaseException:
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):proc.kill()
                await proc.wait()
            raise
    if code or not output.is_file() or not output.stat().st_size:
        raise RuntimeError(f'{Path(cmd[0]).name} did not produce {output.name} (exit {code}). See {folder / "render.log"}.')


async def render(job):
    p=job['plan']
    folder=directory()/job['id']
    ffmpeg=binary('ffmpeg') or await asyncio.to_thread(ensure_tool,'ffmpeg')
    if not ffmpeg:raise ValueError('Install FFmpeg before rendering.')
    fps=p['fps'];width,height=_frames[p['aspect']]
    clips=[]
    total=sum(s['seconds'] for s in p['shots'])
    done=0
    ff=[ffmpeg,'-nostdin','-hide_banner','-loglevel','error','-y']
    for i,s in enumerate(p['shots']):
        key=s['id'];raw=folder/(key+'.avi')
        w,h,_,rate=dimensions(p,s)
        metadata=dict(id=key,seed=s['seed'],width=w,height=h,frames=s['seconds']*rate+1)
        if s['source']:
            old,oldkey=s['source'].split('/')
            previous=json.loads((directory()/old/'job.json').read_text('utf8'))
            original=next(v for v in previous['shots'] if v['id']==oldkey)
            for attr in ('width','height','frames','seed'):metadata[attr]=original[attr]
            await asyncio.to_thread(shutil.copyfile,directory()/old/(oldkey+'.avi'),raw)
        else:
            if not engine.ready():raise ValueError('Install the local video runtime first.')
            log(job,stage=f'Generating shot {i+1}/{len(p["shots"])} · {w} × {h} · CPU',progress=int(done*94/total))
            await process(arguments(p,s),folder,raw)
        log(job,stage=f'Finishing shot {i+1} of {len(p["shots"])}')
        clip=folder/('clip-'+key+'.mp4')
        chain=[f'tpad=stop_mode=clone:stop_duration={s["seconds"]}',f'fps={fps}',f'trim=end_frame={s["seconds"]*fps}',
               'setpts=PTS-STARTPTS',f'scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos',
               f'crop={width}:{height}','setsar=1',_grades[p['grade']]]
        if s['caption']:
            name='text-'+key+'.txt'
            import textwrap
            (folder/name).write_text('\n'.join(textwrap.wrap(s['caption'],32 if width==1080 else 54)),'utf8')
            chain.append("drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':textfile="+name+
                         ":expansion=none:fontsize=44:fontcolor=white:box=1:boxcolor=black@0.60:boxborderw=14:x=(w-text_w)/2:y=h*0.86-text_h")
        await process(ff+['-i',raw.name,'-vf',','.join(chain),'-an','-pix_fmt','yuv420p','-c:v','libx264',
                         '-threads','4','-preset','fast','-crf','16','-movflags','+faststart',clip.name],folder,clip)
        clips.append("file '"+clip.name+"'")
        metadata['url']='/api/director/video/'+job['id']+'/'+clip.name
        job['shots'].append(metadata)
        done+=s['seconds']
        log(job,progress=int(94*done/total))
    (folder/'shots.txt').write_text('\n'.join(clips),'ascii')
    log(job,stage='Assembling master',progress=96)
    args=ff+['-f','concat','-safe','1','-i','shots.txt']
    if p.get('audio'):
        args+=['-protocol_whitelist','file','-i',str(directory()/(p['audio']+'.audio')),'-map','0:v','-map','1:a',
               '-af',f'apad,atrim=duration={total},afade=t=out:st={max(0,total-.4)}:d=0.4','-c:a','aac','-b:a','192k']
    await process(args+['-c:v','copy','-t',str(total),'-movflags','+faststart','master.mp4'],folder,folder/'master.mp4')
    log(job,video='/api/director/video/'+job['id']+'/master.mp4')


async def run(job):
    try:
        async with _queue:
            log(job,state='running')
            plan=job['plan']
            if plan is None or (any(not shot.get('source') for shot in plan['shots']) and not engine.ready()):
                loop=asyncio.get_running_loop()
                def progress(name,count,size):
                    if count%16777216==0 or count==size:
                        loop.call_soon_threadsafe(update,name,count,size)
                def update(name,count,size):
                    if job['state']=='running':
                        log(job,stage='Verifying and installing '+name,progress=int(count*100/size))
                await asyncio.to_thread(engine.install,progress,lambda:job['state']=='cancelled')
            if plan is not None and job['state']!='cancelled':
                await render(job)
            if job['state']=='cancelled':return
            log(job,state='done',stage='Ready',progress=100)
    except asyncio.CancelledError:
        log(job,state='cancelled',stage='Stopped')
        raise
    except Exception as e:
        log(job,state='failed',error=str(e)[:600],stage='Unable to finish')
    finally:
        _running.pop(job['id'],None)


async def shutdown():
    tasks=[t for _,t in _running.values()]
    for t in tasks:t.cancel()
    await asyncio.gather(*tasks,return_exceptions=True)


@router.get('')
async def list_jobs():
    jobs=[]
    for path in sorted(directory().glob('*/job.json'),key=lambda f:f.stat().st_mtime,reverse=True)[:50]:
        item=json.loads(path.read_text('utf8'))
        if item['state'] in ('running','queued') and item['id'] not in _running:
            item.update(state='failed',error='Interrupted. Reuse the completed shots in a new cut.')
        jobs.append(item)
    return {'ready':engine.ready(),'ffmpeg':bool(binary('ffmpeg')),'download_bytes':sum(x[1] for x in engine.FILES.values()),'jobs':jobs}


@router.post('')
async def command(request:Request):
    payload=await request.json()
    if not isinstance(payload,dict):raise HTTPException(400,'Expected an object.')
    if payload.get('action')=='cancel':
        pair=_running.get(str(payload.get('id')))
        if not pair:raise HTTPException(404,'Job no longer running.')
        job,t=pair
        job['state']='cancelled'
        t.cancel()
        await asyncio.gather(t,return_exceptions=True)
        _running.pop(job['id'],None)
        log(job,state='cancelled',stage='Stopped')
        return job
    if payload.get('action') not in ('setup','render'):raise HTTPException(400,'Unknown action.')
    if len(_running)>=8:raise HTTPException(409,'Render queue is full.')
    try:plan=validate(payload.get('plan')) if payload['action']=='render' else None
    except (TypeError,ValueError) as e:raise HTTPException(400,str(e)) from e
    key=uuid.uuid4().hex
    job=dict(id=key,state='queued',stage='Waiting',progress=0,error='',plan=plan,video='',shots=[],created=time.time())
    (directory()/key).mkdir()
    log(job)
    _running[key]=(job,asyncio.create_task(run(job)))
    return job


@router.post('/audio')
async def audio(file:UploadFile=File(...)):
    key=uuid.uuid4().hex
    target=directory()/(key+'.audio')
    try:
        with target.open('xb') as f:
            while data:=await file.read(1024*1024):
                if f.tell()+len(data)>100_000_000:raise HTTPException(413,'Maximum track size is 100 MB.')
                f.write(data)
        with target.open('rb') as f:header=f.read(12)
        if not (header.startswith((b'ID3',b'OggS',b'fLaC',b'\xff\xfb',b'\xff\xf3',b'\xff\xf2')) or
                header[4:8]==b'ftyp' or header[:4]==b'RIFF' and header[8:12]==b'WAVE'):
            raise HTTPException(400,'Use WAV, MP3, M4A, Ogg or FLAC audio.')
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return {'id':key}


@router.get('/video/{key}/{filename}')
async def video(key:str,filename:str):
    if not _ID.fullmatch(key) or not re.fullmatch(r'(master|clip-[A-Za-z0-9_-]{1,32})\.mp4',filename):
        raise HTTPException(404)
    path=directory()/key/filename
    if not path.is_file():raise HTTPException(404)
    return FileResponse(path,media_type='video/mp4')

