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
 spellcheck:true,
 max_tokens:4096,
 context_chars:100000,
 providers:[{id:'fixture-provider',name:'Fixture Provider',base_url:'https://fixture.invalid/v1',api_key:''}],
 profiles:[{id:'fixture-profile',name:'Fixture Model',provider:'fixture-provider',model:'fixture-model',context_window:128000,max_tokens:4096}],
 default_profile:'fixture-profile',
 mcp_servers:{'fixture-mcp':{command:'fixture-command'}},
 runpod:{pod_id:'',model:'',idle_minutes:20,max_minutes:60,max_hourly_usd:0,unlimited_session_supported:true}
};
const fixtureChats=[
 {id:'chat-alpha',title:'Alpha sidebar chat',last_user:'Please inspect the sidebar',last_assistant:'Sidebar inspected',updated:new Date(Date.now()-120000).toISOString(),message_count:6,workspace:fixtureConfig.workspace},
 {id:'chat-beta',title:'Beta mobile layout',last_user:'Check the narrow layout',last_assistant:'Narrow layout checked',updated:new Date(Date.now()-360000).toISOString(),message_count:4,workspace:fixtureConfig.workspace}
];
const requestedApiPaths=[];
const fixtureInnovationSurfaces=['capsules','studio','localization','agentos','egm','color','time','cognition','evolution','release'];
const fixtureInnovationTitles={
 1:'Chained evidence ledger',
 8:'Capsule rollback plan',
 11:'One-prompt promo pipeline',
 21:'Polyglot hardcoded-string scanner',
 31:'Visual AGENTS.md builder',
 51:'Screen eyedropper',
 61:'Whole-file undo timeline',
 100:'Complete feature map'
};
const fixtureInnovations=Array.from({length:100},(_,index)=>{
 const n=index+1,surface=fixtureInnovationSurfaces[Math.floor(index/10)];
 return {n,title:fixtureInnovationTitles[n]||'Fixture capability '+n,description:'Plain fixture description for capability '+n+'.',group:'Fixture group',surface,novel:false};
});

function jsonResponse(pathname){
 const pathOnly=pathname.replace(/^\/api/,'').split('?')[0];
 if(pathOnly==='/config')return fixtureConfig;
 if(pathOnly==='/innovations/catalog')return {items:fixtureInnovations};
 if(pathOnly==='/chats')return fixtureChats;
 if(pathOnly==='/runs')return [];
 if(pathOnly==='/mcp/status')return {servers:{'fixture-mcp':{enabled:true,state:'ok',tools:3,active:true}}};
 if(pathOnly==='/runpod')return {configured:false,ready:false,remote_status:'EXITED',billing_24h:null,billing_latest:null};
 if(pathOnly==='/terminal/state')return {session_id:'fixture-terminal',broker_ready:true,elevated:false,busy:false,events:[],next:0};
 if(pathOnly==='/bot-roster')return {bots:[],manager_id:null};
 if(pathOnly==='/models')return {data:[]};
 if(pathOnly==='/cybersecurity/tools')return {tools:{nmap:{available:false,path:''},sslscan:{available:true,path:'C:/fixture/sslscan.exe'}},built_in_baseline:true,checked_at:'2026-01-01T00:00:00Z'};
 if(pathOnly==='/skills')return [];
 if(pathOnly==='/history')return {versions:[],baseline:null,current_diff:{files:[]}};
 if(pathOnly==='/files')return {path:fixtureConfig.workspace,parent:'C:/fixture',entries:[]};
 if(pathOnly==='/dirs')return {path:fixtureConfig.workspace,parent:'C:/fixture',entries:[]};
 if(pathOnly==='/ping')return {ok:true,text:'fixture response'};
 if(pathOnly==='/mobile/devices')return [];
 if(pathOnly==='/mobile')return {enabled:false,devices:[]};
 if(pathOnly==='/bot-computer')return {enabled:false,bots:[]};
 if(pathOnly==='/mcp/check')return {tools:[]};
 return {};
}

