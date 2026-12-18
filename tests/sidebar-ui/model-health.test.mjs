import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {existsSync} from 'node:fs';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright-core';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const webRoot=path.join(root,'web');
const mime=new Map([
 ['.html','text/html; charset=utf-8'],['.js','text/javascript; charset=utf-8'],['.css','text/css; charset=utf-8'],
 ['.json','application/json; charset=utf-8'],['.svg','image/svg+xml'],['.png','image/png'],['.ico','image/x-icon'],
 ['.wav','audio/wav'],['.ttf','font/ttf']
]);

const fixtureConfig={
 workspace:'C:/fixture/mccode-project',
 auto_fallback:false,
 h2_enabled:true,
 max_tokens:4096,
 context_chars:100000,
 providers:[{id:'fixture-provider',name:'Fixture Provider',base_url:'https://fixture.invalid/v1',api_key:''}],
 profiles:[
  {id:'profile-up',name:'Living Model',provider:'fixture-provider',model:'m-up',max_tokens:4096},
  {id:'profile-down',name:'Dead Model',provider:'fixture-provider',model:'m-down',max_tokens:4096},
  {id:'profile-unknown',name:'Unpolled Model',provider:'fixture-provider',model:'m-unknown',max_tokens:4096}
 ],
 default_profile:'profile-up',
 mcp_servers:{},
 runpod:{pod_id:'',model:'',idle_minutes:20,max_minutes:60,max_hourly_usd:0}
};
const healthBody={
 profiles:{
  'profile-up':{ok:true},
  'profile-down':{ok:false,error:'Model API 402: out of credit'}
 },
 checked_at:1700000000,cached:false
};
const requestedApiPaths=[];

function jsonResponse(pathname){
 const pathOnly=pathname.replace(/^\/api/,'').split('?')[0];
 if(pathOnly==='/config')return fixtureConfig;
 if(pathOnly==='/profiles/health')return healthBody;
 if(pathOnly==='/chats')return [];
 if(pathOnly==='/runs')return [];
 if(pathOnly==='/mcp/status')return {servers:{}};
 if(pathOnly==='/runpod')return {configured:false,ready:false,remote_status:'EXITED'};
 if(pathOnly==='/terminal/state')return {session_id:'fixture-terminal',broker_ready:true,elevated:false,busy:false,events:[],next:0};
 if(pathOnly==='/bot-roster')return {bots:[],manager_id:null};
 if(pathOnly==='/skills')return [];
 if(pathOnly==='/files')return {path:fixtureConfig.workspace,parent:'C:/fixture',entries:[]};
 if(pathOnly==='/mobile/devices')return [];
 return {};
}

