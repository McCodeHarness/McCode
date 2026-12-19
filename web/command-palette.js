/* Searchable command palette for fast, discoverable navigation across McCode. */
(()=>{
 const dialog=document.querySelector('#commandDialog'),input=document.querySelector('#commandSearch'),results=document.querySelector('#commandResults');
 if(!dialog||!input||!results)return;
 const actions=[
  ['All tools','Search every local creation, proof, planning and release tool','tools creation proof planning release analysis experiments',()=>window.McLab.open()],
  ['New chat','Start with a fresh conversation','new create conversation',()=>document.querySelector('#newChat')?.click()],
  ['Toggle focus layout','Hide the sidebar and activity panel for a wider work area','focus fullscreen expand hide panels',()=>window.mcToggleFocusMode?.()],
  ['Choose a model','Search and pin configured model profiles','model provider profile switchboard',()=>document.querySelector('#profileSwitch')?.click()],
  ['Version history','Compare checkpoints and restore a reviewed file','history checkpoint restore changes',()=>document.querySelector('#historyBtn')?.click()],
  ['Proof capsules','Open evidence capture, verification, export and replay tools','proof evidence capsule verify export replay',()=>window.McLab.openSurface?.('capsules')],
  ['Open browser','Browse a site inside McCode','web browser crawler',()=>document.querySelector('#browserBtn')?.click()],
  ['Files and editor','Browse project files and edit a file','file code editor project',()=>document.querySelector('#filesBtn')?.click()],
  ['PowerShell terminal','Run a command in the selected project','terminal command shell powershell',()=>document.querySelector('#terminalBtn')?.click()],
  ['Git changes','Review the current working tree','git diff changes source control',()=>document.querySelector('#gitBtn')?.click()],
  ['Export conversation','Download this chat and its changed files as Markdown','save download transcript share conversation files sources',()=>window.mcExportConversation?.()],
  ['Find in conversation','Search this chat and jump to a matching message','find search conversation messages history error path',()=>window.mcOpenConversationSearch?.()],
  ['Inspect context','See estimated model-window use, headroom, and largest messages','tokens context budget window compact',()=>document.querySelector('#ctxDetails')?.click()],
  ['Session activity','See tool calls and subagent progress','agent activity tools subagents',()=>document.querySelector('#activityBtn')?.click()],
  ['Settings and models','Configure providers, profiles, and workspace','settings provider api configuration',()=>document.querySelector('#settingsBtn')?.click()],
  ['RunPod server controls','View server status and explicit start/stop controls','gpu cloud server compute runpod cost',()=>document.querySelector('#runpodBtn')?.click()],
  ['Personal vault','Open encrypted local logins and saved details','vault passwords autofill',()=>document.querySelector('#vaultBtn')?.click()],
  ['MCP marketplaces','Find integrations and tools','mcp tools marketplace integrations',()=>document.querySelector('#marketBtn')?.click()],
  ['Schedules and cron','Review recurring tasks','schedule automation cron',()=>document.querySelector('#schedulesBtn')?.click()],
  ['SSH connections','Open remote host connections','ssh remote server',()=>document.querySelector('#sshBtn')?.click()],
  ['Local memory','Review saved project memory','memory notes context',()=>document.querySelector('#memoryBtn')?.click()],
  ['Skills','Browse agent skills','skills instructions',()=>document.querySelector('#skillsBtn')?.click()],
  ['Change project folder','Choose the project folder for new work','workspace project folder change',()=>document.querySelector('#workspace')?.click()]
 ].map(([label,detail,keywords,run])=>({kind:'action',label,detail,keywords,run}));
 let chats=[],projects=[],recipes=[],activeIndex=0,loading=false;
 const key='mccode-recent-workspaces-v1';
 function localProjects(){try{return JSON.parse(localStorage.getItem(key)||'[]').filter(x=>typeof x==='string'&&x.trim()).slice(0,8)}catch{return []}}
 function localRecipes(){try{return JSON.parse(localStorage.getItem('mccode-prompt-recipes-v1')||'[]').filter(x=>x&&typeof x.id==='string'&&typeof x.name==='string'&&typeof x.prompt==='string').slice(0,100).map(recipe=>({kind:'recipe',label:recipe.name,detail:(recipe.category||'Other')+' · '+(document.querySelector('#prompt')?.value.trim()?'Add to current draft':'Insert into composer'),keywords:recipe.prompt,run:()=>window.mcInsertPromptRecipe?.(recipe.id,!!document.querySelector('#prompt')?.value.trim())}))}catch{return []}}
 const leaf=path=>path.replace(/[\\/]+$/,'').split(/[\\/]/).pop()||path;
 function row(item,group){const b=document.createElement('button');b.type='button';b.className='command-option';b.setAttribute('role','option');b.dataset.kind=item.kind;const icon=document.createElement('span');icon.className='command-option-icon';icon.textContent=item.kind==='chat'?'◷':item.kind==='project'?'⌂':item.kind==='recipe'?'▤':'↗';const copy=document.createElement('span');copy.className='command-option-copy';const title=document.createElement('strong');title.textContent=item.label;const detail=document.createElement('small');detail.textContent=item.detail||group;copy.append(title,detail);const hint=document.createElement('kbd');hint.textContent=item.kind==='action'?'↵':item.kind==='chat'?'OPEN':item.kind==='recipe'?'DRAFT':'SWITCH';b.append(icon,copy,hint);b.onclick=()=>{dialog.close();item.run()};return b}
 function matches(item,query){if(!query)return true;const hay=(item.label+' '+(item.detail||'')+' '+(item.keywords||'')).toLocaleLowerCase();return query.trim().toLocaleLowerCase().split(/\s+/).every(part=>hay.includes(part))}
 function render(){const query=input.value;results.replaceChildren();activeIndex=0;const groups=[['ACTIONS',actions.filter(x=>matches(x,query))],['TOOLS',query.trim()?(window.McLab?.list()||[]).map(t=>({kind:'action',label:t.title,detail:(t.suiteTitle?t.suiteTitle+' · ':'')+t.description,run:()=>window.McLab.open(t.id)})).filter(x=>matches(x,query)):[]],['PROMPT RECIPES',recipes.filter(x=>matches(x,query))],['RECENT CHATS',chats.filter(x=>matches(x,query))],['RECENT PROJECTS',projects.filter(x=>matches(x,query))]];let count=0;for(const [name,items] of groups){if(!items.length)continue;const heading=document.createElement('div');heading.className='command-group-label';heading.textContent=name;results.append(heading);for(const item of items){results.append(row(item,name));count++}}if(!count){const empty=document.createElement('div');empty.className='command-empty';empty.textContent=loading?'Loading recent chats…':'No matches. Try a shorter search.';results.append(empty)}highlight()}
 function highlight(){const rows=[...results.querySelectorAll('.command-option')];rows.forEach((row,i)=>{row.classList.toggle('is-active',i===activeIndex);row.setAttribute('aria-selected',i===activeIndex?'true':'false')});rows[activeIndex]?.scrollIntoView({block:'nearest'})}
 async function loadChats(){loading=true;render();try{const response=await fetch('/api/chats',{headers:{'X-McCode':'1'}});if(!response.ok)throw Error('Unable to load recent chats');chats=(await response.json()).slice(0,40).map(item=>({kind:'chat',label:item.title||item.id,detail:(item.updated||'Recent chat')+' · '+item.id,keywords:item.id,run:()=>{if(typeof loadChat==='function')loadChat(item.id).catch(error=>toast(error.message))}}))}catch{chats=[]}finally{loading=false;render()}}
 async function switchProject(path){if(typeof busy!=='undefined'&&busy)return toast('Stop the active run before switching projects.');try{await selectProjectFolder(path);toast('Project switched to '+path)}catch(error){toast(error.message)}}
 function open(){if(dialog.open){input.focus();input.select();return}projects=localProjects().map(path=>({kind:'project',label:leaf(path),detail:path,keywords:path,run:()=>switchProject(path)}));recipes=localRecipes();dialog.showModal();input.value='';render();input.focus();loadChats()}
 document.querySelectorAll('#commandBtn,#commandBtnTop').forEach(button=>button.addEventListener('click',open));
 input.addEventListener('input',render);
 input.addEventListener('keydown',event=>{const count=results.querySelectorAll('.command-option').length;if(event.key==='ArrowDown'){event.preventDefault();activeIndex=Math.min(count-1,activeIndex+1);highlight()}else if(event.key==='ArrowUp'){event.preventDefault();activeIndex=Math.max(0,activeIndex-1);highlight()}else if(event.key==='Enter'){event.preventDefault();results.querySelectorAll('.command-option')[activeIndex]?.click()}else if(event.key==='Escape'){event.preventDefault();dialog.close()}});
 dialog.addEventListener('close',()=>{const trigger=document.activeElement?.id==='commandSearch'?document.querySelector('#commandBtnTop'):document.querySelector('#commandBtn');trigger?.focus()});
 document.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();open()}else if(event.key==='Escape'&&dialog.open){event.preventDefault();dialog.close()}});
})();