async function serveFixture(req,res){
 const url=new URL(req.url,'http://fixture.local');
 if(url.pathname.startsWith('/api/')){
  requestedApiPaths.push(url.pathname);
  const body=jsonResponse(url.pathname);
  res.writeHead(200,{'content-type':'application/json; charset=utf-8','cache-control':'no-store'});
  res.end(JSON.stringify(body));
  return;
 }
 const relative=url.pathname==='/'?'index.html':url.pathname.startsWith('/innovations')?'innovations.html':decodeURIComponent(url.pathname.replace(/^\/static\//,''));
 if(url.pathname!=='/'&&!url.pathname.startsWith('/innovations')&&!url.pathname.startsWith('/static/')){
  res.writeHead(404,{'content-type':'text/plain; charset=utf-8'});res.end('not found');return;
 }
 const file=path.normalize(path.join(webRoot,relative));
 if(!file.startsWith(webRoot)){res.writeHead(403);res.end();return}
 try{
  const data=await readFile(file);
  res.writeHead(200,{'content-type':mime.get(path.extname(file))||'application/octet-stream'});
  res.end(data);
 }catch{
  res.writeHead(404,{'content-type':'text/plain; charset=utf-8'});res.end('not found');
 }
}

function browserExecutable(){
 const candidates=[
  process.env.CHROME_PATH,
  process.env.EDGE_PATH,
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

async function openApp(context,size={width:1280,height:820}){
 const page=await context.newPage();
 const problems=[];
 page.on('pageerror',error=>problems.push('pageerror: '+error.message));
 page.on('console',message=>{if(message.type()==='error')problems.push('console: '+message.text())});
 await page.setViewportSize(size);
 await page.goto(baseURL,{waitUntil:'domcontentloaded'});
 try{
  await page.waitForSelector('#chatList .recent-chat-card',{state:'attached',timeout:7000});
 }catch(error){
  throw new Error('fixture chats did not render: '+error.message+'\nAPI paths: '+requestedApiPaths.join(', ')+'\nBrowser problems:\n'+problems.join('\n'));
 }
 await page.waitForTimeout(80);
 page.fixtureProblems=problems;
 return page;
}

async function visiblePanelIds(page){
 return page.evaluate(()=>{
  const ids=['projectPanel','conversationPanel','mcpPanel','serverInfoPanel','sidebarTools'];
  return ids.filter(id=>{
   const node=document.getElementById(id);
   if(!node||node.hidden)return false;
   const style=getComputedStyle(node);
   const rect=node.getBoundingClientRect();
   return style.display!=='none'&&style.visibility!=='hidden'&&rect.width>0&&rect.height>0;
  });
 });
}

test('bottom icon tab bar exposes five accessible tabs and one visible sidebar section',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 const tabBar=page.locator('#sidebarTabBar');
 assert.equal(await tabBar.count(),1,'sidebar tab bar should exist');
 assert.equal(await tabBar.getAttribute('role'),'tablist');
 for(const name of ['Project folder','Conversations','Active MCPs','Paid model','Tools']){
  const tab=page.getByRole('tab',{name,exact:true});
  assert.equal(await tab.count(),1,`missing tab: ${name}`);
  assert.ok((await tab.getAttribute('title'))?.length>0,`${name} should have a tooltip`);
  assert.ok((await tab.getAttribute('aria-controls'))?.length>0,`${name} should control a panel`);
 }
 assert.equal(await page.locator('#sidebarTabBar [role="tab"][aria-selected="true"]').count(),1);
 assert.equal((await visiblePanelIds(page)).length,1);
 const boxes=await page.evaluate(()=>{
  const aside=document.querySelector('aside').getBoundingClientRect();
  const bar=document.getElementById('sidebarTabBar').getBoundingClientRect();
  return {asideBottom:aside.bottom,barBottom:bar.bottom,barTop:bar.top};
 });
 assert.ok(boxes.asideBottom-boxes.barBottom<32,'tab bar should sit at the bottom of the sidebar');
 for(const selector of ['#projectPanel summary','#conversationPanel summary','#mcpPanel summary','#serverInfoPanel summary']){
  assert.equal(await page.locator(selector).isVisible(),false,`${selector} should no longer be a collapsible section header`);
 }
 await context.close();
});

test('clicking tabs switches sections while preserving controls, IDs, tools, and header collapse',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 const panels={project:'projectPanel',conversations:'conversationPanel',mcps:'mcpPanel',paid:'serverInfoPanel',tools:'sidebarTools'};
 async function expectOnly(tabName,panelId){
  await page.getByRole('tab',{name:tabName,exact:true}).click();
  assert.deepEqual(await visiblePanelIds(page),[panelId]);
  assert.equal(await page.getByRole('tab',{name:tabName,exact:true}).getAttribute('aria-selected'),'true');
 }
 await expectOnly('Conversations',panels.conversations);
 assert.ok(await page.locator('#chatSearch').isVisible());
 assert.ok(await page.locator('#chatList').isVisible());
 assert.equal(await page.locator('#chatListResize').isVisible(),false);
 await expectOnly('Active MCPs',panels.mcps);
 assert.equal(await page.locator('#mcpList input[type="checkbox"]').count(),1);
 await expectOnly('Paid model',panels.paid);
 assert.ok(await page.locator('#runpodBtn').isVisible());
 await expectOnly('Project folder',panels.project);
 assert.ok(await page.locator('#workspace').isVisible());
 assert.match(await page.locator('#workspace').textContent(),/fixture\/mccode-project/);
 await expectOnly('Tools',panels.tools);
 for(const id of ['schedulesBtn','sshBtn','browserBtn','marketBtn','vaultBtn','activityBtn','securityReviewBtn','filesBtn','terminalBtn','gitBtn','historyBtn','memoryBtn','skillsBtn','botsBtn','devicesBtn','settingsBtn','killBtn']){
  assert.ok(await page.locator('#'+id).isVisible(),`#${id} should remain visible in Tools`);
 }
 await page.evaluate(()=>{
  const dynamic=document.createElement('button');
  dynamic.id='dynamicFixtureTool';
  dynamic.type='button';
  dynamic.textContent='Dynamic fixture tool';
  document.getElementById('sidebarTools').append(dynamic);
 });
 await page.getByRole('tab',{name:'Project folder',exact:true}).click();
 await page.getByRole('tab',{name:'Tools',exact:true}).click();
 assert.ok(await page.locator('#dynamicFixtureTool').isVisible(),'dynamically inserted tools must be preserved');
 assert.equal(await page.locator('#profile').count(),1,'must not duplicate the model selector');
 await page.locator('#sidebarHeaderToggle').click();
 assert.equal(await page.locator('#sidebarHeader').isHidden(),true);
 await page.locator('#sidebarHeaderToggle').click();
 assert.equal(await page.locator('#sidebarHeader').isVisible(),true);
 await page.locator('#collapseBtn').click();
 assert.equal(await page.locator('body').evaluate(node=>node.classList.contains('sidebar-collapsed')),true);
 await page.locator('#menuBtn').click();
 assert.equal(await page.locator('body').evaluate(node=>node.classList.contains('sidebar-collapsed')),false);
 await context.close();
});

test('the selected sidebar section survives a reload',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 await page.getByRole('tab',{name:'Paid model',exact:true}).click();
 await page.reload({waitUntil:'domcontentloaded'});
 await page.waitForSelector('#sidebarTabBar [aria-selected="true"]');
 assert.equal(await page.getByRole('tab',{name:'Paid model',exact:true}).getAttribute('aria-selected'),'true');
 assert.deepEqual(await visiblePanelIds(page),['serverInfoPanel']);
 await context.close();
});

test('tabs support arrow-key navigation with roving tabindex and visible selection',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 const conversations=page.getByRole('tab',{name:'Conversations',exact:true});
 await conversations.click();
 assert.equal(await conversations.getAttribute('tabindex'),'0');
 assert.deepEqual(await page.locator('#sidebarTabBar [role="tab"]').evaluateAll(nodes=>nodes.filter(node=>node!==document.activeElement).map(node=>node.getAttribute('tabindex'))),['-1','-1','-1','-1']);
 await conversations.focus();
 await page.keyboard.press('ArrowRight');
 assert.equal(await page.locator('#sidebarTabBar [aria-selected="true"]').getAttribute('aria-controls'),'mcpPanel');
 assert.deepEqual(await visiblePanelIds(page),['mcpPanel']);
 assert.equal(await page.evaluate(()=>document.activeElement?.getAttribute('aria-controls')),'mcpPanel');
 await page.keyboard.press('ArrowLeft');
 assert.deepEqual(await visiblePanelIds(page),['conversationPanel']);
 await page.keyboard.press('End');
 assert.deepEqual(await visiblePanelIds(page),['sidebarTools']);
 await page.keyboard.press('Home');
 assert.deepEqual(await visiblePanelIds(page),['projectPanel']);
 await context.close();
});