async function serveFixture(req,res){
 const url=new URL(req.url,'http://fixture.local');
 if(url.pathname.startsWith('/api/')){
  requestedApiPaths.push(url.pathname);
  res.writeHead(200,{'content-type':'application/json; charset=utf-8','cache-control':'no-store'});
  res.end(JSON.stringify(jsonResponse(url.pathname)));
  return;
 }
 const relative=url.pathname==='/'?'index.html':decodeURIComponent(url.pathname.replace(/^\/static\//,''));
 if(url.pathname!=='/'&&!url.pathname.startsWith('/static/')){res.writeHead(404);res.end('not found');return}
 const file=path.normalize(path.join(webRoot,relative));
 if(!file.startsWith(webRoot)){res.writeHead(403);res.end();return}
 try{
  const data=await readFile(file);
  res.writeHead(200,{'content-type':mime.get(path.extname(file))||'application/octet-stream'});
  res.end(data);
 }catch{res.writeHead(404);res.end('not found')}
}

function browserExecutable(){
 const candidates=[
  process.env.CHROME_PATH,process.env.EDGE_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
 ].filter(Boolean);
 const found=candidates.find(candidate=>existsSync(candidate));
 if(!found)throw new Error('No local Chrome or Edge executable found; set CHROME_PATH to run browser tests.');
 return found;
}

let server;let baseURL;let browser;
test.before(async()=>{
 server=http.createServer((req,res)=>{serveFixture(req,res).catch(error=>{res.writeHead(500);res.end(String(error))})});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 baseURL=`http://127.0.0.1:${server.address().port}/`;
 browser=await chromium.launch({executablePath:browserExecutable(),headless:true});
});
test.after(async()=>{
 await browser?.close();
 await new Promise(resolve=>server?.close(resolve));
});

test('launch polls /api/profiles/health and marks options bold or greyed',async()=>{
 const context=await browser.newContext();
 const page=await context.newPage();
 const problems=[];
 page.on('pageerror',error=>problems.push('pageerror: '+error.message));
 await page.goto(baseURL,{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>{
  const options=[...document.querySelectorAll('#profile option')];
  return options.length===3&&options.some(o=>o.className==='profile-up')&&options.some(o=>o.className==='profile-down');
 },{timeout:10000});

 assert.ok(requestedApiPaths.includes('/api/profiles/health'),'launch should poll model health');

 const states=await page.evaluate(()=>[...document.querySelectorAll('#profile option')].map(o=>({
  id:o.value,cls:o.className,title:o.title,text:o.textContent,
  weight:getComputedStyle(o).fontWeight,color:getComputedStyle(o).color,disabled:o.disabled
 })));
 const up=states.find(s=>s.id==='profile-up');
 const down=states.find(s=>s.id==='profile-down');
 const unknown=states.find(s=>s.id==='profile-unknown');

 assert.equal(up.cls,'profile-up');
 assert.ok(Number(up.weight)>=700,'responding model should render bold');
 assert.equal(up.text,'Living Model','option label stays untouched');

 assert.equal(down.cls,'profile-down');
 assert.match(down.title,/Not responding.*402/);
 assert.notEqual(down.color,up.color,'dead model should be greyed differently');
 assert.equal(down.disabled,false,'dead entries stay selectable (transient failures)');

 assert.equal(unknown.cls,'','unpolled profile gets no class');
 assert.equal(unknown.title,'');

 const dot=await page.evaluate(()=>({cls:document.getElementById('modelDot').className,title:document.getElementById('modelDot').title}));
 assert.equal(dot.cls,'up','selected model dot reflects health');

 // The visible model list is the switchboard — open it and check row health.
 await page.click('#profileSwitch');
 await page.waitForSelector('#modelSwitchList .model-option',{state:'attached',timeout:5000});
 const rows=await page.evaluate(()=>[...document.querySelectorAll('#modelSwitchList .model-option')].map(r=>({
  id:r.dataset.profileId,
  up:r.classList.contains('health-up'),
  down:r.classList.contains('health-down'),
  dotUp:r.querySelector('.model-option-dot')?.classList.contains('up'),
  dotDown:r.querySelector('.model-option-dot')?.classList.contains('down')
 })));
 assert.deepEqual(rows.find(r=>r.id==='profile-up'),{id:'profile-up',up:true,down:false,dotUp:true,dotDown:false});
 assert.deepEqual(rows.find(r=>r.id==='profile-down'),{id:'profile-down',up:false,down:true,dotUp:false,dotDown:true});
 const un=rows.find(r=>r.id==='profile-unknown');
 assert.ok(un&&!un.up&&!un.down&&!un.dotUp&&!un.dotDown,'unpolled profile gets no health marking');

 assert.deepEqual(problems,[],'no page errors');
 await context.close();
});

test('health classes survive the config refresh that rebuilds options',async()=>{
 const context=await browser.newContext();
 const page=await context.newPage();
 await page.goto(baseURL,{waitUntil:'domcontentloaded'});
 await page.waitForSelector('#profile option.profile-up',{state:'attached',timeout:10000});
 // refreshConfig() replaces every <option>; classes must be reapplied.
 await page.evaluate(()=>refreshConfig());
 const options=await page.evaluate(()=>[...document.querySelectorAll('#profile option')].map(o=>o.className));
 assert.ok(options.includes('profile-up')&&options.includes('profile-down'));
 await context.close();
});

test('quick model list groups stars, reflects health and supports keyboard selection',async()=>{
 const page=await browser.newPage({viewport:{width:1366,height:768}});
 try {
  await page.addInitScript(()=>localStorage.setItem('mccode-pinned-models-v1',JSON.stringify(['profile-unknown','profile-up'])));
  await page.goto(baseURL);
  await page.waitForSelector('#profile option.profile-up',{state:'attached'});
  assert.equal(await page.textContent('#profileSwitch'),'Models');
  await page.click('#modelQuick');
  const read=()=>page.locator('#modelQuickList > *').evaluateAll(rows=>rows.map(r=>r.value||r.tagName));
  assert.deepEqual(await read(),['profile-up','profile-unknown','HR','profile-down']);
  const up=page.locator('#modelQuickList [data-health=up]');
  const down=page.locator('#modelQuickList [data-health=down]');
  assert.ok(await up.evaluate(r=>Number(getComputedStyle(r).fontWeight)>=700));
  assert.notEqual(await up.evaluate(r=>getComputedStyle(r).color),await down.evaluate(r=>getComputedStyle(r).color));
  if(process.env.MODEL_PREVIEW)await page.screenshot({path:process.env.MODEL_PREVIEW,clip:{x:0,y:0,width:1366,height:320}});
  await page.keyboard.press('End');
  await page.keyboard.press('Enter');
  assert.equal(await page.inputValue('#profile'),'profile-down');
  assert.equal(await page.textContent('#profileSwitchName'),'Dead Model');
  assert.equal(await page.getAttribute('#modelDot','class'),'down');
  await page.click('#profileSwitch');
  await page.click('#modelSwitchList [data-profile-id="profile-up"] .model-pin');
  await page.click('#modelSwitchClose');
  await page.click('#modelQuick');
  assert.deepEqual(await read(),['profile-unknown','HR','profile-down','profile-up']);
  await page.keyboard.press('Escape');
  assert.equal(await page.isVisible('#modelQuickList'),false);
 } finally {await page.close()}
});

test('disabled Harness² hides historical trial reports and failures',async()=>{
 const context=await browser.newContext();
 try{
  const page=await context.newPage();
  await page.route('**/api/config',route=>route.fulfill({json:{...fixtureConfig,h2_enabled:undefined}}));
  await page.goto(baseURL,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>document.querySelector('#profile').value==='profile-up');
  assert.equal(await page.isChecked('#h2Toggle'),false);
  const replay=()=>page.evaluate(()=>{
   restoreProgress([{agent:'h2:old:trial1',type:'agent_done',message:'ContextOverflow'},
    {agent:'h2',type:'harness2_done',error:'no candidate produced an artifact'}]);
   return document.querySelectorAll('.h2-trials').length;
  });
  assert.equal(await replay(),0);
  await page.evaluate(()=>document.querySelector('#h2Toggle').click());
  await page.waitForFunction(()=>!document.querySelector('#h2Toggle').disabled);
  assert.equal(await replay(),1);
  await page.evaluate(()=>document.querySelector('#h2Toggle').click());
  await page.waitForFunction(()=>!document.querySelector('#h2Toggle').disabled);
  assert.equal(await replay(),0);
 }finally{await context.close()}
});
