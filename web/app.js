// Qt WebEngine drops repaints of top-layer <dialog> elements until the mouse
// generates frames — render modals as ordinary fixed elements instead. Every
// showModal()/close() call site keeps working unchanged.
(function(){
  if(!window.HTMLDialogElement)return;
  HTMLDialogElement.prototype.showModal=function(){
    if(this.open)return;
    if(!this._mcBackdrop){const bd=document.createElement('div');bd.className='mc-backdrop';this._mcBackdrop=bd}
    this.classList.add('mc-dialog-layer');
    document.body.append(this._mcBackdrop,this);
    this.setAttribute('open','');
  };
  HTMLDialogElement.prototype.show=function(){this.setAttribute('open','')};
  HTMLDialogElement.prototype.close=function(returnValue){
    if(returnValue!==undefined)this.returnValue=returnValue;
    if(!this.open)return;
    this.removeAttribute('open');
    this.classList.remove('mc-dialog-layer');
    if(this._mcBackdrop){this._mcBackdrop.remove();this._mcBackdrop=null}
    this.dispatchEvent(new Event('close'));
  };
  document.addEventListener('keydown',e=>{
    if(e.key!=='Escape')return;
    const d=[...document.querySelectorAll('dialog[open]')].pop();
    if(d&&d.dispatchEvent(new Event('cancel',{cancelable:true})))d.close();
  },true);
})();
if(new URLSearchParams(location.search).get('desktop')==='1')document.getElementById('botsBtn').hidden=true;
const $=s=>document.querySelector(s);let cfg,chatId=null,runId=null,source=null,busy=false,recorder=null,recognition=null,chatSwitchRequest=0,pendingImages=[],chatWorkspacePath='',chatWorkspaceConfirmed=true,teamChatActive=false,teamChatArmed=false,teamManager=null;
const mcClientId=crypto.randomUUID();const appBootChatGeneration=chatSwitchRequest;
async function api(url,data){const headers={'X-McCode-Client':mcClientId};const r=await fetch('/api'+url,data===undefined?{headers}:{method:'POST',headers:{...headers,'Content-Type':'application/json','X-McCode':'1'},body:JSON.stringify(data)});if(!r.ok){let detail=await r.text();try{detail=JSON.parse(detail).detail??detail}catch{}const message=typeof detail==='string'?detail:(detail?.message||JSON.stringify(detail));const error=Error(message);error.status=r.status;error.detail=detail;throw error}return r.json()}
function el(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function teamModeActive(){return !!(teamChatActive||teamChatArmed)}
function teamManagerName(){return String(teamManager?.name||teamManager?.manager||'').trim()}
function ensureTeamModeBadge(){let badge=$('#teamModeBadge');if(!badge){badge=el('span','','badge team-mode-badge');badge.id='teamModeBadge';badge.setAttribute('role','status')}const statusText=$('#status')?.querySelector('span:not(.team-mode-badge)');if(statusText)statusText.after(badge);else if(!badge.isConnected){const thread=$('#threadBadge');if(thread)thread.after(badge);else $('#title')?.after(badge)}return badge}
function renderTeamMode(){const badge=ensureTeamModeBadge(),active=teamChatActive,armed=teamChatArmed&&!active,visible=active||armed,manager=teamManagerName();badge.hidden=!visible;if(!visible){badge.textContent='';badge.removeAttribute('title');badge.removeAttribute('aria-label')}else{const mode=active?'Team chat':'Team chat armed',text=mode+(manager?' · '+manager:'');badge.textContent=text;badge.title=active?'This conversation is led by the designated roster manager.':'The next message starts a new manager-led team chat.';badge.setAttribute('aria-label',text+'. '+badge.title)}const prompt=$('#prompt');if(prompt){prompt.setAttribute('aria-label',visible?'Message the manager-led team':'Message McCode²');prompt.placeholder=visible?'Ask the manager-led team to build, fix, explore, or automate…':'Ask McCode² to build, fix, explore, or automate…'}}
function setTeamMode(active,{armed=false,manager=null}={}){teamChatActive=!!active&&!armed;teamChatArmed=!!armed;teamManager=manager||null;renderTeamMode()}
function clearTeamMode(){teamChatActive=false;teamChatArmed=false;teamManager=null;renderTeamMode()}
window.mcArmTeamChat=async({manager}={})=>{if(busy)throw new Error('Stop the current run before starting a team chat.');if(chatId)$('#newChat').click();if(chatId)throw new Error('Could not start a new team chat while the current conversation is open.');$('#workbench')?.close();setTeamMode(false,{armed:true,manager});const name=teamManagerName();status('Team chat armed'+(name?' with '+name:'')+' — send the first message to activate the manager');$('#prompt')?.focus()};
const CHAT_WORKSPACE_KEY='mccode-chat-workspaces-v1';
function chatWorkspaceMap(){try{const value=JSON.parse(localStorage.getItem(CHAT_WORKSPACE_KEY)||'{}');return value&&typeof value==='object'&&!Array.isArray(value)?value:{}}catch{return {}}}
function chatWorkspaceFor(chat){if(typeof chat==='string')chat={id:chat};if(chat?.workspace)return String(chat.workspace);const record=chatWorkspaceMap()[chat?.id];return typeof record==='string'?record:String(record?.path||'')}
function rememberChatWorkspace(id,path=cfg?.workspace){if(!id||!path)return;const map=chatWorkspaceMap();map[id]={path:String(path),updated:Date.now()};const keep=Object.entries(map).sort((a,b)=>(Number(b[1]?.updated)||0)-(Number(a[1]?.updated)||0)).slice(0,1000);try{localStorage.setItem(CHAT_WORKSPACE_KEY,JSON.stringify(Object.fromEntries(keep)))}catch{}}
function sameWorkspacePath(a,b){const normalize=value=>String(value||'').replace(/[\\/]+$/,'').replace(/\\/g,'/').toLocaleLowerCase();return !!normalize(a)&&normalize(a)===normalize(b)}
function updateWorkspaceSummary(path){const node=$('#workspaceSummary'),value=String(path||'').trim(),label=value.split(/[\\/]+/).filter(Boolean).pop()||'Choose a folder';if(node){node.textContent=label;node.title=value}}
function syncChatWorkspaceNotice(){const notice=$('#chatWorkspaceNotice');if(!notice)return;const target=chatWorkspacePath,current=cfg?.workspace||$('#workspace')?.textContent||'';const differs=!!target&&!sameWorkspacePath(target,current);chatWorkspaceConfirmed=!differs;notice.hidden=!differs;if(differs)$('#chatWorkspaceMessage').textContent='This conversation was last used in '+target+'. Switch to that folder before sending, or explicitly keep the selected project for this chat.'}
async function verifyChatWorkspace(){if(!chatWorkspacePath)return true;let latest;try{latest=await api('/config')}catch(error){toast('Could not verify the selected project before sending: '+error.message);return false}if(!sameWorkspacePath(latest.workspace,cfg?.workspace)){cfg={...cfg,workspace:latest.workspace};$('#workspace').textContent=latest.workspace;updateWorkspaceSummary(latest.workspace)}syncChatWorkspaceNotice();if(!chatWorkspaceConfirmed){toast('Resolve this chat’s project folder before sending.');return false}return true}
window.mcChatWorkspaceFor=chatWorkspaceFor;
async function selectProjectFolder(path, id = chatId) {
  const result = await api('/workspace/select', {workspace: path, chat_id: id});
  if (id && id === chatId) {
    chatWorkspacePath = result.workspace;
    rememberChatWorkspace(id, result.workspace);
  }
  await refreshConfig();
  if (id) await refreshChats();
  return result.workspace;
}
$('#chatWorkspaceSwitch')?.addEventListener('click', async event => {
  const button = event.currentTarget;
  if (button.disabled || !chatWorkspacePath) return;
  button.disabled = true;
  try {
    const path = await selectProjectFolder(chatWorkspacePath, null);
    toast('Project switched to ' + path);
  } catch (error) { toast('Could not switch projects: ' + error.message); }
  finally { button.disabled = false; }
});
$('#chatWorkspaceUseCurrent')?.addEventListener('click', async event => {
  const button = event.currentTarget;
  if (button.disabled || !cfg?.workspace) return;
  button.disabled = true;
  try {
    const path = await selectProjectFolder(cfg.workspace);
    toast('This chat will continue in ' + path);
  } catch (error) { toast('Could not select this project: ' + error.message); }
  finally { button.disabled = false; }
});
function toast(s){$('#toast').textContent=s;$('#toast').style.display='block';setTimeout(()=>$('#toast').style.display='none',4500)}
let lastRunpodStatus=null;
function selectedProfileUsesRunpod(){const profile=cfg?.profiles?.find(p=>p.id===$('#profile')?.value);if(!profile)return false;const provider=cfg?.providers?.find(p=>p.id===profile.provider);return /runpod|proxy\.runpod\.net/i.test([profile.provider,provider?.name,provider?.base_url].filter(Boolean).join(' '))}
function renderRunpodComposerGate(){const gate=$('#runpodComposerGate'),sendButton=$('#send');if(!gate||!sendButton)return;const selected=selectedProfileUsesRunpod();if(!selected){gate.hidden=true;if(!busy)sendButton.disabled=false;return}let blocked=true,title='Checking RunPod status',detail='McCode will verify the server before sending. Your draft stays in the composer.',actionText='View server status',action='view';const s=lastRunpodStatus;if(s?.ready){blocked=false;gate.hidden=true}else{gate.hidden=false;if(s?.unavailable){title='RunPod status could not be confirmed';detail='Sending is paused until McCode can verify the server is ready.';actionText='Check status'}else if(!s){title='Checking RunPod status';detail='Sending will stay paused until McCode confirms the model API is ready.'}else if(!s.configured){title='RunPod needs setup';detail='Open RunPod controls to finish the API and cost settings before sending.';actionText='Open RunPod setup'}else if(s.replacement_pending&&!s.pod_found_id){title='Verifying pending Pod placement';detail='RunPod has not confirmed the server identity yet. Sending remains paused.'}else if(s.session){title=s.stop_pending?'RunPod server is stopping':'RunPod server is starting';detail=(s.phase&&s.phase!=='Idle'?s.phase+' · ':'')+'Your draft is safe. Sending unlocks when the model API reports ready.'}else if(s.remote_status==='EXITED'){title='RunPod server is stopped';detail='Your draft stays here. Start the server when you’re ready to use this model.';actionText='Start server';action='start'}else{title='RunPod readiness is unknown';detail='McCode is checking the server. Sending is paused until its state is confirmed.'} }gate.dataset.state=s?.ready?'ready':s?.session?'starting':s?.remote_status==='EXITED'?'stopped':'checking';$('#runpodComposerTitle').textContent=title;$('#runpodComposerDetail').textContent=detail;const button=$('#runpodComposerAction');button.textContent=actionText;button.disabled=busy;button.onclick=()=>{if(action==='start')document.querySelector('#runpodPower')?.click();else if(s?.unavailable)document.querySelector('#rpNoticeCheck')?.click();else document.querySelector('#runpodBtn')?.click()};if(!busy)sendButton.disabled=blocked}
async function ensureRunpodReadyForRequest(){if(!selectedProfileUsesRunpod())return true;try{lastRunpodStatus=await api('/runpod')}catch(error){lastRunpodStatus={unavailable:true};renderRunpodComposerGate();toast('RunPod status could not be confirmed. McCode did not send the request.');return false}renderRunpodComposerGate();if(lastRunpodStatus?.ready)return true;toast(lastRunpodStatus?.remote_status==='EXITED'&&!lastRunpodStatus?.session?'RunPod is stopped. Start the server before sending; your draft is safe.':'RunPod is not ready yet. McCode did not send the request.');return false}
document.addEventListener('mccode:runpod-status',event=>{lastRunpodStatus=event.detail;renderRunpodComposerGate()});document.addEventListener('mccode:config-loaded',renderRunpodComposerGate);
const LAB_NOTE = 'Tools execute directly · Context is stored locally';
function errorNotice(e, raw){
 const match=/(?:HTTP|API)\s*(\d{3})\b/i.exec(raw)||/\b(401|403|404|408|429|500|502|503|504|524)\b/.exec(raw);
 const code=Number(e.status||e.status_code||(match&&match[1])||0),text=raw.toLowerCase();
 if(e.type==='fallback')return 'McCode switched to another model profile.';
 if([408,504,524].includes(code)||/timed? ?out|timeout|deadline exceeded/.test(text))return 'Model request timed out'+(code?' (HTTP '+code+')':'')+'.';
 if(code===429||/rate.?limit|too many requests/.test(text))return 'Model provider rate limited the request'+(code?' (HTTP '+code+')':'')+'.';
 if(code===401||code===403||/unauthorized|invalid api key|forbidden/.test(text))return 'Model provider rejected access'+(code?' (HTTP '+code+')':'')+'.';
 if(code===404)return 'Model or API endpoint was not found (HTTP 404).';
 if(code===502||code===503)return 'Model provider is temporarily unavailable (HTTP '+code+').';
 return 'The model request failed'+(code?' (HTTP '+code+')':'')+'.';
}
function providerHtmlError(raw){
 if(!/<(?:!doctype\s+html|html|head|body)\b/i.test(raw))return null;
 const doc=new DOMParser().parseFromString(raw,'text/html'),title=(doc.title||'').trim(),codeMatch=/(?:\b|\|)(524|522|521|520|502|503|504)\b/.exec(title+' '+raw.slice(0,1800));
 const code=codeMatch?.[1]||'',stamp=(raw.match(/\b20\d\d-\d\d-\d\d\s+\d\d:\d\d:\d\d\s+UTC\b/)||[])[0]||'';
 const service=title.split('|')[0].trim()||'Model provider',displayService=/runpod/i.test(service)?'RunPod gateway':service;
 return {summary:code==='524'?`${displayService} timed out before the model API responded (HTTP 524).`:`${displayService} returned an HTML error page${code?' (HTTP '+code+')':''}.`,explanation:code==='524'?'The gateway stopped waiting for the upstream server. The response is preserved below for diagnosis.':'The response is shown as readable text below and is not executed as application markup.',stamp};
}
function setLabNote(err){
 const n=document.getElementById('labNote');if(!n)return;
 if(!err){n.classList.remove('error');n.removeAttribute('role');n.removeAttribute('aria-live');n.textContent=LAB_NOTE;n.title='Model lab status';return}
 n.classList.add('error');n.setAttribute('role','alert');n.setAttribute('aria-live','assertive');n.title=err.full;n.replaceChildren();
 const message=el('span',err.text,'lab-note-message'),actions=el('span',undefined,'lab-note-actions');
 const details=el('button','View details','lab-note-action');details.type='button';details.onclick=()=>{const panel=$('#errorHistory');if(panel){panel.open=true;err.card?.scrollIntoView({behavior:'smooth',block:'center'})}};
 const retry=el('button','Retry last request','lab-note-action');retry.type='button';retry.title='Start a new run with the most recent unanswered request';retry.onclick=retryLastRequest;
 const onReset=el('button','⏳ On reset','lab-note-action');onReset.type='button';onReset.title='Queue the last request to run automatically when the model\'s limits reset';onReset.onclick=async()=>{try{const last=await lastRequestText();if(!last)return toast('No saved request to schedule.');await schedulePromptWhenReset(last)}catch(e){toast(e.message)}};
 const change=el('button','Choose model','lab-note-action primary');change.type='button';change.onclick=()=>$('#profileSwitch')?.click();
 const copy=el('button','Copy','lab-note-action');copy.type='button';copy.onclick=async()=>{try{await navigator.clipboard.writeText(err.full);copy.textContent='Copied';setTimeout(()=>copy.textContent='Copy',1400)}catch{toast('Could not copy error details')}};
 const dismiss=el('button','×','lab-note-action dismiss');dismiss.type='button';dismiss.title='Dismiss this bar; the error remains in chat history';dismiss.setAttribute('aria-label',dismiss.title);dismiss.onclick=()=>setLabNote(null);
 actions.append(details,retry,onReset,change,copy,dismiss);n.append(message,actions);
}
let retryInProgress=false;
async function retryLastRequest(){if(isKaggleSelected())return toast("Send a fresh message to Kaggle from the composer.");if(retryInProgress)return;if(busy)return toast('Wait for the current run to finish before retrying.');if(!chatId)return toast('Open the conversation containing the failed request first.');const buildApproval=await workspaceTaskApproval();if(buildApproval===null)return;if(!(await ensureRunpodReadyForRequest()))return;if(chatWorkspacePath&&!(await verifyChatWorkspace()))return;retryInProgress=true;try{const chat=await api('/chats/'+chatId),messages=Array.isArray(chat.messages)?chat.messages:[];let index=-1;for(let i=messages.length-1;i>=0;i--)if(messages[i]?.role==='user'){index=i;break}if(index<0)return toast('This conversation has no request to retry.');if(messages.slice(index+1).some(message=>message?.role==='assistant'&&message.content))return toast('This request already has a response. Retry is available only for an unanswered request.');const user=messages[index],parts=Array.isArray(user.content)?user.content:[],texts=Array.isArray(user.content)?parts.filter(part=>part?.type==='text').map(part=>String(part.text||'')):[],labels=texts.filter(text=>/^Attached image:\s*/i.test(text)),text=(Array.isArray(user.content)?texts.filter(value=>!/^Attached image:\s*/i.test(value)).join('\n'):String(user.content||'')).trim(),images=[];for(const part of parts.filter(part=>part?.type==='image_url')){const url=part.image_url?.url||part.image_url;if(typeof url!=='string'||!/^data:image\/(?:png|jpeg|webp|gif);base64,/i.test(url))return toast('A saved image is unavailable for retry. Add it again and resend the request.');images.push({name:(labels[images.length]||'Attached image: retry-image-'+(images.length+1)).replace(/^Attached image:\s*/i,'').trim(),data_url:url})}if(!text&&!images.length)return toast('The saved request is empty and cannot be retried.');const retryText=text||('Please inspect the attached image'+(images.length===1?'':'s')+' and help me with it.');const content=[{type:'text',text:retryText},...images.flatMap(image=>[{type:'text',text:'Attached image: '+image.name},{type:'image_url',image_url:{url:image.data_url}}])];running(true);status('Retrying last request…');const result=await api('/run',{harness2:$('#h2Toggle').checked,evidence_capsule:!!document.getElementById('evidenceCapsule')?.checked,chat_id:chatId,message:retryText,images,profile:$('#profile').value,goal:false,allow_build_output:buildApproval,team:teamModeActive()});chatId=result.chat_id;setTeamMode(!!result.team,{manager:result.team_manager});localStorage.setItem('mccode-chat',chatId);rememberChatWorkspace(chatId,cfg?.workspace);chatWorkspacePath=cfg?.workspace||'';syncChatWorkspaceNotice();message('user',content,result.history_count-1);runId=result.run_id;$('#title').textContent=retryText.slice(0,70);await refreshChats();localStorage.setItem('mccode-run',JSON.stringify(result));connectRun(result);toast('Retry started · your composer draft was kept')}catch(error){running(false);status('Retry could not start');toast(error.message)}finally{retryInProgress=false}}
function persistentError(e,historical=false){
 if(skipTrialEvent(e))return;
 if(!['provider_error','error','fallback'].includes(e.type))return;
 let panel=$('#errorHistory');
 if(!panel){panel=el('details',undefined,'error-history');panel.id='errorHistory';const heading=el('summary',undefined,'error-history-heading'),label=el('span','Saved request issues','error-history-label'),latest=el('span','','error-history-latest');heading.append(label,latest);panel.append(heading);$('#conversation').prepend(panel)}
 const key=e.id||JSON.stringify([e.type,e.profile,e.agent,e.message,e.error,e.from_profile,e.to]);
 if([...panel.querySelectorAll('[data-error-key]')].some(n=>n.dataset.errorKey===key))return;
 const card=el('section',undefined,'error-record');card.dataset.errorKey=key;
 const label=[e.type==='fallback'?'Model fallback':'Error',e.provider,e.profile||e.from_profile,e.agent].filter(Boolean).join(' · ');
 const text=(e.message||'Unknown error')+(e.error?'\n'+e.error:''),htmlError=providerHtmlError(text);card.append(el('strong',label));if(e.timestamp){const date=new Date(e.timestamp);if(Number.isFinite(date.getTime())){const time=el('time',date.toLocaleString(),'error-record-time');time.dateTime=date.toISOString();card.append(time)}}
 if(htmlError){card.append(el('p',htmlError.summary,'provider-error-summary'),el('p',htmlError.explanation,'provider-error-explanation'));if(htmlError.stamp)card.append(el('small','Provider timestamp · '+htmlError.stamp,'provider-error-time'));const details=el('details',undefined,'provider-error-details');details.append(el('summary','View raw provider response'),el('pre',text));card.append(details)}else card.append(el('pre',text));
 const copy=el('button','Copy error');copy.onclick=()=>navigator.clipboard.writeText(text).catch(()=>toast('Could not copy error'));card.append(copy);
 if(/429|rate.?limit|quota|too many requests|cooldown|insufficient|credit|exhausted|usage.?limit|limits reset/i.test(text)){const sched=el('button','⏳ Run when limits reset');sched.title='Queue this chat\'s last request to run automatically when the model\'s limits reset';sched.onclick=async()=>{sched.disabled=true;try{const last=await lastRequestText();if(!last){sched.disabled=false;return toast('No saved request to schedule.')}await schedulePromptWhenReset(last,{chatId});sched.textContent='Queued ✓'}catch(err){sched.disabled=false;toast(err.message)}};card.append(sched)}
 panel.append(card);
 const raw=String(e.message||'')+(e.error?'\n'+e.error:''),summary=errorNotice(e,raw),who=e.provider||e.profile||e.from_profile||'';
 const count=panel.querySelectorAll('.error-record').length,heading=panel.querySelector('.error-history-heading');heading.querySelector('.error-history-label').textContent=`Saved request issues · ${count}`;heading.querySelector('.error-history-latest').textContent='Latest: '+summary+(who?' · '+who:'');heading.title=summary+(who?' · '+who:'');
 if(!historical)setLabNote({text:'⚠ '+summary+(who?' · '+who:''),full:label+'\n'+text,card});
}
function restoreErrors(events=[]){$('#errorHistory')?.remove();setLabNote(null);events.forEach(event=>persistentError(event,true))}
let phoneReceiptUntil=0,lastNormalStatus='Ready when you are';
function resizeComposer(){const p=$('#prompt');if(!p)return;const width=p.clientWidth;if(p._sizedValue===p.value&&p._sizedWidth===width)return;p._sizedValue=p.value;p._sizedWidth=width;const c=getComputedStyle(p),line=parseFloat(c.lineHeight)||parseFloat(c.fontSize)*1.5,padding=parseFloat(c.paddingTop)+parseFloat(c.paddingBottom),border=parseFloat(c.borderTopWidth)+parseFloat(c.borderBottomWidth),min=line+padding+border,max=line*4+padding+border;p.style.height='auto';const height=Math.min(max,Math.max(min,p.scrollHeight+border));p.style.height=height+'px';p.style.overflowY=p.scrollHeight+border>max+1?'auto':'hidden'}
window.addEventListener('resize',()=>resizeComposer());
function status(s){resizeComposer();const label='receiving instruction remotely from phone';if(s!==label)lastNormalStatus=s;$('#status span').textContent=Date.now()<phoneReceiptUntil?label:s;$('#status span').title=''}
const CODE_EXT={python:'py',py:'py',javascript:'js',js:'js',typescript:'ts',ts:'ts',powershell:'ps1',ps1:'ps1',bash:'sh',sh:'sh',html:'html',css:'css',json:'json',yaml:'yaml',yml:'yml',cpp:'cpp',c:'c',csharp:'cs',cs:'cs',java:'java',rust:'rs',rs:'rs',go:'go',kotlin:'kt',kt:'kt',dart:'dart',sql:'sql',xml:'xml',toml:'toml',ini:'ini',txt:'txt'};
function renderText(container,text,rich=false){const pieces=String(text).split(/```([^\n]*)\n([\s\S]*?)```/g);for(let i=0;i<pieces.length;i+=3){if(rich&&window.mcRenderProse)window.mcRenderProse(container,pieces[i]);else container.append(el('span',pieces[i]));if(i+2<pieces.length){const lang=(pieces[i+1]||'').trim().toLowerCase(),body=pieces[i+2],pre=el('pre'),code=el('code',body),copy=el('button',undefined,'icon-button code-copy');copy.title='Copy code';copy.setAttribute('aria-label','Copy code');copy.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/></svg>';copy.onclick=()=>navigator.clipboard.writeText(code.textContent);const head=el('div',undefined,'code-block-head');head.append(el('span',lang||'code','code-block-lang'));const fname=el('input');fname.type='text';fname.placeholder='filename.'+(CODE_EXT[lang]||'txt');fname.className='code-block-name';fname.setAttribute('aria-label','Filename to save code as');const edit=el('button','Edit','icon-button');edit.title='Edit code inline';const save=el('button','Save','icon-button');save.title='Save code to file in workspace';let editing=false;edit.onclick=()=>{editing=!editing;if(editing){const ta=el('textarea');ta.className='code-editor code-block-editor';ta.value=code.textContent;ta.spellcheck=false;ta.onkeydown=e=>{if(e.key==='Tab'){e.preventDefault();ta.setRangeText('    ',ta.selectionStart,ta.selectionEnd,'end')}};pre.replaceChildren(copy,ta);ta.dataset.editor='1';edit.textContent='Done'}else{const ta=pre.querySelector('textarea');code.textContent=ta?ta.value:code.textContent;pre.replaceChildren(copy,code);edit.textContent='Edit'}};save.onclick=()=>{const ta=pre.querySelector('textarea');reviewCodeSave(fname.value.trim()||fname.placeholder,ta?ta.value:code.textContent)};head.append(fname,edit,save);const wrap=el('div',undefined,'code-block');pre.append(copy,code);wrap.append(head,pre);container.append(wrap)}}}

async function reviewCodeSave(filename,initialContent){
 const panel=workbench('Review code save');panel.classList.add('code-save-content');
 panel.append(el('p','Review the exact workspace file and proposed contents before saving. Existing files are backed up automatically.','muted'));
 const path=field(panel,'Workspace-relative file path',filename);path.className='code-save-path';path.spellcheck=false;
 const editor=el('textarea',undefined,'code-editor code-save-editor');editor.value=initialContent;editor.spellcheck=false;editor.setAttribute('aria-label','Proposed file contents');panel.append(el('label','Proposed contents'),editor);
 const status=el('p','Loading file preview…','code-save-status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');panel.append(status);
 const compare=el('div',undefined,'code-save-review-grid'),before=el('section',undefined,'code-save-pane'),after=el('section',undefined,'code-save-pane');
 before.append(el('h3','Current file'),el('pre','Loading…','code-save-preview'));after.append(el('h3','Proposed file'),el('pre',initialContent,'code-save-preview'));compare.append(before,after);panel.append(compare);
 const actions=el('div',undefined,'code-save-actions'),preview=el('button','Review changes'),save=el('button','Save reviewed file','primary');save.disabled=true;actions.append(preview,save);panel.append(actions);
 let reviewedPath='',reviewedContent='',existing='',reviewedSha=null;
 function invalidate(){reviewedPath='';save.disabled=true;save.textContent='Review before saving';status.textContent='The path or code changed. Review the updated contents before saving.';after.querySelector('pre').textContent=editor.value}
 path.addEventListener('input',invalidate);editor.addEventListener('input',invalidate);
 async function review(){preview.disabled=true;save.disabled=true;status.textContent='Reading the selected workspace file…';try{const result=await api('/code-save?path='+encodeURIComponent(path.value.trim()));path.value=result.path;existing=result.content||'';reviewedSha=result.sha256||null;const current=before.querySelector('pre'),proposed=after.querySelector('pre');current.textContent=result.exists?existing:'(This file does not exist yet.)';proposed.textContent=editor.value;before.querySelector('h3').textContent=result.exists?'Current file':'New file';const oldLines=existing.split('\n'),newLines=editor.value.split('\n');let prefix=0;while(prefix<oldLines.length&&prefix<newLines.length&&oldLines[prefix]===newLines[prefix])prefix++;let suffix=0;while(suffix<oldLines.length-prefix&&suffix<newLines.length-prefix&&oldLines[oldLines.length-1-suffix]===newLines[newLines.length-1-suffix])suffix++;const removed=oldLines.length-prefix-suffix,added=newLines.length-prefix-suffix;reviewedPath=path.value;reviewedContent=editor.value;const changed=existing!==editor.value;status.textContent=changed?(result.exists?`Review ready · ${removed} line${removed===1?'':'s'} removed, ${added} added · previous version will be backed up`:`Review ready · new ${result.path}`):'This file already matches the proposal; there is nothing to save.';save.textContent=result.exists?'Replace file after review':'Create file after review';save.disabled=!changed}catch(error){status.textContent=error.message;before.querySelector('pre').textContent='Preview unavailable';reviewedPath=''}finally{preview.disabled=false}}
 preview.onclick=review;save.onclick=async()=>{if(!reviewedPath||reviewedPath!==path.value||reviewedContent!==editor.value)return review();save.disabled=true;preview.disabled=true;status.textContent='Saving reviewed file…';try{const result=await api('/code-save',{path:reviewedPath,content:reviewedContent,expected_sha256:reviewedSha});status.textContent=result.backup_created?'Saved · previous version backed up':'Saved · new workspace file created';save.textContent='Saved ✓';window.mcSessionArtifacts?.event({type:'files_changed',modified_files:[result.path]});toast('Saved '+result.path)}catch(error){status.textContent='Save failed · '+error.message;save.disabled=false;if(error.message.includes('changed since you reviewed it'))await review()}finally{preview.disabled=false}};
 review();
}
// Follow the answer until the reader takes control. Reconnecting to the same
// stream, a late render, or scrolling back to the bottom must not reset that choice.
const replyScroll=(()=>{
 const box=$('#conversation');
 let run=null,paused=false,reply=null,finished=false;
 const pause=()=>{if(run!==null)paused=true};
 box.addEventListener('wheel',e=>{if(e.deltaY)pause()},{passive:true});
 box.addEventListener('touchmove',pause,{passive:true});
 const grip=e=>{
   const rect=box.getBoundingClientRect(),edge=Math.max(14,box.offsetWidth-box.clientWidth);
   if(e.target===box&&(e.clientX>=rect.right-edge||e.clientX<=rect.left+edge&&getComputedStyle(box).direction==='rtl'))pause();
 };
 box.addEventListener('pointerdown',grip,true);
 box.addEventListener('mousedown',grip,true);
 document.addEventListener('keydown',e=>{
   if(!['ArrowUp','ArrowDown','PageUp','PageDown','Home','End',' '].includes(e.key))return;
   if(e.target===document.body||e.target===box||box.contains(e.target)&&!e.target.closest('input,textarea,button,select,[contenteditable]'))pause();
 },true);
 return {
   start(id){if(id!==run){run=id;reply=null;paused=false;finished=false}},
   response(id,final){
     if(finished&&reply!==id)paused=false;
     reply=id;finished=final;
   },
   active(){return run!==null&&run===runId},
   paused(){return paused},
   follow(){if(this.active()&&!paused)box.scrollTop=box.scrollHeight}
 };
})();
function atConversationBottom(){if(replyScroll.active())return !replyScroll.paused();const c=$('#conversation');return c.scrollTop+c.clientHeight>=c.scrollHeight-48}
function keepConversationScroll(stick){if(replyScroll.active()){replyScroll.follow();return}if(stick){const c=$('#conversation');c.scrollTop=c.scrollHeight}}
function responseFollowup(text,action){const excerpt=String(text||'').trim().replace(/\s+/g,' ').slice(0,1400),suffix=String(text||'').length>1400?'… [excerpt shortened; use the full response in conversation history]':'';const instructions={implement:'Implement the approach described in this assistant response in the current project. Inspect relevant files, make the changes, and verify the result.',clarify:'Explain this assistant response more clearly, with a concrete example and any important assumptions.',alternative:'Suggest a different approach to the idea in this assistant response and briefly compare the trade-offs.'};const prompt='Follow up on this assistant response:\n“'+excerpt+suffix+'”\n\n'+instructions[action];$('#prompt').value=prompt;$('#prompt').dispatchEvent(new Event('input',{bubbles:true}));$('#prompt').focus();resizeComposer();$('#prompt').scrollIntoView({behavior:'smooth',block:'center'})}
function message(role,text,idx){resizeComposer();window.mcSessionArtifacts?.message(role,text);const stick=atConversationBottom();$('.welcome')?.remove();const m=el('article',undefined,'message '+role);m.append(el('div',role==='user'?'You':'McCode','message-label'));const b=el('div',undefined,'body');if(Array.isArray(text)){for(const part of text){if(part.type==='text')renderText(b,part.text,role==='assistant');if(part.type==='image_url'){const img=el('img');img.src=part.image_url.url;b.append(img)}}}else renderText(b,text||'',role==='assistant');m.append(b);if(role==='assistant'){const copy=el('button',undefined,'icon-button copy-response');copy.title='Copy this response';copy.setAttribute('aria-label','Copy this response');copy.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/></svg>';copy.onclick=async()=>{try{await navigator.clipboard.writeText(b.innerText);toast('Response copied')}catch(e){toast('Could not copy response')}};m.append(copy);const actions=el('div',undefined,'response-followups');for(const [label,action] of [['Implement','implement'],['Clarify','clarify'],['Alternative','alternative']]){const button=el('button',label);button.type='button';button.onclick=()=>responseFollowup(Array.isArray(text)?text.filter(x=>x.type==='text').map(x=>x.text).join('\n'):text,action);actions.append(button)}m.append(actions)}if(role==='user'&&idx!==undefined){const actions=el('div',undefined,'message-actions'),fork=el('button','Fork from here','branch-message');fork.type='button';fork.title='Create a new chat from before this request and keep the original chat unchanged';fork.onclick=()=>branchFrom(idx);const r=el('button',undefined,'icon-button revert');r.title='Roll the chat back to before this message';r.setAttribute('aria-label',r.title);r.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 7 4 12l5 5"/><path d="M4 12h10a6 6 0 1 1 0 12"/></svg>';r.onclick=()=>revertTo(idx);actions.append(fork,r);m.append(actions)}$('#conversation').append(m);keepConversationScroll(stick);return m}
async function revertTo(idx){if(busy)return toast('Stop the current run before reverting.');try{const r=await api('/chats/'+chatId+'/revert',{index:idx});$('#prompt').value=typeof r.removed==='string'?r.removed:'';await loadChat(chatId);$('#prompt').focus()}catch(e){toast(e.message)}}
async function branchFrom(idx){if(busy)return toast('Stop the active run before creating a branch.');if(pendingImages.length)return toast('Send or remove staged images before branching.');try{const origin=chatWorkspaceFor(chatId),result=await api('/chats/'+chatId+'/branch',{index:idx});if(origin)rememberChatWorkspace(result.chat_id,origin);await loadChat(result.chat_id);const draft=result.draft;if(Array.isArray(draft)){const textParts=draft.filter(part=>part?.type==='text').map(part=>part.text||'');$('#prompt').value=textParts.filter(text=>!/^Attached image:\s*/i.test(text)).join('\n');for(const part of draft.filter(part=>part?.type==='image_url')){const url=part.image_url?.url||part.image_url;if(typeof url!=='string'||!url.startsWith('data:image/'))continue;const blob=await (await fetch(url)).blob(),previous=textParts.find(text=>/^Attached image:\s*/i.test(text)),name=previous?previous.replace(/^Attached image:\s*/i,'').trim():'branch-image-'+(pendingImages.length+1);pendingImages.push({id:crypto.randomUUID(),name,dataUrl:url,preview:URL.createObjectURL(blob)})}renderPendingImages()}else $('#prompt').value=String(draft||'');saveDraft();resizeComposer();$('#prompt').focus();toast('Branch ready · edit the draft and send when you’re ready')}catch(error){toast(error.message)}}
const goalRun={elapsed:0,since:0,paused:false,done:false,timer:null};
let ctxChars=0,ctxStats={messages:0,images:0,roles:{},largest:[],basis:'Saved conversation text estimate'},ctxToolSchemaChars=0;
function ctxModel(){return cfg?.profiles?.find(p=>p.id===$('#profile')?.value)||null}
function ctxLimit(value){const n=Number(value);return Number.isSafeInteger(n)&&n>0?n:0}
function ctxKnownWindow(profile){
 const provider=cfg?.providers?.find(p=>p.id===profile?.provider);
 if(/^https:\/\/api\.experientiallabs\.ai(?:\/|$)/i.test(provider?.base_url||'') &&
    /^deepseek-v4\.1-flash-1214(?:-uncensored(?::free)?)?$/i.test(profile?.model||''))return 1048576;
 return 0;
}
function ctxCapacity(profile=ctxModel()){
 if(!profile&&isKaggleSelected())return 16384;
 return ctxLimit(profile?.context_tokens)||ctxLimit(profile?.context_length)||ctxLimit(profile?.context_window)||
  ctxKnownWindow(profile)||ctxLimit(cfg?.context_tokens);
}
function ctxWindow(){return ctxCapacity()||128000}
function ctxFmt(value){
 const n=Number(value)||0;
 if(n>=1000000)return Number((n/1000000).toFixed(2))+'M';
 return n>=1000?Number((n/1000).toFixed(1))+'k':String(Math.round(n));
}
function ctxInputEstimate(){
 const draft=$('#prompt')?.value||'';
 if(isKaggleSelected())return Math.ceil(draft.length/4);
 const images=Number(ctxStats.images||0)+pendingImages.length;
 return Math.ceil((ctxChars+ctxToolSchemaChars+draft.length)/4)+images*4096;
}
function contextBudgetDraftChanged(){ctxRender()}
function ctxRender(){
 const fill=$('#ctxFill');if(!fill)return;
 const windowTokens=ctxWindow(),estimated=ctxInputEstimate();
 const pct=Math.max(0,Math.min(100,Math.round(estimated/windowTokens*100)));
 const label=$('#ctxLabel'),bar=$('#ctxTrack');
 fill.style.width=pct+'%';fill.className=pct>=90?'crit':pct>=70?'warn':'';
 label.textContent='~'+ctxFmt(estimated)+' / '+ctxFmt(windowTokens)+' tokens · '+pct+'%'+(ctxCapacity()?'':' (default)');
 const model=ctxModel()?.name||$('#profile')?.selectedOptions[0]?.text||'Selected model';
 label.title=model+' · '+windowTokens.toLocaleString()+' tokens. Estimated active input, including the draft and a rough image allowance. Output limits are separate.'+
  (ctxCapacity()?'':' Set Context window in the profile to replace the default.')+
  (estimated>=windowTokens?' This history may need compaction.':'');
 bar.setAttribute('aria-label',label.textContent+' estimated for '+model);
 ctxInspectorRender();
}
function ctxEstimate(messages,working){const roles={},largest=[];let chars=0,images=0;for(const message of messages||[]){const role=message.role||'other',name=role==='user'?'You':role==='assistant'?'McCode':role==='tool'?'Tool output':role,parts=Array.isArray(message.content)?message.content:[],body=Array.isArray(message.content)?parts.reduce((n,part)=>{if(part?.type==='text')return n+String(part.text||'').length;if(part?.type==='image_url'){images++;return n+24}return n+JSON.stringify(part||'').length},0):String(message.content||'').length,extra=JSON.stringify(message.tool_calls||'').length+JSON.stringify(message.function_call||'').length,total=body+extra;chars+=total;roles[name]=(roles[name]||0)+total;largest.push({role:name,chars:total})}ctxChars=chars;ctxToolSchemaChars=0;ctxStats={messages:(messages||[]).length,images,roles,largest:largest.sort((a,b)=>b.chars-a.chars).slice(0,5),basis:'Saved conversation text estimate'};
 if(working){
  ctxChars=working.chars;ctxStats.images=working.images;ctxStats.messages=working.count;
  if(working.summarized){ctxStats.basis='Working context after automatic compaction. Full chat remains available.';ctxStats.roles={};ctxStats.largest=[]}
 }
 ctxRender()}
function ctxInspectorRender(){const root=$('#contextInspectorContent');if(!root)return;const profile=ctxModel(),windowTokens=ctxWindow(),estimated=ctxInputEstimate(),pct=Math.max(0,Math.min(100,Math.round(estimated/windowTokens*100))),remaining=Math.max(0,windowTokens-estimated),make=(tag,text,cls)=>el(tag,text,cls);root.replaceChildren();const summary=make('section',undefined,'ctx-summary');summary.append(make('strong','~'+ctxFmt(estimated)+' tokens','ctx-total'),make('span',ctxFmt(remaining)+' estimated tokens of headroom','ctx-headroom'),make('div',undefined,'ctx-inspector-meter'));const meter=summary.querySelector('.ctx-inspector-meter'),fill=make('i',undefined,pct>=90?'crit':pct>=70?'warn':'');fill.style.width=pct+'%';meter.append(fill);summary.append(make('small',pct+'% of '+ctxFmt(windowTokens)+' token window · '+(profile?.name||'Selected model'),'ctx-model-line'));root.append(summary);const breakdown=make('section',undefined,'ctx-section');breakdown.append(make('h3','Conversation makeup'));const rows=Object.entries(ctxStats.roles).sort((a,b)=>b[1]-a[1]);if(!rows.length)breakdown.append(make('p','No conversation messages are loaded yet.','ctx-empty'));for(const [role,size] of rows){const row=make('div',undefined,'ctx-role-row'),name=make('span',role,'ctx-role-name'),track=make('div',undefined,'ctx-role-track'),amount=make('span','~'+ctxFmt(Math.ceil(size/4)),'ctx-role-amount'),bar=make('i');bar.style.width=(ctxChars?Math.max(2,size/ctxChars*100):0)+'%';track.append(bar);row.append(name,track,amount);breakdown.append(row)}const meta=make('p',ctxStats.messages+' messages · '+ctxStats.images+' image attachment'+(ctxStats.images===1?'':'s')+' · '+ctxFmt(ctxChars)+' text characters · '+ctxStats.basis,'ctx-meta');breakdown.append(meta);root.append(breakdown);const largest=make('section',undefined,'ctx-section');largest.append(make('h3','Largest messages'));if(ctxStats.largest.length){const list=make('ol',undefined,'ctx-largest-list');for(const item of ctxStats.largest){const li=make('li',undefined),name=make('span',item.role),size=make('strong','~'+ctxFmt(Math.ceil(item.chars/4))+' tokens');li.append(name,size);list.append(li)}largest.append(list)}else largest.append(make('p','Message sizes will appear when a conversation is open.','ctx-empty'));root.append(largest);root.append(make('p','This is an estimate, not the provider tokenizer. It counts saved text and a small marker per image; hidden system instructions, image processing, and some tool definitions add usage. The provider may therefore use more context than shown.','ctx-caveat'));const actions=make('div',undefined,'ctx-actions'),compact=make('button','Compact conversation','primary');compact.type='button';compact.disabled=!chatId||busy;compact.title=chatId?'Ask the selected model to summarize older chat history. Nothing is compacted until you choose this action.':'Open a conversation to compact it';compact.onclick=()=>{if(!chatId)return;$('#contextInspector').close();$('#compactChat').click()};const close=make('button','Done');close.type='button';close.onclick=()=>$('#contextInspector').close();actions.append(compact,close);root.append(actions)}
$('#ctxDetails').onclick=()=>{$('#contextInspector').showModal();ctxInspectorRender()};
function goalFmt(ms){const s=Math.floor(ms/1000),d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60),r=s%60;if(d)return `${d}d ${h}h ${m}m ${r}s`;if(h)return `${h}h ${m}m ${r}s`;if(m)return `${m}m ${r}s`;return r+'s'}
function goalTick(){$('#goalTimer').textContent=goalFmt(goalRun.elapsed+(goalRun.paused||goalRun.done?0:Date.now()-goalRun.since))}
function goalPause(v){if(v&&!goalRun.paused)goalRun.elapsed+=Date.now()-goalRun.since;if(!v&&goalRun.paused)goalRun.since=Date.now();goalRun.paused=v;$('#goalState').textContent=v?'Paused goal':'Active goal';$('#goalPause').disabled=v||goalRun.done;$('#goalResume').disabled=!v||goalRun.done;goalTick()}
function goalShow(r){goalRun.persistent=!!r.persistent;const started=Number(r.goal_started)||Date.now()/1000,storedElapsed=r.goal_elapsed_ms??r.elapsed_ms;goalRun.elapsed=storedElapsed==null?Math.max(0,Date.now()-started*1000):Math.max(0,Number(storedElapsed)||0);goalRun.since=(Number(r.goal_running_since)||started)*1000;goalRun.paused=!!r.goal_paused||!!r.paused;goalRun.done=false;$('#goalBar').classList.remove('done');$('#goalBar').hidden=false;$('#goalBar .goal-icon').textContent=r.persistent?'∞':'↻';$('#goalText').textContent=$('#goalText').title=r.goal;$('#title').textContent='↻ '+r.goal;$('#goalState').textContent=goalRun.paused?'Paused goal':r.persistent?'Persistent':'Active goal';$('#goalPause').disabled=goalRun.paused;$('#goalResume').disabled=!goalRun.paused;goalTick();clearInterval(goalRun.timer);goalRun.timer=setInterval(goalTick,1000)}
function goalFinish(){if(goalRun.timer){clearInterval(goalRun.timer);goalRun.timer=null}if(!goalRun.done){if(!goalRun.paused)goalRun.elapsed+=Date.now()-goalRun.since;const hasGoal=!!($('#goalText').title||$('#goalText').textContent);if(hasGoal){goalRun.paused=true;$('#goalState').textContent='Paused goal';$('#goalResume').disabled=false}else goalRun.paused=false;$('#goalPause').disabled=true;goalTick()}}
function goalComplete(){if(goalRun.done)return;goalRun.done=true;goalFinish();$('#goalBar').classList.add('done');$('#goalBar .goal-icon').textContent='✓';$('#goalState').textContent='Goal complete'}
function goalHide(){if(goalRun.timer){clearInterval(goalRun.timer);goalRun.timer=null}goalRun.paused=false;goalRun.done=false;$('#goalBar').hidden=true}
const progressCards=new Map(),progressSeen=new Set();
function progressAgent(e){if(e?.type==='agent_start'||e?.type==='agent_done')return Boolean(e.child||e.roster_bot||(e.agent&&e.agent!=='McCode'));return e?.agent&&e.agent!=='McCode'&&['delta','message','status','tool_start','tool_result','tool_progress','files_changed','provider_error','fallback','todo_update','thread_referenced'].includes(e.type)}
function progressLabel(agent){const raw=String(agent||'agent');if(raw.startsWith('h2:')){const stage=raw.split(':').pop().replace(/[_-]+/g,' '),trial=/^trial\s*(\d+)$/i.exec(stage);if(trial)return h2TrialName(trial[1]);if(/^(select|reflect|judge|compose)/i.test(stage))return 'Jev · Decision Maker';return stage.replace(/\b\w/g,c=>c.toUpperCase())}const label=raw.split(':').pop().replace(/[_-]+/g,' ');return label.replace(/\b\w/g,c=>c.toUpperCase())}
function progressActor(e){return e?.agent&&e.agent!=='McCode'?e.agent:(e?.child||e?.roster_bot||e?.agent||'agent')}
function progressName(e){return e?.roster_bot||e?.child||e?.agent||'agent'}
function progressKey(e){return String(progressActor(e))+'|stage'}
function progressValue(value){if(value==null)return '';if(typeof value==='string')return value;try{return JSON.stringify(value,null,2)}catch{return String(value)}}
function progressDisplay(value){const text=progressValue(value);return text.length>8000?text.slice(0,8000)+chr10+'… display truncated; full result remains in the session log':text}
const chr10=String.fromCharCode(10);
function appendCappedText(node,chunk,limit=20000){const combined=(node.textContent||'')+String(chunk||'');if(combined.length<=limit){node.textContent=combined;return}node.textContent='… earlier live progress truncated; final result remains in the session log'+chr10+combined.slice(-Math.max(1000,limit-120))}
function progressArguments(e){const value=e.input||e.args||e.tool_input||e.arguments||{};if(typeof value!=='string')return value;try{return JSON.parse(value)}catch{return value}}
function progressPath(e){const data=progressArguments(e);return typeof data==='object'&&data?(data.path||data.file||data.cwd||''):''}
function progressTool(e){return String(e.tool||e.tool_name||e.name||'tool').replace(/[_-]+/g,' ')}
function progressCard(e){const key=progressKey(e);let card=progressCards.get(key);if(card)return card;const stick=atConversationBottom();$('.welcome')?.remove();card=el('details',undefined,'progress-card');card.open=true;card.dataset.progressKey=key;const head=el('summary',undefined,'progress-summary'),state=el('span','Preparing…','progress-state');head.append(el('span','Working · '+progressLabel(progressName(e)),'progress-label'),state);state.setAttribute('role','status');state.setAttribute('aria-live','polite');const body=el('div',undefined,'progress-body');card.append(head,body);$('#conversation').append(card);progressCards.set(key,card);keepConversationScroll(stick);return card}
function progressDetail(card,e){const body=card.querySelector('.progress-body'),toolId=String(e.id||e.tool_call_id||e.call_id||body.children.length);let detail=[...body.querySelectorAll('details.progress-tool')].find(node=>node.dataset.toolId===toolId);if(!detail){detail=el('details',undefined,'progress-tool');detail.dataset.toolId=toolId;detail.open=true;const summary=el('summary');detail.append(summary);body.append(detail);while(body.querySelectorAll('details.progress-tool').length>40)body.querySelector('details.progress-tool').remove()}const path=progressPath(e);if(path||!detail.querySelector('summary').textContent)detail.querySelector('summary').textContent=progressTool(e)+(path?' · '+path:'');return detail}
const agentWorkPanels=new Map();let currentAgentWorkPanel=null;
function ensureAgentWorkPanel(run){const runKey=String(run?.run_id||'active');let panel=agentWorkPanels.get(runKey);if(!panel||!panel.isConnected){const stick=atConversationBottom();$('.welcome')?.remove();panel=el('details',undefined,'agent-work-panel');panel.open=false;panel.dataset.runId=runKey;const head=el('summary',undefined,'agent-work-summary'),title=el('span','WORKING','agent-work-title'),state=el('span','Thinking through the task…','agent-work-state');state.setAttribute('role','status');state.setAttribute('aria-live','polite');head.append(title,state);const body=el('div',undefined,'agent-work-body');body.append(el('p','Progress updates and tool activity. Private internal reasoning is not displayed.','agent-work-note'));const items=el('ol',undefined,'agent-work-items');body.append(items);panel.append(head,body);const conversation=$('#conversation'),lastUser=[...conversation.querySelectorAll('.message.user')].at(-1);if(lastUser)lastUser.after(panel);else conversation.append(panel);agentWorkPanels.set(runKey,panel);keepConversationScroll(stick)}currentAgentWorkPanel=panel;return panel}
function agentWorkEvent(e){const panel=currentAgentWorkPanel;if(!panel?.isConnected)return;const state=panel.querySelector('.agent-work-state'),items=panel.querySelector('.agent-work-items');let label='';if(e.type==='status')label=String(e.message||'Working').replace(/\s+/g,' ').slice(0,140);else if(e.type==='tool_start')label='Using '+progressTool(e)+(progressPath(e)?' · '+progressPath(e):'');else if(e.type==='tool_result')label=progressTool(e)+' completed';else if(e.type==='tool_progress')label=String(e.message||'Working with '+progressTool(e)).slice(0,140);else if(e.type==='delta')label='Writing a response';else if(e.type==='message')label='Response ready';else if(e.type==='agent_start')label='Starting '+progressLabel(progressName(e));else if(e.type==='agent_done')label=e.state==='failed'?progressLabel(progressName(e))+' reported an issue':progressLabel(progressName(e))+' completed';else if(e.type==='todo_update'){const todos=e.todos||[];label='Checklist · '+todos.filter(t=>t.status==='completed').length+'/'+todos.length+' done'}else if(e.type==='thread_referenced')label=e.message||('Linked thread '+(e.thread_id||'').slice(0,8));else if(e.type==='files_changed'){const n=(Array.isArray(e.files)?e.files:e.paths||[]).length;label=n?`${n} project file${n===1?'':'s'} changed`:'Project files updated'}else if(e.type==='fallback')label=e.to?'Switching to '+String(e.to):'Switching to a fallback model';else if(e.type==='provider_error')label='Model request needs attention';else if(e.type==='steering_applied'||e.type==='response_interrupted')label='Applying your update';else if(e.type==='harness2_done')label=e.adopted?'Selected trial applied its result':'Three-trial run completed';else if(e.type==='error')label='Run failed';else if(e.type==='done')label='Completed';else if(e.type==='stopped')label='Stopped';if(!label)return;const actor=e.roster_bot?progressLabel(e.roster_bot)+' · ':(e.agent&&e.agent!=='McCode'&&e.agent!=='h2'?progressLabel(e.agent)+' · ':'');const description=actor&&e.type==='delta'?progressLabel(progressName(e))+' is writing a response':actor&&e.type==='message'?progressLabel(progressName(e))+' has a response ready':actor+label;state.textContent=description;const marker=[e.type,e.agent,e.id||e.tool_call_id||e.call_id||'',label,e.timestamp||e.created_at||''].join('|');if(items.lastElementChild?.dataset.marker===marker)return;const item=el('li',description,'agent-work-item');item.dataset.marker=marker;items.append(item);while(items.children.length>32)items.firstElementChild.remove();if(['done','stopped','error','agent_done','harness2_done'].includes(e.type))panel.classList.add('complete')}
const h2trials={};let h2Box=null,h2Lanes=null,h2Logs=null,h2BoardStage=null;
function h2Reset(){for(const k in h2trials)delete h2trials[k];h2Box=h2Lanes=h2Logs=h2BoardStage=null}
function hideTrialReports(){
 document.querySelectorAll('#conversation .h2-trials').forEach(board=>board.remove());
 h2Reset();
}
function skipTrialEvent(e){
 if($('#h2Toggle')?.checked)return false;
 return e.type==='harness2_done'||/^h2(?:$|:)/.test(e.agent||'')||/:trial\d+/.test(e.agent||'');
}
function h2TrialName(n){return ({'1':'Manny','2':'Moe','3':'Jack','jev':'Jev'})[String(n)]||('Trial '+n)}
function h2JevLane(state,detail){h2EnsureBoard();const lane=h2Lanes?.querySelector('[data-trial="jev"]');if(!lane)return;lane.dataset.state=state;lane.querySelector('.h2-lane-state').textContent=state==='done'?'Decision made':state==='working'?'Judging candidates':state==='failed'?'Decision failed':'Waiting';lane.querySelector('.h2-lane-detail').textContent=detail||''}
function h2EnsureBoard(){if(h2Box)return h2Box;h2Box=el('section',undefined,'h2-trials');h2Box.setAttribute('aria-label','Harness² live trial board');const head=el('div',undefined,'h2-board-head');head.append(el('strong','Harness² · three parallel trials','h2-board-title'));h2BoardStage=el('span','Starting shared workspace…','h2-board-stage');h2BoardStage.setAttribute('role','status');h2BoardStage.setAttribute('aria-live','polite');head.append(h2BoardStage);h2Lanes=el('div',undefined,'h2-trial-lanes');for(let n=1;n<=3;n++){const lane=el('article',undefined,'h2-trial-lane');lane.dataset.trial=String(n);lane.append(el('span','Trial '+n+' - '+h2TrialName(n),'h2-lane-name'),el('strong','Waiting','h2-lane-state'),el('span','Queued for the shared task snapshot','h2-lane-detail'));h2Lanes.append(lane)}const jev=el('article',undefined,'h2-trial-lane h2-jev-lane');jev.dataset.trial='jev';jev.append(el('span','Jev · Decision maker','h2-lane-name'),el('strong','Waiting','h2-lane-state'),el('span','Compares the three trials and picks the winner','h2-lane-detail'));h2Lanes.append(jev);h2Logs=el('div',undefined,'h2-trial-logs');h2Box.append(head,h2Lanes,h2Logs);$('#conversation').append(h2Box);return h2Box}
function h2SetStage(text){h2EnsureBoard();h2BoardStage.textContent=text}
function h2SetLane(n,state,detail){h2EnsureBoard();const lane=h2Lanes.querySelector(`[data-trial="${n}"]`);if(!lane)return;lane.dataset.state=state;lane.querySelector('.h2-lane-state').textContent=state==='done'?'Candidate ready':state==='failed'?'Failed':state==='writing'?'Writing candidate…':state==='working'?'Working':state==='reviewing'?'Reviewing result':state==='queued'?'Waiting':'Starting';lane.querySelector('.h2-lane-detail').textContent=detail||''}
function h2BoardEvent(e){if(e.agent!=='h2')return false;if(e.type==='status'){const text=String(e.message||'Harness² is working');if(/preparing.*snapshot/i.test(text))h2SetStage('Preparing one shared task snapshot');else if(/mode=parallel/i.test(text))h2SetStage('Three trials running at the same time');else if(/^select:/i.test(text)){h2SetStage('Jev is comparing the three deliverables');h2JevLane('working','Blind-comparing Manny, Moe and Jack')}else if(/comparing completed answers/i.test(text)){h2SetStage('Jev is reviewing the completed answers');h2JevLane('working','Short review of the finished candidates')}else if(/^applied /i.test(text))h2SetStage('Jev\'s pick applied to the project');else if(/^not applied:/i.test(text)){h2SetStage('Review required · Jev\'s pick was not applied');h2JevLane('failed',text.slice(0,100))}else h2SetStage(text);return true}if(e.type==='harness2_done'){const n=/trial(\d+)/i.exec(String(e.chosen||''))?.[1],winner=n?'Trial '+n+' - '+h2TrialName(n):'a candidate';h2SetStage(e.adopted?'Jev picked '+winner+' — applied':e.error?'Completed with an issue':'Completed · no files adopted');if(e.adopted)h2JevLane('done','Picked '+winner);else if(e.error)h2JevLane('failed',String(e.error).slice(0,100));else h2JevLane('done','No files adopted');return true}return false}
function h2TrialEvent(e){
 const m=/:trial(\d+)/.exec(e.agent||'');if(!m)return false;
 h2EnsureBoard();
 const n=m[1];let row=h2trials[n];
 if(!row){row=el('details',undefined,'h2-trial');row.dataset.trial=n;row.append(el('summary','Trial '+n+' - '+h2TrialName(n)+' is thinking and coming up with an answer…'),el('div',undefined,'trial-log'));h2trials[n]=row;h2SetLane(n,'working','Started on the selected chat model');const rows=[...h2Logs.children],at=rows.findIndex(r=>+r.dataset.trial>+n);at<0?h2Logs.append(row):h2Logs.insertBefore(row,rows[at])}
 const body=row.querySelector('.trial-log'),sum=row.querySelector('summary');
 if(e.type==='delta'){appendCappedText(body,e.content||'');h2SetLane(n,'writing','Drafting its candidate result')}
 else if(e.type==='message'){appendCappedText(body,e.content||e.message||'');h2SetLane(n,'reviewing','Candidate response received; checking its result')}
 else if(e.type==='tool_start'){const tool=e.tool||'tool';appendCappedText(body,'\n› '+tool+' '+(e.arguments||'').toString().slice(0,200));h2SetLane(n,'working','Using '+tool)}
 else if(e.type==='tool_result'){h2SetLane(n,'working',(e.tool||'Tool')+' completed; continuing the trial')}
 else if(e.type==='status'){appendCappedText(body,'\n'+(e.message||''));h2SetLane(n,'working',e.message||'Working through the task')}
 else if(e.type==='agent_done'){const s=(e.message||e.result||e.state||'done').toString();sum.textContent='Trial '+n+' - '+h2TrialName(n)+' — '+s.slice(0,90);appendCappedText(body,'\n'+s);row.classList.add(s.toLowerCase().includes('fail')?'failed':'done');h2SetLane(n,s.toLowerCase().includes('fail')?'failed':'done',s.slice(0,100))}
 else if(e.type==='error'){sum.textContent='Trial '+n+' - '+h2TrialName(n)+' — error';appendCappedText(body,'\n'+(e.message||e.error||''));row.classList.add('failed');h2SetLane(n,'failed',String(e.message||e.error||'Trial failed').slice(0,100))}
 if(!replyScroll.active()||!replyScroll.paused())body.scrollTop=body.scrollHeight;return true}
function progressEvent(e){if(h2BoardEvent(e)||h2TrialEvent(e))return true;if(!progressAgent(e))return false;const marker=[e.type,progressActor(e),e.id||e.tool_call_id||e.call_id||'',e.content||e.message||'',e.timestamp||e.created_at||''].join('|');if(e.type!=='delta'){if(progressSeen.has(marker))return true;if(progressSeen.size>1200)progressSeen.clear();progressSeen.add(marker)}const stick=atConversationBottom(),card=progressCard(e),state=card.querySelector('.progress-state'),body=card.querySelector('.progress-body');if(e.type==='delta'||e.type==='message'){let text=body.querySelector('.progress-text');if(!text){text=el('div',undefined,'progress-text');body.append(text)}if(e.type==='delta')appendCappedText(text,e.content||'',12000);else{text.textContent=progressDisplay(e.content||e.message||'');card.classList.add('complete')}state.textContent=e.type==='delta'?'Writing…':'Response ready';}else if(e.type==='tool_start'){const detail=progressDetail(card,e),input=progressDisplay(progressArguments(e));if(input){detail.append(el('div','Call','progress-detail-label'),el('pre',input,'progress-input'))}state.textContent='Using '+progressTool(e)+'…';}else if(e.type==='tool_result'){const detail=progressDetail(card,e),result=progressDisplay(e.result??e.output??e.content??e.message);let pre=detail.querySelector('.progress-result');if(!pre){detail.append(el('div','Result','progress-detail-label'));pre=el('pre',undefined,'progress-result');detail.append(pre)}pre.textContent=result||'Completed';detail.open=false;state.textContent=progressTool(e)+' completed';}else if(e.type==='files_changed'){state.textContent='Files changed';const files=Array.isArray(e.files)?e.files:(e.paths||[]);let filesNode=body.querySelector('.progress-files');if(!filesNode){filesNode=el('div',undefined,'progress-files');body.append(filesNode)}filesNode.textContent=progressDisplay(files.join('\n')||e.message||'Workspace files updated');}else if(e.type==='todo_update'){const todos=e.todos||[];state.textContent='Checklist · '+todos.filter(t=>t.status==='completed').length+'/'+todos.length+' done';let todoNode=body.querySelector('.progress-todos');if(!todoNode){todoNode=el('div',undefined,'progress-todos');body.append(todoNode)}todoNode.textContent=todos.map(t=>(t.status==='completed'?'☑ ':t.status==='in_progress'?'▶ ':'☐ ')+t.content).join('\n');}else if(e.type==='agent_done'){state.textContent=e.message||'Stage complete';card.classList.add('complete');}else state.textContent=e.message||e.content||({agent_start:'Starting…',tool_progress:'Working…'}[e.type]||'Working…');keepConversationScroll(stick);return true}
function restoreProgress(events=[]){progressCards.clear();progressSeen.clear();currentAgentWorkPanel=null;for(const event of events){if(skipTrialEvent(event))continue;if(event.type==='confidence')confidenceEvent(event);if(event.type==='capsule_finished')capsuleProofEvent(event);progressEvent(event);agentWorkEvent(event)}}
function activity(e){window.mcSessionArtifacts?.event(e)}
async function openChatsList(){const items=await api('/chats');const seen=new Set();const c=workbench('Chats');const list=el('div',undefined,'file-list');let any=false;for(const it of items){if(seen.has(it.id))continue;seen.add(it.id);any=true;const b=el('button',(it.title||it.id));b.onclick=()=>{$('#workbench').close();loadChat(it.id)};list.append(b)}if(!any)list.append(el('p','No chats yet.','muted'));c.append(el('p','Open a conversation','muted'),list)}
let recentChatItems=[];
const pinnedChatsKey='mccode-pinned-chats-v1';
const chatStateKey='mccode-chat-workboard-v1';let chatStateFilter='all';
const expandedChatGroupsKey='mccode-expanded-chat-groups-v1';
function pinnedChatIds(){try{return new Set(JSON.parse(localStorage.getItem(pinnedChatsKey)||'[]').filter(id=>typeof id==='string'))}catch{return new Set()}}
function savePinnedChats(ids){try{localStorage.setItem(pinnedChatsKey,JSON.stringify([...ids]))}catch{toast('Could not save pinned chats on this device.')}}
function chatStates(){try{const value=JSON.parse(localStorage.getItem(chatStateKey)||'{}');return value&&typeof value==='object'?value:{}}catch{return {}}}
function chatState(id){const value=chatStates()[id];return ['active','parked','done'].includes(value)?value:'active'}
function setChatState(id,value){if(!['active','parked','done'].includes(value))return;const states=chatStates();states[id]=value;try{localStorage.setItem(chatStateKey,JSON.stringify(states))}catch{toast('Could not save chat status on this device.')}renderRecentChats();document.dispatchEvent(new CustomEvent('mccode:chat-state-changed',{detail:{id,value}}))}
function expandedChatGroupIds(){try{return new Set(JSON.parse(localStorage.getItem(expandedChatGroupsKey)||'[]').filter(id=>typeof id==='string'))}catch{return new Set()}}
function chatGroupId(title){let hash=2166136261;for(const char of title){hash^=char.codePointAt(0);hash=Math.imul(hash,16777619)}return 'title-'+(hash>>>0).toString(36)}
function chatPreviewText(chat){return (chat.last_user||chat.last_assistant||'No messages yet').replace(/\s+/g,' ').trim()}
function chatTimeLabel(value){const time=Date.parse(value||'');if(!Number.isFinite(time))return 'Recent';const age=Date.now()-time;if(age<60000)return 'Now';if(age<3600000)return Math.floor(age/60000)+'m ago';if(age<86400000)return Math.floor(age/3600000)+'h ago';if(age<604800000)return Math.floor(age/86400000)+'d ago';return new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric'}).format(time)}
async function deleteConversation(chat,button){
 const id=chat.id;
 if(busy&&id===chatId)return toast('Stop the running task before deleting this chat.');
 if(!confirm('Delete “'+(chat.title||id)+'” and its conversation history? Project files will stay on disk. This cannot be undone.'))return;
 button.disabled=true;
 try{
  await api('/chats/'+encodeURIComponent(id)+'/delete',{});
  if(id===chatId)resetNewChat();
  else ++chatSwitchRequest;
  const pins=pinnedChatIds();pins.delete(id);savePinnedChats(pins);
  for(const [key,map] of [[chatStateKey,chatStates()],[CHAT_WORKSPACE_KEY,chatWorkspaceMap()]]){
   delete map[id];localStorage.setItem(key,JSON.stringify(map));
  }
  localStorage.removeItem(draftKey(id));
  await refreshChats();
  toast('Chat deleted');
 }catch(error){toast(error.message)}finally{button.disabled=false}
}
function renderRecentChats(){
 const list=$('#chatList'),query=$('#chatSearch').value.trim().toLocaleLowerCase(),pins=pinnedChatIds();list.replaceChildren();document.querySelectorAll('[data-chat-filter]').forEach(button=>button.setAttribute('aria-pressed',button.dataset.chatFilter===chatStateFilter?'true':'false'));
 const matches=recentChatItems.filter(chat=>(!query||[chat.title,chat.id,chat.last_user,chat.last_assistant,chatWorkspaceFor(chat)].join(' ').toLocaleLowerCase().includes(query))&&(chatStateFilter==='all'||chatState(chat.id)===chatStateFilter));
 const pinned=matches.filter(chat=>pins.has(chat.id)),recent=matches.filter(chat=>!pins.has(chat.id));$('#chatCount').textContent=matches.length+(chatStateFilter==='all'?'':' '+chatStateFilter);
 if(!matches.length){list.append(el('div',query?'No conversations match this search.':'No '+(chatStateFilter==='all'?'':chatStateFilter+' ')+'chats here yet.','recent-chat-empty'));return}
 const section=name=>list.append(el('div',name,'recent-chat-section'));
 const draw=(chat,parent=list,grouped=false)=>{
  const card=el('div',undefined,'recent-chat-card');if(grouped)card.classList.add('recent-chat-member');card.classList.toggle('is-current',chat.id===chatId);
  const open=el('button',undefined,'recent-chat-open');open.type='button';open.title=grouped?(chat.title||chat.id)+' — latest reply: '+(chat.last_assistant||chat.last_user||'No reply yet'):(chat.title||chat.id);
  const top=el('span',undefined,'recent-chat-top');top.append(el('strong',chat.title||'Untitled chat'),el('small',grouped?(chat.last_assistant?'Latest reply · ':'No reply · ')+chatTimeLabel(chat.updated):chatTimeLabel(chat.updated)));
  const preview=el('span',grouped?(chat.last_assistant||chat.last_user||'No reply yet'):chatPreviewText(chat),'recent-chat-preview');if(grouped)preview.classList.add('recent-chat-group-result');
  const meta=el('span',undefined,'recent-chat-meta');meta.append(el('span',chat.message_count+' messages'),chat.last_assistant?el('span','Has reply'):el('span','In progress'));const origin=chatWorkspaceFor(chat);if(origin){const project=el('span',origin.split(/[\\\\/]/).filter(Boolean).pop()||origin,'recent-chat-project');project.title='Project folder: '+origin;meta.append(project)}
  open.append(top,preview,meta);open.onclick=()=>loadChat(chat.id);
  const controls=el('span',undefined,'recent-chat-controls');const state=el('select',undefined,'recent-chat-state');state.setAttribute('aria-label','Work status for '+(chat.title||'chat'));
  for(const [value,label] of [['active','Active'],['parked','Parked'],['done','Done']]){const option=el('option',label);option.value=value;state.append(option)}state.value=chatState(chat.id);state.onchange=()=>setChatState(chat.id,state.value);
  const pin=el('button',pins.has(chat.id)?'★':'☆','recent-chat-pin');pin.type='button';pin.title=pins.has(chat.id)?'Unpin chat':'Pin chat to the top';pin.setAttribute('aria-label',(pins.has(chat.id)?'Unpin ':'Pin ')+(chat.title||'chat'));pin.setAttribute('aria-pressed',pins.has(chat.id)?'true':'false');pin.onclick=event=>{event.stopPropagation();const next=pinnedChatIds();if(next.has(chat.id))next.delete(chat.id);else next.add(chat.id);savePinnedChats(next);renderRecentChats()};
  const ref=el('button','⧉','recent-chat-ref');ref.type='button';ref.title='Thread reference @thread:'+chat.id+' — click to copy, Shift+click to insert into the prompt';ref.setAttribute('aria-label','Copy thread reference for '+(chat.title||'chat'));ref.onclick=event=>{event.stopPropagation();copyThreadRef(chat.id,event.shiftKey)};
  const remove=el('button','Delete','recent-chat-delete');
  remove.type='button';
  remove.setAttribute('aria-label','Delete '+(chat.title||'chat'));
  remove.onclick=event=>{event.stopPropagation();deleteConversation(chat,remove)};
  controls.append(state,pin,ref,remove);card.append(open,controls);parent.append(card)
 };
 const orderedGroups=items=>{const groups=new Map();for(const chat of items){const title=String(chat.title||'').replace(/\s+/g,' ').trim(),workspace=chatWorkspaceFor(chat),projectKey=workspace?workspace.replace(/[\\/]+$/,'').replace(/\\/g,'/').toLocaleLowerCase():'unknown',key=(title?title.toLocaleLowerCase():'untitled:'+chat.id)+'|'+projectKey;if(!groups.has(key))groups.set(key,{title,workspace,items:[]});groups.get(key).items.push(chat)}return [...groups.values()].map(group=>({...group,items:group.items.sort((a,b)=>Date.parse(b.updated||'')-Date.parse(a.updated||''))})).sort((a,b)=>Date.parse(b.items[0].updated||'')-Date.parse(a.items[0].updated||''))};
 const drawRecentGroups=items=>{for(const group of orderedGroups(items)){if(group.items.length<2||!group.title){group.items.forEach(chat=>draw(chat));continue}const id=chatGroupId(group.title.toLocaleLowerCase()+'|'+(group.workspace||'unknown')),expanded=expandedChatGroupIds().has(id),wrap=el('div',undefined,'recent-chat-group'),toggle=el('button',undefined,'recent-chat-group-toggle');toggle.type='button';toggle.setAttribute('aria-expanded',String(expanded));toggle.setAttribute('aria-label','Show '+group.items.length+' conversations titled '+group.title);if(group.items.some(chat=>chat.id===chatId))wrap.classList.add('contains-current');const copy=el('span',undefined,'recent-chat-group-copy');copy.append(el('strong',group.title,'recent-chat-group-name'),el('small',chatTimeLabel(group.items[0].updated)+' · '+group.items.length+' conversations'+(group.workspace?' · '+(group.workspace.split(/[\\/]+/).filter(Boolean).pop()||group.workspace):''),'recent-chat-group-meta'));const chevron=el('span',expanded?'⌃':'⌄','recent-chat-group-chevron');toggle.append(copy,chevron);const children=el('div',undefined,'recent-chat-group-children');children.hidden=!expanded;group.items.forEach(chat=>draw(chat,children,true));toggle.onclick=()=>{const open=children.hidden;children.hidden=!open;toggle.setAttribute('aria-expanded',String(open));chevron.textContent=open?'⌃':'⌄';const keys=expandedChatGroupIds();if(open)keys.add(id);else keys.delete(id);try{localStorage.setItem(expandedChatGroupsKey,JSON.stringify([...keys]))}catch{}};wrap.append(toggle,children);list.append(wrap)}};
 if(pinned.length){section('PINNED');pinned.forEach(chat=>draw(chat))}if(recent.length){section(query?'MORE MATCHES':chatStateFilter==='all'?'RECENT':chatStateFilter.toUpperCase());drawRecentGroups(recent)}
}
document.querySelectorAll('[data-chat-filter]').forEach(button=>button.addEventListener('click',()=>{chatStateFilter=button.dataset.chatFilter;renderRecentChats()}));
(function initRecentChatResize(){
 const list=$('#chatList'),handle=$('#chatListResize'),aside=document.querySelector('aside');if(!list||!handle||!aside)return;
 const key='mccode-recent-chat-height-v1',minimum=88;
 const maximum=()=>Math.max(minimum,Math.floor(Math.min(window.innerHeight*.55,(aside.clientHeight||window.innerHeight)*.55,560)));
 let preferred=180;try{const saved=Number(localStorage.getItem(key));if(Number.isFinite(saved)&&saved>=minimum)preferred=saved}catch{}
 const fitHeight=()=>{const panel=$('#conversationPanel'),panelBox=panel.getBoundingClientRect(),listBox=list.getBoundingClientRect(),handleStyle=getComputedStyle(handle),after=handle.getBoundingClientRect().height+(parseFloat(handleStyle.marginTop)||0)+(parseFloat(handleStyle.marginBottom)||0)+2,room=Math.max(48,Math.floor(panelBox.bottom-listBox.top-after)),minFit=Math.min(minimum,room),height=Math.max(minFit,Math.min(preferred,room));list.style.minHeight=minFit+'px';list.style.height=height+'px';list.style.flex='0 0 '+height+'px';handle.setAttribute('aria-valuemin',String(minFit));handle.setAttribute('aria-valuenow',String(height));handle.setAttribute('aria-valuemax',String(maximum()));return height};
 const setHeight=(raw,save=false)=>{preferred=Math.round(Math.max(minimum,Math.min(maximum(),raw)));const height=fitHeight();if(save)try{localStorage.setItem(key,String(preferred))}catch{}return height};
 setHeight(preferred);window.addEventListener('resize',()=>setHeight(preferred));if(window.ResizeObserver){const observer=new ResizeObserver(()=>fitHeight());observer.observe($('#conversationPanel'));}
 let drag=null;
 handle.addEventListener('pointerdown',event=>{if(event.button!==0)return;drag={pointerId:event.pointerId,y:event.clientY,height:list.getBoundingClientRect().height};handle.setPointerCapture(event.pointerId);event.preventDefault()});
 handle.addEventListener('pointermove',event=>{if(drag&&drag.pointerId===event.pointerId)setHeight(drag.height+event.clientY-drag.y)});
 const finish=event=>{if(!drag||event.pointerId!==drag.pointerId)return;setHeight(list.getBoundingClientRect().height,true);drag=null};
 handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',finish);
 handle.addEventListener('keydown',event=>{const current=list.getBoundingClientRect().height,step=event.shiftKey?64:24;let next;if(event.key==='ArrowUp')next=current-step;else if(event.key==='ArrowDown')next=current+step;else if(event.key==='Home')next=minimum;else if(event.key==='End')next=maximum();else return;event.preventDefault();setHeight(next,true)});
})();
 (function initSidebarResize(){
 const aside=document.querySelector('aside'),body=document.body;if(!aside)return;
 const key='mccode-sidebar-width-v1',minimum=220,maximum=()=>Math.max(minimum,Math.floor(Math.min(440,window.innerWidth*.4)));
 const handle=document.createElement('div');handle.className='sidebar-width-resize';handle.setAttribute('role','separator');handle.setAttribute('aria-orientation','vertical');handle.setAttribute('aria-label','Resize navigation sidebar');handle.setAttribute('aria-controls','chatList');handle.setAttribute('tabindex','0');handle.title='Drag to resize navigation · use Left and Right arrows · double-click to reset';aside.append(handle);
 let preferred=245;try{const saved=Number(localStorage.getItem(key));if(Number.isFinite(saved)&&saved>=minimum)preferred=saved}catch{}
 const apply=(raw,save=false)=>{const width=Math.round(Math.max(minimum,Math.min(maximum(),raw)));body.style.setProperty('--sidebar-width',width+'px');handle.setAttribute('aria-valuemin',String(minimum));handle.setAttribute('aria-valuemax',String(maximum()));handle.setAttribute('aria-valuenow',String(width));handle.setAttribute('aria-valuetext',width+' pixels');if(save){preferred=width;try{localStorage.setItem(key,String(width))}catch{}}return width};
 apply(preferred);window.addEventListener('resize',()=>apply(preferred));let drag=null;
 handle.addEventListener('pointerdown',event=>{if(event.button!==0)return;drag={pointerId:event.pointerId,x:event.clientX,width:aside.getBoundingClientRect().width};handle.setPointerCapture(event.pointerId);event.preventDefault()});
 handle.addEventListener('pointermove',event=>{if(drag&&drag.pointerId===event.pointerId)apply(drag.width+event.clientX-drag.x)});
 const finish=event=>{if(!drag||drag.pointerId!==event.pointerId)return;apply(aside.getBoundingClientRect().width,true);drag=null};handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',finish);
 handle.addEventListener('keydown',event=>{const step=event.shiftKey?48:16,current=aside.getBoundingClientRect().width;let next;if(event.key==='ArrowLeft')next=current-step;else if(event.key==='ArrowRight')next=current+step;else if(event.key==='Home')next=minimum;else if(event.key==='End')next=maximum();else return;event.preventDefault();apply(next,true)});
 handle.addEventListener('dblclick',()=>apply(245,true));
 })();
 (function initSidebarToolsResize(){
 const aside=document.querySelector('aside'),handle=$('#sidebarToolsResize'),tools=$('#sidebarTools');if(!aside||!handle||!tools)return;
 const key='mccode-sidebar-tools-height-v1',minimum=96;
 const defaultHeight=()=>Math.floor(Math.min(window.innerHeight*(window.innerHeight<=820?0.30:0.38),420));
 const availableHeight=()=>{const asideStyle=getComputedStyle(aside);let room=aside.clientHeight-(parseFloat(asideStyle.paddingTop)||0)-(parseFloat(asideStyle.paddingBottom)||0);for(const child of aside.children){if(child===tools||child===handle||child.classList.contains('sidebar-width-resize'))continue;const style=getComputedStyle(child);room-=child.getBoundingClientRect().height+(parseFloat(style.marginTop)||0)+(parseFloat(style.marginBottom)||0)}const style=getComputedStyle(handle);room-=handle.getBoundingClientRect().height+(parseFloat(style.marginBottom)||0);return Math.max(minimum,Math.floor(room))};
 let preferred=defaultHeight();try{const saved=Number(localStorage.getItem(key));if(Number.isFinite(saved)&&saved>=minimum)preferred=saved}catch{}
 const setHeight=(raw,save=false)=>{const maximum=availableHeight(),height=Math.round(Math.max(minimum,Math.min(maximum,raw)));tools.style.maxHeight=height+'px';handle.setAttribute('aria-valuemin',String(minimum));handle.setAttribute('aria-valuemax',String(maximum));handle.setAttribute('aria-valuenow',String(Math.round(tools.getBoundingClientRect().height)));handle.setAttribute('aria-valuetext',Math.round(tools.getBoundingClientRect().height)+' pixels of tools visible');if(save){preferred=height;try{localStorage.setItem(key,String(height))}catch{}}return height};
 const refresh=()=>setHeight(preferred);setTimeout(refresh,0);window.addEventListener('resize',refresh);
 let drag=null;handle.addEventListener('pointerdown',event=>{if(event.button!==0)return;drag={pointerId:event.pointerId,y:event.clientY,height:tools.getBoundingClientRect().height};handle.setPointerCapture(event.pointerId);event.preventDefault()});
 handle.addEventListener('pointermove',event=>{if(drag&&drag.pointerId===event.pointerId)setHeight(drag.height-(event.clientY-drag.y))});
 const finish=event=>{if(!drag||drag.pointerId!==event.pointerId)return;setHeight(tools.getBoundingClientRect().height,true);drag=null};handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',finish);
 handle.addEventListener('keydown',event=>{const step=event.shiftKey?64:24,current=tools.getBoundingClientRect().height;let next;if(event.key==='ArrowUp')next=current+step;else if(event.key==='ArrowDown')next=current-step;else if(event.key==='Home')next=availableHeight();else if(event.key==='End')next=minimum;else return;event.preventDefault();setHeight(next,true)});
 handle.addEventListener('dblclick',()=>{preferred=defaultHeight();setHeight(preferred,true)});
 if(window.ResizeObserver){const observer=new ResizeObserver(refresh);for(const child of aside.children)if(child!==tools&&child!==handle&&!child.classList.contains('sidebar-width-resize'))observer.observe(child);new MutationObserver(records=>{for(const record of records)for(const child of record.addedNodes)if(child instanceof Element&&child!==tools&&child!==handle&&!child.classList.contains('sidebar-width-resize'))observer.observe(child);refresh()}).observe(aside,{childList:true});}
 new MutationObserver(refresh).observe(aside,{attributes:true,attributeFilter:['class']});
 })();
async function refreshChats(){const seen=new Set();recentChatItems=(await api('/chats')).filter(c=>c&&c.id&&!seen.has(c.id)&&seen.add(c.id));const sel=$('#chats');sel.replaceChildren();if(!recentChatItems.length){const o=el('option','No chats yet');o.value='';o.disabled=true;o.selected=true;sel.append(o)}else{if(!chatId||!recentChatItems.some(c=>c.id===chatId)){const ph=el('option','Recent chats…');ph.value='';ph.disabled=true;ph.selected=true;sel.append(ph)}for(const c of recentChatItems){const o=el('option',c.title);o.value=c.id;if(c.id===chatId)o.selected=true;sel.append(o)}}renderRecentChats();localStorage.setItem('mccode-chat-list-updated',String(Date.now()))}
$('#chatSearch').oninput=renderRecentChats;
function threadRef(id=chatId){return '@thread:'+id}
function copyThreadRef(id=chatId,insert=false){if(!id)return;const ref=threadRef(id);if(insert){const p=$('#prompt');p.value=(p.value?p.value.replace(/\s+$/,'')+' ':'')+ref+' ';saveDraft();p.focus();toast('Inserted '+ref+' into the prompt');return}navigator.clipboard.writeText(ref).then(()=>toast('Copied '+ref+' — paste in any chat to reference this thread')).catch(()=>toast('Could not copy '+ref))}
function updateThreadBadge(){const b=$('#threadBadge');if(!b)return;if(!chatId){b.hidden=true;return}b.hidden=false;b.textContent='⧉ '+chatId.slice(0,8);b.title='Thread ID '+chatId+' — click to copy @thread:'+chatId+' (Shift+click inserts into the prompt)'}
$('#threadBadge')?.addEventListener('click',e=>copyThreadRef(chatId,e.shiftKey));
function draftKey(id=chatId){return 'mccode-draft:'+(id||'new')}
function saveDraft(id=chatId){resizeComposer();localStorage.setItem(draftKey(id),$('#prompt').value)}
function restoreDraft(id=chatId){$('#prompt').value=localStorage.getItem(draftKey(id))||'';resizeComposer()}
function renderHistory(messages,generation=chatSwitchRequest){window.mcSessionArtifacts?.load(chatId,messages,[]);const rows=messages.map((m,index)=>({m,index})).filter(({m})=>(m.role==='user'||m.role==='assistant')&&m.content),conversation=$('#conversation'),isCurrent=()=>generation===chatSwitchRequest;let start=Math.max(0,rows.length-80);const renderChunk=async()=>{const chunk=rows.slice(start,Math.min(rows.length,start+80));for(let i=0;i<chunk.length;i++){if(!isCurrent())return false;message(chunk[i].m.role,chunk[i].m.content,chunk[i].index);if(i&&i%20===0){await new Promise(requestAnimationFrame);if(!isCurrent())return false}}if(isCurrent()&&start>0)addEarlier();return isCurrent()};const earlier=()=>{if(!isCurrent()||start<=0)return;const oldHeight=conversation.scrollHeight,anchor=conversation.firstElementChild,nextStart=Math.max(0,start-80),chunk=rows.slice(nextStart,start);start=nextStart;for(const row of chunk){if(!isCurrent())return;const node=message(row.m.role,row.m.content,row.index);if(anchor&&anchor.parentNode===conversation)conversation.insertBefore(node,anchor);else{node.remove();return}}conversation.scrollTop+=conversation.scrollHeight-oldHeight;if(start>0)addEarlier()};const addEarlier=()=>{if(!isCurrent()||conversation.querySelector('.load-earlier'))return;const button=el('button','Load earlier messages','load-earlier');button.onclick=()=>{if(!isCurrent())return;button.remove();earlier()};const anchor=conversation.firstElementChild;if(anchor&&anchor.parentNode===conversation)conversation.insertBefore(button,anchor);else conversation.prepend(button)};return renderChunk()}
async function loadChat(id,saveCurrent=true,guard=null,requestGeneration=null){if(busy){toast('Stop the current run before switching chats.');return false}const generation=requestGeneration??++chatSwitchRequest,isCurrent=()=>generation===chatSwitchRequest&&(!guard||guard());if(!isCurrent())return false;if(saveCurrent)saveDraft();const c=await api('/chats/'+id);if(!isCurrent())return false;if(id!==chatId)resetKaggleSelection();window.mcCloseConversationSearch?.();chatId=id;setTeamMode(!!c.team,{manager:c.team_manager});chatWorkspacePath=chatWorkspaceFor(c);updateThreadBadge();syncChatWorkspaceNotice();localStorage.setItem('mccode-chat',id);renderRecentChats();goalHide();if(c.goal)goalShow({goal:c.goal.text,persistent:c.goal.persistent,goal_started:c.goal.started||0,goal_elapsed_ms:c.goal.elapsed_ms,goal_running_since:c.goal.running_since,goal_paused:c.goal.paused??true});h2Reset();$('#title').textContent=c.title;resetTransientRunUi();$('#conversation').replaceChildren();window.mcSessionArtifacts?.reset(id);const rendered=await renderHistory(c.messages,generation);if(!rendered||!isCurrent())return false;ctxEstimate(c.messages,c.working_context);restoreProgress(c.events||[]);restoreErrors(c.events||[]);await refreshChats();if(!isCurrent())return false;renderQueue(c.queue||{items:[]});restoreDraft();return true}
const kaggleProfileId='kaggle-qwen4-35b-direct';
let kaggleBusy=false;
function isKaggleSelected(){return $('#profile')?.value==='kaggle-qwen4-35b-direct'}
let quotaTimer=null,quotaRequest=false,quotaReading=null,quotaFailed=false;
let kaggleLastReply=0;
function kaggleTime(seconds){
 const n=Math.max(0,Math.ceil(seconds));
 return [Math.floor(n/3600),Math.floor(n%3600/60),n%60].map(x=>String(x).padStart(2,'0')).join(':');
}
function renderKaggleMeter(){
 const meter=$('#kaggleNotice');
 if(!meter||meter.hidden)return;
 const clock=$('#kaggleClock'),state=$('#kaggleState'),idle=$('#kaggleIdle');
 const q=quotaReading,now=Date.now()/1000;
 if(!q){clock.textContent=quotaFailed?'Unavailable':'Checking…';state.textContent=quotaFailed?'Will retry automatically':'Checking Kaggle quota';idle.hidden=true;return}
 const age=Math.max(0,now-q.checked);
 const expired=age>90||quotaFailed;
 const live=['running','idle','generating','stopping'].includes(q.state);
 const elapsed=live&&!expired?age:0;
 clock.textContent=kaggleTime(q.remaining-elapsed);
 clock.title='Kaggle reported '+kaggleTime(q.remaining)+' at '+new Date(q.checked*1000).toLocaleTimeString()+' · '+kaggleTime(q.total)+' weekly allowance · Reset '+new Date(q.resets).toLocaleString();
 const labels={off:'GPU off',queued:'Queued',running:'GPU running',idle:'GPU ready',stopping:'Shutting down',generating:'Generating',unknown:'Session status unknown'};
 const deadline=kaggleLastReply&&q.checked<kaggleLastReply+3?kaggleLastReply+600:q.idle_until;
 const waiting=deadline&&deadline>now&&!kaggleBusy;
 state.textContent=expired?'Last reported · retrying':waiting?'GPU ready':kaggleBusy&&q.state==='off'?'Connecting…':q.state==='idle'&&!kaggleBusy?'Checking shutdown':labels[q.state]||q.state;
 idle.hidden=!waiting||expired;
 if(waiting)idle.textContent='Idle shutdown '+kaggleTime(Math.min(600,deadline-now)).slice(3);
 $('#kaggleQuotaLabel').textContent=expired?'Last GPU balance':live?'Est. GPU time left this week':'GPU time left this week';
}
async function refreshKaggleMeter(){
 if(quotaRequest||$('#kaggleNotice')?.hidden)return;
 quotaRequest=true;
 try{
  const q=await api('/kaggle/quota');
  if(!Number.isFinite(q.remaining)||!q.checked)throw Error();
  quotaReading=q;quotaFailed=false;
 }catch{quotaFailed=true}
 finally{quotaRequest=false;renderKaggleMeter()}
}
function kaggleNotice(){
 let note=$('#kaggleNotice');
 if(!note){
  note=el('div',undefined,'kaggle-notice');
  note.id='kaggleNotice';
  note.innerHTML='<div class="kg-line"><span id="kaggleQuotaLabel">GPU time left this week</span><strong id="kaggleClock" role="timer">Checking…</strong><span id="kaggleState"></span><b id="kaggleIdle" hidden></b></div><div class="kg-note">Only submitted text goes to Kaggle. Cold starts take several minutes. Auto-stop after 10 idle minutes.</div>';
  $('#prompt').before(note);
 }
 note.hidden=!isKaggleSelected()&&!kaggleBusy;
 if(note.hidden){clearInterval(quotaTimer);quotaTimer=null;return}
 if(!quotaTimer){
  let ticks=0;
  quotaTimer=setInterval(()=>{renderKaggleMeter();if(++ticks%30===0)refreshKaggleMeter()},1000);
  refreshKaggleMeter();
 }
 renderKaggleMeter();
}
function resetKaggleSelection(){
 if(!isKaggleSelected())return;
 $('#profile').value=cfg.default_profile||cfg.profiles[0]?.id||'';
 $('#profile').dispatchEvent(new Event('change',{bubbles:true}));
}
async function refreshConfig(tries=3){const previous=$('#profile').value;let last;for(let i=0;i<tries;i++){try{cfg=await api('/config');last=null;break}catch(e){last=e;await new Promise(r=>setTimeout(r,1500))}}if(last)throw last;$('#autoFallbackTop').checked=!!cfg.auto_fallback;const h2=$('#h2Toggle');if(h2&&!h2.disabled){h2.checked=cfg.h2_enabled===true;if(!h2.checked)hideTrialReports()}$('#workspace').textContent=cfg.workspace;updateWorkspaceSummary(cfg.workspace);syncChatWorkspaceNotice();$('#profile').replaceChildren();for(const p of cfg.profiles){const o=el('option',p.name||p.id);o.value=p.id;$('#profile').append(o)}if(cfg.kaggle_direct_available)$('#profile').append(new Option('Qwen4 35B · Kaggle T4 ×2',kaggleProfileId));applyModelHealth();$('#profile').value=Array.from($('#profile').options).some(o=>o.value===previous)?previous:cfg.default_profile;kaggleNotice();if(previous!==$('#profile').value)resetModelIndicator();ctxRender();document.dispatchEvent(new CustomEvent('mccode:config-loaded',{detail:{profile:$('#profile').value}}))}
let pingSeq=0;
async function pingModel(id = $('#profile').value) {
  if(id===kaggleProfileId){toast('Kaggle starts only when you send a message.');return {ok:false,error:'Manual send only'}}
  if (!cfg) return {ok:false, error:'Settings are not loaded'};
  if (!id) return {ok:false, error:'No model profile is selected'};
  const dot = $('#modelDot');
  const isSelected = id === $('#profile').value;
  const sequence = isSelected ? ++pingSeq : null;
  if (isSelected) {
    dot.className = 'testing';
    dot.title = 'Testing selected model…';
    dot.setAttribute('aria-busy', 'true');
  }

  let result;
  try {
    const response = await fetch('/api/ping?profile=' + encodeURIComponent(id), {
      method:'POST',
      headers: {'X-McCode':'1'},
      cache: 'no-store'
    });
    result = await response.json();
  } catch (error) {
    result = {ok:false, error:error.message};
  }

  if (isSelected && sequence === pingSeq && id === $('#profile').value) {
    dot.className = result.ok ? 'up' : 'down';
    dot.title = result.ok ? 'Model responded. Click to test again.' :
      'Model test failed: ' + (result.error || result.detail || 'No valid reply');
    dot.setAttribute('aria-label', dot.title);
    dot.removeAttribute('aria-busy');
    dot.dataset.result = sequence;
    modelHealth[id] = result;
    window.mcModelHealth = modelHealth;
    applyModelHealth();
    document.dispatchEvent(new CustomEvent('mccode:model-health'));
  }
  return result;
}
function resetModelIndicator() {
  ++pingSeq;
  const dot = $('#modelDot');
  dot.className = '';
  dot.title = 'Test selected model';
  dot.setAttribute('aria-label', dot.title);
  dot.removeAttribute('aria-busy');
  delete dot.dataset.result;
}

let modelHealth = {};
function applyModelHealth() {
  const select = $('#profile');
  if (!select) return;
  for (const o of select.options) {
    const h = modelHealth[o.value];
    o.className = h ? (h.ok ? 'profile-up' : 'profile-down') : '';
    o.title = h ? (h.ok ? 'Responded in the latest check' : 'Not responding: ' + (h.error || 'no reply')) : '';
  }
  const dot = $('#modelDot'), h = modelHealth[select.value];
  if (h && !dot.classList.contains('testing')) {
    dot.className = h.ok ? 'up' : 'down';
    dot.title = h.ok ? 'Model responded. Click to test again.' : 'Model test failed: ' + (h.error || 'No valid reply');
    dot.setAttribute('aria-label', dot.title);
  }
}
let modelHealthTimer = null;
async function pollModelHealth(force = false) {
  try {
    const response = await fetch('/api/profiles/health' + (force ? '?force=1' : ''), {
      headers: {'X-McCode':'1'},
      cache: 'no-store'
    });
    const data = await response.json();
    if (data && data.profiles) {
      modelHealth = data.profiles;
      window.mcModelHealth = modelHealth;
      applyModelHealth();
      document.dispatchEvent(new CustomEvent('mccode:model-health'));
      // While the server-side sweep is still running, re-poll so fresh
      // results mark the dropdown as they land.
      if (data.pending > 0 && !modelHealthTimer) {
        modelHealthTimer = setTimeout(() => { modelHealthTimer = null; pollModelHealth(); }, 6000);
      }
    }
  } catch (error) {}
}

$('#modelDot').addEventListener('click', () => {
  if (!$('#modelDot').classList.contains('testing')) void pingModel();
});
$('#profile').onchange=()=>{kaggleNotice();contextBudgetDraftChanged();resetModelIndicator();applyModelHealth();renderRunpodComposerGate()};
$('#autoFallbackTop').onchange=async()=>{try{cfg.auto_fallback=$('#autoFallbackTop').checked;await api('/config',cfg);$('#autoFallback').checked=cfg.auto_fallback;toast('Model fallback '+(cfg.auto_fallback?'on':'off'))}catch(e){toast(e.message);$('#autoFallbackTop').checked=!$('#autoFallbackTop').checked}};

{const h2=$('#h2Toggle');if(h2)h2.onchange=async()=>{const enabled=h2.checked;if(!enabled)hideTrialReports();h2.disabled=true;try{await api('/config/harness2',{enabled});await refreshConfig();toast(enabled?'Harness² enabled':'Single-agent mode enabled')}catch(e){h2.checked=cfg.h2_enabled===true;toast(e.message)}finally{h2.disabled=false}};}
function running(v){if(!v)kaggleBusy=false;busy=v;kaggleNotice();$('#attachBtn').disabled=v;$('#send').textContent=kaggleBusy?'Waiting…':'Send ↑';$('#send').hidden=v&&!kaggleBusy;$('#steer').hidden=$('#queueBtn').hidden=!v||kaggleBusy;$('#stop').hidden=!v;$('#profile').disabled=false;renderRunpodComposerGate();}
function workspaceLooksLikeBuildOutput(entries){const files=entries.filter(item=>!item.directory),dirs=entries.filter(item=>item.directory),buildNames=new Set(['backup','release','releases','dist','build','builds','exe-stage','exe-release','compile-cache','artifacts','out','target']),sourceDirs=new Set(['src','source','app','lib','mccode','web','tests','test','server','scripts']),sourceFiles=files.filter(item=>/\.(?:py|pyw|js|jsx|ts|tsx|mjs|cjs|html|css|scss|dart|rs|go|java|kt|kts|cs|fs|swift|rb|php|vue|svelte)$/i.test(item.name||'')),manifests=new Set(['pyproject.toml','requirements.txt','setup.py','pipfile','environment.yml','package.json','tsconfig.json','bun.lockb','pnpm-lock.yaml','pubspec.yaml','cargo.toml','go.mod','pom.xml','build.gradle','build.gradle.kts','package.swift','gemfile']),hasSource=files.some(item=>manifests.has((item.name||'').toLowerCase())||/\.(?:sln|csproj)$/i.test(item.name||''))||sourceFiles.length||dirs.some(item=>sourceDirs.has((item.name||'').toLowerCase())),buildCount=dirs.filter(item=>buildNames.has((item.name||'').toLowerCase())).length;return files.length<=4&&buildCount>=2&&!hasSource}
async function workspaceTaskApproval(allowPausedRun=false){const workspace=String(cfg?.workspace||'').trim();if(!workspace)return false;let listing;try{listing=await api('/files?path='+encodeURIComponent(workspace))}catch{return false}if(!workspaceLooksLikeBuildOutput(listing.entries||[]))return false;let paired=null;const leaf=workspace.replace(/[\\/]+$/,'').split(/[\\/]/).pop()||'',base=leaf.replace(/(?:[-_.\s]+build(?:[-_.\s]+fast)?|[-_.\s]+(?:dist|release|artifacts?|output))$/i,'').trim();if(base&&base.toLowerCase()!==leaf.toLowerCase()){try{const siblings=await api('/files?path='+encodeURIComponent(listing.parent||'')),candidate=(siblings.entries||[]).find(item=>item.directory&&(item.name||'').toLowerCase()===base.toLowerCase());if(candidate){const source=await api('/files?path='+encodeURIComponent(candidate.path)),entries=source.entries||[],hasFiles=entries.some(item=>!item.directory&&/\.(?:py|pyw|js|jsx|ts|tsx|mjs|cjs|html|css|scss|dart|rs|go|java|kt|kts|cs|fs|swift|rb|php|vue|svelte)$/i.test(item.name||'')),hasDirs=entries.some(item=>item.directory&&new Set(['src','source','app','lib','mccode','web','tests','test','server','scripts']).has((item.name||'').toLowerCase())),hasManifest=entries.some(item=>new Set(['pyproject.toml','requirements.txt','setup.py','pipfile','environment.yml','package.json','tsconfig.json','bun.lockb','pnpm-lock.yaml','pubspec.yaml','cargo.toml','go.mod','pom.xml','build.gradle','build.gradle.kts','package.swift','gemfile']).has((item.name||'').toLowerCase()));if(hasFiles||hasDirs||hasManifest)paired={path:candidate.path,name:candidate.name}}}catch{}}
 let dialog=document.querySelector('#workspaceSourceGuard');if(!dialog){dialog=el('dialog',undefined,'workspace-source-guard');dialog.id='workspaceSourceGuard';dialog.setAttribute('aria-labelledby','workspaceSourceTitle');const head=el('div',undefined,'workspace-source-head'),mark=el('span','↗','workspace-source-mark'),title=el('h2','This looks like build output','');title.id='workspaceSourceTitle';head.append(mark,title);const copy=el('p','The selected folder contains build or release artifacts with little editable source. A coding task here may change files that do not rebuild the app.','workspace-source-copy'),location=el('code',workspace,'workspace-source-path'),actions=el('div',undefined,'workspace-source-actions');const cancel=el('button','Keep my draft','workspace-source-cancel'),choose=el('button','Choose a folder','workspace-source-choose');actions.append(cancel,choose);if(paired){const switchButton=el('button','Switch to '+paired.name,'workspace-source-switch');actions.prepend(switchButton);switchButton.onclick=async()=>{if(busy)return toast('Wait for the active task to finish before changing the project folder.');switchButton.disabled=true;try{await selectProjectFolder(paired.path);dialog.close();toast('Source folder selected. Review your draft, then send it when ready.')}catch(error){toast('Could not switch folders: '+error.message)}finally{switchButton.disabled=false}}}const use=el('button','Use this folder for this request','workspace-source-use');use.title='Explicitly allow one request to target the selected build-output folder';actions.append(use);const note=el('small',busy?'A task is already running. Wait for it to finish before queueing work in a build folder.':'No request is sent until you choose an action.','workspace-source-note');dialog.append(head,copy,location,actions,note);document.body.append(dialog);cancel.onclick=()=>dialog.close();choose.onclick=()=>{dialog.close();document.querySelector('#workspace')?.click()};use.onclick=()=>{dialog.returnValue='allow_build_output';dialog.close()}}
 dialog.returnValue='';const blockedByRun=busy&&!allowPausedRun;dialog.querySelector('.workspace-source-use').disabled=blockedByRun;dialog.querySelector('.workspace-source-choose').disabled=busy;dialog.querySelector('.workspace-source-switch')?.toggleAttribute('disabled',busy);dialog.querySelector('.workspace-source-note').textContent=blockedByRun?'A task is already running. Wait for it to finish before queueing work in a build folder.':'No request is sent until you choose an action.';dialog.showModal();await new Promise(resolve=>dialog.addEventListener('close',resolve,{once:true}));return dialog.returnValue==='allow_build_output'?true:null}
async function send(assistMode=''){
 if(busy){if(!$('#prompt').value.trim())return;return submitFollowup('steer')}
 const selected=$('#profile').value,direct=selected===kaggleProfileId;
 if(kaggleBusy||direct&&busy)return toast('Wait for the current reply before sending another message.');
 if(direct&&(pendingImages.length||teamModeActive()||$('#goalLoop').checked))return toast('Kaggle accepts a single text message. Remove images and turn off Goal and Team.');
 let text=$('#prompt').value.trim();if(!text&&!pendingImages.length)return;const buildApproval=await workspaceTaskApproval();if(buildApproval===null)return;if(!(await ensureRunpodReadyForRequest()))return;if(chatWorkspacePath&&!(await verifyChatWorkspace()))return;if(busy)return toast('A run started. Send again to steer it.');if(!direct&&!cfg.profiles.length){showSettings();return}if(!text&&pendingImages.length)text='Please inspect the attached image'+(pendingImages.length===1?'':'s')+' and help me with it.';const images=pendingImages.map(({name,dataUrl})=>({name,data_url:dataUrl}));const content=[{type:'text',text},...images.flatMap(image=>[{type:'text',text:'Attached image: '+image.name},{type:'image_url',image_url:{url:image.dataUrl}}])];if(selected!==$('#profile').value||busy)return toast('Selection changed. Send again to confirm the current model.');
 const priorDraft=draftKey();kaggleBusy=direct;running(true);status('Starting…');try{const r=await api('/run',{harness2:$('#h2Toggle').checked,evidence_capsule:!!document.getElementById('evidenceCapsule')?.checked,chat_id:chatId,workspace:cfg.workspace,message:text,images,profile:selected,kaggle_direct:direct,goal:$('#goalLoop').checked,persistent:$('#persistLoop').checked,pc_assist:typeof assistMode==='string'?assistMode:'',allow_build_output:buildApproval,team:teamModeActive()});if(r.goal){$('#goalLoop').checked=false;$('#persistLoop').checked=false;}chatId=r.chat_id;setTeamMode(!!r.team,{manager:r.team_manager});updateThreadBadge();localStorage.setItem('mccode-chat',chatId);rememberChatWorkspace(chatId,cfg?.workspace);chatWorkspacePath=cfg?.workspace||'';syncChatWorkspaceNotice();$('#prompt').value='';pendingImages.forEach(image=>URL.revokeObjectURL(image.preview));pendingImages=[];renderPendingImages();resizeComposer();localStorage.removeItem(priorDraft);localStorage.removeItem(draftKey(chatId));message('user',content,r.history_count-1);runId=r.run_id;$('#title').textContent=text.slice(0,70);await refreshChats();localStorage.setItem('mccode-run',JSON.stringify(r));connectRun(r)}catch(e){running(false);status('Could not start');toast(e.message)}}
const partials=new Map(),pendingDeltas=new Map();let deltaFrame=0;
function flushDeltas(){if(deltaFrame){cancelAnimationFrame(deltaFrame);deltaFrame=0}const stick=atConversationBottom();for(const [id,text]of pendingDeltas){let m=partials.get(id);if(!m){m=message('assistant','');partials.set(id,m)}const body=m.querySelector('.body');if(body.lastChild?.nodeType===Node.TEXT_NODE)body.lastChild.appendData(text);else body.append(document.createTextNode(text))}pendingDeltas.clear();keepConversationScroll(stick)}
function appendDelta(e){pendingDeltas.set(e.id,(pendingDeltas.get(e.id)||'')+e.content);if(!deltaFrame)deltaFrame=requestAnimationFrame(flushDeltas)}
function resetTransientRunUi(){if(deltaFrame){cancelAnimationFrame(deltaFrame);deltaFrame=0}pendingDeltas.clear();partials.clear();agentWorkPanels.clear();currentAgentWorkPanel=null;privatePermissionCards.clear()}
let sseRecoveryTimer=null,sseRecoveryAttempts=0;
function finishDisconnectedRun(){if(source){source.close();source=null}if(sseRecoveryTimer){clearTimeout(sseRecoveryTimer);sseRecoveryTimer=null}localStorage.removeItem('mccode-run');running(false);goalFinish();status('Run connection ended');window.mcCrossDeviceSync?.invalidate(chatId);window.mcCrossDeviceSync?.poll();refreshChats().catch(()=>{})}
function scheduleSseRecovery(expectedRun){if(sseRecoveryTimer||sseRecoveryAttempts>=4)return;const attempt=++sseRecoveryAttempts;sseRecoveryTimer=setTimeout(async()=>{sseRecoveryTimer=null;try{const active=await api('/runs');if(!active.some(r=>r.run_id===expectedRun)){finishDisconnectedRun();return}if(attempt<4)scheduleSseRecovery(expectedRun);else status('Connection interrupted. Waiting for the server to reconnect…')}catch(e){if(attempt<4)scheduleSseRecovery(expectedRun)}},Math.min(8000,1000*attempt))}
const privatePermissionCards = new Map();
function privatePermissionEvent(e, activeRunId) {
  const key = e.permission_id;
  if (e.type === 'private_permission_resolved') {
    privatePermissionCards.get(key)?.remove();
    privatePermissionCards.delete(key);
    return;
  }
  if (e.type !== 'private_permission' || privatePermissionCards.has(key)) return;
  const stick = atConversationBottom();
  const card = el('section', undefined, 'message assistant');
  card.setAttribute('aria-label', 'Private solver permission request');
  const body = el('div', undefined, 'body');
  body.append(el('strong', 'Private solver requests permission'), el('p', e.title),
              el('p', 'Workspace: ' + e.workspace));
  if (e.detail && e.detail !== '{}') body.append(el('pre', e.detail));
  const allow = el('button', 'Allow once');
  const decline = el('button', 'Decline');
  const submit = async action => {
    allow.disabled = decline.disabled = true;
    try {
      await api('/runs/' + activeRunId + '/private-permission/' + key, {action});
    } catch (error) {
      allow.disabled = decline.disabled = false;
      toast(error.message);
    }
  };
  allow.onclick = () => submit('allow_once');
  decline.onclick = () => submit('reject_once');
  body.append(allow, decline);
  card.append(body);
  privatePermissionCards.set(key, card);
  $('#conversation').append(card);
  status('Private solver is waiting for your permission');
  keepConversationScroll(stick);
}
function confidenceEvent(e){
 const counts=e.counts||{},total=(counts.verified||0)+(counts.inference||0)+(counts.unknown||0);
 if(!total)return;
 const stick=atConversationBottom();
 const card=el('div',undefined,'confidence-badge');
 card.append(el('strong','Confidence: '+(e.badge||'unverified')));
 card.append(el('span',(counts.verified||0)+' verified · '+(counts.inference||0)+' inference · '+(counts.unknown||0)+' unknown'));
 card.title='Evidence-linked confidence labels. Verified means the response cited tool, test, screenshot or file evidence observed in this run.';
 $('#conversation').append(card);keepConversationScroll(stick);
}
function capsuleProofEvent(e){
 const stick=atConversationBottom();$('.welcome')?.remove();
 const card=el('article',undefined,'proof-card');
 const trust=e.trust||{},score=trust.score??'—';
 const head=el('div',undefined,'proof-card-head');
 head.append(el('strong','Reality Capsule sealed'),el('span',score+'/100 trust','proof-score'));
 const detail=el('p','Status: '+(e.status||'completed')+' · Capsule '+String(e.capsule_id||'').slice(0,18)+' · hash-chained local evidence','proof-detail');
 const actions=el('div',undefined,'proof-actions');
 const open=el('button','Open proof tools');open.type='button';open.onclick=()=>window.McLab?.openSurface?.('capsules');
 const verify=el('button','Verify chain');verify.type='button';
 const exportButton=el('button','Export .mcapsule');exportButton.type='button';
 const result=el('small','','proof-result');
 const capsuleApi=async suffix=>{
  const ws=encodeURIComponent(chatWorkspacePath||cfg?.workspace||'');
  return api('/innovations/capsules/'+encodeURIComponent(e.capsule_id)+suffix+(ws?'?workspace='+ws:''),{});
 };
 verify.onclick=async()=>{verify.disabled=true;try{const row=await capsuleApi('/verify');result.textContent=row.valid?'Chain verified · '+row.entries+' events':'Chain invalid: '+(row.errors||[]).join('; ')}catch(error){result.textContent=error.message}finally{verify.disabled=false}};
 exportButton.onclick=async()=>{exportButton.disabled=true;try{const row=await capsuleApi('/export');result.textContent='Exported '+row.path+' ('+Math.round((row.bytes||0)/1024)+' KB)'}catch(error){result.textContent=error.message}finally{exportButton.disabled=false}};
 actions.append(open,verify,exportButton);
 card.append(head,detail,actions,result);
 $('#conversation').append(card);keepConversationScroll(stick);
 status(e.message||'Reality capsule finished');
}
function connectRun(r){kaggleBusy=!!r.kaggle;if('team' in r)setTeamMode(!!r.team,{manager:r.team_manager});if(source)source.close();if(sseRecoveryTimer){clearTimeout(sseRecoveryTimer);sseRecoveryTimer=null}sseRecoveryAttempts=0;runId=r.run_id;chatId=r.chat_id;updateThreadBadge();chatWorkspacePath=chatWorkspaceFor(chatId);syncChatWorkspaceNotice();running(true);replyScroll.start(r.run_id);ensureAgentWorkPanel(r);if(r.goal)goalShow(r);else goalHide();source=new EventSource('/api/events/'+runId);source.onopen=()=>{sseRecoveryAttempts=0};source.onmessage=async ev=>{const e=JSON.parse(ev.data);if(skipTrialEvent(e))return;if(e.agent==='McCode'&&(e.type==='delta'||e.type==='message'))replyScroll.response(e.id,e.type==='message');if(e.type==='message'&&e.model==='kaggle'){kaggleLastReply=Date.now()/1000;refreshKaggleMeter()}persistentError(e);progressEvent(e);agentWorkEvent(e);if(e.type!=='delta'&&pendingDeltas.size)flushDeltas();if(e.type==='confidence')confidenceEvent(e);if(e.type==='capsule_finished')capsuleProofEvent(e);else if(e.type==='team_session')setTeamMode(true,{manager:{id:e.manager_id,name:e.manager,model_profile_id:e.model_profile_id}});else if(e.type==='private_permission'||e.type==='private_permission_resolved'){privatePermissionEvent(e,r.run_id)}else if(e.type==='queue_state'){renderQueue(e)}else if(e.type==='steering_applied'||e.type==='queued_message'){message('user',e.content);refreshQueue()}else if(e.type==='response_interrupted'){const m=partials.get(e.id);if(m){m.remove();partials.delete(e.id)}status(e.message)}else if(e.type==='delta'&&e.agent==='McCode'){appendDelta(e)}else if(e.type==='message'){window.mcSessionArtifacts?.message('assistant',e.content);if(e.agent==='McCode'){const m=partials.get(e.id);if(m){const stick=atConversationBottom();m.querySelector('.body').replaceChildren();renderText(m.querySelector('.body'),e.content,true);partials.delete(e.id);keepConversationScroll(stick)}else message('assistant',e.content)}else activity(e)}else if(e.type==='events_truncated'){pendingDeltas.clear();status(e.message||'Live stream caught up; final result will still be checked.')}else if(e.type==='assist_pointer')window.mcAssist?.point(e.x,e.y);else if(e.type==='persistent_rest')$('#goalState').textContent='Resting until '+new Date(e.until*1000).toLocaleTimeString();else if(e.type==='persistent_awake')$('#goalState').textContent='Persistent';else if(e.type==='goal_paused')goalPause(true);else if(e.type==='goal_resumed')goalPause(false);else if(e.type==='goal_done')goalComplete();else if(e.type==='goal_updated'){$('#goalText').textContent=$('#goalText').title=e.content;$('#title').textContent='↻ '+e.content}else if(e.type==='performance'){if(e.input_chars!=null&&(!e.agent||e.agent==='McCode')&&(!e.profile||e.profile===$('#profile').value)){ctxChars=e.input_chars;ctxStats.images=Number(e.input_images)||0;ctxToolSchemaChars=Number(e.tools_schema_chars)||0;ctxStats.basis='Most recent model request measurement';ctxRender()}activity(e)}else if(e.type==='fallback'){status('⚠ '+e.message);toast(e.message);$('#profile').value=e.to;resetModelIndicator();ctxRender()}
else if(e.type==='status'||e.type==='tool_progress')status(e.agent+' · '+e.message);else if(e.type==='compaction'){const detail=e.was_messages&&e.messages?'Conversation compacted · '+e.was_messages+' → '+e.messages+' messages':'Conversation compacted';status(detail);toast(detail);activity(e)}else if(e.type==='error'){window.mcSessionArtifacts?.finish('failed');activity(e);status('Run failed')}else if(e.type==='done'){if(e.working_context)ctxEstimate([],e.working_context);window.mcSessionArtifacts?.finish($('#status span').textContent.includes('failed')?'failed':'complete');source.close();source=null;runId=null;localStorage.removeItem('mccode-run');running(false);goalFinish();if(!$('#status span').textContent.includes('failed'))status('Ready when you are');await refreshChats()}else if(e.type==='stopped'){window.mcSessionArtifacts?.finish('stopped');status(e.message)}else if(!['usage','delta'].includes(e.type))activity(e)};source.onerror=()=>{agentWorkEvent({type:'status',message:'Connection interrupted. Reconnecting…'});status('Connection interrupted. Reconnecting…');scheduleSseRecovery(runId)}}
$('#chats').onchange=e=>{if(e.target.value)loadChat(e.target.value)};
$('#ctxCompact').onclick=()=>$('#compactChat').click();
$('#killBtn').onclick=async()=>{const b=$('#killBtn'),label=b.textContent;b.disabled=true;b.textContent='Stopping…';status('Stopping Node, Python, Dart, Bash, Command Prompt, Java/OpenJDK, and console-host processes…');try{const r=await api('/maintenance/kill-orphans',{}),summary=(r.partial?'Partial cleanup · ':'')+(r.result||'Process cleanup finished');toast(summary);status(summary)}catch(e){toast(e.message);status('Process cleanup failed: '+e.message)}finally{b.disabled=false;b.textContent=label}};
$('#compactChat').onclick=async()=>{if(!chatId)return toast('Nothing to compact yet.');const b=$('#compactChat');b.disabled=true;b.textContent='Compacting…';status('Compacting conversation — this can take a minute…');try{const r=await api('/chats/'+chatId+'/compact',{profile:$('#profile').value});if(r.compacting){toast('Compacting in background…');status(r.message||'Compacting in background…')}else{toast(r.compacted?'Chat compacted — '+r.was_messages+' → '+r.messages+' messages':'Nothing to compact');status(r.compacted?'Chat compacted':'Ready when you are');if(!busy)await loadChat(chatId)}}catch(e){toast(e.message);status('Compact failed')}finally{b.disabled=false;b.textContent='⬇ Compact'}};
async function schedulePromptWhenReset(text,opts={}){if(!text)return toast('No prompt to schedule.');try{const schedule={name:'On reset · '+text.slice(0,50),prompt:text,type:'when_limits_reset',seconds:30,goal:opts.goal??$('#goalLoop').checked,profile:opts.profile||$('#profile').value||cfg.default_profile,workspace:opts.workspace||cfg.workspace,enabled:true};if(opts.chatId||chatId)schedule.chat_id=opts.chatId||chatId;if(opts.runAt)schedule.run_at=opts.runAt;await api('/schedules',{action:'create',schedule});toast('Queued — it will run automatically when the model\'s limits reset')}catch(e){toast(e.message)}}
async function lastRequestText(){if(!chatId)return '';const chat=await api('/chats/'+chatId),msgs=chat.messages||[];for(let i=msgs.length-1;i>=0;i--)if(msgs[i]?.role==='user'){const parts=Array.isArray(msgs[i].content)?msgs[i].content.filter(p=>p?.type==='text').map(p=>p.text).filter(t=>!/^Attached image:/i.test(t)):[String(msgs[i].content||'')];const text=parts.join('\n').trim();if(text)return text}return ''}
$('#onResetBtn').onclick=async()=>{const text=$('#prompt').value.trim();if(!text)return toast('Type a prompt first, then click ⏳ On reset.');await schedulePromptWhenReset(text)};
$('#newBtn2').onclick=()=>$('#newChat').click();$('#send').onclick=send;$('#prompt').oninput=()=>{contextBudgetDraftChanged();saveDraft()};$('#prompt').onkeydown=e=>{if(e.isComposing)return;if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}};
$('#stop').onclick=async()=>{const b=$('#stop');if(b.disabled||!runId)return;b.disabled=true;try{await api('/stop/'+runId,{});status('Stopping…')}catch(e){toast(e.message);status('Could not stop run')}finally{b.disabled=false}};
$('#goalPause').onclick=async()=>{if(!runId)return;try{await api('/runs/'+runId+'/goal/pause');goalPause(true)}catch(e){toast(e.message)}};
$('#goalResume').onclick=async()=>{if(!(await ensureRunpodReadyForRequest()))return;if(!runId){const g=$('#goalText').title||$('#goalText').textContent;if(!g)return toast('No goal to resume');$('#prompt').value=g;$('#goalLoop').checked=!goalRun.persistent;$('#persistLoop').checked=!!goalRun.persistent;send();return}const buildApproval=await workspaceTaskApproval(true);if(buildApproval===null)return;if(chatWorkspacePath&&!(await verifyChatWorkspace()))return;try{await api('/runs/'+runId+'/goal/resume',{allow_build_output:buildApproval});goalPause(false)}catch(e){toast(e.message)}};
$('#goalEdit').onclick=()=>{if(!chatId)return toast('Open the chat that contains this goal first.');let dialog=$('#goalEditDialog');if(!dialog){dialog=el('dialog',undefined,'goal-edit-dialog');dialog.id='goalEditDialog';dialog.innerHTML='<div class="dialog-header"><h2>Edit goal</h2><button type="button" class="goal-edit-close" aria-label="Close">✕</button></div><p>Update the goal for this chat. The change is saved even when the goal is paused.</p><textarea class="goal-edit-input" aria-label="Goal text" rows="5"></textarea><div class="goal-edit-actions"><button type="button" class="goal-edit-cancel">Cancel</button><button type="button" class="goal-edit-save primary">Save goal</button></div>';document.body.append(dialog);dialog.querySelector('.goal-edit-close').onclick=()=>dialog.close();dialog.querySelector('.goal-edit-cancel').onclick=()=>dialog.close();dialog.querySelector('.goal-edit-save').onclick=async()=>{const save=dialog.querySelector('.goal-edit-save'),text=dialog.querySelector('.goal-edit-input').value.trim(),targetChat=dialog.dataset.chatId;if(!text)return toast('Enter goal text before saving.');save.disabled=true;try{const result=await api('/goal/'+encodeURIComponent(targetChat)+'/edit',{text});if(chatId===targetChat){$('#goalText').textContent=$('#goalText').title=result.goal;$('#title').textContent='↻ '+result.goal}dialog.close();toast('Goal updated')}catch(error){toast('Goal could not be saved: '+error.message)}finally{save.disabled=false}}}dialog.dataset.chatId=chatId;dialog.querySelector('.goal-edit-input').value=$('#goalText').title||$('#goalText').textContent;dialog.showModal();dialog.querySelector('.goal-edit-input').focus()};
$('#goalEnd').onclick=async()=>{const cid=chatId;try{if(runId)await api('/stop/'+runId,{})}finally{goalHide();if(cid){try{await fetch('/api/goal/'+cid,{method:'DELETE',headers:{'X-McCode':'1'}})}catch(e){}}}};
async function pickWorkspace(){
  if(!cfg)return;
  if(busy)return toast('Finish the active task before changing the project folder.');
  const c=workbench('Project folder');
  c.append(el('p','Choose the folder this conversation should use. You can paste a full folder path.','muted'));
  const input=field(c,'Folder path',cfg.workspace);
  const list=el('div',undefined,'file-list');
  let browseGeneration=0;
  async function browse(path){
    const generation=++browseGeneration;
    list.replaceChildren(el('p','Loading…','muted'));
    try{
      const data=await api('/dirs?path='+encodeURIComponent(path||''));
      if(generation!==browseGeneration)return;
      input.value=data.path;
      list.replaceChildren();
      if(data.parent&&data.parent!==data.path){const up=el('button','↑ '+data.parent);up.onclick=()=>browse(data.parent);list.append(up)}
      for(const d of data.dirs){const b=el('button','▸ '+d.name);b.onclick=()=>browse(d.path);list.append(b)}
      if(!data.dirs.length)list.append(el('p','No subfolders — use this folder or type a path.','muted'));
    }catch(e){if(generation===browseGeneration)list.replaceChildren(el('p',e.message,'error'))}
  }
  input.oninput=()=>{++browseGeneration;list.replaceChildren()};
  const use=el('button','Use this folder','primary'),keep=el('button','Keep current');
  use.onclick=async()=>{
    const requested=input.value;
    use.disabled=true;
    try {
      const path=await selectProjectFolder(requested);
      $('#workbench').close();
      toast('Workspace set to '+path);
    } catch(e) { toast(e.message); }
    finally { use.disabled=false; }
  };
  input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();use.click()}};
  keep.onclick=()=>$('#workbench').close();
  c.append(list,use,keep);
  browse(cfg.workspace);
}
$('#workspace').onclick=pickWorkspace;$('#workspace').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pickWorkspace()}};$('#workspace').title='Change project folder';$('#workspace').style.cursor='pointer';
function resetNewChat(){
 resetKaggleSelection();
 ++chatSwitchRequest;
 window.mcCrossDeviceSync?.clearPending();
 runId=null;
 localStorage.removeItem('mccode-run');
 h2Reset();
 saveDraft();pendingImages.forEach(image=>URL.revokeObjectURL(image.preview));pendingImages=[];renderPendingImages();window.mcCloseConversationSearch?.();chatId=null;clearTeamMode();updateThreadBadge();chatWorkspacePath='';chatWorkspaceConfirmed=true;syncChatWorkspaceNotice();window.mcSessionArtifacts?.reset(null);goalHide();localStorage.removeItem('mccode-chat');resetTransientRunUi();$('#conversation').replaceChildren();restoreErrors([]);$('#events').replaceChildren();$('#activityCount').textContent='0';$('#title').textContent='New chat';ctxEstimate([]);renderQueue({items:[]});restoreDraft();status('Ready when you are');$('#prompt').focus();refreshChats();document.dispatchEvent(new Event('mccode:new-chat'))}
