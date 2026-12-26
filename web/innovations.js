const $=selector=>document.querySelector(selector);
const $$=selector=>[...document.querySelectorAll(selector)];
const state={capsules:[],capsule:null,projects:[],project:null,jobs:[],job:null,scan:null,translation:null,egm:[],egmProject:null,genome:null,evaluation:null,palette:[],studioTimer:null,rea:[],reaInvestigation:null,planApproval:null,methods:null,methodItems:[]};
const API='/api/innovations';

function toast(message){const node=$('#hubToast');node.textContent=message;node.style.display='block';clearTimeout(toast.timer);toast.timer=setTimeout(()=>node.style.display='none',5200)}
function pretty(value){return typeof value==='string'?value:JSON.stringify(value,null,2)}
function output(selector,value){$(selector).textContent=pretty(value)}
async function api(path,body,options={}){
  const init=body instanceof FormData?{method:options.method||'POST',headers:{'X-McCode':'1'},body}:body!==undefined?{method:options.method||'POST',headers:{'content-type':'application/json','X-McCode':'1'},body:JSON.stringify(body)}:{method:options.method||'GET'};
  const response=await fetch(API+path,init);
  const text=await response.text();
  let data;try{data=text?JSON.parse(text):{}}catch{data=text}
  if(!response.ok){const detail=data&&data.detail;throw new Error(typeof detail==='string'?detail:detail?JSON.stringify(detail):text||('HTTP '+response.status))}
  return data;
}
async function mainApi(path,body,options={}){
  const init=body instanceof FormData?{method:options.method||'POST',headers:{'X-McCode':'1'},body}:body!==undefined?{method:options.method||'POST',headers:{'content-type':'application/json','X-McCode':'1'},body:JSON.stringify(body)}:{method:options.method||'GET'};
  const response=await fetch(path,init);
  const text=await response.text();
  let data;try{data=text?JSON.parse(text):{}}catch{data=text}
  if(!response.ok){const detail=data&&data.detail;throw new Error(typeof detail==='string'?detail:detail?JSON.stringify(detail):text||('HTTP '+response.status))}
  return data;
}
async function run(button,fn){
  if(button)button.disabled=true;
  try{return await fn()}catch(error){toast(error.message);throw error}finally{if(button)button.disabled=false}
}
function pill(value){const v=String(value||'').toLowerCase();const cls=['completed','ok','verified','healthy','valid','true'].includes(v)?'ok':['failed','error','invalid','broken'].includes(v)?'bad':'warn';return `<span class="status-pill ${cls}">${escapeHtml(value||'unknown')}</span>`}
function escapeHtml(value){return String(value??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function list(container,items,renderer,onclick){
  const node=$(container);node.replaceChildren();
  if(!items.length){node.innerHTML='<p class="muted">Nothing here yet.</p>';return}
  for(const item of items){const row=document.createElement('div');row.className='list-item';row.innerHTML=renderer(item);row.onclick=()=>onclick(item,row);node.append(row)}
}
function languages(){return $('#locLanguages').value.split(',').map(x=>x.trim()).filter(Boolean)}
function workspaceQuery(value){return value?'?workspace='+encodeURIComponent(value):''}
function artifact(selector,row){const frame=$(selector);if(!frame)return;const doc=row&&row.html_document;if(doc){frame.srcdoc=doc;frame.style.display='block'}else{frame.removeAttribute('srcdoc');frame.style.display='none'}}
function capsuleQuery(){return workspaceQuery(state.capsule?.workspace)}
function egmQuery(){return workspaceQuery(state.egmProject?.workspace)}

function activateTab(name){
  let selected=null;
  $$('.tabs button').forEach(button=>{
    const active=button.dataset.tab===name;
    button.classList.toggle('active',active);
    if(active)selected=button.dataset.tab;
  });
  if(!selected)return;
  $$('.tab-panel').forEach(panel=>panel.classList.toggle('active',panel.id==='tab-'+selected));
}
$$('.tabs button').forEach(button=>button.onclick=()=>activateTab(button.dataset.tab));
const launchParams=new URLSearchParams(location.search);
const launchTab=launchParams.get('tab'),launchFeature=launchParams.get('feature')||'';
if(launchParams.get('embedded')==='1'){
  document.body.classList.add('embedded');
  if(launchFeature){
    const banner=document.createElement('div');
    banner.className='embedded-feature-banner';
    const label=document.createElement('span');label.textContent='Selected tool';
    const strong=document.createElement('strong');strong.textContent=launchFeature;
    banner.append(label,strong);document.body.prepend(banner);
  }
}
if(launchTab)activateTab(launchTab);

async function refreshWorkspace(){try{const cfg=await fetch('/api/config').then(r=>r.json());state.workspace=cfg.workspace||'';$('#workspaceBadge').textContent=cfg.workspace||'No workspace selected';$('#workspaceBadge').title=cfg.workspace||''}catch{$('#workspaceBadge').textContent='Workspace unavailable'}}

/* Feature map */
async function refreshRegistry(){const row=await api('/catalog');const items=row.items||[];$('#registryStats').innerHTML=`<p><b>${items.length}</b> capabilities in this workspace</p>`;list('#registryList',items,x=>`<strong>${escapeHtml(x.title)}</strong><small>${escapeHtml(x.group)} · ${escapeHtml(x.description)}</small>`,()=>{})}
$('#registryRefresh').onclick=event=>run(event.target,refreshRegistry);

/* Runtime method catalog */
async function refreshMethods(){
  const row=await api('/methods');
  state.methods=row;state.methodItems=row.items||[];
  const board=$('#methodFamilies');
  if(board){
    board.replaceChildren();
    for(const [family,meta] of Object.entries(row.families||{})){
      const card=document.createElement('div');card.className='board-card';
      card.innerHTML=`<strong>${escapeHtml(meta.surface)}</strong><small>${meta.count} methods · runtime tool ${escapeHtml(meta.tool)}</small>`;
      board.append(card);
    }
  }
  fillMethodActions();
}
function fillMethodActions(){
  const select=$('#methodAction');if(!select)return;
  const family=$('#methodFamily')?.value||'context';
  select.replaceChildren();
  for(const row of state.methodItems.filter(x=>x.family===family)){
    const option=document.createElement('option');option.value=row.action;option.textContent=`${row.number}. ${row.title}`;option.title=row.summary;select.append(option);
  }
}
async function invokeMethod(family,action,args={}){
  return api(`/methods/${encodeURIComponent(family)}/${encodeURIComponent(action)}`,args);
}
$('#methodFamily')?.addEventListener('change',fillMethodActions);
$('#methodRefreshBtn')?.addEventListener('click',event=>run(event.target,refreshMethods));
$('#methodRunBtn')?.addEventListener('click',event=>run(event.target,async()=>{
  let args;try{args=JSON.parse($('#methodArgs').value||'{}')}catch(error){return toast('Method arguments must be valid JSON: '+error.message)}
  output('#methodOutput',await invokeMethod($('#methodFamily').value,$('#methodAction').value,args));
}));

/* Proof capsules */
async function refreshCapsules(){const data=await api('/capsules');state.capsules=data.capsules||[];renderCapsules()}
function renderCapsules(){list('#capsuleList',state.capsules,x=>`<strong>${escapeHtml(x.task||x.id)} ${pill(x.status)}</strong><small>${escapeHtml(x.id)} · trust ${x.trust?.score??'—'} · ${x.created_at?new Date(x.created_at).toLocaleString():new Date((x.started_at||0)*1000).toLocaleString()}</small>`,(x,row)=>{state.capsule=x;$$('#capsuleList .list-item').forEach(n=>n.classList.remove('selected'));row.classList.add('selected');output('#capsuleDetail',x)})}
$('#capsuleRefresh').onclick=event=>run(event.target,refreshCapsules);
$('#capsuleStart').onclick=event=>run(event.target,async()=>{const row=await api('/capsules/start',{task:$('#capsuleTask').value,capture:true});state.capsule=row;output('#capsuleDetail',row);await refreshCapsules();toast('Manual capsule started; finish it through the API or run lifecycle')});
$('#capsuleVerify').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');output('#capsuleDetail',await api(`/capsules/${state.capsule.id}/verify${capsuleQuery()}`,{}))});
$('#capsuleReport').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');const row=await api(`/capsules/${state.capsule.id}/report${capsuleQuery()}`);output('#capsuleDetail',row.markdown||row)});
$('#capsuleVisualReport').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');const row=await api(`/capsules/${state.capsule.id}/proof-html${capsuleQuery()}`);artifact('#capsuleArtifact',row);output('#capsuleDetail',{path:row.path,bytes:row.bytes,note:'Standalone proof report rendered above and included in .mcapsule exports.'})});
$('#capsuleExport').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');output('#capsuleDetail',await api(`/capsules/${state.capsule.id}/export${capsuleQuery()}`,{}))});
$('#capsuleRollback').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');output('#capsuleDetail',await api(`/capsules/${state.capsule.id}/rollback${capsuleQuery()}`,{dry_run:true}))});
$('#capsuleVisualBtn').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');const file=$('#capsuleVisualFile').files[0];if(!file)return toast('Choose an image first');const form=new FormData();form.append('file',file);form.append('label','hub-visual-proof');output('#capsuleDetail',await api(`/capsules/${state.capsule.id}/visual${capsuleQuery()}`,form))});
$('#capsuleFinish').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');const result=prompt('Completion evidence/result summary for this capsule:',state.capsule.result||'Manual verification completed');if(result===null)return;output('#capsuleDetail',await api(`/capsules/${state.capsule.id}/finish${capsuleQuery()}`,{result,status:'completed'}));await refreshCapsules()});
$('#capsuleNoteBtn').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');const note=$('#capsuleNote').value.trim();if(!note)return toast('Write the ledger note first');output('#capsuleDetail',await api(`/capsules/${state.capsule.id}/event${capsuleQuery()}`,{kind:'manual-note',payload:{note}}));$('#capsuleNote').value=''});
$('#capsuleCheckBtn').onclick=event=>run(event.target,async()=>{if(!state.capsule)return toast('Choose a capsule first');const command=$('#capsuleCheckCmd').value.trim();if(!command)return toast('Enter the command that was observed');output('#capsuleDetail',await api(`/capsules/${state.capsule.id}/check${capsuleQuery()}`,{command,exit_code:Number($('#capsuleCheckExit').value),source:'manual-observation'}))});

/* Video and launch studio */
async function refreshStudio(){const data=await api('/studio/projects');state.projects=data.projects||[];renderStudioProjects();const jobs=await api('/studio/jobs');state.jobs=jobs.jobs||[];renderStudioJobs()}
function renderStudioProjects(){list('#studioProjects',state.projects,x=>`<strong>${escapeHtml(x.product||x.title||x.id)}</strong><small>${escapeHtml(x.kind)} · ${escapeHtml(x.aspect)} · ${x.duration||''}s · ${escapeHtml(x.id)}</small>`,(x,row)=>{state.project=x;$$('#studioProjects .list-item').forEach(n=>n.classList.remove('selected'));row.classList.add('selected');output('#studioOutput',x)})}
function renderStudioJobs(){list('#studioJobs',state.jobs,x=>`<strong>${escapeHtml(x.project_id||x.id)} ${pill(x.status)}</strong><div class="progress"><i style="width:${Math.round(x.progress||0)}%"></i></div><small>${Math.round(x.progress||0)}% · ${escapeHtml(x.message||'')}</small>`,(x,row)=>{state.job=x;$$('#studioJobs .list-item').forEach(n=>n.classList.remove('selected'));row.classList.add('selected');output('#studioOutput',x)})}
async function studioPoll(){try{const jobs=await api('/studio/jobs');state.jobs=jobs.jobs||[];renderStudioJobs();if(state.job){const fresh=state.jobs.find(x=>x.id===state.job.id);if(fresh)state.job=fresh}}catch{}}
$('#studioCreate').onclick=event=>run(event.target,async()=>{const row=await api('/studio/projects',{brief:$('#studioBrief').value,kind:$('#studioKind').value,aspect:$('#studioAspect').value,duration:Number($('#studioDuration').value),style:$('#studioStyle').value,product:$('#studioProduct').value.trim(),audience:$('#studioAudience').value.trim()});state.project=row;output('#studioOutput',row);await refreshStudio()});
$('#studioBrandKit').onclick=event=>run(event.target,async()=>output('#studioOutput',await api('/studio/brand-kit',{})));
$('#studioRefresh').onclick=event=>run(event.target,refreshStudio);
$('#studioVisualize').onclick=event=>run(event.target,async()=>{if(!state.project)return toast('Choose or create a project first');const backend=$('#studioVisualBackend').value;if(backend==='openai-images'&&!confirm('Scene keyframes will be generated through the configured image API and may use provider credits. Continue?'))return;const row=await api(`/studio/projects/${state.project.id}/visualize`,{backend,profile:$('#studioImageProfile').value.trim()});output('#studioOutput',row);await refreshStudio()});
$('#studioRender').onclick=event=>run(event.target,async()=>{if(!state.project)return toast('Choose or create a project first');const row=await api(`/studio/projects/${state.project.id}/render`,{aspects:[...$('#studioRenderAspects').selectedOptions].map(x=>x.value).length?[...$('#studioRenderAspects').selectedOptions].map(x=>x.value):[$('#studioAspect').value],voice:$('#studioVoice').checked,fps:12});state.job=row;output('#studioOutput',row);await refreshStudio()});
for(const [id,action] of [['#studioPause','pause'],['#studioResume','resume'],['#studioCancel','cancel']])$(id).onclick=event=>run(event.target,async()=>{if(!state.job)return toast('Choose a job first');output('#studioOutput',await api(`/studio/jobs/${state.job.id}/${action}`,{}));await refreshStudio()});
setInterval(studioPoll,3500);

/* Translation and localization */
$('#locScan').onclick=event=>run(event.target,async()=>{state.scan=await api('/localization/scan',{});output('#locScanOut',state.scan)});
$('#locTranslate').onclick=event=>run(event.target,async()=>{
  if(!state.scan)state.scan=await api('/localization/scan',{});
  const items=((state.scan.strings||state.scan.items)||[]).slice(0,80);
  state.translation=await api('/localization/translate',{items,languages:languages(),mode:'pseudo',write_catalogs:true});
  output('#locScanOut',{note:'Pseudo-localization catalogs written. Model translation is separate and explicit.',result:state.translation});
});
$('#locTranslateModel').onclick=event=>run(event.target,async()=>{
  if(!confirm('Model translation sends extracted strings to the selected default model profile and may use provider credits. Continue?'))return;
  if(!state.scan)state.scan=await api('/localization/scan',{});
  const items=((state.scan.strings||state.scan.items)||[]).slice(0,80);
  state.translation=await api('/localization/translate',{items,languages:languages(),mode:'model',write_catalogs:true});
  output('#locScanOut',state.translation);
});
$('#locApply').onclick=event=>run(event.target,async()=>{
  if(!state.scan)state.scan=await api('/localization/scan',{});
  const scanItems=((state.scan.strings||state.scan.items)||[]).slice(0,80);
  if(!state.translation)state.translation=await api('/localization/translate',{items:scanItems,languages:languages(),mode:'pseudo',write_catalogs:true});
  const scopedScan={...state.scan,items:scanItems,count:scanItems.length};
  if(!confirm(`Rewrite up to ${scanItems.length} scanned string occurrence(s) into generated i18n key references? Only the first 80 scan rows are in scope. Backups are written under .mccode/i18n/backups first. Continue?`))return;
  output('#locOpsOut',await api('/localization/apply',{scan:scopedScan,translations:state.translation.translations||state.translation,rewrite:true}));
});
$('#locDrift').onclick=event=>run(event.target,async()=>output('#locOpsOut',await api('/localization/drift',{languages:languages()})));
$('#locRtl').onclick=event=>run(event.target,async()=>output('#locOpsOut',await api('/localization/rtl-report',{})));
$('#locStore').onclick=event=>run(event.target,async()=>output('#locOpsOut',await api('/localization/store-listings',{languages:languages(),app_name:'McCode²',description:'Local-first agent workspace',features:['Reality capsules','Harness evolution','Offline localization']})));

/* Agent instructions */
$('#agentAnalyze').onclick=event=>run(event.target,async()=>output('#agentOut',await api('/agent-os/analyze',{})));
$('#agentPreview').onclick=event=>run(event.target,async()=>{const personas=$('#agentPersonas').value.split(',').map(x=>x.trim()).filter(Boolean);const row=await api('/agent-os/build',{personas,write:false});output('#agentOut',row);$('#agentText').value=row.documents?.['AGENTS.md']||row.tree?.['AGENTS.md']||''});
$('#agentWrite').onclick=event=>run(event.target,async()=>{if(!confirm('Write the generated system under .mccode/agent-docs in the current workspace?'))return;const personas=$('#agentPersonas').value.split(',').map(x=>x.trim()).filter(Boolean);output('#agentOut',await api('/agent-os/build',{personas,write:true}))});
$('#agentAudit').onclick=event=>run(event.target,async()=>output('#agentOut',await api('/agent-os/audit',{})));
$('#agentTelemetry').onclick=event=>run(event.target,async()=>output('#agentOut',await api('/agent-os/telemetry')));
$('#agentLint').onclick=event=>run(event.target,async()=>output('#agentLintOut',await api('/agent-os/lint',{text:$('#agentText').value})));
$('#agentEvals').onclick=event=>run(event.target,async()=>output('#agentLintOut',await api('/agent-os/evals',{text:$('#agentText').value})));
$('#agentCompile').onclick=event=>run(event.target,async()=>{if(!confirm('Write cross-harness compatibility files in the workspace?'))return;output('#agentLintOut',await api('/agent-os/compile',{text:$('#agentText').value,write:true}))});

function renderDelegation(data){const board=$('#delegationBoard');if(!board)return;board.replaceChildren();for(const [name,rows] of Object.entries(data.columns||{})){const col=document.createElement('section');col.className='board-column';col.innerHTML=`<h3>${escapeHtml(name)} <span>${rows.length}</span></h3>`;for(const row of rows.slice(0,12)){const card=document.createElement('div');card.className='board-card';card.innerHTML=`<strong>${escapeHtml(row.bot_name||row.worker||row.name||row.id||'assignment')}</strong><small>${escapeHtml(row.task||row.assignment||'')}</small><small>${escapeHtml(row.manager_name||row.manager||'')} · ${escapeHtml(row.status||name)}</small>`;col.append(card)}if(!rows.length)col.insertAdjacentHTML('beforeend','<p class="empty">Empty</p>');board.append(col)}}
async function refreshDelegation(){const data=await api('/collaboration/delegation');renderDelegation(data);output('#cognitionOps',data.summary||data)}
/* Planning and reverse engineering */
async function refreshEgm(){const data=await api('/egm/projects');state.egm=data.projects||[];list('#egmProjects',state.egm,x=>`<strong>${escapeHtml(x.idea||x.id)} ${pill(x.status)}</strong><small>${escapeHtml(x.id)} · findings ${x.open_findings??0}/${x.findings??0}</small>`,(x,row)=>{state.egmProject=x;$$('#egmProjects .list-item').forEach(n=>n.classList.remove('selected'));row.classList.add('selected');output('#egmOut',x)})}
$('#egmRefresh').onclick=event=>run(event.target,refreshEgm);
$('#egmBrainstorm').onclick=event=>run(event.target,async()=>{const row=await api('/egm/brainstorm',{idea:$('#egmIdea').value});state.egmProject=row;output('#egmOut',row);await refreshEgm()});
$('#egmDraft').onclick=event=>run(event.target,async()=>{if(!state.egmProject)return toast('Choose or create an EGM project first');output('#egmOut',await api(`/egm/${state.egmProject.id}/draft${egmQuery()}`,{}));await refreshEgm()});
$('#egmReview').onclick=event=>run(event.target,async()=>{if(!state.egmProject)return toast('Choose an EGM project first');const useModel=confirm('Use the configured model for semantic review? OK uses API credits; Cancel runs deterministic local review only.');output('#egmOut',await api(`/egm/${state.egmProject.id}/review`,{workspace:state.egmProject.workspace,use_model:useModel}));await refreshEgm()});
$('#egmHandoff').onclick=event=>run(event.target,async()=>{if(!state.egmProject)return toast('Choose an EGM project first');output('#egmOut',await api(`/egm/${state.egmProject.id}/handoff${egmQuery()}`,{}))});
$('#reaStatus').onclick=event=>run(event.target,async()=>output('#reaOut',await api('/rea/status')));
$('#reaFiles').onclick=event=>run(event.target,async()=>output('#reaOut',await mainApi('/api/decompilation/files?workspace='+encodeURIComponent(state.workspace||''))));
$('#reaAnalyze').onclick=event=>run(event.target,async()=>{const target=$('#reaTarget').value.trim();if(!target)return toast('Enter a binary path inside the workspace first');if(!confirm('Start local Ghidra/apktool analysis of this workspace binary? It can take minutes but uses no model credits.'))return;const row=await mainApi('/api/decompilation/analyze',{path:target,criterion:$('#reaQuestion').value,workspace:state.workspace||'',tool:'auto'});$('#reaJobId').value=row.id||'';output('#reaOut',row)});
$('#reaJobStatus').onclick=event=>run(event.target,async()=>{const id=$('#reaJobId').value.trim();if(!id)return toast('Enter or create an analysis job id first');const row=await mainApi('/api/decompilation/jobs/'+encodeURIComponent(id));output('#reaOut',row);if(row.status==='complete'&&state.reaInvestigation)await api(`/rea/investigations/${state.reaInvestigation.id}/receipts`,{kind:'decompiler-output',source:row.binary||'analysis job',observation:'Local analysis completed; inspect source/output before drawing conclusions.',confidence:'medium',limitations:'Decompiler output is approximate and must be reviewed.',data:{job:id,tool:row.tool,output:(row.output||'').slice(0,500)}})});
async function refreshRea(){const row=await api('/rea/investigations');state.rea=row.investigations||[];list('#reaInvestigations',state.rea,x=>`<strong>${escapeHtml(x.question||x.id)} ${pill(x.status)}</strong><small>${escapeHtml(x.id)} · receipts ${x.receipts?.length||0}</small>`,(x,row)=>{state.reaInvestigation=x;$$('#reaInvestigations .list-item').forEach(n=>n.classList.remove('selected'));row.classList.add('selected');output('#reaOut',x)})}
$('#reaRefresh').onclick=event=>run(event.target,refreshRea);
$('#reaPlan').onclick=event=>run(event.target,async()=>{const row=await api('/rea/plan',{question:$('#reaQuestion').value,target:$('#reaTarget').value});state.reaInvestigation=row;output('#reaOut',row);await refreshRea()});
$('#reaAddReceipt').onclick=event=>run(event.target,async()=>{if(!state.reaInvestigation)return toast('Choose or create an investigation first');const text=$('#reaReceipt').value.trim();if(!text)return toast('Describe the observed evidence first');output('#reaOut',await api(`/rea/investigations/${state.reaInvestigation.id}/receipts`,{kind:'observation',source:'operator',observation:text,confidence:'medium'}));await refreshRea()});
$('#reaBrief').onclick=event=>run(event.target,async()=>{if(!state.reaInvestigation)return toast('Choose or create an investigation first');output('#reaOut',await api(`/rea/investigations/${state.reaInvestigation.id}/brief${workspaceQuery(state.reaInvestigation.workspace)}`,{}))});

/* Color and design */
function syncColor(value){$('#colorText').value=value;try{$('#colorInput').value=value}catch{}}
$('#colorInput').oninput=event=>syncColor(event.target.value);
$('#colorText').onchange=event=>syncColor(event.target.value);
$('#colorConvert').onclick=event=>run(event.target,async()=>{const row=await api('/color/convert',{color:$('#colorText').value});output('#colorOut',row);await api('/color/remember',{color:$('#colorText').value,source:'manual'})});
$('#colorScale').onclick=event=>run(event.target,async()=>{const row=await api('/color/scale',{color:$('#colorText').value,steps:9,target:'#ffffff'});state.palette=row.scale;output('#colorOut',row)});
$('#eyeDropper').onclick=async event=>{
  await run(event.target,async()=>{
    const color=await window.mcPickColor(()=>toast('Try picking the pixel under your mouse instead.'));
    if(!color)return;
    syncColor(color);
    output('#colorOut',await api('/color/convert',{color}));
    await api('/color/remember',{color,source:'browser-eyedropper'});
  });
};
$('#cursorDropper').onclick=event=>run(event.target,async()=>{toast('Move the mouse over any Windows screen pixel; sampling in 3 seconds…');await new Promise(resolve=>setTimeout(resolve,3000));const row=await api('/color/cursor-pixel',{});syncColor(row.hex);output('#colorOut',row);toast('Picked '+row.hex+' at '+row.x+','+row.y)});
$('#magnifierBtn').onclick=event=>run(event.target,async()=>{const row=await api('/color/magnifier',{cursor:true});const img=$('#magnifierPreview');img.src=row.image_data_url;img.style.display='block';syncColor(row.center_pixel.hex);output('#colorOut',row)});
$('#desktopPixel').onclick=event=>run(event.target,async()=>{const row=await api('/color/desktop-pixel',{x:Number($('#pixelX').value),y:Number($('#pixelY').value)});syncColor(row.hex);output('#colorOut',row)});
$('#colorHistoryBtn').onclick=event=>run(event.target,async()=>output('#colorOut',await api('/color/history')));
$('#paletteExtract').onclick=event=>run(event.target,async()=>{const file=$('#paletteFile').files[0];if(!file)return toast('Choose an image first');const form=new FormData();form.append('file',file);form.append('count','8');const row=await api('/color/palette',form);state.palette=(row.palette||row.colors||[]).map(x=>x.hex||x);output('#colorOpsOut',row)});
$('#colorTokens').onclick=event=>run(event.target,async()=>{const colors=state.palette.length?state.palette:[$('#colorText').value];output('#colorOpsOut',await api('/color/tokens',{colors,format:'css',prefix:'mc'}))});
$('#themeSimulate').onclick=event=>run(event.target,async()=>{const colors=state.palette.length?state.palette:[$('#colorText').value];output('#colorOpsOut',await api('/color/theme-simulation',{colors,name:'hub-theme'}))});
$('#colorDrift').onclick=event=>run(event.target,async()=>output('#colorOpsOut',await api('/color/drift',{})));
$('#contrastBtn').onclick=event=>run(event.target,async()=>output('#colorOpsOut',await api('/color/contrast',{foreground:$('#contrastA').value,background:$('#contrastB').value})));

/* Time travel and code intelligence */
$('#timeTimeline').onclick=event=>run(event.target,async()=>output('#timeOut',await api('/insights/timeline')));
$('#timeHeatmap').onclick=event=>run(event.target,async()=>{const row=await api('/insights/heatmap');artifact('#timeArtifact',row);output('#timeOut',row)});
$('#timeRisk').onclick=event=>run(event.target,async()=>output('#timeOut',await api('/insights/risk')));
$('#timeGraph').onclick=event=>run(event.target,async()=>output('#timeOut',await api('/insights/architecture')));
$('#timeAutopsy').onclick=event=>run(event.target,async()=>output('#timeOut',await api('/insights/autopsy',{question:$('#autopsyQuestion').value})));
$('#timeBisect').onclick=event=>run(event.target,async()=>{if(!$('#bisectCommand').value.trim())return toast('Enter a test command first');output('#timeOut',await api('/insights/bisect',{command:$('#bisectCommand').value}))});
$('#deadCode').onclick=event=>run(event.target,async()=>output('#intelOut',await api('/insights/dead-code')));
$('#depsScan').onclick=event=>run(event.target,async()=>output('#intelOut',await api('/insights/dependencies')));
$('#testGaps').onclick=event=>run(event.target,async()=>output('#intelOut',await api('/insights/test-gaps')));
$('#impactBtn').onclick=event=>run(event.target,async()=>output('#intelOut',await api('/insights/impact',{symbol:$('#impactSymbol').value})));
$('#repoMapBtn').onclick=event=>run(event.target,async()=>output('#intelOut',await invokeMethod('context','repomap_build',{})));
$('#hybridRetrieveBtn').onclick=event=>run(event.target,async()=>output('#intelOut',await invokeMethod('context','retrieval_pipeline',{query:$('#contextQuery').value,limit:8})));
$('#indexFreshnessBtn').onclick=event=>run(event.target,async()=>output('#intelOut',await invokeMethod('context','index_freshness_check',{})));
$('#symbolDefsBtn').onclick=event=>run(event.target,async()=>output('#intelOut',await invokeMethod('context','symbol_defs',{symbol:$('#impactSymbol').value})));
$('#symbolRefsBtn').onclick=event=>run(event.target,async()=>output('#intelOut',await invokeMethod('context','symbol_refs',{symbol:$('#impactSymbol').value})));

/* Human cognition layer */
$('#crystalBtn').onclick=event=>run(event.target,async()=>output('#cognitionOut',await api('/collaboration/crystallize',{prompt:$('#crystalPrompt').value})));
$('#sketchCapture').onclick=event=>run(event.target,async()=>{const file=$('#sketchFile').files[0];if(!file)return toast('Choose a sketch or screenshot first');const form=new FormData();form.append('file',file);form.append('text',$('#crystalPrompt').value);form.append('source','sketch');const row=await api('/collaboration/capture-sketch',form);state.captureId=row.id;output('#cognitionOut',row)});
$('#sketchVision').onclick=event=>run(event.target,async()=>{if(!state.captureId)return toast('Capture a sketch task first');if(!confirm('Send the captured sketch to the default/configured vision-capable model profile? This may use provider credits. Continue?'))return;output('#cognitionOut',await api(`/collaboration/captures/${state.captureId}/vision`,{}))});
$('#voiceLocalTranscribe').onclick=event=>run(event.target,async()=>{const file=$('#voiceFile').files[0];if(!file)return toast('Choose an audio file first');const form=new FormData();form.append('audio',file);const data=await api('/collaboration/transcribe-local',form);$('#crystalPrompt').value=(data.text||'').trim()||$('#crystalPrompt').value;output('#cognitionOut',data)});
$('#voiceTranscribe').onclick=event=>run(event.target,async()=>{const file=$('#voiceFile').files[0];if(!file)return toast('Choose an audio file first');if(!confirm('Transcription sends this audio to the configured transcription model/provider and may use provider credits. Continue?'))return;const form=new FormData();form.append('audio',file);form.append('profile','');const response=await fetch('/api/transcribe',{method:'POST',headers:{'X-McCode':'1'},body:form});const data=await response.json();if(!response.ok)throw Error(data.detail||'Transcription failed');$('#crystalPrompt').value=(data.text||'').trim()||$('#crystalPrompt').value;output('#cognitionOut',data)});
$('#voiceCapture').onclick=event=>run(event.target,async()=>output('#cognitionOut',await api('/collaboration/capture',{audio_transcript:$('#crystalPrompt').value,source:'voice-transcript'})));
$('#assumptionAdd').onclick=event=>run(event.target,async()=>output('#cognitionOut',await api('/collaboration/assumptions',{text:$('#assumptionText').value,blast_radius:'medium'})));
$('#assumptionRefresh').onclick=event=>run(event.target,async()=>output('#cognitionOut',await api('/collaboration/assumptions')));
$('#tasteAdd').onclick=event=>run(event.target,async()=>output('#cognitionOps',await api('/collaboration/taste',{domain:'general',principle:$('#tasteText').value})));
$('#delegationBtn').onclick=event=>run(event.target,refreshDelegation);
$('#planDiffBtn').onclick=event=>run(event.target,async()=>{state.planApproval=await api('/collaboration/plan-approval',{old:$('#planOld').value,new:$('#planNew').value,title:'McCode plan revision'});output('#cognitionOps',state.planApproval)});
$('#planApprove').onclick=event=>run(event.target,async()=>{if(!state.planApproval)return toast('Record a plan diff first');output('#cognitionOps',await api(`/collaboration/plan-approvals/${state.planApproval.id}`,{decision:'approved',comment:'Approved in McCode Tools'}))});
$('#planReject').onclick=event=>run(event.target,async()=>{if(!state.planApproval)return toast('Record a plan diff first');output('#cognitionOps',await api(`/collaboration/plan-approvals/${state.planApproval.id}`,{decision:'rejected',comment:'Rejected in McCode Tools'}))});
$('#planListBtn').onclick=event=>run(event.target,async()=>output('#cognitionOps',await api('/collaboration/plan-approvals')));
$('#arenaBtn').onclick=event=>run(event.target,async()=>{const profiles=$('#arenaProfiles').value.split(',').map(x=>x.trim()).filter(Boolean);if(profiles.length<2)return toast('Enter at least two configured profile ids');if(!confirm('The arena sends the prompt to every selected model profile and may use provider credits. Continue?'))return;output('#cognitionOps',await api('/collaboration/arena',{prompt:$('#crystalPrompt').value,profiles}))});
$('#offlineAdd').onclick=event=>run(event.target,async()=>output('#cognitionOps',await api('/collaboration/offline-queue',{prompt:$('#offlinePrompt').value,chat_id:$('#contextChatId').value||'',auto_launch:$('#offlineAuto').checked})));
$('#offlineRefresh').onclick=event=>run(event.target,async()=>output('#cognitionOps',await api('/collaboration/offline-queue')));
$('#offlineActivate').onclick=event=>run(event.target,async()=>output('#cognitionOps',await api('/collaboration/offline-queue/activate-due',{})));
$('#boundariesLoad').onclick=event=>run(event.target,async()=>{const row=await api('/collaboration/boundaries');$('#boundariesText').value=JSON.stringify(row,null,2);output('#cognitionOps',row)});
$('#boundariesSave').onclick=event=>run(event.target,async()=>{let value;try{value=JSON.parse($('#boundariesText').value||'{}')}catch(error){return toast('Boundaries must be valid JSON: '+error.message)}if(!confirm('Saving boundaries can deny tools during future agent runs. Continue?'))return;output('#cognitionOps',await api('/collaboration/boundaries',value))});
$('#orchPlanBtn').onclick=event=>run(event.target,async()=>output('#cognitionOps',await invokeMethod('orchestration','delegator_plan',{goal:$('#orchGoal').value})));
$('#orchWavesBtn').onclick=event=>run(event.target,async()=>output('#cognitionOps',await invokeMethod('orchestration','wave_schedule',{tasks:[{id:'inspect',title:'Inspect evidence'},{id:'implement',title:'Implement change',depends_on:['inspect']},{id:'verify',title:'Verify result',depends_on:['implement']}]})));
$('#orchLedgerBtn').onclick=event=>run(event.target,async()=>output('#cognitionOps',await invokeMethod('orchestration','progressledger_read',{})));
$('#orchReflectionsBtn').onclick=event=>run(event.target,async()=>output('#cognitionOps',await invokeMethod('orchestration','reflection_retrieve',{query:$('#orchGoal').value})));

/* Harness improvement gym */
async function refreshBenchmarks(){const row=await api('/evolution/benchmarks');list('#benchmarkList',row.benchmarks||[],x=>`<strong>${escapeHtml(x.title)}</strong><small>${escapeHtml(x.id)} · ${escapeHtml(x.domain)}</small>`,()=>{})}
$('#evoBase').onclick=event=>run(event.target,async()=>{state.genome=await api('/evolution/base',{});output('#evoOut',state.genome)});
$('#evoMutate').onclick=event=>run(event.target,async()=>{if(!state.genome)return toast('Create a base genome first');state.genome=await api('/evolution/mutate',{genome:state.genome,operator:$('#mutationOperator').value,component:$('#mutationComponent').value});output('#evoOut',state.genome)});
$('#evoStatic').onclick=event=>run(event.target,async()=>{if(!state.genome)return toast('Create or mutate a genome first');state.evaluation=await api('/evolution/evaluate-static',{genome:state.genome,record:true});output('#evoOut',state.evaluation)});
$('#evoTrials').onclick=event=>run(event.target,async()=>{if(!state.genome)return toast('Create or mutate a genome first');if(!confirm('Real benchmark trials make model requests and may consume provider credits. Continue?'))return;state.evaluation=await api('/evolution/evaluate-trials',{genome:state.genome,record:true,concurrency:1});output('#evoOut',state.evaluation)});
$('#evoLineage').onclick=event=>run(event.target,async()=>output('#evoLineageOut',await api('/evolution/lineage')));
$('#evoLandscape').onclick=event=>run(event.target,async()=>{const row=await api('/evolution/landscape');artifact('#evoArtifact',row);output('#evoLineageOut',row)});
$('#evoTransfer').onclick=event=>run(event.target,async()=>output('#evoLineageOut',await api('/evolution/transfer',{})));
$('#evoPromoCheck').onclick=event=>run(event.target,async()=>{if(!state.evaluation)return toast('Evaluate a genome first');output('#evoLineageOut',await api('/evolution/promotion-check',{challenger:state.evaluation}))});
$('#evoSchedule').onclick=event=>run(event.target,async()=>{if(!confirm('Create a recurring local schedule that asks McCode to run Harness improvement gym experiments? It may consume model credits when it fires.'))return;output('#evoLineageOut',await api('/evolution/schedule',{schedule:{name:'Harness evolution experiment',type:'cron',cron:'0 3 * * *',prompt:'Run a Harness improvement gym evolution experiment with explicit budget, compare lineage, and report evidence. Do not promote without regression checks.'}}))});
$('#evoPromote').onclick=event=>run(event.target,async()=>{if(!state.genome)return toast('Create or mutate a genome first');if(!state.evaluation)return toast('Evaluate the genome before promotion');const decision=await api('/evolution/promotion-check',{challenger:state.evaluation});if(!decision.allowed){output('#evoLineageOut',decision);return toast('Promotion blocked: '+((decision.reasons||[]).join('; ')||'regression guardrails'))}if(!confirm('Promote this genome into the active Harness² configuration? The previous genome is preserved for rollback.'))return;output('#evoLineageOut',await api('/evolution/promote',{genome:state.genome,evaluation:state.evaluation}))});
$('#evoRollback').onclick=event=>run(event.target,async()=>{if(!confirm('Rollback the active Harness² genome to the preserved previous genome?'))return;output('#evoLineageOut',await api('/evolution/rollback',{}))});
$('#evalSuitesBtn').onclick=event=>run(event.target,async()=>output('#evoLineageOut',await invokeMethod('verification','eval_suite_list',{})));
$('#passkBtn').onclick=event=>run(event.target,async()=>{
  const trials=(state.evaluation?.trials||state.evaluation?.results||[]).map(x=>!!(x.passed??x.success));
  if(!trials.length)return toast('Evaluate trials first so pass^k has repeated outcomes');
  output('#evoLineageOut',await invokeMethod('verification','passk_compute',{outcomes:trials,k:Math.min(3,trials.length)}));
});
$('#varianceBtn').onclick=event=>run(event.target,async()=>{
  const trials=state.evaluation?.trials||state.evaluation?.results||[];
  if(!trials.length)return toast('Evaluate repeated trials first');
  output('#evoLineageOut',await invokeMethod('verification','variance_report',{runs:trials}));
});
$('#ciGateBtn').onclick=event=>run(event.target,async()=>{
  if(!state.evaluation)return toast('Evaluate a genome first');
  output('#evoLineageOut',await invokeMethod('verification','ci_gate',{evidence:{tests_passed:!!state.evaluation.passed,regressions:(state.evaluation.regressions||[]).length,forbidden_paths:0,pass_rate_min:state.evaluation.pass_rate}}));
});

/* Release and core powerups */
$('#usageBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await api('/core/usage')));
$('#resilienceBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await api('/core/resilience')));
$('#healthBtn').onclick=event=>run(event.target,async()=>{const row=await api('/core/health');artifact('#releaseArtifact',row);output('#releaseOut',row)});
$('#memoryCardsBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await api('/core/memory-cards')));
$('#memoryAdd').onclick=event=>run(event.target,async()=>{const text=$('#memoryText').value.trim();if(!text)return toast('Write the memory first');output('#releaseOut',await api('/core/memory-cards',{text,kind:'manual'}));$('#memoryText').value=''});
$('#contextBtn').onclick=event=>run(event.target,async()=>{const id=$('#contextChatId').value.trim();if(!id)return toast('Enter a chat id');const row=await api('/core/context/'+encodeURIComponent(id));artifact('#releaseArtifact',row);output('#releaseOut',row)});
$('#opsDashboardBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await api('/operations')));
$('#auditVerifyBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await invokeMethod('observability','audit_verify',{})));
$('#jobsBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await invokeMethod('execution','job_list',{})));
$('#approvalsBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await invokeMethod('execution','approval_list',{})));
$('#checkpointsBtn').onclick=event=>run(event.target,async()=>output('#releaseOut',await invokeMethod('observability','checkpoint_list',{})));
$('#runbookBtn').onclick=event=>run(event.target,async()=>output('#releaseOps',await api('/core/runbook',{write:true})));
$('#packageBtn').onclick=event=>run(event.target,async()=>{if(!confirm('Package local release evidence into .mccode/core/release-packages? This does not publish anything.'))return;output('#releaseOps',await api('/core/package-release',{notes:'Local evidence package generated from McCode Tools.',include_capsules:true}))});
$('#skillGenerate').onclick=event=>run(event.target,async()=>output('#releaseOps',await api('/core/generate-skill',{name:$('#skillName').value,description:'Generated release evidence workflow',workflow:$('#skillWorkflow').value})));
$('#bookmarkAdd').onclick=event=>run(event.target,async()=>output('#releaseOps',await api('/core/bookmarks',{chat_id:$('#contextChatId').value,text:$('#bookmarkText').value,kind:'decision'})));
$('#bookmarkSearch').onclick=event=>run(event.target,async()=>output('#releaseOps',await api('/core/bookmarks?query='+encodeURIComponent($('#bookmarkText').value))));

$('#refreshAll').onclick=event=>run(event.target,async()=>{await refreshWorkspace();await Promise.allSettled([refreshCapsules(),refreshStudio(),refreshEgm(),refreshBenchmarks(),refreshRea(),refreshRegistry(),refreshDelegation(),refreshMethods()]);toast('Tools refreshed')});
(async()=>{await refreshWorkspace();await Promise.allSettled([refreshCapsules(),refreshStudio(),refreshEgm(),refreshBenchmarks(),refreshRea(),refreshRegistry(),refreshDelegation(),refreshMethods()]);try{const boundaries=await api('/collaboration/boundaries');$('#boundariesText').value=JSON.stringify(boundaries,null,2)}catch{}})();
