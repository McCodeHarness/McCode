"""Local UGC presenter trimming, loudness normalization and vertical mastering."""
import asyncio, contextlib, json, math, re, subprocess, textwrap, time, uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from . import director
from .windows_tools import ensure as ensure_tool

def gate(request:Request):
    if request.headers.get('x-mccode')!='1':raise HTTPException(403,'Missing X-McCode header.')
router=APIRouter(prefix='/api/presenter',dependencies=[Depends(gate)])
_running={};_queue=asyncio.Lock();_ID=re.compile('[a-f0-9]{32}')
_VCODECS={'h264','hevc','vp8','vp9','mpeg4','mjpeg','prores'}
_ACODECS={'aac','mp3','opus','vorbis','pcm_s16le','pcm_s24le','pcm_f32le','alac'}
_ROLES=('presenter','cutaway','endcard')
def scratch():
    p=director.directory().parent/'presenter';p.mkdir(parents=True,exist_ok=True);return p
def media_path(key):
    if not isinstance(key,str) or not _ID.fullmatch(key):raise ValueError('Invalid media identifier.')
    return scratch()/(key+'.media')
def meta_path(path):return Path(str(path)+'.json')
def demuxer(path,image):
    if image:return 'image2'
    with path.open('rb') as f:head=f.read(16)
    if head[4:8]==b'ftyp':return 'mov'
    if head.startswith(b'\x1aE\xdf\xa3'):return 'matroska'
    if head[:4]==b'RIFF' and head[8:12]==b'AVI ':return 'avi'
    raise ValueError('Use MP4, MOV, WebM or AVI presenter footage.')
def asset(key,role):
    p=media_path(key);m=meta_path(p)
    if not p.is_file() or not m.is_file():raise ValueError('Upload the '+role+' asset again.')
    try:data=json.loads(m.read_text('utf8'))
    except Exception as e:raise ValueError('Stored media metadata is unreadable.') from e
    if data.get('role')!=role:raise ValueError('Each asset must be uploaded in its correct slot.')
    return p,data
def number(value,lo,hi,name):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=float(value)<=hi:
        raise ValueError('Invalid '+name+'.')
    return float(value)
def stamp(x):return (f'{x:.3f}'.rstrip('0').rstrip('.') or '0')
def cue_text(value):
    if not isinstance(value,str):raise ValueError('Invalid subtitle cue.')
    text=' '.join(''.join(ch for ch in value if ch in '\t ' or ord(ch)>=32).split())
    if not text or len(text)>120:raise ValueError('Subtitle cues must be 1–120 characters.')
    return text
def validate(payload):
    if not isinstance(payload,dict):raise ValueError('Expected a render object.')
    if payload.get('consent') is not True:raise ValueError('Confirm consent for the people in this footage.')
    if type(payload.get('push')) is not bool:raise ValueError('Invalid push-in choice.')
    start=number(payload.get('start'),0,240,'trim start');end=number(payload.get('end'),start+.5,300,'trim end')
    main=end-start;endcard=number(payload.get('endcard'),1,10,'endcard duration');total=main+endcard
    if total>60:raise ValueError('Trim plus endcard must not exceed 60 seconds.')
    cs=number(payload.get('cutawayStart'),0,main,'cutaway start')
    cd=number(payload.get('cutawaySeconds'),.4,main,'cutaway duration')
    if cs+cd>main+.001:raise ValueError('The product cutaway must fit inside the presenter footage.')
    ids=payload.get('assets')
    if not isinstance(ids,dict):raise ValueError('Missing media assets.')
    media={};sourcemeta=None
    for role in _ROLES:
        path,meta=asset(ids.get(role),role);media[role]=ids[role]
        if role=='presenter':sourcemeta=meta
    if end>float(sourcemeta.get('duration',0))+.08:raise ValueError('Trim end exceeds the uploaded footage duration.')
    raw=payload.get('cues',[]);cues=[];last=0
    if not isinstance(raw,list) or len(raw)>40:raise ValueError('Use at most 40 subtitle cues.')
    for item in raw:
        if not isinstance(item,dict):raise ValueError('Invalid subtitle cue.')
        s=number(item.get('start'),0,total,'subtitle start');e=number(item.get('end'),s+.2,total,'subtitle end')
        if s<last-.001:raise ValueError('Subtitle cues must not overlap.')
        cues.append({'start':s,'end':e,'text':cue_text(item.get('text'))});last=e
    return dict(start=start,end=end,main=main,endcard=endcard,total=total,cutawayStart=cs,
                cutawaySeconds=cd,push=payload['push'],assets=media,cues=cues)