$('#newChat').onclick=async()=>{if(busy)return toast('Stop the current run before starting a new chat.');resetNewChat();const dialog=$('#newChatFolder');if(!dialog)return;const current=cfg?.workspace||'';$('#newChatFolderKeepLabel').textContent=current?('Keep current — '+current):'Keep current project folder';dialog.showModal()};
$('#newChatFolderBrowse')?.addEventListener('click',()=>{$('#newChatFolder').close();$('#workspace')?.click()});
$('#newChatFolderTemp')?.addEventListener('click',async event=>{const button=event.currentTarget;if(button.disabled)return;button.disabled=true;try{const result=await api('/workspace/scratch',{});await refreshConfig();toast('New chat will work in '+result.workspace);$('#newChatFolder').close()}catch(error){toast('Could not use the scratch folder: '+error.message)}finally{button.disabled=false}});document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>{$('#prompt').value=b.dataset.prompt;saveDraft();$('#prompt').focus()});document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>$('#'+b.dataset.close).close());
function field(parent,label,value,type='text'){const l=el('label',label),input=el('input');input.type=type;input.value=value??'';l.append(input);parent.append(l);return input}
function providerCard(p={id:'provider-'+Date.now(),name:'',base_url:'https://api.notrack.ai/v1',api_key:''}){const card=el('div',undefined,'config-card');card.dataset.id=p.id;const row=el('div',undefined,'two');card.append(row);const name=field(row,'Provider name',p.name),url=field(row,'Base URL',p.base_url),key=field(card,p.has_key?'API key (visible on this device; blank keeps current)':'API key',p.api_key,'text'),limits=el('div',undefined,'two');card.append(limits);const interval=field(limits,'Minimum request interval (seconds)',p.request_interval_seconds??(p.base_url?.includes('inceptionlabs.ai')?10:0),'number'),cooldown=field(limits,'Rate-limit cooldown (seconds)',p.rate_limit_cooldown_seconds??60,'number');interval.min=0;interval.max=3600;cooldown.min=1;cooldown.max=3600;card.append(el('p','These limits are shared across chats, main agents, subagents, and compaction. The cooldown respects a longer Retry-After.','muted'));const pricing=el('div',undefined,'two');card.append(pricing);const inputPrice=field(pricing,'Input price per million tokens',p.input_price_per_million??'','number'),outputPrice=field(pricing,'Output price per million tokens',p.output_price_per_million??'','number');inputPrice.min=outputPrice.min=0;inputPrice.step=outputPrice.step='0.000001';card.read=()=>({...p,id:p.id,name:name.value,base_url:url.value,api_key:key.value,request_interval_seconds:Number(interval.value),rate_limit_cooldown_seconds:Number(cooldown.value),input_price_per_million:inputPrice.value?Number(inputPrice.value):undefined,output_price_per_million:outputPrice.value?Number(outputPrice.value):undefined});const remove=el('button','Remove'),list=el('button','List models');remove.onclick=()=>card.remove();list.onclick=async()=>{try{await saveSettings(false);const data=await api('/models',{provider:p.id});const pre=el('pre',(data.data||[]).map(x=>x.id).join('\n'));pre.style.cssText='max-height:180px;overflow:auto;font-size:11px';card.append(pre)}catch(e){$('#settingsError').textContent=e.message}};card.append(remove,list);$('#providers').append(card)}
function profileCard(p={id:'profile-'+Date.now(),name:'',provider:cfg.providers[0]?.id||'',model:''}){const card=el('div',undefined,'config-card');const row=el('div',undefined,'two');card.append(row);const name=field(row,'Profile name',p.name||p.id),model=field(row,'Model ID',p.model),row2=el('div',undefined,'two');card.append(row2);const l=el('label','Provider'),sel=el('select');sel.style.width='100%';for(const c of $('#providers').children){const v=c.read(),o=el('option',v.name||v.id);o.value=v.id;sel.append(o)}sel.value=p.provider;l.append(sel);row2.append(l);const context=field(card,'Context window (tokens)',p.context_tokens||'','number');
 context.min='1';context.step='1';context.placeholder=String(ctxCapacity(p)||128000)+' (automatic)';
 const tokens=field(row2,'Max output tokens',p.max_tokens||cfg.max_tokens,'number'),description=field(card,'Task specialization',p.description||'');const priceRow=el('div',undefined,'two');card.append(priceRow);const profileInputPrice=field(priceRow,'Input $/M tokens (optional)',p.input_price_per_million??'','number'),profileOutputPrice=field(priceRow,'Output $/M tokens (optional)',p.output_price_per_million??'','number');profileInputPrice.min=profileOutputPrice.min=0;profileInputPrice.step=profileOutputPrice.step='0.000001';const remove=el('button','Remove'),def=el('button',cfg.default_profile===p.id?'✓ Default':'Set default');def.onclick=()=>{cfg.default_profile=p.id;document.querySelectorAll('.default-button').forEach(b=>b.textContent='Set default');def.textContent='✓ Default'};def.className='default-button';remove.onclick=()=>{card.remove();renderHarness2RoleSettings()};card.read=()=>({...p,id:p.id,name:name.value,provider:sel.value,model:model.value,max_tokens:Number(tokens.value),context_tokens:context.value?Number(context.value):undefined,description:description.value,input_price_per_million:profileInputPrice.value?Number(profileInputPrice.value):undefined,output_price_per_million:profileOutputPrice.value?Number(profileOutputPrice.value):undefined,...(p.extra?{extra:p.extra}:{})});name.addEventListener('input',renderHarness2RoleSettings);card.append(remove,def);$('#profiles').append(card)}