test('conversation search plus chat, tools, and sidebar resize controls remain functional',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 await page.getByRole('tab',{name:'Conversations',exact:true}).click();
 assert.equal(await page.locator('#chatList .recent-chat-card').count(),2);
 await page.locator('#chatSearch').fill('alpha');
 assert.equal(await page.locator('#chatList .recent-chat-card').count(),1);
 assert.match(await page.locator('#chatList').textContent(),/Alpha sidebar chat/);
 await page.locator('#chatSearch').fill('');
 assert.equal(await page.locator('#chatListResize').isVisible(),false,'chat tab should fill its section instead of exposing a resize split');
 const widthBefore=await page.locator('aside').evaluate(node=>node.getBoundingClientRect().width);
 await page.locator('.sidebar-width-resize').focus();
 await page.keyboard.press('ArrowRight');
 const widthAfter=await page.locator('aside').evaluate(node=>node.getBoundingClientRect().width);
 assert.ok(widthAfter>widthBefore,'sidebar width resize handle should still resize the sidebar');
 await page.getByRole('tab',{name:'Tools',exact:true}).click();
 assert.equal(await page.locator('#sidebarToolsResize').isVisible(),false,'tools tab should fill its section instead of exposing a resize split');
 assert.ok(await page.locator('#sidebarTools').evaluate(node=>node.getBoundingClientRect().height)>200,'tools tab should use the available sidebar height');
 await context.close();
});

