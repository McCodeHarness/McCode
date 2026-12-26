// Invoked by the native desktop toolbar. No polling or remote PID endpoint.
(()=>{
 let inFlight=false;
 window.mcIdentifyPID=async (text,mode='')=>{
  if(!text){toast('That window changed. Select its current PID badge again.');return}
  if(inFlight||!cfg||!$('#profile').value||kaggleBusy||busy&&!chatId){
   toast('The chat is not ready. Click the PID badge again when ready.');return
  }
  inFlight=true;
  const modes=['#persistLoop','#goalLoop','#h2Toggle'].map(q=>[$(q),$(q).checked]);
  for(const [el] of modes)el.checked=false;
  const p=$('#prompt'),old=p.value,images=pendingImages,key=draftKey(),id=chatId;
  const start=p.selectionStart,end=p.selectionEnd,readOnly=p.readOnly;
  try{
   p.readOnly=true;
   p.value=text;pendingImages=[];resizeComposer();
   if(busy)await submitFollowup('steer');
   else await send(mode);
   if(p.value===text)toast('Window reference was not sent. Check the current chat and retry.');
   return p.value!==text;
  }catch(e){toast(e.message);return false}
  finally{
   for(const [el,on] of modes)el.checked=on;
   p.readOnly=readOnly;
   inFlight=false;
   const unchanged=id===chatId||!id&&draftKey()!==key&&!p.value;
   if(unchanged&&(!p.value||p.value===text)){
    p.value=old;p.setSelectionRange(start,end);
    if(old)localStorage.setItem(draftKey(),old);
    pendingImages=[...images,...pendingImages];renderPendingImages();resizeComposer();
   }else if(old)localStorage.setItem(key,old);
  }
 };
})();
(()=>{
 const persist=document.querySelector('#persistLoop'),goal=document.querySelector('#goalLoop'),trial=document.querySelector('#h2Toggle');
 persist.addEventListener('change',()=>{
  if(persist.checked){
   goal.checked=false;
   if(trial.checked){trial.checked=false;trial.dispatchEvent(new Event('change',{bubbles:true}))}
  }
 });
 for(const el of [trial,goal])el.addEventListener('change',()=>{if(el.checked)persist.checked=false});
})();


(()=> {
 let sid=null,es=null,epoch=0,dictation=[],notice='',point=null,lastRun='',mode='',sending=false;
 async function end(){
  ++epoch;es?.close();es=null;
  const current=sid;sid=null;
  if(current)try{await api('/speech/stop/'+current,{})}catch{}
 }
 async function listen(on){
  if(!on)return end();
  if(speechSession||recorder?.state==='recording'){notice='Finish chat dictation before starting PC Assist voice.';return}
  await end();
  const ticket=epoch;
  try{
   const r=await api('/speech/start',{});
   if(ticket!==epoch){await api('/speech/stop/'+r.id,{});return}
   sid=r.id;es=new EventSource('/api/speech/events/'+sid);
   es.onmessage=ev=>{
    if(ticket!==epoch)return;
    const e=JSON.parse(ev.data);
    if(e.type==='text')dictation.push(e.text);
    if(e.type==='error'||e.type==='done'){notice=e.message||'Dictation ended';end()}
   };
   es.onerror=()=>{notice='Dictation connection ended';end()};
  }catch(e){notice=e.message;end()}
 }
 function statusView(){
  const state={ready:!!cfg&&!sending,busy,canStop:!!(busy&&runId),model:$('#profile').selectedOptions[0]?.textContent||'',
    status:$('#status span')?.textContent||'',chat:$('#title')?.textContent||'New chat',
    reply:[...document.querySelectorAll('article.message.assistant .body')].at(-1)?.innerText.slice(-2400)||'',
    voice:!!sid,dictation:dictation.splice(0),notice,point};
  notice='';point=null;return JSON.stringify(state)
 }
 window.mcAssist={
  state:statusView,listen,
  point(x,y){point={x,y}},
  stop(){end();if(busy&&runId)$('#stop').click()},
  async send(text,requested){
   if(sending)return;
   if(busy&&(lastRun!==runId||mode!==requested)){notice='A different task is running. Finish it or use its own chat controls.';return}
   if(!text.trim()||!['guide','act'].includes(requested))return;
   sending=true;
   try{
    const sent=await window.mcIdentifyPID('PC Assist · '+(requested==='guide'?'Guide me':'Do it')+' · Windows computer use\n'+text,requested);
    if(sent){lastRun=runId;mode=requested;notice=busy?'Request accepted':'Sent'}
    else notice='Request not sent. Check the active chat and model.';
   }catch(e){notice=e.message}finally{sending=false}
  }
 };
})();