def creationflags():
    return getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)
async def capture(cmd,cwd,timeout):
    proc=await asyncio.create_subprocess_exec(*cmd,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE,creationflags=creationflags())
    try:out,err=await asyncio.wait_for(proc.communicate(),timeout)
    except BaseException as e:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):proc.kill()
        await proc.communicate()
        if isinstance(e,(asyncio.TimeoutError,TimeoutError)):raise ValueError('Media inspection timed out.') from e
        raise
    if proc.returncode:raise ValueError('Unsupported or unreadable media.')
    return out
async def probe(path,image):
    exe=director.binary('ffprobe') or ensure_tool('ffprobe')
    if not exe:raise ValueError('Install FFmpeg with ffprobe before using Presenter.')
    demux=demuxer(path,image)
    cmd=[exe,'-v','error','-protocol_whitelist','file','-f',demux,
         '-show_format','-show_streams','-of','json',str(path)]
    try:data=json.loads(await capture(cmd,path.parent,20))
    except json.JSONDecodeError as e:raise ValueError('Media inspection failed.') from e
    reported=data.get('format',{}).get('format_name','').split(',')
    if demux not in reported:raise ValueError('This media container is not supported.')
    streams=data.get('streams') if isinstance(data.get('streams'),list) else []
    videos=[s for s in streams if s.get('codec_type')=='video']
    if not videos:raise ValueError('No decodable image or video stream was found.')
    v=videos[0];codec=v.get('codec_name','')
    try:width=int(v.get('width',0));height=int(v.get('height',0))
    except (TypeError,ValueError):width=height=0
    if not 16<=width<=8000 or not 16<=height<=8000:raise ValueError('Unsupported media dimensions.')
    if image:
        if codec not in ('png','mjpeg'):raise ValueError('Use PNG or JPEG still images.')
        return {'width':width,'height':height,'duration':0,'codec':codec}
    audio=[s for s in streams if s.get('codec_type')=='audio']
    if codec not in _VCODECS:raise ValueError('Use common camera codecs such as H.264, HEVC, VP9 or ProRes.')
    if not audio or audio[0].get('codec_name') not in _ACODECS:raise ValueError('Presenter footage needs embedded audio for lip sync.')
    try:duration=float(data.get('format',{}).get('duration') or v.get('duration') or 0)
    except (TypeError,ValueError):duration=0
    if not math.isfinite(duration) or not .25<=duration<=300:raise ValueError('Use footage between 0.25 seconds and 5 minutes.')
    return {'width':width,'height':height,'duration':duration,'codec':codec}
async def process(cmd,folder,output,timeout):
    with (folder/'render.log').open('ab') as handle:
        proc=await asyncio.create_subprocess_exec(*cmd,cwd=folder,stdin=subprocess.DEVNULL,stdout=handle,
                                                  stderr=subprocess.STDOUT,creationflags=creationflags())
        try:code=await asyncio.wait_for(proc.wait(),timeout)
        except BaseException as e:
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):proc.kill()
                await proc.wait()
            if isinstance(e,(asyncio.TimeoutError,TimeoutError)):raise RuntimeError('FFmpeg timed out.') from e
            raise
    if code or not output.is_file() or not output.stat().st_size:
        raise RuntimeError('FFmpeg did not produce '+output.name+' (exit '+str(code)+').')
def input_args(path,demux,*opts):
    return ['-protocol_whitelist','file','-f',demux,*opts,'-i',str(path)]
def ffbase(exe):return [exe,'-nostdin','-hide_banner','-loglevel','error','-y']
def log(job,**fields):
    job.update(fields);dest=scratch()/job['id']/'job.json';tmp=dest.with_suffix('.new')
    tmp.write_text(json.dumps(job,ensure_ascii=False),'utf8');tmp.replace(dest)
def write_cues(folder,cues):
    filters=[]
    for i,c in enumerate(cues):
        name='cue-'+str(i)+'.txt'
        (folder/name).write_text('\n'.join(textwrap.wrap(c['text'],26)),'utf8')
        filters.append("drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':textfile="+name+
            ":expansion=none:fontsize=42:fontcolor=white:borderw=2:bordercolor=black@0.85:box=1:boxcolor=black@0.58:boxborderw=13:x=(w-text_w)/2:y=h*0.86-text_h:enable='between(t,"+
            stamp(c['start'])+','+stamp(c['end'])+")'")
    return ','.join(filters)