test('narrow Android-width layout keeps tabs usable without sidebar overflow',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context,{width:390,height:760});
 await page.locator('#menuBtn').click();
 assert.ok(await page.locator('aside').evaluate(node=>node.classList.contains('open')));
 assert.ok(await page.locator('#sidebarTabBar').isVisible());
 await page.getByRole('tab',{name:'Tools',exact:true}).click();
 assert.deepEqual(await visiblePanelIds(page),['sidebarTools']);
 const measurements=await page.evaluate(()=>{
  const aside=document.querySelector('aside'),bar=document.getElementById('sidebarTabBar'),panel=document.getElementById('sidebarTools');
  const a=aside.getBoundingClientRect(),b=bar.getBoundingClientRect(),p=panel.getBoundingClientRect();
  return {scrollWidth:aside.scrollWidth,clientWidth:aside.clientWidth,panelBottom:p.bottom,barTop:b.top,barBottom:b.bottom,asideBottom:a.bottom};
 });
 assert.ok(measurements.scrollWidth<=measurements.clientWidth+1,'sidebar should not gain horizontal overflow');
 assert.ok(measurements.panelBottom<=measurements.barTop+1,'active panel should not slide under the bottom tab bar');
 assert.ok(measurements.asideBottom-measurements.barBottom<32,'tab bar should remain bottom anchored');
 await page.getByRole('tab',{name:'Conversations',exact:true}).click();
 assert.deepEqual(await visiblePanelIds(page),['conversationPanel']);
 assert.ok(await page.locator('#chatSearch').isVisible());
 assert.equal(await page.getByRole('tab',{name:'Conversations',exact:true}).getAttribute('aria-selected'),'true');
 await page.waitForTimeout(250);
 const conversationLayout=await page.evaluate(()=>{
  const firstCard=document.querySelector('#chatList .recent-chat-card'),open=firstCard?.querySelector('.recent-chat-open'),controls=firstCard?.querySelector('.recent-chat-controls'),title=firstCard?.querySelector('.recent-chat-top strong');
  const card=firstCard?.getBoundingClientRect(),openBox=open?.getBoundingClientRect(),controlsBox=controls?.getBoundingClientRect(),titleBox=title?.getBoundingClientRect();
  const panel=document.getElementById('conversationPanel').getBoundingClientRect(),list=document.getElementById('chatList').getBoundingClientRect(),bar=document.getElementById('sidebarTabBar').getBoundingClientRect();
  const listNode=document.getElementById('chatList'),content=document.querySelector('#conversationPanel .conversation-panel-content'),listStyle=getComputedStyle(listNode),contentBox=content.getBoundingClientRect();
  const tabs=[...document.querySelectorAll('#sidebarTabBar [role="tab"]')].map(node=>node.getBoundingClientRect().width);
  return {
   cardWidth:card?.width||0,openWidth:openBox?.width||0,controlsTop:controlsBox?.top||0,openBottom:openBox?.bottom||0,
   titleFont:parseFloat(getComputedStyle(title).fontSize),titleWidth:titleBox?.width||0,
   panelBottom:panel.bottom,listBottom:list.bottom,listHeight:list.height,barTop:bar.top,
   listFlex:listStyle.flex,listComputedHeight:listStyle.height,contentBottom:contentBox.bottom,contentHeight:contentBox.height,
   tabCount:tabs.length,tabWidthDelta:tabs.length?Math.max(...tabs)-Math.min(...tabs):0,
   chatResizeVisible:!!document.getElementById('chatListResize')?.offsetParent,
   toolsResizeVisible:!!document.getElementById('sidebarToolsResize')?.offsetParent
  };
 });
 assert.equal(conversationLayout.chatResizeVisible,false,'chat list must not expose a resize split inside the Conversations tab');
 assert.equal(conversationLayout.toolsResizeVisible,false,'tools resize handle must stay hidden outside the Tools tab');
 assert.ok(conversationLayout.listHeight>=150,'opening a hidden mobile sidebar should preserve the chat-list height');
 assert.ok(conversationLayout.listBottom>conversationLayout.barTop-40,'chat list should fill the sidebar space above the tab bar: '+JSON.stringify(conversationLayout));
 assert.ok(conversationLayout.openWidth>=conversationLayout.cardWidth*.9,'conversation text should get the full row before row controls');
 assert.ok(conversationLayout.controlsTop>=conversationLayout.openBottom-1,'row controls should sit below the readable conversation text');
 assert.ok(conversationLayout.titleFont>=11,'conversation titles must remain readable at narrow width');
 assert.ok(conversationLayout.titleWidth>=conversationLayout.cardWidth*.7,'conversation title should occupy most of the card width');
 assert.equal(conversationLayout.tabCount,5);
 assert.ok(conversationLayout.tabWidthDelta<=2,'bottom tabs should divide the sidebar width evenly');
 await page.locator('#collapseBtn').click();
 assert.equal(await page.locator('aside').isVisible(),false);
 await page.locator('#menuBtn').click();
 assert.equal(await page.locator('aside').isVisible(),true,'mobile menu must reopen a collapsed sidebar');
 assert.ok(await page.locator('#sidebarTabBar').isVisible());
 await context.close();
});

