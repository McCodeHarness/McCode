// Paid compute is started only by this explicit user action.
(()=>{
 const style=document.createElement('style');style.textContent=`
#runpodPower{display:block;width:100%;padding:12px 4px;margin:0 0 8px;font-weight:700;font-size:12px;line-height:1.3;text-align:center;letter-spacing:.04em;text-transform:uppercase;border:0;border-radius:6px;cursor:pointer}
#runpodPower.start{background:#c62828;color:#fff}
#runpodPower.busy{background:#f9d71c;color:#111;cursor:default}
#runpodPower.checking{background:#3a303d;color:#e5d9e6;cursor:wait;border:1px solid #564b59}
#runpodPower.busy.can-stop{cursor:pointer}
#runpodPower.ready{background:#2e9e4f;color:#111}
#runpodPower:disabled{opacity:.75}
#runpodNotice{padding:9px 10px;margin:0 0 8px;border:1px solid #60465f;border-radius:9px;background:linear-gradient(145deg,#261b29,#1b171f 78%);color:#ddd0de;font-size:10px;line-height:1.4;overflow:hidden;overflow-wrap:anywhere;box-shadow:0 7px 20px #0002}
#runpodNotice[hidden]{display:none}
#runpodNotice .rp-notice-head{display:flex;align-items:center;gap:6px;min-width:0;margin-bottom:6px}
#runpodNotice .rp-notice-led{width:7px;height:7px;flex:none;border-radius:50%;background:#9c8b9c;box-shadow:0 0 0 3px #9c8b9c18}
#runpodNotice.is-spinning .rp-notice-led{background:#f1cf43;box-shadow:0 0 0 3px #f1cf4327;animation:rp-led-pulse 1.4s ease-in-out infinite}
#runpodNotice.is-ready .rp-notice-led{background:#60d68a;box-shadow:0 0 0 3px #60d68a24}
#runpodNotice.is-searching .rp-notice-led{background:#f1cf43;box-shadow:0 0 0 3px #f1cf4327;animation:rp-led-pulse 1.4s ease-in-out infinite}
#runpodNotice.is-verifying .rp-notice-led{background:#dc9fff;box-shadow:0 0 0 3px #dc9fff27;animation:rp-led-pulse 1.4s ease-in-out infinite}
#runpodNotice.is-stopped .rp-notice-led{background:#60d68a;box-shadow:0 0 0 3px #60d68a24}
#runpodNotice.is-stopping .rp-notice-led{background:#ec9a66;box-shadow:0 0 0 3px #ec9a6627}
#runpodNotice .rp-notice-head strong{flex:1;min-width:28px;margin:0;overflow:hidden;color:#f1d8ee;font-size:10px;font-weight:700;line-height:1.2;text-overflow:ellipsis;white-space:nowrap}
#runpodNotice .rp-notice-check{display:inline-flex;flex:none;align-items:center;justify-content:center;width:auto;max-width:max-content;min-width:39px;padding:3px 5px;border:1px solid #564253;border-radius:5px;background:#221a25;color:#d8c4dc;font:600 8px/1.1 'DM Sans',sans-serif;text-align:center;white-space:nowrap;cursor:pointer}
#runpodNotice .rp-notice-check:hover{border-color:#a65ca8;background:#342238;color:#fff}
#runpodNotice .rp-notice-check:focus-visible{outline:2px solid #e8ace8;outline-offset:2px}
#runpodNotice .rp-notice-check:disabled{opacity:.55;cursor:wait}
#runpodNotice .rp-notice-badge{flex:none;padding:2px 5px;border:1px solid #564253;border-radius:5px;color:#beadbf;font-size:7px;font-weight:700;letter-spacing:.45px;white-space:nowrap}
#runpodNotice.is-spinning .rp-notice-badge{border-color:#695a2f;background:#302918;color:#f6dc76}
#runpodNotice.is-ready .rp-notice-badge{border-color:#315942;background:#1c3024;color:#8ce6a8}
#runpodNotice.is-searching .rp-notice-badge{border-color:#695a2f;background:#302918;color:#f6dc76}
#runpodNotice.is-verifying .rp-notice-badge{border-color:#614070;background:#291d30;color:#e5bdff}
#runpodNotice.is-stopped .rp-notice-badge{border-color:#315942;background:#1c3024;color:#8ce6a8}
#runpodNotice.is-stopping .rp-notice-badge{border-color:#684234;background:#30201a;color:#ffc09b}
#runpodNotice .rp-notice-copy{display:-webkit-box;overflow:hidden;color:#cbbccc;font-size:9px;line-height:1.4;overflow-wrap:anywhere;-webkit-box-orient:vertical;-webkit-line-clamp:3}
#runpodNotice .rp-notice-progress{height:4px;margin:7px 0;border-radius:4px;background:#392d3c;overflow:hidden}
#runpodNotice .rp-notice-progress[hidden]{display:none}
#runpodNotice .rp-notice-progress i{display:block;width:0;height:100%;border-radius:4px;background:linear-gradient(90deg,#ae64ad,#efb2e8);transition:width .4s ease}
#runpodNotice.is-spinning .rp-notice-progress i{background:linear-gradient(90deg,#bc9e28,#f9de50);box-shadow:0 0 9px #f9de5070}
#rpStartupTimeline{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;margin:7px 0 2px;padding:0;list-style:none}
#rpStartupTimeline[hidden]{display:none}
#rpStartupTimeline li{display:flex;align-items:center;gap:5px;min-width:0;padding:4px 5px;border:1px solid #352b38;border-radius:5px;background:#17131a;color:#897f8b;font-size:8px;line-height:1.2}
#rpStartupTimeline li::before{display:inline-flex;align-items:center;justify-content:center;width:13px;height:13px;flex:none;border:1px solid #504554;border-radius:50%;content:attr(data-step);font-size:7px;font-weight:700}
#rpStartupTimeline li span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#rpStartupTimeline li[data-state="done"]{border-color:#31513c;color:#9bd5a9}
#rpStartupTimeline li[data-state="done"]::before{content:"✓";border-color:#3f7650;background:#1c3024}
#rpStartupTimeline li[data-state="current"]{border-color:#77642b;background:#292316;color:#f3da79;box-shadow:inset 2px 0 #e1c64a}
#rpStartupTimeline li[data-state="current"]::before{border-color:#9b8439;background:#45381b;color:#fff0a1}
#rpStartupTimeline li[data-state="waiting"]{opacity:.63}
#rpStartupTimeline li[data-state="blocked"]{border-color:#75414a;background:#2a1c21;color:#f0adb5}
#rpStartupTimeline li[data-state="blocked"]::before{content:"!";border-color:#9b525c}
#runpodNotice .rp-notice-metrics{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5px 8px;margin-top:7px;padding-top:6px;border-top:1px solid #3a2e3c}
#runpodNotice .rp-notice-metrics>div{display:flex;min-width:0;flex-direction:column;gap:2px}
#runpodNotice .rp-notice-metrics small{color:#9b879e;font-size:7px;font-weight:700;letter-spacing:.55px;text-transform:uppercase}
#runpodNotice .rp-notice-metrics b{overflow:hidden;color:#eee3ef;font:600 9px 'DM Sans',sans-serif;text-overflow:ellipsis;white-space:nowrap;font-variant-numeric:tabular-nums}
#runpodNotice .rp-notice-metrics .rp-notice-cost{color:#eac9e6}
#runpodNotice .rp-burn-panel{margin-top:7px;padding:7px;border:1px solid #8b5744;border-left:3px solid #f0a875;border-radius:8px;background:linear-gradient(115deg,#30231f,#241b20);box-shadow:inset 0 1px #ffffff08}
#runpodNotice .rp-burn-panel[hidden]{display:none}
#runpodNotice .rp-burn-head{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:6px}
#runpodNotice .rp-burn-copy{display:grid;min-width:0;gap:2px}
#runpodNotice .rp-burn-head strong{overflow:hidden;color:#ffcfaa;font-size:8px;font-weight:750;letter-spacing:.35px;text-overflow:ellipsis;text-transform:uppercase;white-space:nowrap}
#runpodNotice .rp-burn-head b{color:#fff0df;font:700 11px 'DM Sans',sans-serif;font-variant-numeric:tabular-nums;white-space:nowrap}
#runpodNotice .rp-burn-detail{display:flex;justify-content:space-between;gap:5px;margin-top:4px;color:#d0b9aa;font-size:8px;line-height:1.25}
#runpodNotice .rp-burn-detail span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#runpodNotice .rp-burn-stop{flex:none;padding:6px 7px;border:1px solid #a65f4b;border-radius:6px;background:#5a2c29;color:#ffe0d3;font:700 9px 'DM Sans',sans-serif;cursor:pointer}
#runpodNotice .rp-burn-stop:hover{border-color:#f2a385;background:#73372f}
#runpodNotice .rp-burn-stop:focus-visible{outline:2px solid #ffc4a9;outline-offset:2px}
#runpodNotice .rp-burn-stop:disabled{opacity:.55;cursor:wait}
#runpodNotice.is-ready .rp-burn-panel{border-color:#526e4c;border-left-color:#8dca83;background:linear-gradient(115deg,#242b21,#211d20)}
#runpodNotice.is-ready .rp-burn-head strong{color:#c3e9ad}
@keyframes rp-led-pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.55;transform:scale(.78)}}
.runpod-status-chip{display:inline-flex;align-items:center;gap:6px;max-width:225px;min-width:0;padding:6px 10px;border:1px solid #3b4140;border-radius:999px;background:#1c2020;color:#d6dcda;font:600 10px/1.2 'DM Sans',sans-serif;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-variant-numeric:tabular-nums}
.runpod-status-chip[hidden]{display:none}
.runpod-status-chip>i{width:7px;height:7px;flex:none;margin:0;border-radius:50%;background:#8c9693;box-shadow:0 0 0 3px #8c969318}
.runpod-status-chip>span{overflow:hidden;text-overflow:ellipsis}
.runpod-status-chip[data-state="ready"]{border-color:#315942;background:#1c3024;color:#a9ebbf}
.runpod-status-chip[data-state="ready"]>i{background:#60d68a;box-shadow:0 0 0 3px #60d68a24}
.runpod-status-chip[data-state="starting"],.runpod-status-chip[data-state="searching"]{border-color:#695a2f;background:#302918;color:#f6dc76}
.runpod-status-chip[data-state="starting"]>i,.runpod-status-chip[data-state="searching"]>i{background:#f1cf43;box-shadow:0 0 0 3px #f1cf4324}
.runpod-status-chip[data-state="stopped"]{border-color:#3b4140;background:#1c2020;color:#bac2bf}
.runpod-status-chip[data-state="unavailable"]{border-color:#684234;background:#30201a;color:#ffc09b}
.runpod-status-chip:focus-visible{outline:2px solid #e8ace8;outline-offset:2px}
#rpBilling{margin:4px 0 8px;color:#bdb0bd;font-size:10px;line-height:1.45;white-space:pre-wrap;overflow-wrap:anywhere}
#rpBilling:empty{display:none}
#rpStatus.is-spinning::after{display:inline-block;min-width:1.3em;content:"";animation:runpod-dots 1.2s steps(1,end) infinite}
@keyframes runpod-dots{0%,100%{content:""}16.66%{content:"."}33.33%,66.66%{content:".."}50%{content:"..."}83.33%{content:"."}}`;
 document.head.append(style);
 const power=document.createElement('button');power.id='runpodPower';power.type='button';power.className='checking';power.disabled=true;power.title='Confirming RunPod state before enabling server controls';power.innerHTML='<div>Checking</div><div>SERVER STATUS</div>';
 const button=document.createElement('button');button.id='runpodBtn';button.textContent='⏻  RunPod server';
 const statusChip=document.createElement('button');statusChip.id='runpodStatusChip';statusChip.type='button';statusChip.className='runpod-status-chip';statusChip.hidden=true;statusChip.dataset.state='checking';statusChip.setAttribute('aria-label','RunPod status');statusChip.title='Open RunPod controls. This shortcut never starts or stops compute.';statusChip.innerHTML='<i aria-hidden="true"></i><span>RunPod · Checking</span>';
 document.querySelector('.model-switcher')?.after(statusChip);
 statusChip.addEventListener('click',()=>button.click());
 const notice=document.createElement('div');notice.id='runpodNotice';notice.hidden=true;notice.setAttribute('role','status');notice.setAttribute('aria-live','polite');notice.innerHTML='<div class="rp-notice-head"><i class="rp-notice-led" aria-hidden="true"></i><strong id="rpNoticeTitle">RunPod status</strong><button id="rpNoticeCheck" class="rp-notice-check" type="button" title="Refresh RunPod status without starting or stopping compute">↻ Check</button><span id="rpNoticeBadge" class="rp-notice-badge">CHECKING</span></div><span id="runpodNoticeText" class="rp-notice-copy"></span><section id="rpBurnPanel" class="rp-burn-panel" aria-label="Paid compute cost" aria-describedby="runpodNoticeText" hidden><div class="rp-burn-head"><span class="rp-burn-copy"><strong id="rpBurnTitle">Compute may be billing</strong><b id="rpBurnRate">$0.00/min</b></span><button id="rpBurnStop" class="rp-burn-stop" type="button" title="Request RunPod shutdown and wait for confirmed stopped status">Stop</button></div><div class="rp-burn-detail"><span id="rpBurnEstimate">Estimated so far $0.0000</span><span id="rpBurnProjection">Projected —</span></div></section><button id="rpAlertRetry" class="rp-notice-check" type="button" hidden>▶ Play spoken alert</button><div class="rp-notice-progress" id="rpNoticeProgress" role="progressbar" aria-label="RunPod startup progress" aria-valuemin="0" aria-valuemax="7" hidden><i></i></div><ol id="rpStartupTimeline" aria-label="Server startup steps" hidden></ol><div class="rp-notice-metrics"><div><small>Rate / cap</small><b id="rpNoticeRate">Loading</b></div><div><small>Session estimate</small><b id="rpNoticeCost" class="rp-notice-cost">$0.00</b></div><div><small>Next retry</small><b id="rpNoticeCountdown" aria-live="off">—</b></div><div><small>Hard stop</small><b id="rpNoticeDeadline">—</b></div></div>';
 const serverPanel=document.createElement('details');serverPanel.id='serverInfoPanel';serverPanel.className='sidebar-panel server-info-panel';serverPanel.innerHTML='<summary><span>PAID MODEL</span><small id="runpodPanelSummaryStatus" data-state="checking">Checking</small></summary><div class="server-info-content"></div>';
 const serverPref=localStorage.getItem('mccode-sidebar-server-info');serverPanel.open=serverPref===null?true:serverPref==='1';serverPanel.addEventListener('toggle',()=>{try{localStorage.setItem('mccode-sidebar-server-info',serverPanel.open?'1':'0')}catch{}});
 serverPanel.querySelector('.server-info-content').append(notice,power,button);document.querySelector('#mcpPanel')?.after(serverPanel);
 const dialog=document.createElement('dialog');dialog.id='runpodDialog';
 dialog.innerHTML=`<div class="dialog-header"><h2>RunPod server</h2><button id="rpClose">✕</button></div>
 <p>Start a paid session explicitly. Chats and schedules never start the server automatically.</p>
 <p id="rpStatus" role="status" aria-live="polite">Loading…</p><p id="rpBilling" role="note"></p><pre id="rpError" class="error" style="white-space:pre-wrap"></pre>
 <div class="dialog-actions"><button id="rpStart" class="primary">Start paid session</button><button id="rpStop">Shut down server</button></div>
 <details><summary>API connection & cost safeguards</summary>
 <label>Pod ID<input id="rpPod" autocomplete="off"></label>
 <label>RunPod control API key<input id="rpKey" type="text" autocomplete="off" spellcheck="false"></label>
 <label>Pod gateway inference key<input id="rpInference" type="text" autocomplete="off" spellcheck="false"></label>
 <label>Hugging Face model ID<input id="rpModel"></label>
 <label>Hugging Face read token<input id="rpHFToken" type="text" autocomplete="off" spellcheck="false" placeholder="Required only for gated repositories"></label>
 <p>Before starting this model, sign in to Hugging Face and accept the repository access conditions. Then create a token with read access and paste it here. <a href="https://huggingface.co/prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1" target="_blank" rel="noopener noreferrer">Open model access page</a> · <a href="https://huggingface.co/settings/tokens" target="_blank" rel="noopener noreferrer">Create a Hugging Face token</a></p>
 <div class="two"><label>Idle shutdown (minutes)<input id="rpIdle" type="number" min="1" max="480"></label>
 <label>Maximum session (minutes; 0 = unlimited)<input id="rpMax" type="number" min="0" step="1" placeholder="0 = unlimited"></label></div>
 <label>Maximum compute price (USD/hour)<input id="rpCap" type="number" min="0.01" max="2.49" step="0.01"></label>
 <p id="rpMaxHelp">McCode automatically installs and verifies the gateway and watchdog in the stopped Pod before paid startup. Set the maximum session to 0 for no hard time limit. The idle shutdown still stops an unused ready server, and the watchdog stops the Pod if McCode loses its heartbeat. Control API outages can delay stopping. Stopped Pod storage still costs money.</p>
 <button id="rpSave">Save connection</button><button id="rpPrepare">Prepare Qwen API profile</button>
 <p>Preparation adds a selectable profile without changing your default model. See RUNPOD.md in the project.</p></details>`;
 document.body.append(dialog);
 const find=id=>document.getElementById(id);let busy=false,lastActionError='',lastStatus=null,noticeVisible=false,idleMinutes=10,hourlyCap=0.99,unlimitedSessionSupported=false,retryCountdownKey='',retryDeadlineMs=0,runpodAudio=null,announcedPodSession=null,announcedReadyPod=null,alertRetryKind='',audioQueue=Promise.resolve(),sessionReadyObserved=false;
 const startupSteps=['Check model access & price cap','Inspect Pod & GPU memory','Prepare gateway & watchdog','Install startup files','Verify Pod setup','Find capacity & start Pod','Wait for model API'];
 const startupTimeline=find('rpStartupTimeline');for(const [index,text] of startupSteps.entries()){const item=document.createElement('li'),label=document.createElement('span');item.dataset.step=String(index+1);label.textContent=text;item.append(label);startupTimeline.append(item)}
 const audioBuffers={pod:null,ready:null},audioLoads={};
 async function loadAlertClip(kind){if(audioBuffers[kind])return audioBuffers[kind];if(!audioLoads[kind])audioLoads[kind]=(async()=>{const file=kind==='ready'?'runpod-ready.wav':'pod-found-announcement.wav',response=await fetch('/static/'+file,{cache:'force-cache'});if(!response.ok)throw Error(`Voice announcement audio request failed (${response.status})`);return runpodAudio.decodeAudioData(await response.arrayBuffer())})();audioBuffers[kind]=await audioLoads[kind];return audioBuffers[kind]}
 async function playRunpodAlert(kind){const text=kind==='ready'?'The selected model API is ready.':'A pod has been located and a suitable server is being spun up for your selected model.';const retry=find('rpAlertRetry');retry.hidden=true;try{const AudioClass=window.AudioContext||window.webkitAudioContext;if(!AudioClass)throw Error('Web Audio is unavailable');runpodAudio??=new AudioClass();if(runpodAudio.state==='suspended')await runpodAudio.resume();const buffer=await loadAlertClip(kind),source=runpodAudio.createBufferSource();source.buffer=buffer;source.connect(runpodAudio.destination);toast(text);await new Promise((resolve,reject)=>{source.onended=resolve;source.onerror=()=>reject(Error('Voice announcement playback failed'));try{source.start()}catch(error){reject(error)}});find('runpodNoticeText').textContent=text+' Spoken announcement played.'}catch(error){alertRetryKind=kind;retry.hidden=false;retry.textContent='▶ Play '+(kind==='ready'?'ready alert':'Pod found alert');find('runpodNoticeText').textContent=text+` Spoken announcement failed: ${error?.message||error}. Select “${retry.textContent}” to retry.`;toast(text+' · Spoken alert failed; use the RunPod status button to retry.')}}
 function queueRunpodAlert(kind){const task=audioQueue.then(()=>playRunpodAlert(kind));audioQueue=task.catch(()=>{});return task}
 window.mcUnlockRunpodAudio=()=>{try{const AudioClass=window.AudioContext||window.webkitAudioContext;if(!AudioClass)return;runpodAudio??=new AudioClass();if(runpodAudio.state==='suspended')runpodAudio.resume().catch(()=>{});loadAlertClip('pod').catch(()=>{});loadAlertClip('ready').catch(()=>{})}catch{}};
 window.mcRunpodPodFoundAlert=async()=>{noticeVisible=true;return queueRunpodAlert('pod')};
 async function call(path,body){const r=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-McCode':'1'},...(body===undefined?{}:{body:JSON.stringify(body)})});const d=await r.json();if(!r.ok)throw Error(d.detail||'Request failed');return d}
 function updateServerDisclosure(s){const node=find('runpodPanelSummaryStatus');if(!node)return;let state='unknown',label='Status unknown';if(!s.configured){state='setup';label='Setup required'}else if(s.ready){state='ready';label='Ready'}else if(s.stop_pending||s.unmanaged_stop){state='stopping';label='Stopping'}else if(s.capacity_retry){state='searching';label='Searching'}else if(s.session){state='starting';label='Starting'}else if(s.remote_status==='EXITED'){state='stopped';label='Stopped'}else if(s.remote_status==='RUNNING'){state='unknown';label='Check status'}node.dataset.state=state;node.textContent=label;node.title=s.error||label+'. View this section for detailed server status.'}
 function updateStatusChip(s){if(!statusChip)return;updateServerDisclosure(s);statusChip.hidden=!s.configured&&!s.session;if(statusChip.hidden)return;let state='checking',label='RunPod · Status unknown';if(s.ready){state='ready';label=`RunPod ready${Number(s.hourly_usd)>0?' · $'+Number(s.hourly_usd).toFixed(2)+'/h':''}`}else if(s.replacement_pending&&!s.pod_found_id){state='searching';label='RunPod · Verifying placement'}else if(s.capacity_retry){state='searching';label=s.remote_status==='EXITED'?'Finding GPU · compute stopped':'Finding an available GPU'}else if(s.stop_pending||s.unmanaged_stop){state='unavailable';label='RunPod · Stopping'}else if(s.session){state='starting';label='RunPod · Starting server'}else if(s.remote_status==='EXITED'){state='stopped';label='RunPod · Stopped'}else if(s.remote_status==='RUNNING'){state='unavailable';label='RunPod · Pod needs checking'}statusChip.dataset.state=state;statusChip.querySelector('span').textContent=label;statusChip.setAttribute('aria-label',label+'. Open RunPod controls.');statusChip.title=label+(Number(s.hourly_usd)>0?' · provider rate; compute is charged while running':'')+'. Click to view controls only; this does not start or stop the server.'}
  call('config').then(cfg=>{const n=Number(cfg.runpod?.idle_minutes),cap=Number(cfg.runpod?.max_hourly_usd);if(n>0)idleMinutes=n;if(cap>0)hourlyCap=cap}).catch(()=>{});
 function billingTime(value){const d=new Date(value);return Number.isFinite(d.getTime())?d.toISOString().replace('T',' ').replace(/\.\d{3}/,'').replace(/Z$/,' UTC'):String(value||'unknown')}
 function billingSummary(s){const b=s.billing_24h,checkedMs=Number(s.billing_checked_at)*1000,checked=checkedMs>0?billingTime(checkedMs):'unknown';if(!b)return s.billing_error?`RunPod billing refresh failed: ${s.billing_error}`:'RunPod billing data is loading.';if(Number(b.record_count||0)===0)return `Provider-reported usage is pending (no hourly records posted). Checked ${checked} UTC. Not an invoice.`;const lines=[`Provider-reported last 24h total: $${Number(b.total_usd).toFixed(6)} (GPU $${Number(b.gpu_usd).toFixed(6)}, disk $${Number(b.disk_usd).toFixed(6)}).`,`${Number(b.record_count)||0} hourly records; provider window ${billingTime(b.start_time)} – ${billingTime(b.end_time)}; checked ${checked}.`];const latest=s.billing_latest;if(latest?.start_time&&latest?.end_time)lines.push(`Latest reported hour ${billingTime(latest.start_time)} – ${billingTime(latest.end_time)}: $${Number(latest.total_usd).toFixed(6)} (GPU $${Number(latest.gpu_usd).toFixed(6)}, disk $${Number(latest.disk_usd).toFixed(6)}).`);lines.push('Provider data may lag; this is not an invoice.');if(s.billing_error)lines.push(`Refresh failed; showing the last successful snapshot: ${s.billing_error}`);if(checkedMs>0&&checkedMs>Date.now()+60000)lines.push('Warning: provider check timestamp is ahead of this computer clock.');else if(checkedMs>0&&Date.now()-checkedMs>15*60*1000)lines.push('Warning: this snapshot is more than 15 minutes old.');const windowEnd=Date.parse(b.end_time);if(Number.isFinite(windowEnd)&&checkedMs>0&&windowEnd>checkedMs+60000)lines.push('Warning: provider window ends after the check time; treat this total as provisional.');const latestEnd=Date.parse(latest?.end_time||'');if(Number.isFinite(latestEnd)&&checkedMs>0&&latestEnd>checkedMs+60000)lines.push('Warning: latest hourly bucket ends after the check time.');return lines.join('\n')}
 function updateNoticeMetrics(s,phase,label,statusText,spinning){
  const searching=!!(s.session&&s.capacity_retry&&!s.replacement_pending);
  const verifying=!!(s.replacement_pending&&!s.pod_found_id);
  const stopping=!!(s.stop_pending||s.unmanaged_stop);
  if(!s.session)sessionReadyObserved=false;else if(s.ready)sessionReadyObserved=true;
  const connected=!!(s.ready||sessionReadyObserved);
  const title=find('rpNoticeTitle'),badge=find('rpNoticeBadge'),progress=find('rpNoticeProgress');
  title.textContent=s.ready?'Model API ready':searching?'Finding an available GPU':verifying?'Verifying pending Pod placement':stopping?'Stopping server':s.session?'Starting server':s.remote_status==='EXITED'?'Server stopped':'RunPod status';
  badge.textContent=s.ready?'READY':searching?'SEARCHING':verifying?'VERIFYING':stopping?'STOPPING':s.session?'STARTING':s.remote_status==='EXITED'?'STOPPED':'CHECK';
  for(const cls of ['is-searching','is-verifying','is-ready','is-stopped','is-stopping'])notice.classList.remove(cls);
  notice.classList.toggle('is-searching',searching);notice.classList.toggle('is-verifying',verifying);notice.classList.toggle('is-ready',!!s.ready);notice.classList.toggle('is-stopped',!s.session&&s.remote_status==='EXITED');notice.classList.toggle('is-stopping',stopping);
  const rate=Number(s.hourly_usd);find('rpNoticeRate').textContent=Number.isFinite(rate)&&rate>0?`$${rate.toFixed(2)}/h · cap $${hourlyCap.toFixed(2)}`:`Up to $${hourlyCap.toFixed(2)}/h`;
  find('rpNoticeCost').textContent=`$${Number(s.estimated_compute_usd||0).toFixed(4)}`;
  find('rpNoticeCost').title=searching?'RunPod confirmed the Pod is EXITED; estimated compute is $0.00.':`Estimated compute: $${Number(s.estimated_compute_usd||0).toFixed(4)}`;
  const billingExposed=!!(s.remote_status==='RUNNING'||(s.session&&!searching)||s.stop_pending||s.unmanaged_stop);
  const canRequestStop=!!(s.session||s.remote_status==='RUNNING'||s.unmanaged_stop);
  const ratePerHour=Number(s.hourly_usd)||0;
  const estimated=Number(s.estimated_compute_usd)||0;
  const deadline=Number(s.deadline)||0;
  const remainingHours=deadline>0&&!s.unmanaged_stop?Math.max(0,deadline-Date.now()/1000)/3600:null;
  const projected=remainingHours===null||!ratePerHour?null:estimated+ratePerHour*remainingHours;
  find('rpBurnPanel').hidden=!billingExposed;
  find('rpBurnTitle').textContent=s.ready?'Paid session running':s.stop_pending||s.unmanaged_stop?'Shutdown requested · compute may still bill':'Compute may be billing';
  find('rpBurnRate').textContent=ratePerHour>0?`$${(ratePerHour/60).toFixed(4)}/min`:'Rate unavailable';
  find('rpBurnEstimate').textContent=`Est. $${estimated.toFixed(4)}`;
  find('rpBurnEstimate').title=`Estimated compute so far: $${estimated.toFixed(4)}`;
  const unlimitedActive=!!(s.session&&!s.deadline&&!s.unmanaged_stop);
  find('rpBurnProjection').textContent=unlimitedActive?'No hard stop · idle shutdown':projected===null?'By stop —':`By stop ~$${projected.toFixed(2)}`;
  find('rpBurnProjection').title=unlimitedActive?'No maximum session duration is set. Idle auto-stop and the renewable Pod watchdog remain active.':projected===null?'No confirmed shutdown deadline is available.':`Estimated total compute by the current hard stop: $${projected.toFixed(2)}`;
  find('rpBurnPanel').title=s.stop_pending||s.unmanaged_stop?'Shutdown is not yet confirmed; compute may continue billing.':s.ready?'Model ready; idle auto-stop applies after inactivity.':'Model is not ready; the idle timer has not started.';
  find('rpBurnStop').hidden=!canRequestStop||s.stop_pending;
  find('rpBurnStop').disabled=busy||!s.configured||!canRequestStop||s.stop_pending;
  find('rpBurnStop').textContent=s.stop_pending?'Pending':'Stop';
  find('rpBurnStop').title=s.stop_pending?'Waiting for RunPod to confirm shutdown.':'Request RunPod shutdown; McCode will keep checking until stopped is confirmed.';
  const retryAt=Number(s.next_retry_at);
  if(Number.isFinite(retryAt)&&retryAt>0){retryCountdownKey='';retryDeadlineMs=0;find('rpNoticeCountdown').textContent=`${Math.max(0,Math.ceil(retryAt-Date.now()/1000))}s`}
  else{const retryMatch=`${phase||''} ${s.error||''}`.match(/(?:retry|retrying automatically|rechecking)(?:\s+#?(\d+)(?:\s+of\s+\d+)?)?\s+in\s+(\d+)\s+seconds/i);if(retryMatch){const key=retryMatch[0];if(key!==retryCountdownKey){retryCountdownKey=key;retryDeadlineMs=Date.now()+Number(retryMatch[2])*1000}find('rpNoticeCountdown').textContent=`${Math.max(0,Math.ceil((retryDeadlineMs-Date.now())/1000))}s`}else{retryCountdownKey='';retryDeadlineMs=0;find('rpNoticeCountdown').textContent=searching?'Checking now':'—'}}
  if(s.deadline&&!s.unmanaged_stop){const left=Math.max(0,Math.ceil(Number(s.deadline)-Date.now()/1000));find('rpNoticeDeadline').textContent=`${new Date(Number(s.deadline)*1000).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'})} · ${Math.floor(left/60)}m left`}
  else find('rpNoticeDeadline').textContent=s.session&&!s.unmanaged_stop?'Unlimited · idle shutdown applies':'No session';
  const step=label.match(/^Step (\d+) of 7/);progress.hidden=!s.session||connected||searching||verifying||stopping||!step;
  if(!progress.hidden){progress.setAttribute('aria-valuenow',step[1]);progress.title=`Startup step ${step[1]} of 7`;progress.querySelector('i').style.width=`${Math.round(Number(step[1])/7*100)}%`}
  const timelineStep=connected?7:step?Number(step[1]):0;startupTimeline.hidden=!(s.session||s.replacement_pending);
  [...startupTimeline.children].forEach((item,index)=>{const number=index+1;const state=connected||number<timelineStep?'done':number===timelineStep?'current':'waiting';item.dataset.state=state;item.setAttribute('aria-current',state==='current'?'step':'false')});
  const detail=searching?`${label} · Placement has not been confirmed; compute remains stopped while RunPod looks for capacity.`:verifying?'RunPod has not confirmed the pending Pod identity. Placement is paused to prevent duplicate Pods.':statusText;
  find('runpodNoticeText').textContent=`${detail}${s.error?' · '+s.error:''}`;
  notice.classList.toggle('is-spinning',spinning&&!searching&&!verifying);find('rpNoticeCheck').disabled=busy;find('rpNoticeCheck').textContent=busy?'Checking…':'↻ Check';
 }
 function phaseLabel(phase){
  if(/^Start paused:/i.test(phase))return 'Start paused · '+phase.slice(13);
  if(/^Pod stopped$/i.test(phase))return 'Stopped (confirmed)';
  if(/stopping|shutdown|recovering interrupted/i.test(phase))return 'Stopping · '+phase;
  if(/Model API ready/i.test(phase))return 'Model API ready';
  if(/Waiting for RunPod to resolve the pending replacement|Checking for an untracked replacement Pod|Replacement identity is ambiguous|Replacement placement unconfirmed|Untracked replacement confirmed EXITED|Starting RunPod|Searching for a suitable 96 GB|No in-cap capacity|No GPU capacity|retry \d+ (of|in)|Requesting RunPod to start|Original Pod host is full|alternate Community GPU locations|No capacity at |Requesting .* in .* at USD /i.test(phase))return 'Step 6 of 7 · '+phase;
  if(/Waiting|heartbeat|model to load/i.test(phase))return 'Step 7 of 7 · '+phase;
  if(/Verifying installed|Verified current|Verifying the running Pod identity/i.test(phase))return 'Step 5 of 7 · '+phase;
  if(/Installing|Preparing/i.test(phase))return 'Step 4 of 7 · '+phase;
  if(/Inspecting Pod/i.test(phase))return 'Step 3 of 7 · '+phase;
  if(/Pod status|price cap|GPU VRAM|model memory/i.test(phase))return 'Step 2 of 7 · '+phase;
  if(/settings|blocked|Hugging Face|model access/i.test(phase))return 'Step 1 of 7 · '+phase;
  return phase
 }
 function podFoundTransition(previous,current){
  if(!previous||!current.session||!current.pod_found_id||current.remote_status==='EXITED'||current.stop_pending||current.unmanaged_stop)return false;
  const found=current.pod_found_id!==previous.pod_found_id;
  if(!found||current.pod_found_id===announcedPodSession)return false;
  announcedPodSession=current.pod_found_id;
  return true;
 }
 function modelReadyTransition(previous,current){if(!previous||!current.session||!current.ready||previous.ready||current.stop_pending||current.unmanaged_stop)return false;const id=current.pod_found_id||current.deadline||current.phase;if(!id||id===announcedReadyPod)return false;announcedReadyPod=id;return true}
 async function refresh(){const previous=lastStatus;const s=lastStatus=await call('runpod');updateStatusChip(s);document.dispatchEvent(new CustomEvent('mccode:runpod-status',{detail:s}));if(podFoundTransition(previous,s))window.mcRunpodPodFoundAlert?.(s);if(modelReadyTransition(previous,s))queueRunpodAlert('ready');const phase=s.phase&&s.phase!=='Idle'?s.phase:(s.watchdog_installed?'Ready for an explicit start':'Ready · automatic Pod setup runs when you start');const label=phaseLabel(phase);const state=`${s.replacement_pending&&!s.pod_found_id?'Pending Pod placement unresolved; a new start is paused':s.session?(s.unmanaged_stop?'Shutdown requested for a previously untracked Pod; it may still bill':s.ready?'Model API ready':s.stop_pending?'Stopping — compute may still bill':s.capacity_retry&&s.remote_status==='EXITED'?'Searching for eligible capacity; compute remains stopped':'Pod startup in progress — compute may be billing'):(s.remote_status==='EXITED'?'Stopped (confirmed)':s.remote_status==='RUNNING'?'Pod running without a McCode session':'No active session; remote state '+s.remote_status)}`;const gateway=s.session?(s.watchdog_current===false?' · Watchdog update pending next start':s.watchdog_current===true?' · Watchdog current':' · Watchdog version not verified'):'';const idlePolicy=s.session&&!s.unmanaged_stop?(s.ready?(s.idle_deadline?` · Idle auto-stop by ${new Date(s.idle_deadline*1000).toLocaleTimeString()} after ${idleMinutes} min without model requests; active requests reset the timer; outages may delay it`:` · Idle auto-stop after ${idleMinutes} min without model requests`):` · Idle timer starts when ready (${idleMinutes} min)`):'';const billing=billingSummary(s);const estimateLabel=s.unmanaged_stop?(s.estimate_at_authorized_cap?'Estimated since shutdown request (using cap)':'Estimated since shutdown request'):'Estimated active compute';const phaseText=label===state?'':label+' · ';const statusText=phaseText+state;const live=`${statusText}${gateway} · ${s.remote_status}${idlePolicy}${s.deadline&&!s.unmanaged_stop?' · Shuts down by '+new Date(s.deadline*1000).toLocaleTimeString():''} · ${estimateLabel} $${s.estimated_compute_usd.toFixed(4)}${s.hourly_usd?' at $'+s.hourly_usd+'/hour':''}`;find('rpStatus').textContent=live;find('rpBilling').textContent=billing;notice.hidden=!(noticeVisible||s.session||s.replacement_pending||lastActionError||s.error||s.remote_status==='RUNNING');const spinning=busy||(s.session&&!s.ready&&!s.stop_pending)||/Preparing|Installing|Verifying|Requesting|Checking|Waiting|Stopping/i.test(phase);updateNoticeMetrics(s,phase,label,statusText,spinning);find('rpStatus').classList.toggle('is-spinning',spinning);button.textContent=s.session?'⏻ RunPod: '+(s.stop_pending?'stop pending':'paid session'):s.remote_status==='EXITED'?'⏻ RunPod server':'⏻ RunPod: '+s.remote_status;button.title=s.deadline?'Session ends by '+new Date(s.deadline*1000).toLocaleTimeString():s.remote_status;find('rpError').textContent=lastActionError||s.error||(!s.configured?'RunPod is not configured yet. Open API connection & cost safeguards, save the Pod ID and keys.':'');power.title=!s.configured?'Open RunPod settings to finish setup':s.replacement_pending&&!s.pod_found_id?'Resolve pending Pod and request shutdown if RunPod confirms it':s.session?'Stop the current RunPod session':'Start the RunPod server';find('rpStart').disabled=busy||s.session||s.remote_status!=='EXITED'||!s.configured||(s.replacement_pending&&!s.pod_found_id);find('rpStop').disabled=busy||!s.configured||(!s.session&&s.remote_status==='EXITED');find('rpStop').textContent=s.replacement_pending&&!s.pod_found_id?'Resolve & stop pending Pod':'Shut down server';find('rpStop').title=s.replacement_pending&&!s.pod_found_id?'Search RunPod for the pending Pod ID and stop it if found':'Request shutdown and confirm EXITED';find('rpSave').disabled=busy;find('rpPrepare').disabled=busy||s.session;
  if(s.session&&s.stop_pending){power.className='busy';power.innerHTML='<div>Stopping</div><div>SERVER</div>';power.disabled=true}
  else if(s.session&&s.ready){power.className='ready';power.innerHTML='<div>Stop</div><div>SERVER</div>';power.disabled=busy}
  else if(s.replacement_pending&&!s.pod_found_id){power.className='busy can-stop';power.innerHTML='<div>Resolve / stop</div><div>PENDING POD</div>';power.disabled=busy}
  else if(s.session){power.className='busy can-stop';power.innerHTML=s.capacity_retry?'<div>Stop</div><div>SEARCHING FOR POD</div>':'<div>Stop</div><div>STARTING SERVER</div>';power.disabled=busy}
  else if(s.remote_status==='EXITED'){power.className='start';power.innerHTML='<div>Start</div><div>SERVER</div>';power.disabled=busy||!s.configured}
  else{power.className='busy can-stop';power.innerHTML='<div>Stop</div><div>VERIFY / STOP</div>';power.disabled=busy||!s.configured}}
 async function load(){lastActionError='';const cfg=await call('config');const v=cfg.runpod;idleMinutes=Number(v.idle_minutes)||idleMinutes;hourlyCap=Number(v.max_hourly_usd)||hourlyCap;unlimitedSessionSupported=v.unlimited_session_supported===true;for(const [id,k] of Object.entries({rpPod:'pod_id',rpModel:'model',rpIdle:'idle_minutes',rpMax:'max_minutes',rpCap:'max_hourly_usd'}))find(id).value=v[k];find('rpMax').disabled=!unlimitedSessionSupported;find('rpMaxHelp').textContent=unlimitedSessionSupported?'Set maximum session to 0 for unlimited runtime. Idle shutdown still stops an unused ready server, and the renewable watchdog stops the Pod if McCode loses its heartbeat. Control API outages can delay stopping. Stopped Pod storage still costs money.':`This installed McCode backend does not support unlimited sessions yet. Its existing ${v.max_minutes}-minute setting is preserved; install the McCode update to enable unlimited runtime.`;find('rpKey').value=v.api_key||'';find('rpInference').value=v.inference_key||'';find('rpHFToken').value=v.hf_token||'';find('rpHFToken').placeholder=v.has_hf_token?'Saved Hugging Face read token':'Required only for gated repositories';await refresh()}
 async function action(fn){let failure='';lastActionError='';noticeVisible=true;busy=true;find('rpStart').disabled=true;find('rpStop').disabled=true;find('rpStatus').classList.add('is-spinning');notice.classList.add('is-spinning');find('runpodNoticeText').textContent='Step 1 of 7 · Checking settings and price cap';try{await fn();await refresh()}catch(e){failure=e.message;if(failure.includes('/mccode/lease')&&(failure.includes('404')||failure.includes('502')||failure.includes('503')))failure='The Pod gateway is not ready yet; compute may be billing during startup.'}finally{busy=false;try{await refresh()}catch(e){failure=e.message}if(failure){lastActionError=failure;noticeVisible=true;find('rpError').textContent=failure;find('rpStatus').textContent='Start paused · '+failure;find('rpStatus').classList.remove('is-spinning');find('runpodNoticeText').textContent='Start paused · '+failure;notice.classList.remove('is-spinning')}}}
 async function checkStatusOnly(){if(busy)return;busy=true;noticeVisible=true;lastActionError='';find('rpNoticeCheck').disabled=true;find('rpNoticeCheck').textContent='Checking…';power.disabled=true;try{await refresh()}catch(e){statusFailure(e)}finally{busy=false;find('rpNoticeCheck').disabled=false;find('rpNoticeCheck').textContent='↻ Check';if(lastStatus){try{await refresh()}catch(e){statusFailure(e)}}else power.disabled=false}}
 find('rpNoticeCheck').onclick=checkStatusOnly;
 find('rpBurnStop').onclick=()=>{const s=lastStatus;if(!s||!(s.session||s.remote_status==='RUNNING'||s.unmanaged_stop)||s.stop_pending)return;action(async()=>{if(s.replacement_pending&&!s.pod_found_id)find('runpodNoticeText').textContent='Checking RunPod account for the pending Pod. If its identity is confirmed, McCode will request shutdown and verify EXITED.';await call('runpod/stop',{})})};
 find('rpAlertRetry').onclick=()=>{window.mcUnlockRunpodAudio?.();queueRunpodAlert(alertRetryKind||'pod')};
 power.onclick=()=>{if(!lastStatus){checkStatusOnly();return}if(lastStatus.replacement_pending&&!lastStatus.pod_found_id){action(async()=>{find('runpodNoticeText').textContent='Checking RunPod account for the pending Pod. If its identity is confirmed, McCode will request shutdown and verify EXITED.';await call('runpod/stop',{})});return}window.mcUnlockRunpodAudio?.();action(async()=>{const s=await call('runpod');lastStatus=s;if(!s.configured)throw Error('RunPod is not configured. Open RunPod server settings and save the Pod ID and keys.');await call(s.session||s.remote_status!=='EXITED'?'runpod/stop':'runpod/start',{})})};
 button.onclick=()=>{dialog.showModal();load().catch(e=>find('rpError').textContent=e.message)};
 find('rpClose').onclick=()=>dialog.close();
 find('rpStart').onclick=()=>{window.mcUnlockRunpodAudio?.();action(()=>call('runpod/start',{}))};
 find('rpStop').onclick=()=>action(async()=>{if(lastStatus?.replacement_pending&&!lastStatus?.pod_found_id)find('runpodNoticeText').textContent='Checking RunPod account for the pending Pod. If its identity is confirmed, McCode will request shutdown and verify EXITED.';await call('runpod/stop',{})});
 find('rpSave').onclick=()=>action(async()=>{const runpod={pod_id:find('rpPod').value.trim(),api_key:find('rpKey').value.trim(),inference_key:find('rpInference').value.trim(),hf_token:find('rpHFToken').value.trim(),model:find('rpModel').value.trim(),idle_minutes:Number(find('rpIdle').value),max_minutes:unlimitedSessionSupported?Number(find('rpMax').value):Number(lastStatus?.max_minutes??find('rpMax').value),max_hourly_usd:Number(find('rpCap').value)};await call('runpod/save',runpod);await load();await refreshConfig();toast('RunPod connection saved')});
 find('rpPrepare').onclick=()=>action(async()=>{await call('runpod/prepare',{});await load();await refreshConfig()});
 function statusFailure(error){lastStatus=null;updateServerDisclosure({configured:true,remote_status:'UNKNOWN',error:error?.message||String(error)});statusChip.hidden=false;statusChip.dataset.state='unavailable';statusChip.querySelector('span').textContent='RunPod · Status unavailable';statusChip.setAttribute('aria-label','RunPod status unavailable. Open RunPod controls.');statusChip.title='RunPod status is unavailable. Click to retry from the controls; this does not start or stop compute.';const message='RunPod status unavailable: '+(error?.message||'unknown error');noticeVisible=true;notice.hidden=false;find('rpNoticeTitle').textContent='RunPod status';find('rpNoticeBadge').textContent='UNAVAILABLE';find('rpNoticeCheck').disabled=busy;find('rpNoticeCheck').textContent='↻ Check';find('rpError').textContent=message;find('rpStatus').textContent=message;find('runpodNoticeText').textContent=message;button.textContent='⏻ RunPod: status unavailable';power.className='busy';power.innerHTML='<div>Check</div><div>SERVER STATUS</div>';power.disabled=busy;power.title='Click to retry a read-only RunPod status check'}
 setInterval(()=>{refresh().catch(statusFailure)},1500);refresh().catch(statusFailure);
})();
