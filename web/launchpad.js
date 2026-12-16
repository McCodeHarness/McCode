/* Project launchpad: a deliberate, low-friction first step for every empty chat. */
(()=>{
 const source=document.querySelector('.welcome');
 const template=document.createElement('section');template.className='welcome project-launchpad';
 // Decorative wireframe terrain is local and scales with the workspace.
 function landscape(){
  const lines=Array.from({length:31},(_,i)=>{
   const d=['M0',119+i*2,'C94',168-i*2,84,31+i*3,185,88+i*2,
    'S297',164-i*3,355,102-i*2,'S448',-3+i*5,528,60+i*3].join(' ');
   return '<path d="'+d+'"/>';
  });
  return '<svg class="studio-art" aria-hidden="true" viewBox="0 0 528 186" fill="none"><defs><linearGradient id="contour"><stop stop-color="#ac81ff" stop-opacity="0"/><stop offset=".4" stop-color="#9774fb"/><stop offset=".74" stop-color="#ffa6df"/><stop offset="1" stop-color="#f6b9ff" stop-opacity=".05"/></linearGradient></defs><circle cx="348" cy="77" r="49" fill="#dc9aed" opacity=".065"/><circle cx="348" cy="77" r="49" stroke="#dba4ff" stroke-opacity=".25"/><g stroke="url(#contour)" stroke-width=".85">'+lines.join('')+'</g><path fill="#f8ddff" d="M231 54l1 5 5 1-5 1-1 5-1-5-5-1 5-1zm200-35 1 4 4 1-4 1-1 4-1-4-4-1 4-1z"/><g fill="#cf9bec"><circle cx="295" cy="25" r="1.5"/><circle cx="410" cy="72" r="2"/><circle cx="207" cy="40" r="1"/></g></svg>';
 }
 template.innerHTML='<div class="studio-hero">'+landscape()+
  '<button class="studio-project" type="button" title="Choose project folder"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 18V6q0-2 2-2h5l3 3h6q2 0 2 2v9q0 2-2 2H5q-2 0-2-2ZM3 10h18"/></svg><span>Choose a folder</span>⌄</button>'+
  '<div class="launch-heading"><h2>What shall we <span>build?</span></h2></div>'+
  '<div class="launch-project-insight" aria-live="polite"><span class="launch-stack">Inspecting project…</span><span class="launch-file-count"></span><button class="launch-source-switch" type="button" hidden>Choose source folder ↗</button></div></div>'+
  '<details class="launch-brief launch-brief-primary"><summary><span class="launch-brief-summary"><b>Write a task brief</b><small>Define the outcome, steps and checks</small></span><span class="launch-brief-mark" aria-hidden="true">＋</span></summary><div class="launch-brief-body"><div class="launch-brief-intro"><span>TASK DETAILS</span><p>Prepare a draft here, then review it in the composer before sending.</p></div><div class="launch-brief-recovery" role="status" aria-live="polite" hidden><span class="launch-brief-recovery-text">Recovered an unfinished task brief saved on this device.</span><button class="launch-brief-discard" type="button">Discard</button></div><section class="launch-model-readiness" data-state="checking" aria-label="Selected model readiness"><span class="launch-model-dot" aria-hidden="true"></span><div class="launch-model-copy"><b class="launch-model-title">Checking selected model…</b><small class="launch-model-detail">Your draft is safe while readiness is checked.</small></div><button class="launch-model-test" type="button">Test selected · may use API credits</button><button class="launch-model-action" type="button" hidden></button></section><label class="launch-brief-kind">What kind of work?<select class="launch-brief-type"><option value="build">Build a feature</option><option value="fix">Fix a bug</option><option value="explore">Explore and explain</option><option value="review">Review for risks</option></select></label><label class="launch-brief-field">What should McCode accomplish?<textarea class="launch-brief-outcome" rows="2" placeholder="Example: make recent chats easier to scan and reopen"></textarea></label><div class="launch-brief-starters" role="group" aria-label="Start from a task recipe"><span>START WITH</span><button type="button" data-brief-starter="explore">Understand this project</button><button type="button" data-brief-starter="fix">Find a bug</button><button type="button" data-brief-starter="build">Add a feature</button></div><div class="launch-brief-actions"><button class="launch-brief-prepare" type="button"><span aria-hidden="true">↗</span> Prepare task draft</button><span class="launch-brief-feedback" role="status" aria-live="polite">Saved here as you type. Review the prepared draft before sending.</span></div><details class="launch-brief-advanced"><summary>Refine your task <span>Optional · acceptance criteria and workflow</span></summary><label class="launch-brief-field">What does done look like? <span>Optional</span><textarea class="launch-brief-done" rows="2" placeholder="Example: long titles stay readable and clicking a result opens the right chat"></textarea></label><div class="launch-brief-options"><label><input class="launch-brief-plan" type="checkbox"> Show me a short plan before edits</label><label><input class="launch-brief-verify" type="checkbox" checked> Run focused checks before finishing</label></div></details></div></details>'+ 
  '<section class="launch-scan" aria-label="Read-only project briefing"><div class="launch-scan-copy"><div class="launch-scan-badges"><span class="launch-scan-overline">PROJECT BRIEFING</span><span class="launch-scan-readonly">READ ONLY</span></div><h3>Find a place to start</h3><p>Rank three improvements by impact and effort.</p><div class="launch-scan-model" aria-live="polite">Checking selected model…</div></div><button class="launch-scan-start" type="button"><span class="launch-scan-glyph" aria-hidden="true">↗</span><strong>Scan this project</strong><small>Uses your selected model</small></button><div class="launch-scan-note">Read-only request · RunPod never starts automatically</div><div class="launch-scan-status" role="status" aria-live="polite"></div></section>'+ 
  '<div class="launch-recent-projects" hidden><div class="launch-recent-title">RECENT PROJECTS</div><div class="launch-recent-list"></div></div>'+ 
  '<section class="launch-continue" aria-label="Continue a conversation" hidden><div class="launch-continue-head"><div><div class="launch-label">Recent conversations</div><p>Resume a thread or review its earlier chats.</p></div><span class="launch-continue-count"></span></div><div class="launch-continue-list"></div></section>'+ 
  '<section class="launch-options" aria-label="Draft starters">'+
  '<div class="suggestions launch-actions">'+
   '<button data-prompt="Inspect this project, identify the most important unfinished or fragile area, and propose a concise implementation plan before changing files."><span class="launch-action-icon">✦</span><span class="launch-action-copy"><b>Plan a change</b><span>Identify priorities</span></span><span class="launch-arrow" aria-hidden="true">↗</span></button>'+
   '<button data-prompt="Inspect this project and implement a useful feature that fits its existing architecture and visual style. Explain the change and verify the relevant behavior."><span class="launch-action-icon">＋</span><span class="launch-action-copy"><b>Build a feature</b><span>Draft a feature request</span></span><span class="launch-arrow" aria-hidden="true">↗</span></button>'+
   '<button data-prompt="Investigate the current project for a real bug or broken behavior, trace its cause, fix it, and verify the affected path."><span class="launch-action-icon">⌕</span><span class="launch-action-copy"><b>Fix a bug</b><span>Trace and repair</span></span><span class="launch-arrow" aria-hidden="true">↗</span></button>'+
   '<button data-prompt="Map this project’s architecture: explain how the app starts, its key modules, and the safest places to make changes. Do not modify files yet."><span class="launch-action-icon">▧</span><span class="launch-action-copy"><b>Explore code</b><span>Map the architecture</span></span><span class="launch-arrow" aria-hidden="true">↗</span></button></div></section>';
 const starters=template.querySelector('.launch-options');
 template.querySelector('.launch-brief').before(starters);
 const icons=[
  'M12 2l2.3 7.7L22 12l-7.7 2.3L12 22l-2.3-7.7L2 12l7.7-2.3Z',
  'M12 4v16M4 12h16',
  'M17 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0ZM15.5 14.5 21 20',
  'm8 6-6 6 6 6m8-12 6 6-6 6M14 4l-4 16'
 ];
 starters.querySelectorAll('.launch-action-icon').forEach((icon,i)=>{
  icon.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none" aria-hidden="true"><path d="'+icons[i]+'"/></svg>';
 });
 let initialPanel=null;
 if(source){initialPanel=template.cloneNode(true);source.replaceWith(initialPanel)}
 else{const conversation=document.querySelector('#conversation');if(conversation&&!conversation.children.length){initialPanel=template.cloneNode(true);conversation.append(initialPanel)}}
 const recentKey='mccode-recent-workspaces-v1';
 const briefDraftKey='mccode-task-brief:new';
 let inspectedPath='';
 let workspaceKind='checking';
 let pairedSource=null;
 let runpodSnapshot=null;
 function workspacePath(){return document.querySelector('#workspace')?.textContent?.trim()||''}
 function recentWorkspaces(){try{const value=JSON.parse(localStorage.getItem(recentKey)||'[]');return Array.isArray(value)?value.filter(x=>typeof x==='string'&&x.trim()).slice(0,8):[]}catch{return []}}
 function rememberWorkspace(path){const paths=[path,...recentWorkspaces().filter(x=>x!==path)].slice(0,8);try{localStorage.setItem(recentKey,JSON.stringify(paths))}catch{}}
 function workspaceName(path){const clean=path.replace(/[\\/]+$/,'');return clean.split(/[\\/]/).pop()||path}
 function briefFields(panel){return {type:panel.querySelector('.launch-brief-type'),outcome:panel.querySelector('.launch-brief-outcome'),done:panel.querySelector('.launch-brief-done'),plan:panel.querySelector('.launch-brief-plan'),verify:panel.querySelector('.launch-brief-verify'),recovery:panel.querySelector('.launch-brief-recovery'),feedback:panel.querySelector('.launch-brief-feedback')}}
 function refreshBriefRecovery(panel){const fields=briefFields(panel);if(fields.recovery.hidden)return;let saved;try{saved=JSON.parse(localStorage.getItem(briefDraftKey)||'null')}catch{}const current=workspacePath(),norm=path=>String(path||'').replace(/[\\/]+$/,'').replace(/\\/g,'/').toLocaleLowerCase(),different=!!(saved?.workspace&&current&&norm(saved.workspace)!==norm(current)),project=different?` It was drafted for ${workspaceName(saved.workspace)}; preparing it will use the currently selected project.`:'';fields.recovery.querySelector('.launch-brief-recovery-text').textContent='Recovered an unfinished task brief saved on this device.'+project}
 function restoreBrief(panel){const fields=briefFields(panel);let saved;try{saved=JSON.parse(localStorage.getItem(briefDraftKey)||'null')}catch{}if(!saved||typeof saved!=='object')return;fields.type.value=['build','fix','explore','review'].includes(saved.type)?saved.type:'build';fields.outcome.value=typeof saved.outcome==='string'?saved.outcome:'';fields.done.value=typeof saved.done==='string'?saved.done:'';fields.plan.checked=!!saved.plan;fields.verify.checked=saved.verify!==false;const advanced=panel.querySelector('.launch-brief-advanced');if(advanced)advanced.open=!!(fields.done.value.trim()||fields.plan.checked||!fields.verify.checked);fields.recovery.hidden=!(fields.outcome.value.trim()||fields.done.value.trim());if(!fields.recovery.hidden)panel.querySelector(".launch-brief").open=true;refreshBriefRecovery(panel)}
 function saveBrief(panel){const fields=briefFields(panel),value={type:fields.type.value,outcome:fields.outcome.value,done:fields.done.value,plan:fields.plan.checked,verify:fields.verify.checked,workspace:workspacePath(),saved_at:Date.now()};if(!value.outcome.trim()&&!value.done.trim()){localStorage.removeItem(briefDraftKey);fields.recovery.hidden=true;return}try{localStorage.setItem(briefDraftKey,JSON.stringify(value));fields.recovery.hidden=false;fields.recovery.querySelector('.launch-brief-recovery-text').textContent='Task brief autosaved on this device.'}catch{fields.feedback.textContent='Could not save this brief on this device. Prepare it to save it in the composer.'}}
 async function findPairedSource(path,parent){
  const name=workspaceName(path),base=name.replace(/(?:[-_.\s]+build(?:[-_.\s]+fast)?|[-_.\s]+(?:dist|release|artifacts?|output))$/i,'').trim();
  if(!parent||!base||base.toLowerCase()===name.toLowerCase())return null;
  try{
   const siblings=await api('/files?path='+encodeURIComponent(parent));
   const candidate=(Array.isArray(siblings.entries)?siblings.entries:[]).find(item=>item.directory&&String(item.name||'').toLowerCase()===base.toLowerCase());
   if(!candidate?.path)return null;
   const result=await api('/files?path='+encodeURIComponent(candidate.path)),entries=Array.isArray(result.entries)?result.entries:[],names=new Set(entries.map(item=>String(item.name||'').toLowerCase()));
   const manifest=['pyproject.toml','requirements.txt','setup.py','package.json','tsconfig.json','pubspec.yaml','cargo.toml','go.mod','pom.xml','build.gradle','build.gradle.kts','package.swift','gemfile'].some(value=>names.has(value));
   const sourceDirs=new Set(['src','source','app','lib','mccode','web','tests','test','server','scripts']);
   const sourceFolders=entries.filter(item=>item.directory&&sourceDirs.has(String(item.name||'').toLowerCase())).length;
   const sourceFiles=entries.filter(item=>!item.directory&&/\.(?:py|pyw|js|jsx|ts|tsx|mjs|cjs|html|css|scss|dart|rs|go|java|kt|kts|cs|fs|swift|rb|php|vue|svelte)$/i.test(String(item.name||''))).length;
   const buildFolders=entries.filter(item=>item.directory&&['backup','release','releases','dist','build','builds','exe-stage','exe-release','compile-cache','artifacts','out','target'].includes(String(item.name||'').toLowerCase())).length;
   if(buildFolders>=2&&!sourceFolders&&!sourceFiles)return null;
   if(sourceFolders>=2||sourceFiles>=3||(manifest&&(sourceFolders||sourceFiles)))return {path:candidate.path,name:String(candidate.name||base)};
  }catch{}
  return null;
 }
 function useSourceOrChoose(button){
  if(pairedSource&&workspaceKind==='build-output'&&workspacePath()===inspectedPath){switchWorkspace(pairedSource.path,button);return}
  document.querySelector('#workspace')?.click();
 }
 function renderRecent(panel){
  const shelf=panel.querySelector('.launch-recent-projects'),list=panel.querySelector('.launch-recent-list');if(!shelf||!list)return;
  const current=workspacePath(),paths=recentWorkspaces().filter(path=>path!==current).slice(0,5);shelf.hidden=!paths.length;list.replaceChildren();
  for(const path of paths){const button=document.createElement('button');button.type='button';button.className='launch-recent-item';button.title=path;button.append(document.createTextNode(workspaceName(path)));button.addEventListener('click',()=>switchWorkspace(path,button));list.append(button)}
 }
 async function switchWorkspace(path,button){
  if(button.disabled)return;button.disabled=true;status('Switching project…');
  try{await selectProjectFolder(path);status('Ready when you are');toast('Project switched to '+path)}
  catch(error){status('Could not switch project');toast(error.message)}
  finally{button.disabled=false;renderAllRecent()}
 }
 function allPanels(){return [template,...document.querySelectorAll('.project-launchpad')]}
 function renderAllRecent(){allPanels().forEach(renderRecent)}
 function relativeChatTime(value){const date=new Date((value||'').replace(' ','T')+'Z');if(!Number.isFinite(date.getTime()))return 'Recent';const seconds=Math.round((date.getTime()-Date.now())/1000),units=[['day',86400],['hour',3600],['minute',60]];for(const [unit,size] of units)if(Math.abs(seconds)>=size)return new Intl.RelativeTimeFormat(undefined,{numeric:'auto'}).format(Math.round(seconds/size),unit);return 'Just now'}
 function openConversation(chat,button){if(typeof loadChat!=='function')return toast('Chat navigation is still loading. Try again in a moment.');button.disabled=true;loadChat(chat.id).catch(error=>toast(error.message)).finally(()=>{button.disabled=false})}
 function orderedChatGroups(items){const groups=new Map();for(const chat of items){if(!chat?.id)continue;const rawTitle=String(chat.title||'').replace(/\s+/g,' ').trim(),title=rawTitle||'Untitled chat',workspace=chat.workspace||'',projectKey=workspace?workspace.replace(/[\\/]+$/,'').replace(/\\/g,'/').toLocaleLowerCase():'unknown',key=(rawTitle?title.toLocaleLowerCase():'untitled:'+chat.id)+'|'+projectKey;if(!groups.has(key))groups.set(key,{title,workspace,items:[]});groups.get(key).items.push(chat)}return [...groups.values()].map(group=>({...group,items:group.items.sort((a,b)=>Date.parse((b.updated||'').replace(' ','T')+'Z')-Date.parse((a.updated||'').replace(' ','T')+'Z'))})).sort((a,b)=>Date.parse((b.items[0]?.updated||'').replace(' ','T')+'Z')-Date.parse((a.items[0]?.updated||'').replace(' ','T')+'Z'))}
 function renderContinue(panel,items){
  const shelf=panel.querySelector('.launch-continue'),list=panel.querySelector('.launch-continue-list');if(!shelf||!list)return;
  const chats=(Array.isArray(items)?items:[]).map(chat=>({...chat,workspace:chat.workspace||window.mcChatWorkspaceFor?.(chat.id)||''})),groups=orderedChatGroups(chats).slice(0,3),scan=panel.querySelector('.launch-scan');shelf.hidden=!groups.length;panel.classList.toggle('has-recent-chats',groups.length>0);if(scan)scan.before(shelf);list.replaceChildren();
  panel.querySelector('.launch-continue-count').textContent=groups.length?`${chats.length} chat${chats.length===1?'':'s'}`:'';
  for(const group of groups){
   const wrap=document.createElement('article');wrap.className='launch-continue-workstream';
   const chat=group.items[0],button=document.createElement('button');button.type='button';button.className='launch-continue-card';button.title='Resume '+group.title;
   const top=document.createElement('span');top.className='launch-continue-top';const title=document.createElement('strong');title.textContent=group.title;const state=typeof chatState==='function'?chatState(chat.id):'active',badge=document.createElement('small');badge.className='launch-continue-state '+state;badge.textContent=state==='done'?'Done':state==='parked'?'Parked':'Active';badge.setAttribute('aria-label','Work status: '+badge.textContent);const when=document.createElement('time');when.textContent=relativeChatTime(chat.updated);const meta=document.createElement('span');meta.className='launch-continue-card-meta';meta.append(badge,when);top.append(title,meta);
   const preview=document.createElement('span');preview.className='launch-continue-preview';preview.textContent=chat.last_user||chat.last_assistant||'Open this conversation to continue.';
   const project=document.createElement('span');project.className='launch-continue-project'+(group.workspace?'':' missing');project.textContent=group.workspace?'Project · '+workspaceName(group.workspace):'Older chat · project folder not recorded';project.title=group.workspace||'This older conversation has no saved project folder.';if(group.workspace&&!sameWorkspacePath(group.workspace,workspacePath()))project.classList.add('different');
   const bottom=document.createElement('span');bottom.className='launch-continue-bottom';bottom.append(document.createTextNode(group.items.length>1?`${group.items.length} chats`:`${Number(chat.message_count)||0} ${Number(chat.message_count)===1?'message':'messages'}`));const arrow=document.createElement('span');arrow.className='launch-continue-arrow';arrow.textContent=group.workspace&&!sameWorkspacePath(group.workspace,workspacePath())?'Review project ↗':state==='done'?'Review result ↗':state==='parked'?'Resume parked ↗':'Resume latest ↗';bottom.append(arrow);button.append(top,preview,project,bottom);button.addEventListener('click',()=>openConversation(chat,button));wrap.append(button);
   if(group.items.length>1){const toggle=document.createElement('button');toggle.type='button';toggle.className='launch-continue-expand';toggle.setAttribute('aria-expanded','false');toggle.textContent=`Show ${group.items.length-1} earlier conversations`;const history=document.createElement('div');history.className='launch-continue-history';history.hidden=true;toggle.addEventListener('click',()=>{const open=history.hidden;history.hidden=!open;toggle.setAttribute('aria-expanded',String(open));toggle.textContent=open?'Hide earlier conversations':`Show ${group.items.length-1} earlier conversations`;if(open&&!history.childElementCount){for(const prior of group.items.slice(1)){const item=document.createElement('button');item.type='button';item.className='launch-continue-history-item';const head=document.createElement('span');head.className='launch-continue-history-head';const date=document.createElement('time');date.textContent=relativeChatTime(prior.updated);const messages=document.createElement('small');const count=Number(prior.message_count)||0;messages.textContent=`${count} ${count===1?'message':'messages'}`;head.append(date,messages);const excerpt=document.createElement('span');excerpt.className='launch-continue-history-preview';excerpt.textContent=prior.last_user||prior.last_assistant||'No message preview available.';item.append(head,excerpt);item.title='Resume conversation from '+date.textContent;item.addEventListener('click',()=>openConversation(prior,item));history.append(item)}}});wrap.append(toggle,history)}
   list.append(wrap)
  }
 } async function loadContinue(panel){try{renderContinue(panel,await api('/chats'))}catch{const shelf=panel.querySelector('.launch-continue');if(shelf)shelf.hidden=true}}
 document.addEventListener('mccode:chat-state-changed',()=>document.querySelectorAll('.project-launchpad').forEach(loadContinue));
 function renderDraft(panel){
  let card=panel.querySelector('.launch-draft-card');const draft=localStorage.getItem('mccode-draft:new')||'';
  if(!draft.trim()){card?.remove();return}
  if(!card){card=document.createElement('section');card.className='launch-draft-card';card.setAttribute('aria-label','Recovered draft');const copy=document.createElement('div');copy.className='launch-draft-copy';const label=document.createElement('span');label.className='launch-draft-label';label.textContent='UNSENT DRAFT · SAVED ON THIS DEVICE';const preview=document.createElement('p');preview.className='launch-draft-preview';copy.append(label,preview);const actions=document.createElement('div');actions.className='launch-draft-actions';const resume=document.createElement('button');resume.type='button';resume.className='launch-draft-resume';resume.textContent='Resume draft';resume.addEventListener('click',()=>{const input=document.querySelector('#prompt');if(input){input.value=localStorage.getItem('mccode-draft:new')||'';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();input.scrollIntoView({behavior:'smooth',block:'center'})}});const discard=document.createElement('button');discard.type='button';discard.className='launch-draft-discard';discard.textContent='Discard';discard.addEventListener('click',()=>{localStorage.removeItem('mccode-draft:new');const input=document.querySelector('#prompt');if(input&&!chatId)input.value='';renderAllDrafts()});actions.append(resume,discard);card.append(copy,actions);const anchor=panel.querySelector(':scope > .launch-brief');if(anchor)panel.insertBefore(card,anchor);else panel.append(card)}
  card.querySelector('.launch-draft-preview').textContent=draft.trim().slice(0,320)+(draft.trim().length>320?'…':'');
 }
 function renderAllDrafts(){allPanels().forEach(renderDraft)}
 async function inspectWorkspace(path){
  if(!path||path===inspectedPath)return;inspectedPath=path;
  workspaceKind='checking';pairedSource=null;
  const labels=[...document.querySelectorAll('.launch-stack'),template.querySelector('.launch-stack')].filter(Boolean),counts=[...document.querySelectorAll('.launch-file-count'),template.querySelector('.launch-file-count')].filter(Boolean);
  const sourceButtons=[...document.querySelectorAll('.launch-source-switch'),template.querySelector('.launch-source-switch')].filter(Boolean);sourceButtons.forEach(button=>button.hidden=true);
  labels.forEach(node=>node.textContent='Inspecting project…');counts.forEach(node=>node.textContent='');
  try{
   const result=await api('/files?path='+encodeURIComponent(path));
   if(workspacePath()!==path)return;
   const entries=Array.isArray(result.entries)?result.entries:[],names=new Set(entries.map(item=>String(item.name||'').toLowerCase()));
   const stacks=[];
   if(['pyproject.toml','requirements.txt','setup.py','pipfile','environment.yml'].some(name=>names.has(name)))stacks.push('Python');
   if(['package.json','tsconfig.json','bun.lockb','pnpm-lock.yaml'].some(name=>names.has(name)))stacks.push('JavaScript / TypeScript');
   if(names.has('pubspec.yaml'))stacks.push('Flutter / Dart');
   if(names.has('cargo.toml'))stacks.push('Rust');
   if(names.has('go.mod'))stacks.push('Go');
   if([...names].some(name=>name.endsWith('.sln')||name.endsWith('.csproj')))stacks.push('.NET');
   if(names.has('pom.xml')||names.has('build.gradle')||names.has('build.gradle.kts'))stacks.push('Java');
   if(names.has('package.swift'))stacks.push('Swift');
   if(names.has('gemfile'))stacks.push('Ruby');
   const files=entries.filter(item=>!item.directory).length,folders=entries.length-files;
   const buildNames=new Set(['backup','release','releases','dist','build','builds','exe-stage','exe-release','compile-cache','artifacts','out','target']);
   const sourceDirs=new Set(['src','source','app','lib','mccode','web','tests','test','server']);
   const buildFolders=entries.filter(item=>item.directory&&buildNames.has(String(item.name||'').toLowerCase())).length;
   const sourceFiles=entries.filter(item=>!item.directory&&/\.(?:py|pyw|js|jsx|ts|tsx|mjs|cjs|html|css|scss|dart|rs|go|java|kt|kts|cs|fs|swift|rb|php|vue|svelte)$/i.test(String(item.name||''))).length;
   const sourceFolders=entries.filter(item=>item.directory&&sourceDirs.has(String(item.name||'').toLowerCase())).length;
   const buildOutput=files<=4&&buildFolders>=2&&sourceFiles===0&&sourceFolders===0&&!stacks.length;
   if(buildOutput)pairedSource=await findPairedSource(path,result.parent);
   if(workspacePath()!==path)return;
   workspaceKind=buildOutput?'build-output':(stacks.length||sourceFiles||sourceFolders?'source':'unknown');
   const label=buildOutput?(pairedSource?`Build output folder · source project found: ${pairedSource.name}`:'Build output folder detected · source code not found'):stacks.length?stacks.join(' · '):'Project folder';
   labels.forEach(node=>node.textContent=label);counts.forEach(node=>node.textContent=buildOutput?`${files} files · ${buildFolders} build folders`:`${files} file${files===1?'':'s'} · ${folders} folder${folders===1?'':'s'} at project root`);
   sourceButtons.forEach(button=>{button.hidden=!buildOutput;button.textContent=pairedSource?`Open ${pairedSource.name} source ↗`:'Choose source folder ↗';button.title=pairedSource?`Switch to ${pairedSource.path}; no scan or server start will occur`:'Open the folder picker to select the editable source project'});allPanels().forEach(updateScanModel);
  }catch(error){if(workspacePath()===path){workspaceKind='unknown';labels.forEach(node=>node.textContent='Project details unavailable');counts.forEach(node=>node.textContent='You can still start a task or change projects');allPanels().forEach(updateScanModel)}}
 }
 function updateScanModel(panel){
  const modelNode=panel.querySelector('.launch-scan-model'),button=panel.querySelector('.launch-scan-start');if(!modelNode||!button)return;
  const briefPrepare=panel.querySelector('.launch-brief-prepare');if(briefPrepare)briefPrepare.disabled=workspaceKind==='checking'||!workspacePath()||workspacePath()!==inspectedPath;
  button.disabled=false;
  if(workspaceKind==='checking'||!workspacePath()||workspacePath()!==inspectedPath){modelNode.dataset.state=button.dataset.state='unknown';modelNode.textContent='Checking the selected project folder before preparing a scan.';button.querySelector('strong').textContent='Checking project folder';button.querySelector('small').textContent='No request is sent during this check';button.disabled=true;return}
  if(workspaceKind==='build-output'&&workspacePath()===inspectedPath){modelNode.dataset.state=button.dataset.state='workspace';modelNode.textContent=pairedSource?`Editable source project found beside this build folder: ${pairedSource.name}.`:'Selected folder contains build artifacts, but McCode could not find the editable source project.';button.querySelector('strong').textContent=pairedSource?'Switch to source project':'Choose source folder';button.querySelector('small').textContent=pairedSource?'Change folders only · no scan or server start':'Open the folder picker to select your code';return}
  const select=document.querySelector('#profile'),profiles=typeof cfg!=='undefined'&&Array.isArray(cfg?.profiles)?cfg.profiles:[],profile=profiles.find(item=>item.id===select?.value);
  const provider=profile&&Array.isArray(cfg?.providers)?cfg.providers.find(item=>item.id===profile.provider):null;
  modelNode.dataset.state='selected';button.dataset.state='selected';
  if(select?.value==='kaggle-qwen4-35b-direct'){
   modelNode.textContent='Qwen4 on Kaggle only receives the text you send.';
   button.querySelector('strong').textContent='Project scan unavailable';
   button.querySelector('small').textContent='Choose an agent model for project access';
   button.disabled=true;return;
  }
  if(!profile){modelNode.textContent='Connect or choose a model to start';button.querySelector('strong').textContent='Set up a model';button.querySelector('small').textContent='Choose a profile first';return}
  if(provider?.runpod_managed){
   const name=profile.name||profile.model;
   if(runpodSnapshot?.ready){modelNode.dataset.state=button.dataset.state='ready';modelNode.textContent=`Selected · ${name} · API ready`;button.querySelector('strong').textContent='Scan this project';button.querySelector('small').textContent='Read-only scan · server ready'}
   else if(runpodSnapshot?.replacement_pending&&!runpodSnapshot?.pod_found_id){modelNode.dataset.state=button.dataset.state='unknown';modelNode.textContent=`Selected · ${name} · verifying pending Pod placement`;button.querySelector('strong').textContent='View placement check';button.querySelector('small').textContent='RunPod has not confirmed the Pod identity'}
   else if(runpodSnapshot?.capacity_retry){modelNode.dataset.state=button.dataset.state='searching';modelNode.textContent=`Selected · ${name} · searching for an available Pod`;button.querySelector('strong').textContent='View Pod search';button.querySelector('small').textContent=runpodSnapshot.remote_status==='EXITED'?'Compute remains stopped · retrying within your cap':'Placement not confirmed · checking RunPod'}
   else if(runpodSnapshot?.session){modelNode.dataset.state=button.dataset.state='starting';modelNode.textContent=`Selected · ${name} · server starting`;button.querySelector('strong').textContent='View server startup';button.querySelector('small').textContent='Review progress · no scan sent yet'}
   else if(runpodSnapshot?.remote_status==='EXITED'){modelNode.dataset.state=button.dataset.state='stopped';modelNode.textContent=`Selected · ${name} · server stopped`;button.querySelector('strong').textContent='Review server startup';button.querySelector('small').textContent='Choose Start in RunPod controls'}
   else{modelNode.dataset.state=button.dataset.state='unknown';modelNode.textContent=`Selected · ${name} · checking server status`;button.querySelector('strong').textContent='Check server status';button.querySelector('small').textContent='Verify before scanning'}
  }else{modelNode.textContent=`Selected model · ${profile.name||profile.model}`;button.querySelector('strong').textContent='Scan this project';button.querySelector('small').textContent='Read-only scan · no file changes'}
 }
 function updateModelReadiness(panel){
  const strip=panel.querySelector('.launch-model-readiness');if(!strip)return;
  const title=strip.querySelector('.launch-model-title'),detail=strip.querySelector('.launch-model-detail'),test=strip.querySelector('.launch-model-test'),action=strip.querySelector('.launch-model-action'),select=document.querySelector('#profile'),profiles=Array.isArray(cfg?.profiles)?cfg.profiles:[],profile=profiles.find(item=>item.id===select?.value),provider=profile&&cfg?.providers?.find(item=>item.id===profile.provider),s=runpodSnapshot;
  strip.dataset.state='checking';action.hidden=true;test.hidden=false;test.disabled=false;test.textContent='Test · API use';
  if(select?.value==='kaggle-qwen4-35b-direct'){
   title.textContent='Qwen4 35B · Kaggle on demand';detail.textContent='GPUs start only on Send. Each reply resets the 10-minute idle timer.';
   test.hidden=true;return;
  }
  if(!profile){strip.dataset.state='setup';title.textContent='No model selected';detail.textContent='Choose or configure a model before starting a task.';test.hidden=true;action.hidden=false;action.textContent='Choose a model';action.onclick=()=>document.querySelector('#profileSwitch')?.click();return}
  if(provider?.runpod_managed){
   if(s?.ready){strip.dataset.state='ready';title.textContent='Model ready · '+(profile.name||profile.model);detail.textContent='The API is responding. Retesting may use API credits; task drafts stay local until you press Send.';test.textContent='Test again · API use'}
   else if(s?.session){strip.dataset.state='starting';title.textContent='Model server is starting';detail.textContent=(s.phase&&s.phase!=='Idle'?s.phase+' · ':'')+'Wait for API readiness; your draft stays here.';test.hidden=true;action.hidden=false;action.textContent='View startup';action.onclick=()=>document.querySelector('#runpodBtn')?.click()}
   else if(s?.capacity_retry||s?.replacement_pending){strip.dataset.state='searching';title.textContent='Searching for an available server';detail.textContent='No compute starts from this card. Your task draft is safe.';test.hidden=true;action.hidden=false;action.textContent='View search';action.onclick=()=>document.querySelector('#runpodBtn')?.click()}
   else if(s?.remote_status==='EXITED'){strip.dataset.state='stopped';title.textContent='Model server is stopped';detail.textContent='Start it explicitly when you are ready. Drafting does not start paid compute.';test.hidden=true;action.hidden=false;action.textContent='Review server controls';action.onclick=()=>document.querySelector('#runpodBtn')?.click()}
   else{strip.dataset.state='checking';title.textContent='Checking RunPod readiness';detail.textContent='The model is not tested by this card. Check status or choose another model.';test.hidden=true;action.hidden=false;action.textContent='View RunPod status';action.onclick=()=>document.querySelector('#runpodBtn')?.click()}
   return;
  }
  const dot=document.querySelector('#modelDot');
  if(dot?.classList.contains('up')){strip.dataset.state='ready';title.textContent='Model ready · '+(profile.name||profile.model);detail.textContent='The selected endpoint responded. Testing sends a short request and may use API credits; your task only sends when you press Send.';test.textContent='Test again · API use'}
  else if(dot?.classList.contains('testing')){strip.dataset.state='checking';title.textContent='Testing · '+(profile.name||profile.model);detail.textContent='Checking the selected endpoint with a short request.';test.disabled=true;test.textContent='Checking…'}
  else if(dot?.classList.contains('down')){strip.dataset.state='offline';title.textContent='Model did not respond';detail.textContent='Check the provider URL, credentials, and model settings, or choose another profile.';action.hidden=false;action.textContent='Open model settings';action.onclick=()=>document.querySelector('#settingsBtn')?.click()}
  else{strip.dataset.state='untested';title.textContent='Selected · '+(profile.name||profile.model);detail.textContent='Test sends one short model request and may use API credits; it does not send your task or start RunPod.'}
 }
 function updateAllModelReadiness(){allPanels().forEach(updateModelReadiness)}
 function onRunpodStatus(event){runpodSnapshot=event.detail||null;allPanels().forEach(updateScanModel)}
 function renderOpportunityBoard(panel){
  const answers=document.querySelectorAll('#conversation .message.assistant .body');
  const answer=answers[answers.length-1];
  if(!answer)return;
  const raw=answer.innerText||answer.textContent||'';
  const start=raw.indexOf('"opportunities"');if(start<0)return;
  const objectStart=raw.lastIndexOf('{',start);if(objectStart<0)return;
  let end=-1,depth=0,inString=false,escaped=false;
  for(let i=objectStart;i<raw.length;i++){const ch=raw[i];if(inString){if(escaped)escaped=false;else if(ch==='\\')escaped=true;else if(ch==='"')inString=false;continue}if(ch==='"'){inString=true;continue}if(ch==='{')depth++;else if(ch==='}'&&--depth===0){end=i+1;break}}
  if(end<0)return;
  let data;try{data=JSON.parse(raw.slice(objectStart,end))}catch{return}
  if(!Array.isArray(data.opportunities)||!data.opportunities.length)return;
  const article=answer.closest('.message.assistant');if(!article)return;
  let root=article.querySelector('.launch-opportunity-board');if(!root){root=document.createElement('section');root.className='launch-opportunity-board';root.setAttribute('aria-label','Project opportunities');answer.after(root)}
  const signature=JSON.stringify(data.opportunities.slice(0,3));if(root.dataset.signature===signature)return;root.dataset.signature=signature;root.replaceChildren();
  const head=document.createElement('div');head.className='launch-opportunity-head';
  const title=document.createElement('h4');title.textContent='Choose your next win';
  const sub=document.createElement('span');sub.textContent=`${Math.min(3,data.opportunities.length)} evidence-backed options`;
  head.append(title,sub);root.append(head);
  const cards=document.createElement('div');cards.className='launch-opportunity-grid';root.append(cards);
  data.opportunities.slice(0,3).forEach((item,index)=>{
   if(!item||typeof item!=='object')return;
   const card=document.createElement('article');card.className='launch-opportunity-card';
   const rank=document.createElement('span');rank.className='launch-opportunity-rank';rank.textContent=String(index+1).padStart(2,'0');
   const name=document.createElement('h5');name.textContent=String(item.title||`Opportunity ${index+1}`);
   const benefit=document.createElement('p');benefit.className='launch-opportunity-benefit';benefit.textContent=String(item.benefit||'');
   const evidence=document.createElement('div');evidence.className='launch-opportunity-evidence';evidence.textContent=Array.isArray(item.evidence)?item.evidence.map(String).join(' · '):String(item.evidence||'');
   const meta=document.createElement('div');meta.className='launch-opportunity-meta';
   const effort=document.createElement('span');effort.textContent='EFFORT · '+String(item.effort||'Unrated');
   const risk=document.createElement('span');risk.textContent='RISK · '+String(item.risk||'Unrated');meta.append(effort,risk);
   const choose=document.createElement('button');choose.type='button';choose.className='launch-opportunity-choose';choose.textContent='Prepare task ↗';
   choose.addEventListener('click',()=>{
    const prompt=document.querySelector('#prompt');
    const task=String(item.task||`Implement this opportunity: ${item.title||''}. Benefit: ${item.benefit||''}. Evidence: ${evidence.textContent}. Effort: ${item.effort||'unrated'}. Risk: ${item.risk||'unrated'}. First inspect the relevant files and verify assumptions, then implement the smallest complete solution and run relevant checks.`).trim();
    prompt.value=task;prompt.dispatchEvent(new Event('input',{bubbles:true}));prompt.focus();prompt.scrollIntoView({behavior:'smooth',block:'center'});
    choose.textContent='Prepared ✓';toast('Task prepared in the composer. Review it, then choose Send when ready.');
   });
   card.append(rank,name,benefit,evidence,meta,choose);cards.append(card);
  });
 }
 async function startProjectScan(panel,button){
  const note=panel.querySelector('.launch-scan-status');if(button.disabled)return;
  if(workspaceKind==='checking'||workspacePath()!==inspectedPath){note.textContent='Checking the selected project folder first. No request was sent.';return}
  if(workspaceKind==='build-output'){note.textContent=pairedSource?'Switching to the detected editable source folder. No briefing or server start is being sent.':'This folder contains build artifacts rather than editable source code. Choose the folder with the project source before starting a briefing.';useSourceOrChoose(button);return}
  if(busy){note.textContent='Stop the active run before starting a project briefing.';return}
  const select=document.querySelector('#profile'),profiles=typeof cfg!=='undefined'&&Array.isArray(cfg?.profiles)?cfg.profiles:[],profile=profiles.find(item=>item.id===select?.value);
  if(!profile){note.textContent='Choose a model profile first. The briefing will not start paid compute.';document.querySelector('#settingsBtn')?.click();return}
  const input=document.querySelector('#prompt');
  if(input?.value.trim()){note.textContent='Your composer has an unsent draft. Send it or clear it before starting this briefing.';input.focus();input.scrollIntoView({behavior:'smooth',block:'center'});return}
  const provider=Array.isArray(cfg?.providers)?cfg.providers.find(item=>item.id===profile.provider):null;
  button.disabled=true;note.textContent=provider?.runpod_managed?'Checking that the selected RunPod model is already ready…':'Preparing the read-only briefing…';
  try{
   if(provider?.runpod_managed){
    let state;try{state=await api('/runpod')}catch(error){note.textContent='RunPod status could not be verified. No scan was sent and no server was started.';return}
    if(!state.session||!state.ready){note.textContent=state.session?'RunPod is still starting. Wait until the model is ready, then retry.':'RunPod is stopped. Start it explicitly or choose another model; this briefing will not start paid compute.';document.querySelector('#runpodPower')?.scrollIntoView({behavior:'smooth',block:'center'});return}
   }
   const prompt=`Read-only project briefing for the active workspace: ${workspacePath()||'the selected project'}. Do not create, edit, move, or delete files. Do not run write commands, make network requests, or start paid services. Use read-only tools to inspect the project structure, its documentation, and available tests. Return exactly three evidence-backed opportunities, ranked by user impact, as the final content of your response in this exact JSON shape (no markdown fences): {"opportunities":[{"title":"short name","benefit":"user-facing outcome","evidence":["path: concrete evidence"],"effort":"S/M/L","risk":"plain-language risk","task":"a concrete implementation prompt"}]}. Include the three ranked entries and stop; do not implement anything.`;
   input.value=prompt;input.dispatchEvent(new Event('input',{bubbles:true}));
   await send();
   if(chatId)note.textContent='Project briefing started · read-only request sent to '+(profile.name||profile.model)+'.';
   else note.textContent='The briefing was not started. Review the composer and try again.';
  }catch(error){note.textContent='Could not start the briefing: '+error.message}
  finally{button.disabled=false;updateScanModel(panel)}
 }
 function bind(panel){
  panel.querySelector('.studio-project').addEventListener('click',()=>document.querySelector('#workspace')?.click());
  renderRecent(panel);
  renderDraft(panel);
  updateScanModel(panel);
  updateModelReadiness(panel);
  panel.querySelector('.launch-source-switch')?.addEventListener('click',event=>useSourceOrChoose(event.currentTarget));
  panel.querySelector('.launch-scan-start')?.addEventListener('click',event=>{if(workspaceKind==='build-output'&&workspacePath()===inspectedPath){useSourceOrChoose(event.currentTarget);return}const select=document.querySelector('#profile'),profile=cfg?.profiles?.find(item=>item.id===select?.value),provider=profile&&cfg.providers?.find(item=>item.id===profile.provider);if(provider?.runpod_managed&&!runpodSnapshot?.ready){document.querySelector('#runpodBtn')?.click();return}startProjectScan(panel,event.currentTarget)});
  const brief=panel.querySelector('.launch-brief'),briefOutcome=panel.querySelector('.launch-brief-outcome'),briefDone=panel.querySelector('.launch-brief-done'),briefPrepare=panel.querySelector('.launch-brief-prepare'),briefFeedback=panel.querySelector('.launch-brief-feedback');
   restoreBrief(panel);const savedFields=briefFields(panel);[savedFields.type,savedFields.outcome,savedFields.done,savedFields.plan,savedFields.verify].forEach(field=>{field?.addEventListener('input',()=>saveBrief(panel));field?.addEventListener('change',()=>saveBrief(panel))});
   const briefStarters={explore:{type:'explore',outcome:'Map this project’s structure and trace its main user workflow. Identify the entry point, the important files, and the data or tools involved before suggesting changes.'},fix:{type:'fix',outcome:'Inspect this project for a reproducible bug. Reproduce the behavior, trace it to the root cause, make a focused repair, and add a regression check where practical.'},build:{type:'build',outcome:'Inspect this project and identify one high-value feature that fits its existing architecture. Implement it using the project’s established patterns and verify the main user workflow.'}};
   panel.querySelectorAll('[data-brief-starter]').forEach(button=>button.addEventListener('click',()=>{const starter=briefStarters[button.dataset.briefStarter];if(!starter)return;savedFields.type.value=starter.type;savedFields.outcome.value=starter.outcome;saveBrief(panel);savedFields.feedback.textContent='Starter loaded and saved on this device. Refine the outcome, then prepare a draft to review; nothing has been sent.';savedFields.outcome.focus();savedFields.outcome.setSelectionRange(savedFields.outcome.value.length,savedFields.outcome.value.length)}));
   panel.querySelector('.launch-brief-discard')?.addEventListener('click',()=>{localStorage.removeItem(briefDraftKey);savedFields.type.value='build';savedFields.outcome.value='';savedFields.done.value='';savedFields.plan.checked=false;savedFields.verify.checked=true;savedFields.recovery.hidden=true;savedFields.feedback.textContent='Saved task brief discarded.'});
  panel.querySelector('.launch-model-test')?.addEventListener('click',async event=>{const button=event.currentTarget,strip=panel.querySelector('.launch-model-readiness'),title=strip.querySelector('.launch-model-title'),detail=strip.querySelector('.launch-model-detail'),profileId=document.querySelector('#profile')?.value;if(!profileId){updateModelReadiness(panel);return}button.disabled=true;button.textContent='Checking…';title.textContent='Testing selected model…';detail.textContent='Sending one short completion request; provider API credits may be used. Your task is not sent and no RunPod server is started.';strip.dataset.state='checking';try{const result=await window.pingModel(profileId);title.textContent=result?.ok?'Model ready · '+(cfg?.profiles?.find(item=>item.id===profileId)?.name||profileId):'Model did not respond';detail.textContent=result?.ok?'The short test request completed and may use API credits. Your task will only be sent when you press Send.':String(result?.error||'The endpoint did not respond. Review model settings or select another profile.');strip.dataset.state=result?.ok?'ready':'offline';if(!result?.ok){const action=strip.querySelector('.launch-model-action');action.hidden=false;action.textContent='Open model settings';action.onclick=()=>document.querySelector('#settingsBtn')?.click()}}catch(error){strip.dataset.state='offline';title.textContent='Model check failed';detail.textContent=error.message}finally{button.disabled=false;button.textContent='Test selected · may use API credits';updateAllModelReadiness()}});
  briefPrepare?.addEventListener('click',()=>{
   const outcome=briefOutcome?.value.trim()||'';if(!outcome){briefFeedback.textContent='Describe the outcome you want first.';briefOutcome?.focus();return}
   if(workspaceKind==='build-output'&&workspacePath()===inspectedPath){briefFeedback.textContent=pairedSource?'Switch to the editable source project first.':'Choose the folder with your source code first.';useSourceOrChoose(briefPrepare);return}
   const type=panel.querySelector('.launch-brief-type')?.value||'build',names={build:'Build a feature',fix:'Fix a bug',explore:'Explore and explain the project',review:'Review the project for risks'},kind=names[type]||names.build,done=briefDone?.value.trim()||'The requested outcome works as described and can be explained clearly.',instructions=[];
   if(type==='explore')instructions.push('Do not change files; inspect the relevant project areas and explain your findings.');
   else if(type==='review')instructions.push('Do not edit files; report only actionable findings, ordered by impact, with exact file and code evidence.');
   else if(type==='fix')instructions.push('Trace the problem to its root cause, make a focused repair, and add or update a regression check where appropriate.');
   else instructions.push('Inspect the existing architecture and visual patterns, then implement the requested improvement.');
   if(panel.querySelector('.launch-brief-plan')?.checked)instructions.push('First give me a short plan and wait for my approval before making edits.');
   if(panel.querySelector('.launch-brief-verify')?.checked)instructions.push('Run the focused tests or checks for the affected behavior and report their actual results.');
   instructions.push('Keep work scoped to this request, preserve unrelated changes, and list the files changed.');
   const prompt=document.querySelector('#prompt');if(!prompt){briefFeedback.textContent='The message composer is unavailable. Try opening a new chat again.';return}
   prompt.value=`${kind}\n\nProject folder\n${workspacePath()}\n\nOutcome\n${outcome}\n\nDone when\n${done}\n\nWorking agreement\n${instructions.map(item=>'• '+item).join('\n')}`;
   prompt.dispatchEvent(new Event('input',{bubbles:true}));localStorage.removeItem(briefDraftKey);savedFields.recovery.hidden=true;briefFeedback.textContent='Draft prepared. Review and edit it in the composer before sending.';brief?.removeAttribute('open');prompt.focus();prompt.scrollIntoView({behavior:'smooth',block:'center'});toast('Task brief ready to review in the composer.');
  });
  renderOpportunityBoard(panel);
  loadContinue(panel);
  panel.querySelectorAll('[data-prompt]').forEach(button=>button.addEventListener('click',()=>{
   const prompt=document.querySelector('#prompt');
   prompt.value=button.dataset.prompt;
   prompt.dispatchEvent(new Event('input',{bubbles:true}));
   prompt.focus();
  }));
  const conversation=document.querySelector('#conversation');
  if(conversation&&!conversation.dataset.opportunityObserver){
   conversation.dataset.opportunityObserver='1';
   new MutationObserver(()=>allPanels().forEach(renderOpportunityBoard)).observe(conversation,{childList:true,subtree:true,characterData:true});
  }
  renderOpportunityBoard(panel);
 }
 function syncWorkspace(){
  const path=workspacePath();
  for(const panel of allPanels()){
   const button=panel.querySelector('.studio-project');
   button.querySelector('span').textContent=path?(workspaceName(path)||path):'Choose a folder';
   button.title=path||'Choose project folder';
  }
  if(path){rememberWorkspace(path);renderAllRecent();inspectWorkspace(path)}
 }
 bind(initialPanel||template);syncWorkspace();
 const composer=document.querySelector('#prompt');
 if(composer)composer.addEventListener('input',()=>{if(!chatId)renderAllDrafts()});
 const workspace=document.querySelector('#workspace');
 if(workspace)new MutationObserver(syncWorkspace).observe(workspace,{subtree:true,childList:true,characterData:true});
 document.querySelector('#profile')?.addEventListener('change',()=>{allPanels().forEach(updateScanModel);updateAllModelReadiness()});
 document.querySelector('#modelDot')?.addEventListener('DOMAttrModified',()=>updateAllModelReadiness());
 new MutationObserver(updateAllModelReadiness).observe(document.querySelector('#modelDot'),{attributes:true,attributeFilter:['class']});
 document.addEventListener('mccode:config-loaded',()=>{allPanels().forEach(updateScanModel);allPanels().forEach(refreshBriefRecovery);updateAllModelReadiness()});
 document.addEventListener('mccode:runpod-status',event=>{onRunpodStatus(event);updateAllModelReadiness()});
 document.addEventListener('mccode:new-chat',()=>{
  const next=template.cloneNode(true);
  bind(next);
  document.querySelector('#conversation').replaceChildren(next);
  syncWorkspace();
 });
})();