test('manager progress events render one named card per roster worker',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 await page.evaluate(()=>{
  restoreProgress([
   {type:'agent_start',agent:'McCode',child:'Builder-aaaaaaaaaaaa',roster_bot:'Builder',manager:'Manager'},
   {type:'status',agent:'Builder-aaaaaaaaaaaa',roster_bot:'Builder',message:'Thinking'},
   {type:'tool_start',agent:'Builder-aaaaaaaaaaaa',roster_bot:'Builder',tool:'write_file',id:'call-builder-1',arguments:{path:'output/builder.txt'}},
   {type:'tool_result',agent:'Builder-aaaaaaaaaaaa',roster_bot:'Builder',tool:'write_file',id:'call-builder-1',result:'written'},
   {type:'agent_done',agent:'McCode',child:'Builder-aaaaaaaaaaaa',roster_bot:'Builder',manager:'Manager',state:'completed'},
   {type:'agent_start',agent:'McCode',child:'Researcher-bbbbbbbbbbbb',roster_bot:'Researcher',manager:'Manager'},
   {type:'status',agent:'Researcher-bbbbbbbbbbbb',roster_bot:'Researcher',message:'Thinking'},
   {type:'agent_done',agent:'McCode',child:'Researcher-bbbbbbbbbbbb',roster_bot:'Researcher',manager:'Manager',state:'completed'}
  ]);
 });
 assert.equal(await page.locator('.progress-card').count(),2);
 const names=await page.locator('.progress-card .progress-label').allTextContents();
 assert.deepEqual(names,['Working · Builder','Working · Researcher']);
 assert.deepEqual(await page.locator('.progress-card.complete').count(),2);
 assert.match(await page.locator('.progress-card').first().textContent(),/output\/builder\.txt/);
 assert.match(await page.locator('.progress-card').first().textContent(),/written/);
 await context.close();
});