async def render(job):
    p=job['plan'];folder=scratch()/job['id'];exe=director.binary('ffmpeg') or ensure_tool('ffmpeg')
    if not exe:raise ValueError('Install FFmpeg before rendering.')
    source,_=asset(p['assets']['presenter'],'presenter');cut,_=asset(p['assets']['cutaway'],'cutaway');card,_=asset(p['assets']['endcard'],'endcard')
    info=await probe(source,False);await probe(cut,True);await probe(card,True)
    if p['end']>info['duration']+.08:raise ValueError('Trim end exceeds the uploaded footage duration.')
    ff=ffbase(exe);main=p['main'];total=p['total'];endcard=p['endcard']
    frames=max(1,round(main*24))
    vf='fps=24,setpts=PTS-STARTPTS,scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,setsar=1'
    if p['push']:
        vf+=",zoompan=z='1+0.045*on/"+str(frames)+"':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=24"
    vf+=',format=yuv420p'
    af='loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,atrim=duration='+stamp(main)+',asetpts=PTS-STARTPTS'
    cmd=ff+input_args(source,demuxer(source,False),'-ss',stamp(p['start']),'-t',stamp(main))+[
        '-map','0:v:0','-map','0:a:0','-vf',vf,'-af',af,'-t',stamp(main),'-avoid_negative_ts','make_zero',
        '-c:v','libx264','-preset','fast','-crf','12','-pix_fmt','yuv420p','-c:a','aac','-b:a','256k','base.mp4']
    log(job,stage='Trimming and normalizing presenter audio',progress=12)
    await process(cmd,folder,folder/'base.mp4',420)
    scale='scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,setsar=1,fps=24,format=yuv420p'
    ce=p['cutawayStart']+p['cutawaySeconds'];subs=write_cues(folder,p['cues']);fade=max(0,total-.5)
    parts=['[1:v]'+scale+'[p]','[2:v]'+scale+',trim=duration='+stamp(endcard)+',setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.35[e]',
        "[0:v][p]overlay=x=0:y=0:eof_action=pass:enable='between(t,"+stamp(p['cutawayStart'])+','+stamp(ce)+
        ")',fps=24,format=yuv420p,setsar=1,fade=t=out:st="+stamp(max(0,main-.35))+':d=0.35,settb=AVTB[m]',
        '[e]settb=AVTB[ev]','[m][ev]concat=n=2:v=1:a=0[j]',
        '[j]'+(subs+',' if subs else '')+'format=yuv420p[vout]',
        '[0:a]aresample=48000,apad=whole_dur='+stamp(total)+',atrim=duration='+stamp(total)+
        ',afade=t=out:st='+stamp(fade)+':d=0.5[aout]']
    cmd=ff+input_args('base.mp4','mov')+input_args(cut,'image2','-loop','1','-framerate','24','-t',stamp(main))+input_args(
        card,'image2','-loop','1','-framerate','24','-t',stamp(endcard))+[
        '-filter_complex',';'.join(parts),'-map','[vout]','-map','[aout]','-t',stamp(total),
        '-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-r','24','-color_primaries','bt709',
        '-color_trc','bt709','-colorspace','bt709','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart','presenter.mp4']
    log(job,stage='Compositing cutaway, subtitles and branded endcard',progress=58)
    await process(cmd,folder,folder/'presenter.mp4',600)
    log(job,video='/api/presenter/video/'+job['id'],progress=96)
def clean_job(folder,ok):
    for pattern in ('base.mp4','cue-*.txt'):
        for p in folder.glob(pattern):p.unlink(missing_ok=True)
    if not ok:(folder/'presenter.mp4').unlink(missing_ok=True)
async def run(job):
    folder=scratch()/job['id'];ok=False
    try:
        async with _queue:
            log(job,state='running');await render(job);log(job,state='done',stage='Ready',progress=100);ok=True
    except asyncio.CancelledError:
        log(job,state='cancelled',stage='Stopped');raise
    except Exception as e:
        log(job,state='failed',error=(str(e) or type(e).__name__)[:600],stage='Unable to finish')
    finally:
        clean_job(folder,ok);_running.pop(job['id'],None)