function renderHarness2RoleSettings(){
 const select=$('#h2JudgeProfile'),note=$('#h2JudgeStatus');if(!select||!cfg)return;
 select.replaceChildren();
 const profiles=$('#profiles')?[...$('#profiles').children].map(card=>card.read()):(cfg.profiles||[]);
 const jev=profiles.find(profile=>String(profile.id||'').trim().toLowerCase()==='jev'||String(profile.name||'').trim().toLowerCase()==='jev');
 const option=el('option',jev?`JEV · ${jev.model||jev.id}`:'JEV profile required — add one above');
 option.value=jev?jev.id:'__missing_jev__';option.disabled=!jev;select.append(option);
 select.value=jev?jev.id:'__missing_jev__';
 note.textContent=jev?`JEV is the required Harness² decision maker · ${jev.name||jev.id}`:'Harness² is paused until a model profile named JEV is added above. Parallel runs will not start with a different judge.';
}
function showSettings(){$('#settingsError').textContent='';if(!cfg){$('#settingsError').textContent='Still loading settings — retrying…';$('#settings').showModal();refreshConfig().then(()=>{if($('#settings').open)showSettings()}).catch(e=>$('#settingsError').textContent='Could not load settings: '+e.message);return}$('#workspaceInput').value=cfg.workspace;$('#configPathText').textContent=cfg.config_path||'data/config.json';$('#maxTokens').value=cfg.max_tokens;$('#contextChars').value=cfg.context_chars;$('#autoFallback').checked=!!cfg.auto_fallback;$('#autoFallbackTop').checked=!!cfg.auto_fallback;$('#providers').replaceChildren();cfg.providers.forEach(providerCard);$('#profiles').replaceChildren();cfg.profiles.forEach(profileCard);renderHarness2RoleSettings();$('#mcpInput').value=JSON.stringify(cfg.mcp_servers||{},null,2);$('#speechEngine').value=cfg.speech?.engine||'windows';$('#speechProvider').value=cfg.speech?.provider||'';$('#speechModel').value=cfg.speech?.model||'whisper-1';$('#settings').showModal()}
async function saveSettings(close=true){try{const profiles=[...$('#profiles').children].map(c=>c.read()),jevProfile=profiles.find(profile=>String(profile.id||'').trim().toLowerCase()==='jev'||String(profile.name||'').trim().toLowerCase()==='jev'),selectorProfile=jevProfile?.id||'',value={...cfg,workspace:$('#workspaceInput').value,max_tokens:Number($('#maxTokens').value),context_chars:Number($('#contextChars').value),auto_fallback:$('#autoFallback').checked,providers:[...$('#providers').children].map(c=>c.read()),profiles,harness2:{...(cfg.harness2||{}),selector_profile:selectorProfile},mcp_servers:JSON.parse($('#mcpInput').value),speech:{engine:$('#speechEngine').value,provider:$('#speechProvider').value,model:$('#speechModel').value}};if(!value.profiles.some(p=>p.id===value.default_profile))value.default_profile=value.profiles[0]?.id||'';await api('/config',value);await refreshConfig();if(close){$('#settings').close();toast('Settings saved')}}catch(e){$('#settingsError').textContent=e.message;throw e}}
$('#settingsBtn').onclick=showSettings;$('#copyConfigPath').onclick=async()=>{const path=cfg?.config_path||'data/config.json';try{await navigator.clipboard.writeText(path);toast('Configuration path copied')}catch{toast(path)}};$('#addProvider').onclick=()=>providerCard();$('#addProfile').onclick=()=>{profileCard();renderHarness2RoleSettings()};$('#saveSettings').onclick=()=>saveSettings().catch(()=>{});
$('#memoryBtn').onclick=async()=>{$('#libraryTitle').textContent='Local memory';const c=$('#libraryContent');c.replaceChildren();let cards=[];try{cards=(await api('/innovations/core/memory-cards')).cards||[]}catch{}if(cards.length){for(const card of cards){const item=el('details'),summary=el('summary',card.key+' · '+(card.kind||'text')+' · '+card.chars+' characters');item.append(summary,el('pre',typeof card.value==='string'?card.value:JSON.stringify(card.value,null,2)));c.append(item)}}else{const entries=await api('/memory');for(const [k,v]of Object.entries(entries)){c.append(el('h3',k),el('pre',v))}if(!Object.keys(entries).length)c.append(el('p','No memories yet. Ask McCode to remember something.','muted'))}const key=field(c,'Memory key',''),value=field(c,'Memory value',''),save=el('button','Save memory');save.onclick=async()=>{await api('/memory',{key:key.value,value:value.value});$('#library').close();toast('Memory saved')};c.append(save);$('#library').showModal()};
$('#skillsBtn').onclick=async()=>{$('#libraryTitle').textContent='Skills';const c=$('#libraryContent');c.replaceChildren();for(const s of await api('/skills')){const d=el('details');d.append(el('summary',s.name),el('pre',s.content));c.append(d)}c.append(el('p','Add a folder containing SKILL.md under McCode/skills. New skills are available immediately.','muted'));$('#library').showModal()};
$('#mic').onclick=async()=>{if((cfg.speech?.engine||'windows')==='windows')return windowsSpeech();if(cfg.speech?.engine==='api')return recordAudio();if(recognition){recognition.stop();return}if(recorder?.state==='recording'){recorder.stop();return}const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(SR){recognition=new SR();recognition.continuous=true;recognition.interimResults=true;const before=$('#prompt').value;recognition.onresult=e=>{let words='';for(const r of e.results)words+=r[0].transcript+' ';$('#prompt').value=before+(before?' ':'')+words};recognition.onerror=e=>{toast('Speech recognition: '+e.error+'. Use API recording fallback.');recognition=null;$('#mic').classList.remove('recording');$('#mic').textContent='♩ Voice';$('#mic').onclick=recordAudio};recognition.onend=()=>{recognition=null;$('#mic').classList.remove('recording');$('#mic').textContent='♩ Voice'};recognition.start();$('#mic').classList.add('recording');$('#mic').textContent='■ Stop voice'}else await recordAudio()};
async function recordAudio(){
 const mic=$('#mic'),el=$('#prompt'),lvl=$('#micLevel');
 if(recorder?.state==='recording'){recorder.stop();el.focus();resizeComposer();return}
 try{
  const stream=await navigator.mediaDevices.getUserMedia({audio:true}),chunks=[];
  let ctx,an,raf;
  if(lvl){lvl.hidden=false;ctx=new(window.AudioContext||window.webkitAudioContext)();an=ctx.createAnalyser();an.fftSize=256;ctx.createMediaStreamSource(stream).connect(an);const buf=new Uint8Array(an.frequencyBinCount);
   (function tick(){if(recorder?.state!=='recording')return;an.getByteTimeDomainData(buf);let m=0;for(const v of buf)m=Math.max(m,Math.abs(v-128));lvl.firstElementChild.style.height=Math.min(100,m/1.28)+'%';raf=requestAnimationFrame(tick)})();}
  recorder=new MediaRecorder(stream);
  recorder.ondataavailable=e=>chunks.push(e.data);
  recorder.onstop=async()=>{
   stream.getTracks().forEach(t=>t.stop());cancelAnimationFrame(raf);ctx?.close();
   if(lvl){lvl.hidden=true;lvl.firstElementChild.style.height='0%'}
   mic.classList.remove('recording');mic.textContent='♩ Voice';
   try{const f=new FormData();f.append('audio',new Blob(chunks,{type:recorder.mimeType}),'speech.webm');f.append('profile',$('#profile').value);status('Transcribing…');const r=await fetch('/api/transcribe',{method:'POST',headers:{'X-McCode':'1'},body:f});const data=await r.json();if(!r.ok)throw Error(data.detail);const s=el.selectionStart,d=el.selectionEnd,pre=s>0&&!/\s$/.test(el.value.slice(0,s))?' ':'';el.setRangeText(pre+(data.text||'').trim(),s,d,'end');el.focus();resizeComposer();status('Transcription ready')}catch(e){toast(e.message);status('Transcription failed')}
  };
  recorder.start();mic.classList.add('recording');mic.textContent='■ Stop voice';
 }catch(e){toast(e.message)}
}
Promise.all([refreshConfig(),refreshChats()]).then(async()=>{const generation=appBootChatGeneration;if(generation!==chatSwitchRequest)return;const active=await api('/runs');if(generation!==chatSwitchRequest)return;const saved=JSON.parse(localStorage.getItem('mccode-run')||'null');const match=active.find(r=>r.run_id===saved?.run_id)||active[0];if(match){if(saved&&saved.run_id===match.run_id&&saved.goal_started)match.goal_started=saved.goal_started;const chat=await api('/chats/'+match.chat_id);if(generation!==chatSwitchRequest)return;$('#conversation').replaceChildren();if(!await renderHistory(chat.messages.slice(0,match.history_count),generation)||generation!==chatSwitchRequest)return;restoreProgress(chat.events||[]);$('#title').textContent=chat.title;renderQueue(chat.queue);connectRun(match);restoreDraft();status('Reconnected to running task')}else{const last=localStorage.getItem('mccode-chat');if(last&&recentChatItems.some(c=>c.id===last))await loadChat(last,false);else{localStorage.removeItem('mccode-chat');restoreDraft(null)}}}).then(()=>{window.mcWorkspaceReady=true;window.dispatchEvent(new Event('mccode-ready'))}).catch(e=>toast(e.message)).finally(()=>pollModelHealth());

