(()=>{
  'use strict';
  const MAX_OUTPUT=500000, LS_OPEN='mccode-terminal-dock-open', LS_HEIGHT='mccode-terminal-dock-height';
  let cursor=0, polling=false, timer=null, started=false, sessionId='',elevationRequested=false,elevationFailed=false;
  const $=s=>document.querySelector(s);
  const node=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
  const icon=(label,path)=>{const b=node('button','terminal-icon');b.type='button';b.title=label;b.setAttribute('aria-label',label);b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true">'+path+'</svg>';return b};

  function build(){
    if($('#terminalDock'))return;
    const dock=node('section','terminal-dock');dock.id='terminalDock';dock.setAttribute('aria-label','Terminal console');
    dock.innerHTML='<div class="terminal-dock-head">'
      +'<button type="button" class="terminal-dock-toggle" aria-expanded="false"><span class="terminal-chevron">▸</span><span>Terminal</span></button>'
      +'<span id="terminalPrivilege" class="terminal-privilege">Starting…</span>'
      +'<span id="terminalBusy" class="terminal-busy" hidden>Running</span>'
      +'<span class="terminal-head-space"></span>'
      +'<button type="button" id="terminalElevate" class="terminal-elevate" title="Start an elevated terminal">Elevate</button>'
      +'</div>';
    const body=node('div','terminal-dock-body');
    const controls=node('div','terminal-controls');
    const shell=node('select','terminal-shell');shell.id='terminalShell';shell.setAttribute('aria-label','Terminal shell');
    for(const [v,t] of [['powershell','PowerShell'],['cmd','CMD']]){const o=node('option','',t);o.value=v;shell.append(o)}
    const cwd=node('input','terminal-cwd');cwd.id='terminalCwd';cwd.setAttribute('aria-label','Working directory');cwd.placeholder='Working directory';
    const clear=icon('Clear visible terminal output','<path d="M4 7h16M10 11v6M14 11v6M9 7V4h6v3M6 7l1 14h10l1-14"/>');clear.id='terminalClear';
    const copy=icon('Copy terminal output','<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/>');copy.id='terminalCopy';
    controls.append(shell,cwd,clear,copy);body.append(controls);
    const output=node('pre','terminal-output-dock');output.id='terminalDockOutput';output.setAttribute('aria-live','off');body.append(output);
    const composer=node('div','terminal-command-row');
    const command=node('textarea','terminal-command-dock');command.id='terminalCommand';command.rows=2;command.placeholder='Enter a command. Ctrl + Enter runs it.';command.setAttribute('aria-label','Terminal command');
    const relaunch=node('button','terminal-relaunch','Kill & Relaunch');relaunch.id='terminalRelaunch';relaunch.type='button';
    const run=node('button','terminal-run','Run');run.id='terminalRun';run.type='button';
    composer.append(command,relaunch,run);body.append(composer);dock.append(body);
    const main=document.querySelector('main');main.append(dock);
    const saved=Number(localStorage.getItem(LS_HEIGHT));if(Number.isFinite(saved)&&saved>=180&&saved<=560)dock.style.height=saved+'px';
    dock.classList.toggle('expanded',localStorage.getItem(LS_OPEN)==='1');setOpen(dock.classList.contains('expanded'));
    dock.querySelector('.terminal-dock-toggle').onclick=()=>setOpen(!dock.classList.contains('expanded'));
    $('#terminalBtn').onclick=()=>setOpen(true);
    clear.onclick=()=>{output.textContent=''};
    copy.onclick=async()=>{try{await navigator.clipboard.writeText(output.textContent);window.toast?.('Terminal output copied')}catch{window.toast?.('Could not copy terminal output')}};
    run.onclick=runCommand;relaunch.onclick=relaunchShell;
    command.onkeydown=e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();runCommand()}};
    new ResizeObserver(entries=>{const h=Math.round(entries[0].contentRect.height);if(dock.classList.contains('expanded')&&h>=180&&h<=560)localStorage.setItem(LS_HEIGHT,String(h))}).observe(dock);
  }
  function setOpen(open){
    const dock=$('#terminalDock');if(!dock)return;
    dock.classList.toggle('expanded',open);localStorage.setItem(LS_OPEN,open?'1':'0');
    dock.querySelector('.terminal-dock-toggle').setAttribute('aria-expanded',String(open));
    if(open){poll();$('#terminalCommand').focus()}
    if(timer){clearTimeout(timer);timer=null}if(open) schedule();
  }
  function append(text){
    const out=$('#terminalDockOutput');if(!out||!text)return;
    const stick=out.scrollTop+out.clientHeight>=out.scrollHeight-24;
    out.textContent+=String(text);
    if(out.textContent.length>MAX_OUTPUT)out.textContent='[Older terminal output trimmed]\n'+out.textContent.slice(-(MAX_OUTPUT-32));
    if(stick)out.scrollTop=out.scrollHeight;
  }
  function renderEvent(e){
    if(e.type==='files_changed'){if(!e.chat_id||e.chat_id===chatId)window.mcSessionArtifacts?.event(e);return}
    const prefix=e.command?'$ '+e.command+'\n':'';
    const meta=[e.shell,e.cwd,e.elevated===true?'Administrator':''].filter(Boolean).join(' · ');
    const result=e.text??e.output??'';
    const exit=e.exit_code===undefined||e.exit_code===null?'':`\nExit code: ${e.exit_code}`;
    append((prefix||meta?`${prefix}${meta?`[${meta}]\n`:''}`:'')+result+exit+'\n');
  }
  function updateState(s){
    const p=$('#terminalPrivilege'),b=$('#terminalBusy'),e=$('#terminalElevate');if(!p)return;
    if(s.session_id&&sessionId&&s.session_id!==sessionId){cursor=0;$('#terminalDockOutput').textContent='[Terminal session restarted]\n'}
    if(s.session_id)sessionId=s.session_id;
    const elevated=s.elevated===true,ready=s.broker_ready===true;
    if(elevated){elevationRequested=true;elevationFailed=false}
    p.textContent=elevated?'Administrator':!ready?'Starting…':elevationRequested&&!elevationFailed?'Requesting administrator…':elevationFailed?'Standard · administrator access not granted':'Standard';p.classList.toggle('elevated',elevated);p.classList.toggle('starting',!ready&&!elevated||elevationRequested&&!elevated&&!elevationFailed);
    e.hidden=elevated||!elevationFailed;e.disabled=!ready||elevated;b.hidden=!s.busy;
    for(const event of s.events||[]){const eventId=Number(event.id)||0;if(eventId&&eventId<=cursor)continue;if(eventId)cursor=eventId;renderEvent(event)}
    if(s.next!==undefined)cursor=Math.max(cursor,Number(s.next)||0);
  }
  async function poll(){
    if(polling||!$('#terminalDock')?.classList.contains('expanded'))return;polling=true;
    try{let s=await api('/terminal/state?after='+encodeURIComponent(cursor));if(sessionId&&s.session_id!==sessionId)s=await api('/terminal/state?after=0');updateState(s);if(s.broker_ready&&!s.elevated&&!elevationRequested)requestElevation()}catch(e){const p=$('#terminalPrivilege');if(p)p.textContent='Terminal unavailable'}finally{polling=false}
  }
  function schedule(){timer=setTimeout(async()=>{await poll();if($('#terminalDock')?.classList.contains('expanded'))schedule()},1000)}
  async function runCommand(){
    const command=$('#terminalCommand'),run=$('#terminalRun');const text=command.value.trim();if(!text)return window.toast?.('Enter a command first.');
    run.disabled=true;
    try{const r=await api('/terminal',{chat_id:chatId,command:text,cwd:$('#terminalCwd').value.trim()||cfg?.workspace||'',shell:$('#terminalShell').value,timeout:300});
      if(r.cwd)$('#terminalCwd').value=r.cwd;if(r.modified_files?.length)window.mcSessionArtifacts?.event({type:'files_changed',modified_files:r.modified_files});
      command.value='';await poll();
    }catch(e){append('Error: '+e.message+'\n')}finally{run.disabled=false;command.focus()}
  }
  async function relaunchShell(){const b=$('#terminalRelaunch');b.disabled=true;try{updateState(await api('/terminal/relaunch',{}));append('[Terminal killed and relaunched]\n');await poll()}catch(e){window.toast?.(e.message)}finally{b.disabled=false}}
  async function requestElevation(){if(elevationRequested)return;elevationRequested=true;elevationFailed=false;const p=$('#terminalPrivilege');if(p)p.textContent='Requesting administrator…';try{const r=await api('/terminal/elevate',{});updateState(r);if(r.message)window.toast?.(r.message)}catch(e){elevationFailed=true;const p=$('#terminalPrivilege'),b=$('#terminalElevate');if(p){p.textContent='Standard · administrator access not granted';p.classList.remove('starting')}if(b){b.hidden=false;b.disabled=false;b.textContent='Retry admin access';b.title='Retry the Windows administrator permission request'}window.toast?.('Administrator access was not granted. The terminal is still available as Standard; select Retry admin access to try again.')}}
  function ready(){if(started)return;started=true;build();$('#terminalElevate').onclick=()=>{elevationRequested=false;requestElevation()};$('#terminalElevate').hidden=true;$('#terminalCwd').value=(typeof cfg!=='undefined'&&cfg?.workspace)||'';if($('#terminalDock').classList.contains('expanded'))poll()}
  if(window.mcWorkspaceReady)ready();else window.addEventListener('mccode-ready',ready,{once:true});
})();
document.head.insertAdjacentHTML('beforeend','<link rel="stylesheet" href="'+(window.MCCODE_PHONE_PREFIX||'')+'/static/plum-theme.css">');
