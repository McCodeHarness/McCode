(()=>{
 const desktop=new URLSearchParams(location.search).get('desktop')==='1';
 let timer=null,inFlight=false,initialized=false,lastInstruction=0,pending=null,phoneTimer=null,lastRunCheck=0;
 const revisions=new Map();
 const hasDraft=()=>Boolean($('#prompt')?.value.trim())||window.mcDictationActive===true;
 function showPhoneReceipt(){
  if(!desktop)return;
  clearTimeout(phoneTimer);
  const label='receiving instruction remotely from phone';
  phoneReceiptUntil=Date.now()+2000;
  status(label);
  phoneTimer=setTimeout(()=>{phoneReceiptUntil=0;status(lastNormalStatus)},2000);
 }
 function clearPending(){pending=null;$('#crossDeviceNotice')?.remove()}
 function showPending(chat){pending=chat;let node=$('#crossDeviceNotice');if(!node){node=el('div',undefined,'cross-device-notice');node.id='crossDeviceNotice';$('#status').insertAdjacentElement('afterend',node)}node.replaceChildren();node.append(el('span','Another device sent an instruction to '+(chat.title||'a chat')+'.'));const open=el('button','Open updated chat');open.onclick=()=>applyPending();node.append(open)}
 function safe(snapshot){return !busy&&chatId===snapshot.chatId&&(snapshot.allowDraft?$('#prompt').value===snapshot.draftValue:!hasDraft())}
 async function loadCandidate(chat,snapshot,notify=true){
  if(!safe(snapshot))return showPending(chat);
  try{
   const runs=await api('/runs');if(!safe(snapshot))return showPending(chat);
   const run=runs.find(item=>item.chat_id===chat.id);
   if(run){
    const detail=await api('/chats/'+chat.id);if(!safe(snapshot))return showPending(chat);
    saveDraft();chatId=chat.id;localStorage.setItem('mccode-chat',chatId);restoreDraft();$('#title').textContent=detail.title;$('#conversation').replaceChildren();partials.clear();pendingDeltas.clear();await renderHistory((detail.messages||[]).slice(0,run.history_count));renderQueue(detail.queue||{items:[]});await refreshChats();localStorage.setItem('mccode-run',JSON.stringify(run));connectRun(run);
   }else{
    const same=chatId===chat.id,conversation=$('#conversation'),wasBottom=atConversationBottom(),top=conversation.scrollTop;
    if(await loadChat(chat.id,true,()=>safe(snapshot))===false)return showPending(chat);
    if(same&&!wasBottom)conversation.scrollTop=top;
   }
   revisions.set(chat.id,chat.revision);clearPending();if(notify&&chat.instruction?.source==='phone')showPhoneReceipt();
  }catch(e){showPending(chat)}
 }
 async function applyPending(){if(!pending)return;if(busy)return toast('Finish or stop the current run before switching chats.');await loadCandidate(pending,{chatId,allowDraft:true,draftValue:$('#prompt').value})}
 async function poll(){
  if(inFlight)return;inFlight=true;
  try{
   const chats=await api('/chats');
   const instructions=chats.filter(c=>c.instruction).sort((a,b)=>a.instruction.revision-b.instruction.revision);
   if(!initialized){
    initialized=true;lastInstruction=Math.max(0,...instructions.map(c=>c.instruction.revision));
    for(const chat of chats)revisions.set(chat.id,chat.revision);
    // A reopened phone must catch up even when no new instruction arrives afterward.
    const latest=instructions.at(-1)||chats.find(c=>c.id===chatId);
    if(!desktop&&latest&&!busy&&!hasDraft()&&!chatSwitchRequest)await loadCandidate(latest,{chatId},false);
    return;
   }
   if(busy&&Date.now()-lastRunCheck>5000){
    lastRunCheck=Date.now();const runs=await api('/runs');
    if(busy&&!runs.some(r=>r.run_id===runId))finishDisconnectedRun();
   }
   const updates=instructions.filter(c=>c.instruction.revision>lastInstruction);
   for(const chat of updates){
    lastInstruction=Math.max(lastInstruction,chat.instruction.revision);
    if(chat.instruction.client_id===mcClientId){if(pending?.id===chat.id)clearPending();continue}
    // The current SSE stream already carries instructions and replies in this run.
    if(chat.id===chatId&&busy){if(chat.instruction.source==='phone')showPhoneReceipt();continue}
    if(busy||(!chatId&&chatSwitchRequest)||(hasDraft()&&chat.id!==chatId)){showPending(chat);continue}
    await loadCandidate(chat,{chatId,allowDraft:chat.id===chatId,draftValue:$('#prompt').value});
   }
   if(!updates.length&&pending&&!busy&&!hasDraft()&&(chatId||!chatSwitchRequest))await loadCandidate(pending,{chatId});
   const current=chats.find(c=>c.id===chatId);
   // Reply/tool completion can change history without another user instruction.
   if(current&&!busy&&revisions.get(current.id)!==current.revision){
    await loadCandidate(current,{chatId,allowDraft:true,draftValue:$('#prompt').value},false);
   }
  }catch(e){/* Retry after offline transitions. */}finally{inFlight=false}
 }
 function start(){if(timer)return;poll();timer=setInterval(poll,1000)}
 function stop(){clearInterval(timer);clearTimeout(phoneTimer);timer=null}
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
 window.mcCrossDeviceSync={poll,start,stop,clearPending,openPending:applyPending,invalidate:id=>revisions.delete(id)};
 if(window.mcWorkspaceReady)start();else window.addEventListener('mccode-ready',start,{once:true});
})();