$('#menuBtn').onclick=()=>{if(matchMedia('(max-width:700px)').matches){document.body.classList.remove('sidebar-collapsed');document.querySelector('aside').classList.toggle('open')}else document.body.classList.toggle('sidebar-collapsed')};
$('#collapseBtn').onclick=()=>{document.body.classList.add('sidebar-collapsed');document.querySelector('aside').classList.remove('open')};
{
  const header=$('#sidebarHeader'),toggle=$('#sidebarHeaderToggle'),key='mccode-sidebar-header-hidden';
  function showSidebarHeader(expanded){
    header.hidden=!expanded;
    toggle.setAttribute('aria-expanded',String(expanded));
    toggle.title=expanded?'Hide sidebar header':'Show sidebar header';
    toggle.setAttribute('aria-label',toggle.title);
  }
  let hidden=false;
  try{hidden=localStorage.getItem(key)==='1'}catch{}
  showSidebarHeader(!hidden);
  toggle.onclick=()=>{
    showSidebarHeader(header.hidden);
    try{localStorage.setItem(key,header.hidden?'1':'0')}catch{}
  };
}




let speechSession=null,speechEvents=null;
async function windowsSpeech(){
 const mic=$('#mic'),el=$('#prompt'),lvl=$('#micLevel');
 const done=msg=>{speechEvents?.close();speechSession=null;mic.classList.remove('recording');mic.textContent='♩ Voice';if(lvl){lvl.hidden=true;lvl.firstElementChild.style.height='0%'}if(msg)status(msg)};
 if(speechSession){await api('/speech/stop/'+speechSession,{});done('Dictation stopped');el.focus();resizeComposer();return}
 try{
  const r=await api('/speech/start',{});speechSession=r.id;
  mic.classList.add('recording');mic.textContent='■ Stop voice';status('Starting Windows dictation…');
  if(lvl)lvl.hidden=false;
  el.focus();resizeComposer();
  let sigWarned=false;
  speechEvents=new EventSource('/api/speech/events/'+r.id);
  speechEvents.onmessage=ev=>{
   const e=JSON.parse(ev.data);
   if(e.type==='ready')status('Listening · Windows speech');
   if(e.type==='level'&&lvl){lvl.hidden=false;lvl.firstElementChild.style.height=Math.min(100,e.audio)+'%'}
   if(e.type==='signal'&&!sigWarned&&e.problem!=='None'){sigWarned=true;status('No mic signal — check the microphone')}
   if(e.type==='signal'&&e.problem==='None')sigWarned=false;
   if(e.type==='text'){const s=el.selectionStart,d=el.selectionEnd,pre=s>0&&!/\s$/.test(el.value.slice(0,s))?' ':'';el.setRangeText(pre+e.text,s,d,'end');el.focus()}
   if(e.type==='error'){toast(e.message);status('Speech unavailable')}
   if(e.type==='done'||e.type==='error')done();
  };
  speechEvents.onerror=()=>done('Speech connection ended');
 }catch(e){toast(e.message)}
}