test('unified tool workspace presents all tools without origin labels',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 try{await page.waitForFunction(()=>window.McLab&&window.McLab.list().length===200,null,{timeout:5000})}catch(error){throw new Error(error.message+String.fromCharCode(10)+'fixture problems:'+String.fromCharCode(10)+page.fixtureProblems.join(String.fromCharCode(10)))}
 const catalog=await page.evaluate(()=>window.McLab.list());
 assert.equal(catalog.length,200);
 assert.equal(new Set(catalog.map(tool=>tool.id)).size,200);
 assert.equal(catalog.filter(tool=>tool.id.startsWith('innovation-')).length,100);
 assert.equal(catalog.filter(tool=>!tool.id.startsWith('innovation-')).length,100);
 assert.equal(catalog.filter(tool=>tool.embedded).length,100);
 for(const tool of catalog){
  assert.ok(tool.title,'every tool needs a title');
  assert.ok(tool.description,'every tool needs a plain-language description');
  assert.ok(tool.suiteTitle,'every tool needs a workspace area');
 }
 await page.locator('#mcWorkbench').click();
 const workspace=page.locator('#toolWorkspace');
 await assertVisibleWorkspaceOpen(workspace);
 assert.equal(await workspace.locator('css=input[type=search]').getAttribute('aria-label'),'Search tools');
 const visibleText=await workspace.evaluate(node=>node.shadowRoot.textContent);
 assert.doesNotMatch(visibleText,/development preview|experimental catalog|100\s*\+\s*100/i);
 assert.match(visibleText,/What would you like to do\?/);
 await workspace.locator('css=input[type=search]').fill('chained evidence');
 await page.waitForTimeout(80);
 const firstResult=workspace.locator('css=.tile').first();
 assert.match(await firstResult.textContent(),/Proof capsules/);
 assert.match(await firstResult.textContent(),/Chained evidence ledger/);
 await page.keyboard.press('Enter');
 assert.match(await workspace.locator('css=article > h2').first().textContent(),/Chained evidence ledger/);
 assert.match(await workspace.locator('css=article').textContent(),/Proof capsules/);
 await context.close();
});

async function assertVisibleWorkspaceOpen(workspace){
 await workspace.locator('css=dialog[open]').waitFor({state:'attached',timeout:3000});
 assert.ok(await workspace.evaluate(node=>node.shadowRoot.querySelector('dialog').open));
}

test('embedded tool deep links expose the exact control in the correct area',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 const problems=[];page.on('pageerror',error=>problems.push(error.message));page.on('console',message=>{if(message.type()==='error')problems.push(message.text())});
 await page.waitForFunction(()=>window.McLab&&window.McLab.list().length===200);
 await page.evaluate(()=>window.McLab.open('innovation-8'));
 const workspace=page.locator('#toolWorkspace');
 await assertVisibleWorkspaceOpen(workspace);
 const frameElement=workspace.locator('css=.innovation-frame');
 await frameElement.waitFor({state:'attached',timeout:3000});
 const src=await frameElement.getAttribute('src');
 assert.match(src,/embedded=1/);
 assert.match(src,/tab=capsules/);
 assert.match(src,/feature=Capsule\+rollback\+plan/);
 assert.match(src,/target=capsuleRollback/);
 const frame=frameElement.contentFrame();
 const target=frame.locator('#capsuleRollback');
 await target.waitFor({state:'attached',timeout:5000});
 assert.equal(await frame.locator('body').evaluate(node=>node.classList.contains('embedded')),true);
 assert.equal(await frame.locator('.hub-guide').first().isHidden(),true);
 await page.waitForTimeout(450);
 assert.equal(await target.evaluate(node=>node.classList.contains('hub-pulse')),true);
 assert.equal(await workspace.evaluate(node=>node.shadowRoot.querySelector('article').scrollTop),0,'embedded deep links must not hide the tool header');
 assert.equal(await frame.locator('body').evaluate(()=>document.activeElement&&document.activeElement.id),'capsuleRollback');
 assert.deepEqual(problems,[]);
 await context.close();
});

