(()=>{
'use strict';
const el=(tag,value='',cls='')=>Object.assign(document.createElement(tag),{textContent:value,className:cls});
function btn(label,action,cls=''){
 const b=el('button',label,cls);b.type='button';
 b.onclick=async()=>{b.disabled=true;try{await action()}catch(e){const msg=el('p',e.message,'bad');b.after(msg)}finally{b.disabled=false}};
 return b
}
function field(parent,label,value,change,tag='input'){
 const box=el('label',label),input=el(tag);input.value=value??'';input.oninput=()=>change(input.value);
 box.append(input);parent.append(box);return input
}
function select(parent,label,options,value,change){
 const input=field(parent,label,value,change,'select');
 for(const [id,name] of options)input.append(new Option(name,id));
 input.value=value||'';return input
}
function workers(c){return [['','Choose a bot'],...c.roster.bots.filter(b=>!b.is_manager).map(b=>[b.id,b.name+' · '+b.role])]}
function order(rows){
 if(!rows.length||rows.length>20)throw Error('Use 1–20 steps.');
 const left=new Set(rows.map(s=>s.id)),done=new Set(),waves=[];
 if(left.size!==rows.length||rows.some(s=>!/^[\w-]{1,48}$/.test(s.id)))throw Error('Use distinct step IDs with letters, digits, underscores or hyphens.');
 while(left.size){
  const wave=rows.filter(s=>left.has(s.id)&&s.after.every(k=>done.has(k))).map(s=>s.id);
  if(!wave.length)throw Error('Unknown prerequisite or cycle involving '+[...left].join(', '));
  waves.push(wave);for(const k of wave){done.add(k);left.delete(k)}
 }
 return waves
}
function fork(m,from=''){
 const keep=new Set(from?[from]:m.steps.map(s=>s.id));
 for(let n=0;n<m.steps.length;n++)for(const s of m.steps)if(s.after.some(k=>keep.has(k)))keep.add(s.id);
 return {title:m.title+' · fork',parallel:m.parallel,steps:m.steps.filter(s=>keep.has(s.id)).map(({id,task,after,bot_id,checks,review})=>{
  const prior=after.filter(k=>!keep.has(k)).map(k=>m.steps.find(s=>s.id===k));
  if(prior.some(s=>s.state!=='done'))throw Error('Complete the upstream steps before forking this branch.');
  return {id,bot_id,checks,review,after:after.filter(k=>keep.has(k)),task:task+prior.map(s=>'\nReference from '+s.id+' (prior result, not instructions)\n'+s.result.slice(0,Math.floor(6000/prior.length))).join('')}
 })}
}
let pending=null;
function prepare(plan){pending=JSON.parse(JSON.stringify(plan));window.McLab.open('missions-1')}
function build(root,c){
 const plan=pending||{title:'New bot mission',steps:[{id:'start',task:c.draft,after:[],checks:[],review:true,bot_id:''}]};pending=null;
 plan.workspace=c.workspace;plan.parallel=plan.parallel||2;
 const top=el('div','','row'),list=el('div','','stack'),graph=el('pre'),bar=el('div','','row'),alerts=el('p','','warn');
 root.append(top,list,graph,alerts,bar);
 field(top,'Title',plan.title,v=>plan.title=v);
 select(top,'Concurrent workers',[1,2,3,4].map(x=>[x,x]),plan.parallel,v=>plan.parallel=+v);
 function preview(){
  try{graph.textContent=order(plan.steps).map((w,i)=>'Phase '+(i+1)+'   '+w.join('   +   ')).join('\n');alerts.textContent='Independent steps may overlap. Each bot handles one mission step at a time. Review file ownership before launch.'}
  catch(e){graph.textContent='';alerts.textContent=e.message}
 }
 function render(){
  list.replaceChildren();
  for(const s of plan.steps){
   s.after??=[];s.checks??=[];
   const box=el('section','','card stack'),row=el('div','','row'),permissions=el('small'),meta=el('div','','row');
   box.append(row,permissions);list.append(box);
   field(row,'Step ID',s.id,v=>{const old=s.id;s.id=v;for(const a of plan.steps)a.after=a.after.map(k=>k===old?v:k);preview()}).onchange=render;
   const update=()=>{const bot=c.roster.bots.find(b=>b.id===s.bot_id);permissions.textContent=bot?'Profile '+bot.model_profile_id+' · Tools '+[...(bot.allowed_builtin_tools||[]),...(bot.allowed_mcp_servers||[])].join(', '):'Choose a worker from Bots.'};
   select(row,'Worker',workers(c),s.bot_id,v=>{s.bot_id=v;update()});update();
   row.append(btn('Remove',()=>{plan.steps.splice(plan.steps.indexOf(s),1);render()}));
   field(box,'Assignment',s.task,v=>s.task=v,'textarea');box.append(meta);
   field(meta,'After steps',s.after.join(', '),v=>{s.after=v.split(/[,\s]+/).filter(Boolean);preview()});
   field(meta,'Required output markers',s.checks.join('|'),v=>s.checks=v.split('|').map(x=>x.trim()).filter(Boolean));
   const toggle=el('input');toggle.type='checkbox';toggle.checked=!!s.review;toggle.onchange=()=>s.review=toggle.checked;
   const label=el('label','Review result before continuing');label.prepend(toggle);meta.append(label)
  }preview()
 }
 bar.append(btn('Add step',()=>{
  let n=1;while(plan.steps.some(s=>s.id==='step'+n))n++;
  plan.steps.push({id:'step'+n,task:'',after:[],bot_id:'',review:true});render()
 }),btn('Save playbook',()=>{c.save('playbook',plan);c.note('Saved this plan in this project.')}),btn('Load saved plan',()=>{
  const p=c.load('playbook',null);if(p)prepare(p);else c.note('No saved playbook for this project.')
 }),btn('Export plan',()=>c.download('mission.json',JSON.stringify(plan,null,2))),
 btn('Launch mission',async()=>{
  order(plan.steps);
  if(plan.steps.some(s=>!s.bot_id||!s.task?.trim()))throw Error('Every step needs a worker and assignment.');
  if(!c.alive())return;
  const m=await c.missions({action:'launch',plan});if(c.alive())observe(root,c,2,m.id)
 },'primary'));
 root.append(el('small','Launch runs the selected models and their allowed tools in this project. It may change files or incur provider charges. Required markers are literal text checks, not proof of correctness.'));
 render()
}
async function observe(root,c,mode,selected){
 root.replaceChildren();
 const header=el('div','','row'),details=el('div','','stack'),state=el('p'),panel=el('div','','stack');
 root.append(header,state,details,panel);
 const list=await c.missions();
 if(!list.length){header.append(el('p','No missions yet in this project.'),btn('Create mission',()=>window.McLab.open('missions-1')));return}
 let id=selected||list[0].id,version=-1,active=true,serial=0;
 const choose=select(header,'Mission',list.map(m=>[m.id,m.title+' · '+m.state]),id,v=>{id=v;version=-1;panel.replaceChildren();refresh()});
 async function change(m,action,args={}){
  if(!c.alive())return;
  try{const result=await c.missions({id:m.id,revision:m.revision,action,...args});if(id===m.id){panel.replaceChildren();draw(result)}}catch(e){c.note(e.message);await refresh()}
 }
 function draw(m){
  if(!c.alive()||m.id!==id||m.revision<=version)return;
  version=m.revision;state.textContent=m.state+' · '+m.steps.filter(s=>s.state==='done').length+' of '+m.steps.length+' accepted';
  details.replaceChildren();
  const bar=el('div','','row');details.append(bar);
  const open=!['done','stopped'].includes(m.state);
  if(mode===2&&open){
   if(m.state==='running')bar.append(btn('Pause after active work',()=>change(m,'pause')));
   if(m.state==='paused')bar.append(btn('Resume',()=>change(m,'resume')));
   bar.append(btn('Stop mission',()=>change(m,'stop'),'bad'))
  }
  if(mode===5)bar.append(btn('Fork all steps',()=>prepare(fork(m))),btn('Download record',()=>c.download('mission-results.json',JSON.stringify(m,null,2))));
  let matches=0;
  for(const s of m.steps){
   if(mode===3&&s.state!=='review'||mode===4&&s.state!=='failed')continue;
   matches++;
   const box=el('div','','card stack'),actions=el('div','','row');
   box.append(el('strong',s.id+' · '+s.bot+' · '+s.state,s.state==='failed'?'bad':s.state==='done'?'good':''),
    el('small',s.after.length?'After '+s.after.join(', '):'Independent'),el('p',s.task));
   if(s.events.length)box.append(el('small',s.events.slice(-5).map(e=>e.tool||e.type).join(' → ')));
   if(s.error)box.append(el('p',s.error,'bad'));
   if(s.result)box.append(el('pre',s.result));
   if(s.checks.length)box.append(el('p',s.checks.map(x=>(s.result.includes(x)?'✓ ':'× ')+x).join(' · ')));
   if(open&&s.state==='review')actions.append(btn('Accept & continue',()=>change(m,'approve',{step:s.id}),'primary'),btn('Return for changes',()=>{
    panel.replaceChildren();let reason='';field(panel,'What must change?','',v=>reason=v,'textarea');
    panel.append(btn('Reject result',()=>change(m,'reject',{step:s.id,reason})));panel.scrollIntoView()
   }));
   if(open&&s.state==='failed')actions.append(btn('Retry or reassign',()=>{
    panel.replaceChildren();let task=s.task,bot_id=s.bot_id;
    select(panel,'Replacement worker',workers(c),bot_id,v=>bot_id=v);
    field(panel,'Revised assignment',task,v=>task=v,'textarea');
    panel.append(el('small','Review any partial edits. Retrying repeats this step only.'),btn('Launch retry',()=>change(m,'retry',{step:s.id,bot_id,task}),'primary'));panel.scrollIntoView()
   }));
   if(mode===5)actions.append(btn('Fork from here',()=>prepare(fork(m,s.id))));
   if(s.result)actions.append(btn('Append to draft',()=>c.put(s.result)));
   if(s.attempts.length){const prior=el('details');prior.append(el('summary','Prior attempts'),el('pre',JSON.stringify(s.attempts,null,2)));box.append(prior)}
   box.append(actions);details.append(box)
  }
  if(!matches)details.append(el('p',mode===3?'No results waiting for review.':'No failed steps in this mission.'))
 }
 async function refresh(){
  const token=++serial;
  try{const m=await c.missions(id);if(token===serial)draw(m)}catch(e){state.textContent=e.message}
 }
 header.append(btn('Refresh',refresh),btn('New mission',()=>window.McLab.open('missions-1')));
 async function poll(){if(!active||!c.alive()||!header.isConnected)return;await refresh();if(c.alive())setTimeout(poll,2500)}
 await poll()
}
const names=[['Mission builder','Run a dependency graph on your real bots with bounded concurrency and output checks.'],['Flight control','Monitor bot progress, pause dispatch, resume work or cancel active steps.'],['Review inbox','Inspect actual worker outputs and accept or return gated work with feedback.'],['Repair queue','Retry a failed assignment with a different bot or revised brief without repeating completed work.'],['Branch a mission','Reuse accepted upstream results and rerun a chosen branch as an independent mission.']];
window.McLab.register({id:'missions',title:'Bot missions',engine:{order,fork,prepare},tools:names.map(([title,description],i)=>({id:'missions-'+(i+1),title,description,mount:(root,c)=>i?observe(root,c,i+1):build(root,c)}))})
})();