$('#attachBtn').onclick=()=>$('#attachmentInput').click();
function renderPendingImages(){const tray=$('#pendingImages');if(!tray)return;tray.replaceChildren();tray.hidden=!pendingImages.length;for(const image of pendingImages){const card=el('div',undefined,'pending-image');const preview=el('img');preview.src=image.preview;preview.alt='Preview of '+image.name;const name=el('span',image.name,'pending-image-name');const remove=el('button','×','pending-image-remove');remove.type='button';remove.title='Remove '+image.name;remove.setAttribute('aria-label',remove.title);remove.onclick=()=>{URL.revokeObjectURL(image.preview);pendingImages=pendingImages.filter(item=>item.id!==image.id);renderPendingImages()};card.append(preview,name,remove);tray.append(card)}contextBudgetDraftChanged()}
window.mcClearPendingImages=()=>{pendingImages.forEach(image=>URL.revokeObjectURL(image.preview));pendingImages=[];renderPendingImages()};
function readImage(file){return new Promise((resolve,reject)=>{if(file.size>8*1024*1024)return reject(Error(file.name+' is over the 8 MB image limit.'));const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=()=>reject(Error('Could not read '+file.name));reader.readAsDataURL(file)})}
async function addComposerFiles(fileList){const files=[...fileList];if(!files.length)return;if(busy)return toast('Wait until this run finishes before attaching files.');const images=files.filter(file=>file.type.startsWith('image/'));if(pendingImages.length+images.length>4)return toast('Attach up to four images per request.');if(pendingImages.reduce((sum,image)=>sum+Math.floor((image.dataUrl.length-30)*.75),0)+images.reduce((sum,image)=>sum+image.size,0)>20*1024*1024)return toast('Images exceed the 20 MB total request limit.');for(const file of files){try{if(file.type.startsWith('image/')){if(!['image/png','image/jpeg','image/webp','image/gif'].includes(file.type))throw Error(file.name+' format is not supported; use PNG, JPEG, WebP, or GIF.');const dataUrl=await readImage(file);pendingImages.push({id:crypto.randomUUID(),name:file.name,dataUrl,preview:URL.createObjectURL(file)})}else{const data=new FormData();data.append('file',file);const response=await fetch('/api/attachments',{method:'POST',headers:{'X-McCode':'1'},body:data});if(!response.ok)throw Error(await response.text());const result=await response.json();$('#prompt').value+=($('#prompt').value?'\n':'')+'Attached file: '+result.path}}catch(error){toast(error.message)}}renderPendingImages();if(images.length)toast(images.length+' image'+(images.length===1?'':'s')+' ready for the next request');$('#prompt').focus()}
$('#attachmentInput').onchange=async()=>{await addComposerFiles($('#attachmentInput').files);$('#attachmentInput').value=''};
$('#prompt').addEventListener('paste',e=>{const files=[...(e.clipboardData?.items||[])].filter(item=>item.kind==='file').map(item=>item.getAsFile()).filter(Boolean);if(files.some(file=>file.type.startsWith('image/'))){e.preventDefault();addComposerFiles(files)}});
const composer=$('.composer');composer.addEventListener('dragover',e=>{if([...e.dataTransfer?.types||[]].includes('Files')){e.preventDefault();composer.classList.add('is-file-hover')}});composer.addEventListener('dragleave',e=>{if(!composer.contains(e.relatedTarget))composer.classList.remove('is-file-hover')});composer.addEventListener('drop',e=>{if([...e.dataTransfer?.types||[]].includes('Files')){e.preventDefault();composer.classList.remove('is-file-hover');addComposerFiles(e.dataTransfer.files)}});
$('#checkMcp').onclick=async()=>{try{await saveSettings(false);$('#mcpResult').textContent='Connecting…';const result=await api('/mcp/check',{});$('#mcpResult').textContent=result.tools.length?result.tools.map(t=>t.function.description).join('\n'):'No MCP servers configured.'}catch(e){$('#mcpResult').textContent=e.message}};
const integrationFilter=el('input',undefined,'integration-filter');
integrationFilter.type='search';
integrationFilter.placeholder='Find an integration';
integrationFilter.setAttribute('aria-label','Find an integration');
const integrationHelp=el('p','Agents start integrations as needed. Check a server to connect it on every run this session.','integration-help');
$('#mcpList').before(integrationFilter,integrationHelp);
function filterIntegrations(){
 const needle=integrationFilter.value.trim().toLowerCase();
 for(const row of $('#mcpList').querySelectorAll('.mcp-row')){
  row.hidden=!row.querySelector('.mcp-name').textContent.toLowerCase().includes(needle);
 }
}
integrationFilter.oninput=filterIntegrations;
async function refreshMcp(){try{const r=await api('/mcp/status');const list=$('#mcpList'),entries=Object.entries(r.servers||{});const on=entries.filter(([n,s])=>s.enabled).length;$('#mcpCount').textContent=entries.length?on+'/'+entries.length:'';list.replaceChildren();for(const[name,s]of entries){const row=el('div',undefined,'mcp-row '+s.state+(s.active?' live':''));const t=el('input');t.type='checkbox';t.checked=!!s.enabled;t.disabled=s.state==='disabled';t.title='Keep connected during runs. When unchecked, agents can start this server on demand.';t.onclick=async e=>{e.stopPropagation();t.disabled=true;try{await api('/mcp/toggle',{server:name,enabled:t.checked})}catch(err){t.checked=!t.checked;toast(err.message)}t.disabled=false;refreshMcp()};row.append(t,el('i'),el('span',name,'mcp-name'),el('span',s.state==='ok'?s.tools+' tools':s.state==='off'?(s.enabled?'Pinned':'On demand'):s.state,'mcp-info'));if(s.error)row.title=s.error;if(s.active)row.title=(row.title?row.title+' — ':'')+'connected now';list.append(row)}filterIntegrations();if(!entries.length)list.append(el('div','No MCP servers configured','mcp-empty'))}catch(e){}}
function restoreSidebarDisclosure(id,key){const panel=$('#'+id);if(!panel)return;const saved=localStorage.getItem(key);if(saved!==null)panel.open=saved==='1';panel.addEventListener('toggle',()=>{try{localStorage.setItem(key,panel.open?'1':'0')}catch{}})}
restoreSidebarDisclosure('projectPanel','mccode-sidebar-project-v1');restoreSidebarDisclosure('conversationPanel','mccode-sidebar-conversations-v1');restoreSidebarDisclosure('mcpPanel','mccode-sidebar-mcp-v1');
$('#mcpPanel').addEventListener('toggle',()=>{if($('#mcpPanel').open)refreshMcp()});
setInterval(()=>{if($('#mcpPanel').open)refreshMcp()},4000);refreshMcp();
function workbench(title){$('#workbenchTitle').textContent=title;const c=$('#workbenchContent');c.replaceChildren();if(!$('#workbench').open)$('#workbench').showModal();return c}
async function showFiles(path=''){try{const data=await api('/files?path='+encodeURIComponent(path)),c=workbench('Files & editor');const location=field(c,'Folder',data.path),go=el('button','Open folder');go.onclick=()=>showFiles(location.value);c.append(go);const up=el('button','↑ Parent');up.onclick=()=>showFiles(data.parent);c.append(up);const list=el('div',undefined,'file-list');for(const entry of data.entries){const b=el('button',(entry.directory?'▸ ':'  ')+entry.name);b.onclick=()=>entry.directory?showFiles(entry.path):editFile(entry.path);list.append(b)}c.append(list)}catch(e){toast(e.message)}}
async function editFile(path,create=false){
 let file;
 try{file=await api('/file?path='+encodeURIComponent(path))}catch(e){
  if(!create||e.status!==404){toast(e.message);return false}
  file={path,content:''}
 }
 try{
  const c=workbench('Edit file'),label=el('p',path,'muted'),editor=el('textarea');
  editor.className='code-editor';editor.value=file.content;editor.spellcheck=false;
  editor.onkeydown=e=>{if(e.key==='Tab'){e.preventDefault();editor.setRangeText('    ',editor.selectionStart,editor.selectionEnd,'end')}};
  const save=el('button','Save file','primary');
  save.onclick=async()=>{try{await api('/file',{path,content:editor.value});toast('File saved')}catch(e){toast(e.message)}};
  const context=el('button','Add to prompt');
  context.onclick=()=>{$('#prompt').value+='\nUse file: '+path;$('#workbench').close()};
  c.append(label,editor,save,context);
  return true
 }catch(e){toast(e.message);return false}
}
function workspaceAgentsPath(){
 let base=String(cfg?.workspace||'').trim();
 const backslash=String.fromCharCode(92);
 while(base.endsWith('/')||base.endsWith(backslash))base=base.slice(0,-1);
 if(!base)return '';
 return base+(base.includes(backslash)?backslash:'/')+'AGENTS.md'
}
if(!new URLSearchParams(location.search).has('right'))document.addEventListener('mc-open-artifact-file',event=>{const path=event.detail?.path;if(path)window.editFile?.(path)});
$('#agentsMdBtn').onclick=()=>{const path=workspaceAgentsPath();if(!path)return toast('Choose a project folder first.');editFile(path,true)};
$('#filesBtn').onclick=()=>showFiles();
$('#terminalBtn').onclick=()=>{const c=workbench('PowerShell terminal'),cwd=field(c,'Working directory',cfg.workspace),command=el('textarea');command.rows=3;command.placeholder='Enter a PowerShell command';command.className='code-editor terminal-command';const run=el('button','Run command','primary'),out=el('pre',undefined,'terminal-output');run.onclick=async()=>{run.disabled=true;out.textContent='Running…';try{const result=await api('/terminal',{command:command.value,cwd:cwd.value,timeout:300});out.textContent=result.output+'\nExit code: '+result.exit_code}catch(e){out.textContent=e.message}finally{run.disabled=false}};command.onkeydown=e=>{if(e.key==='Enter'&&e.ctrlKey)run.click()};c.append(command,run,out)};
$('#gitBtn').onclick=async()=>{const c=workbench('Git changes');c.append(el('p','Reading working tree…','muted'));try{const r=await api('/git');c.replaceChildren(el('pre',r.status.output+'\n'+r.stat.output+'\n'+r.diff.output,'terminal-output'))}catch(e){c.replaceChildren(el('p',e.message,'error'))}};

