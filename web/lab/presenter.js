const $=id=>document.getElementById(id);
const assets={};let systemReady=false,active=false,job=null,timer=null,polling=false,localUrl=null,resultUrl=null,resultFor='';
async function api(url,options={}){
  options.headers=Object.assign({'X-McCode':'1'},options.headers||{});
  const r=await fetch(url,options);
  if(!r.ok){const raw=await r.text();let message=raw||('HTTP '+r.status);try{const data=JSON.parse(raw);message=data.detail||message}catch{}throw new Error(String(message))}
  return (r.headers.get('content-type')||'').includes('application/json')?r.json():r;
}
function say(id,text,bad){const n=$(id);n.textContent=text;n.classList.toggle('bad',!!bad);n.classList.toggle('ok',!bad)}
function number(id){const n=Number($(id).value);return Number.isFinite(n)?n:0}
function seconds(x){return x.toFixed(1)+' s'}
function parseCues(){
  const lines=$('cues').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean),out=[];
  if(lines.length>40)throw new Error('Use at most 40 subtitle cues.');
  lines.forEach((line,index)=>{
    const parts=line.split('|');if(parts.length<3)throw new Error('Subtitle line '+(index+1)+': use start | end | text.');
    const start=Number(parts[0].trim()),end=Number(parts[1].trim()),text=parts.slice(2).join('|').trim();
    if(!Number.isFinite(start)||!Number.isFinite(end)||start<0||end<=start+.19)throw new Error('Subtitle line '+(index+1)+' has invalid times.');
    if(!text||text.length>120)throw new Error('Subtitle line '+(index+1)+' must be 1–120 characters.');
    if(out.length&&start<out[out.length-1].end-.001)throw new Error('Subtitle cues must not overlap.');
    out.push({start,end,text});
  });return out;
}
function values(){return{start:number('start'),end:number('end'),cutawayStart:number('cutawayStart'),cutawaySeconds:number('cutawaySeconds'),endcard:number('endcard')}}
function update(){
  const v=values(),main=Math.max(0,v.end-v.start),total=main+Math.max(0,v.endcard),problems=[];
  try{const cues=parseCues();if(cues.some(c=>c.end>total+.001))problems.push('A subtitle cue extends beyond the export duration.')}catch(e){problems.push(e.message)}
  if(!systemReady)problems.push('Local FFmpeg and ffprobe are required.');
  if(!assets.presenter||!assets.cutaway||!assets.endcard)problems.push('Upload presenter footage, a product still and an endcard still.');
  if(!$('consent').checked)problems.push('Explicit consent is required.');
  if(!(v.end>=v.start+.5))problems.push('Trim end must be at least 0.5 seconds after trim start.');
  if(total>60)problems.push('Trim plus endcard must not exceed 60 seconds.');
  if(!(v.endcard>=1&&v.endcard<=10))problems.push('Endcard duration must be 1–10 seconds.');
  if(!(v.cutawaySeconds>=.4)||v.cutawayStart<0||v.cutawayStart+v.cutawaySeconds>main+.001)problems.push('The product cutaway must fit inside the trimmed presenter footage.');
  $('totalTime').textContent=seconds(total)+' / 60 s';
  say('hint',problems[0]||'Ready to export locally. Maximum duration: 60 seconds.',!!problems.length);
  $('renderBtn').disabled=active||!!problems.length;
}
async function upload(role,input){
  const file=input.files&&input.files[0];if(!file)return;
  const state=role+'State';say(state,'Uploading and inspecting '+file.name+'…');
  const body=new FormData();body.append('file',file,file.name||role);
  try{
    const data=await api('/api/presenter/media/'+role,{method:'POST',body});assets[role]=data.id;
    say(state,(role==='presenter'?'Presenter footage':'Still image')+' ready · '+data.width+' × '+data.height+(data.duration?' · '+seconds(data.duration):''));
    if(role==='presenter'){
      if(localUrl)URL.revokeObjectURL(localUrl);localUrl=URL.createObjectURL(file);
      $('preview').src=localUrl;$('empty').hidden=true;$('mediaInfo').textContent=file.name+' · local preview';
    }
  }catch(e){delete assets[role];say(state,e.message,true)}
  update();
}
function showJob(j){
  $('runPanel').hidden=false;$('jobState').textContent=j.state;$('jobState').className='pill '+j.state;
  $('bar').style.width=Math.max(0,Math.min(100,j.progress||0))+'%';
  $('jobDetail').textContent=(j.stage||'Working')+(j.error?'\n'+j.error:'');
  $('cancelBtn').hidden=!['queued','running'].includes(j.state);$('downloadBtn').disabled=j.state!=='done';
}
async function loadResult(id){
  if(resultUrl&&resultFor===id)return;
  const response=await api('/api/presenter/video/'+id),blob=await response.blob();
  if(!blob.size)throw new Error('The exported file is empty.');
  if(resultUrl)URL.revokeObjectURL(resultUrl);resultUrl=URL.createObjectURL(blob);resultFor=id;
  $('preview').src=resultUrl;$('empty').hidden=true;$('mediaInfo').textContent='Exported 1080 × 1920 · 24 fps MP4';
}
async function poll(){
  if(!job||polling)return;polling=true;
  try{
    const j=await api('/api/presenter/job/'+job.id);job=j;showJob(j);
    if(['done','failed','cancelled'].includes(j.state)){
      clearInterval(timer);timer=null;active=false;update();
      if(j.state==='done')await loadResult(j.id);
    }
  }catch(e){$('jobDetail').textContent=e.message}
  finally{polling=false}
}
async function startRender(){
  let cues;try{cues=parseCues()}catch(e){say('hint',e.message,true);return}
  const v=values(),payload={action:'render',consent:$('consent').checked,push:$('push').checked,start:v.start,end:v.end,endcard:v.endcard,
    cutawayStart:v.cutawayStart,cutawaySeconds:v.cutawaySeconds,assets:{presenter:assets.presenter,cutaway:assets.cutaway,endcard:assets.endcard},cues};
  try{
    active=true;update();job=await api('/api/presenter',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    showJob(job);if(timer)clearInterval(timer);timer=setInterval(poll,1000);poll();
  }catch(e){active=false;update();say('hint',e.message,true)}
}
async function cancelRender(){
  if(!job)return;$('cancelBtn').disabled=true;
  try{const j=await api('/api/presenter',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'cancel',id:job.id})});job=j;showJob(j)}
  catch(e){$('jobDetail').textContent=e.message}
  clearInterval(timer);timer=null;active=false;update();
}
async function downloadResult(){
  try{
    if(job&&(!resultUrl||resultFor!==job.id))await loadResult(job.id);
    if(!resultUrl)throw new Error('No completed export is available.');
    const a=document.createElement('a');a.href=resultUrl;a.download='mccode-presenter-1080x1920.mp4';document.body.append(a);a.click();a.remove();
  }catch(e){$('jobDetail').textContent=e.message}
}
for(const role of ['presenter','cutaway','endcard'])$(role+'File').addEventListener('change',event=>upload(role,event.target));
for(const node of document.querySelectorAll('input,textarea'))node.addEventListener('input',update);
$('renderBtn').addEventListener('click',startRender);$('cancelBtn').addEventListener('click',cancelRender);$('downloadBtn').addEventListener('click',downloadResult);
$('back').addEventListener('click',()=>parent.postMessage('mc-close-director',location.origin));
$('preview').addEventListener('timeupdate',()=>{const t=$('preview').currentTime||0;$('clock').textContent=String(Math.floor(t/60)).padStart(2,'0')+':'+(t%60).toFixed(1).padStart(4,'0')});
$('preview').addEventListener('loadedmetadata',()=>{if(Number.isFinite($('preview').duration)&&!active){$('end').value=Math.min(57,Math.max(.5,$('preview').duration)).toFixed(1);update()}});
(async()=>{try{const s=await api('/api/presenter');systemReady=!!(s.ffmpeg&&s.ffprobe);$('systemState').textContent=systemReady?'Local FFmpeg ready':'FFmpeg not found';$('systemState').className='pill '+(systemReady?'ready':'error')}catch(e){$('systemState').textContent=e.message;$('systemState').className='pill error'}update()})();
window.addEventListener('beforeunload',()=>{if(localUrl)URL.revokeObjectURL(localUrl);if(resultUrl)URL.revokeObjectURL(resultUrl)});