async def shutdown():
    tasks=[pair[1] for pair in _running.values()]
    for task in tasks:task.cancel()
    await asyncio.gather(*tasks,return_exceptions=True)
def sweep():
    now=time.time()
    for p in scratch().iterdir():
        if p.is_file() and p.name.endswith(('.media','.media.json')) and now-p.stat().st_mtime>86400:
            p.unlink(missing_ok=True)
@router.get('')
async def status():
    sweep();jobs=[]
    for path in sorted(scratch().glob('*/job.json'),key=lambda f:f.stat().st_mtime,reverse=True)[:20]:
        try:item=json.loads(path.read_text('utf8'))
        except Exception:continue
        if item.get('state') in ('queued','running') and item.get('id') not in _running:item['state']='failed';item['error']='Interrupted.'
        jobs.append(item)
    return {'ffmpeg':bool(director.binary('ffmpeg')),'ffprobe':bool(director.binary('ffprobe')),'jobs':jobs}
@router.post('/media/{kind}')
async def upload(kind:str,file:UploadFile=File(...)):
    if kind not in _ROLES:raise HTTPException(404,'Unknown media slot.')
    sweep();image=kind!='presenter';key=uuid.uuid4().hex;target=media_path(key);limit=20_000_000 if image else 500_000_000
    try:
        with target.open('xb') as out:
            while chunk:=await file.read(1024*1024):
                if out.tell()+len(chunk)>limit:raise HTTPException(413,'Media exceeds the local size limit.')
                out.write(chunk)
        if target.stat().st_size<12:raise HTTPException(400,'The uploaded file is empty or truncated.')
        with target.open('rb') as handle:head=handle.read(16)
        video=(head[4:8]==b'ftyp' or head.startswith(b'\x1aE\xdf\xa3') or head[:4]==b'RIFF' and head[8:12]==b'AVI ')
        if image and not (head.startswith(b'\x89PNG\r\n\x1a\n') or head.startswith(b'\xff\xd8\xff')):
            raise HTTPException(400,'Use PNG or JPEG still images.')
        if not image and not video:raise HTTPException(400,'Use MP4, MOV, WebM or AVI presenter footage.')
        try:info=await probe(target,image)
        except ValueError as e:raise HTTPException(400,str(e)) from e
        info.update(role=kind,created=time.time(),size=target.stat().st_size)
        meta_path(target).write_text(json.dumps(info),'utf8')
        return {'id':key,'kind':kind,'width':info['width'],'height':info['height'],'duration':info['duration']}
    except BaseException:
        target.unlink(missing_ok=True);meta_path(target).unlink(missing_ok=True);raise
@router.post('')
async def command(request:Request):
    try:length=int(request.headers.get('content-length','0') or 0)
    except ValueError:length=0
    if length>200_000:raise HTTPException(413,'Render request is too large.')
    try:payload=await request.json()
    except Exception:raise HTTPException(400,'Expected JSON.')
    if not isinstance(payload,dict):raise HTTPException(400,'Expected an object.')
    if payload.get('action')=='cancel':
        pair=_running.get(str(payload.get('id')))
        if not pair:raise HTTPException(404,'Job no longer running.')
        job,task=pair;job['state']='cancelled';task.cancel();await asyncio.gather(task,return_exceptions=True)
        _running.pop(job['id'],None);log(job,state='cancelled',stage='Stopped');return job
    if payload.get('action')!='render':raise HTTPException(400,'Unknown action.')
    if len(_running)>=4:raise HTTPException(409,'Presenter queue is full.')
    try:plan=validate(payload)
    except ValueError as e:raise HTTPException(400,str(e)) from e
    key=uuid.uuid4().hex;folder=scratch()/key;folder.mkdir()
    job=dict(id=key,state='queued',stage='Waiting',progress=0,error='',plan=plan,video='',created=time.time())
    log(job);_running[key]=(job,asyncio.create_task(run(job)));return job
@router.get('/job/{key}')
async def get_job(key:str):
    if not _ID.fullmatch(key):raise HTTPException(404)
    path=scratch()/key/'job.json'
    if not path.is_file():raise HTTPException(404)
    return json.loads(path.read_text('utf8'))
@router.get('/video/{key}')
async def video(key:str):
    if not _ID.fullmatch(key):raise HTTPException(404)
    path=scratch()/key/'presenter.mp4'
    if not path.is_file():raise HTTPException(404)
    return FileResponse(path,media_type='video/mp4')