document.querySelector('aside').addEventListener('click',e=>{if(e.target.closest('button'))document.querySelector('aside').classList.remove('open')});
document.querySelector('main').addEventListener('click',e=>{if(!e.target.closest('#menuBtn'))document.querySelector('aside').classList.remove('open')});
$('#activityBtn').onclick=()=>{const c=workbench('Agent activity');if(!$('#events').children.length)c.append(el('p','No tool activity in this chat yet.','muted'));else for(const e of $('#events').children)c.append(e.cloneNode(true))};

let queueSnapshot={items:[],paused:false},queuePending=false,queueDragId=null,queueEditorOpenId=null;const queueDrafts=new Map();
function queueEditorState(){const active=document.activeElement;const text=active?.matches?.('#chatQueue textarea')?active:null;for(const input of document.querySelectorAll('#chatQueue textarea[data-queue-id]'))queueDrafts.set(Number(input.dataset.queueId),input.value);return text?{id:Number(text.dataset.queueId),start:text.selectionStart,end:text.selectionEnd}:null}
async function refreshQueue(){if(chatId)renderQueue(await api('/chats/'+chatId+'/queue'))}
function renderQueue(data){
 if(typeof busy!=='undefined'&&busy)data={...data,items:(data.items||[]).filter(item=>item.kind!=='steer')};
 const focus=queueEditorState();queueSnapshot=data;const ids=new Set((data.items||[]).map(item=>item.id));
 for(const id of queueDrafts.keys())if(!ids.has(id))queueDrafts.delete(id);
 if(!ids.has(queueEditorOpenId))queueEditorOpenId=null;
 const container=$('#chatQueue');container.replaceChildren();container.hidden=!data.items?.length;if(!data.items?.length)return;
 container.setAttribute('aria-label','Queued messages');
 const header=el('div',undefined,'queue-header'),heading=el('div',undefined,'queue-heading');
 heading.append(el('span','UP NEXT','queue-overline'),el('b',(data.paused?'Paused':'Ready')+' · '+data.items.length+' '+(data.items.length===1?'message':'messages')));
 const toggle=el('button',data.paused?'Resume queue':'Pause queue','queue-pause');toggle.title=data.paused?'Resume queued messages':'Pause queued messages';toggle.disabled=queuePending;toggle.onclick=()=>queueAction({action:data.paused?'resume':'pause'});
 header.append(heading,toggle);container.append(header);
 for(const [index,item]of data.items.entries()){
  const row=el('article',undefined,'queue-item'),top=el('div',undefined,'queue-item-top'),identity=el('div',undefined,'queue-item-identity');
  const drag=el('span','⠿','queue-drag-handle');drag.title='Drag onto another queued message to combine them';drag.draggable=!queuePending;drag.setAttribute('aria-label',drag.title);
  drag.ondragstart=e=>{if(queuePending){e.preventDefault();return}queueDragId=item.id;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('application/x-mccode-queue-id',String(item.id));e.dataTransfer.setData('text/plain',String(item.id))};drag.ondragend=()=>queueDragId=null;
  row.ondragover=e=>{const types=e.dataTransfer?.types;if(!queuePending&&queueDragId&&queueDragId!==item.id&&types?.includes('application/x-mccode-queue-id')){e.preventDefault();e.dataTransfer.dropEffect='move'}};
  row.ondrop=e=>{const sourceId=e.dataTransfer?.getData('application/x-mccode-queue-id');if(queuePending||!sourceId||String(sourceId)===String(item.id))return;e.preventDefault();const source=queueSnapshot.items.find(x=>String(x.id)===String(sourceId));if(!source)return;queueAction({action:'merge',source_id:source.id,target_id:item.id,source_message:queueDrafts.get(source.id)??source.message,target_message:queueDrafts.get(item.id)??item.message})};
  const kind=el('span',item.kind==='steer'?'Steer next':'Queued next','queue-kind');kind.setAttribute('aria-label',item.kind==='steer'?'Steering message':'Next queued message');
  identity.append(drag,kind);top.append(identity);
  const controls=el('div',undefined,'queue-item-controls');
  const up=el('button','↑','queue-move');up.title='Move queued message '+(index+1)+' up';up.setAttribute('aria-label',up.title);up.disabled=queuePending||index===0;up.onclick=()=>{const order=data.items.map(x=>x.id);[order[index-1],order[index]]=[order[index],order[index-1]];queueAction({action:'reorder',ids:order})};
  const down=el('button','↓','queue-move');down.title='Move queued message '+(index+1)+' down';down.setAttribute('aria-label',down.title);down.disabled=queuePending||index===data.items.length-1;down.onclick=()=>{const order=data.items.map(x=>x.id);[order[index],order[index+1]]=[order[index+1],order[index]];queueAction({action:'reorder',ids:order})};
  const remove=el('button','×','queue-remove');remove.title='Remove queued message '+(index+1);remove.setAttribute('aria-label',remove.title);remove.disabled=queuePending;remove.onclick=()=>queueAction({action:'remove',id:item.id});controls.append(up,down,remove);top.append(controls);
  const body=queueDrafts.get(item.id)??item.message,preview=el('p',body,'queue-message-preview');preview.title=body;preview.tabIndex=0;preview.setAttribute('aria-label','Message '+(index+1)+': '+body);
  const editor=el('details',undefined,'queue-item-editor');editor.open=queueEditorOpenId===item.id;
  const editLabel=el('summary',editor.open?'Close editor':'Edit message');editor.append(editLabel);
  const text=el('textarea');text.dataset.queueId=item.id;text.value=body;text.rows=3;text.disabled=queuePending;text.setAttribute('aria-label','Edit queued message '+(index+1));text.oninput=()=>{queueDrafts.set(item.id,text.value);preview.textContent=text.value||'Empty message';preview.title=text.value};
  editor.addEventListener('toggle',()=>{queueEditorOpenId=editor.open?item.id:(queueEditorOpenId===item.id?null:queueEditorOpenId);editLabel.textContent=editor.open?'Close editor':'Edit message'});
  const save=el('button','Save message','queue-save');save.title='Save queued message '+(index+1);save.disabled=queuePending;save.onclick=()=>{queueEditorOpenId=null;queueAction({action:'edit',id:item.id,message:text.value})};
  editor.append(text,save);row.append(top,preview,editor);container.append(row);
 }
 if(focus&&ids.has(focus.id)){const input=[...container.querySelectorAll('textarea')].find(x=>x.dataset.queueId===focus.id);if(input){const editor=input.closest('details');if(editor)editor.open=true;input.focus();input.setSelectionRange(focus.start,focus.end)}}
}
async function queueAction(value){if(queuePending)return;queuePending=true;renderQueue(queueSnapshot);const queueChat=chatId;try{const result=await api('/chats/'+queueChat+'/queue',value);if(value.action==='edit')queueDrafts.delete(value.id);if(value.action==='merge'){queueDrafts.delete(value.source_id);queueDrafts.delete(value.target_id);$('#chatQueue').replaceChildren();renderQueue(result)}if(value.action==='steer_next')status('Steering received · applying at the next model/tool boundary');if(result.run_id){if(result.started_message)message('user',result.started_message);connectRun(result);localStorage.setItem('mccode-run',JSON.stringify(result))}if(chatId===queueChat)await refreshQueue()}catch(e){toast(e.message);if(chatId===queueChat)await refreshQueue()}finally{queuePending=false;if(chatId===queueChat)renderQueue(queueSnapshot)}}
async function submitFollowup(mode,buildApproval){if(kaggleBusy||isKaggleSelected())return toast('Kaggle does not queue messages. Wait for the current reply.');const text=$('#prompt').value.trim();if(!chatId)return;if(typeof pendingImages!=='undefined'&&pendingImages.length)return toast('Wait for the current run to finish before sending images.');if(mode==='steer'&&!text){const item=queueSnapshot.items.find(x=>x.kind==='queue');if(!item)return toast('No queued message to steer next.');return queueAction({action:'steer_next',id:item.id,message:queueDrafts.get(item.id)??item.message})}if(!text)return;if(buildApproval===undefined){buildApproval=await workspaceTaskApproval();if(buildApproval===null)return}try{const result=await api('/chats/'+chatId+'/messages',{harness2:$('#h2Toggle').checked,message:text,profile:$('#profile').value,mode,allow_build_output:buildApproval,team:teamModeActive()});$('#prompt').value='';resizeComposer();localStorage.removeItem(draftKey());if(result.run_id&&!busy){if(!result.queued)message('user',text,result.history_count-1);connectRun(result);localStorage.setItem('mccode-run',JSON.stringify(result))}await refreshQueue();if(result.kind==='steer')status('Steering received · applying at the next model/tool boundary')}catch(e){toast(e.message)}}
$('#steer').onclick=()=>submitFollowup('steer');
$('#queueBtn').onclick=()=>submitFollowup('queue');
setInterval(()=>{if(!$('#settings').open)refreshConfig().catch(()=>{});if(chatId)refreshQueue().catch(()=>{})},15000);
// Hourly model health re-poll — only while the harness is actually in use
// (visible tab). The server caches results for an hour, so these calls are
// cheap; a fresh probe runs at most once per hour.
setInterval(()=>{if(document.visibilityState==='visible')pollModelHealth()},3600000);
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')pollModelHealth()});
window.addEventListener('storage',e=>{if(e.key!=='mccode-open-chat-request'||!e.newValue)return;let request;try{request=JSON.parse(e.newValue)}catch{return}const requestedId=typeof request?.id==='string'?request.id:'';if(!requestedId||requestedId===chatId)return;const requestNumber=++chatSwitchRequest;const open=()=>{if(requestNumber!==chatSwitchRequest)return;if(busy){toast('Stop the current run before switching chats.');return}loadChat(requestedId,false,()=>requestNumber===chatSwitchRequest,requestNumber).catch(err=>toast(err.message))};if(window.mcWorkspaceReady)open();else window.addEventListener('mccode-ready',open,{once:true})});