test('tool workspace supports keyboard opening, pinning, recent tools, and narrow layouts',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context,{width:430,height:760});
 await page.waitForFunction(()=>window.McLab&&window.McLab.list().length===200);
 await page.keyboard.press('Control+Shift+J');
 const workspace=page.locator('#toolWorkspace');
 await assertVisibleWorkspaceOpen(workspace);
 assert.equal(await workspace.evaluate(node=>node.shadowRoot.activeElement===node.shadowRoot.querySelector('input[type=search]')),true);
 const navBox=await workspace.locator('css=nav').evaluate(node=>({height:node.getBoundingClientRect().height,scrollWidth:node.scrollWidth,clientWidth:node.clientWidth,overflowX:getComputedStyle(node).overflowX}));
 assert.ok(navBox.height<70,'mobile domain navigation should be a compact horizontal strip');
 assert.equal(navBox.overflowX,'auto');
 assert.ok(navBox.scrollWidth>navBox.clientWidth,'all workspace areas should remain reachable by horizontal scrolling');
 await workspace.locator('css=input[type=search]').fill('chat distiller');
 await page.waitForTimeout(80);
 await workspace.locator('css=.tile .star').first().click();
 const pinnedCount=await page.evaluate(()=>JSON.parse(localStorage.getItem('mclab:pins')||'[]').length);
 assert.equal(pinnedCount,1);
 await workspace.locator('css=.tile button').first().click();
 assert.match(await workspace.locator('css=article > h2').first().textContent(),/Chat distiller/);
 await workspace.locator('css=header .brand').click();
 assert.match(await workspace.evaluate(node=>node.shadowRoot.querySelector('article h2')?.textContent||''),/What would you like to do\?/);
 await workspace.locator('css=nav button').nth(1).click();
 assert.match(await workspace.locator('css=.tiles').textContent(),/Chat distiller/);
 await workspace.locator('css=nav button').nth(2).click();
 assert.match(await workspace.locator('css=.tiles').textContent(),/Chat distiller/);
 await page.keyboard.press('Escape');
 assert.equal(await workspace.evaluate(node=>node.shadowRoot.querySelector('dialog').open),false);
 await context.close();
});

test('security review button opens the styled CyberSecurity workbench',async()=>{
 const context=await browser.newContext();
 const page=await openApp(context);
 await page.getByRole('tab',{name:'Tools',exact:true}).click();
 await page.locator('#securityReviewBtn').click();
 const dialog=page.locator('#csCyberSecurityDialog');
 await dialog.waitFor({state:'attached',timeout:3000});
 assert.equal(await dialog.evaluate(node=>node.open),true);
 assert.equal(await page.locator('.cs-workbench').count(),1);
 assert.equal(await page.locator('.cs-workbench [data-tab]').count(),8);
 assert.ok(await page.locator('#csTarget').isVisible());
 assert.ok(await page.locator('#csAuthorized').isVisible());
 const presentation=await page.evaluate(()=>{
  const workbench=document.querySelector('.cs-workbench');
  const card=document.querySelector('.cs-card');
  const dialogNode=document.getElementById('csCyberSecurityDialog');
  const workbenchStyle=getComputedStyle(workbench);
  const cardStyle=getComputedStyle(card);
  return {
   display:workbenchStyle.display,
   color:workbenchStyle.color,
   cardBackground:cardStyle.backgroundImage+cardStyle.backgroundColor,
   dialogWidth:dialogNode.getBoundingClientRect().width,
   bodyScrollHeight:document.querySelector('.cs-body').scrollHeight
  };
 });
 assert.equal(presentation.display,'flex');
 assert.notEqual(presentation.cardBackground,'rgba(0, 0, 0, 0)');
 assert.ok(presentation.dialogWidth>900,'desktop dialog should use the wide workbench layout');
 assert.ok(presentation.bodyScrollHeight>100,'workbench content should render below the tabs');
 await page.locator('[data-tab="network"]').click();
 assert.equal(await page.locator('[data-panel="network"]').isHidden(),false);
 assert.equal(await page.locator('[data-panel="overview"]').isHidden(),true);
 assert.deepEqual(page.fixtureProblems,[]);
 await context.close();
});
