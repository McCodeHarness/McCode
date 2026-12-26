(() => {
  const header=document.querySelector('main>header');
  if(!header || document.getElementById('companionHeaderStyle'))return;
  const style=document.createElement('style');style.id='companionHeaderStyle';
  style.textContent=`
    html body main>header{display:flex!important;flex-wrap:wrap;align-items:center!important;gap:8px!important;padding:8px 10px!important;min-height:0;background:#211725;border-bottom:1px solid #503454}
    main>header>div:has(.eyebrow){display:none!important}
    #menuBtn{display:block!important;flex:0 0 36px;padding:7px!important;min-height:36px}
    .companion-brand{display:flex;align-items:center;gap:6px;font-weight:600;font-size:14px;white-space:nowrap;color:#f4edf5}
    .companion-brand img{width:24px;height:24px}
    html body main>header .header-right{display:contents!important}
    html body main>header .profile-row{flex:1;min-width:100px;justify-content:flex-end;gap:6px}
    html body main>header #profile{width:100%;max-width:230px!important;min-width:0;font-size:12px;padding:8px 6px;background:#302035;border-color:#503454}
    .companion-more{position:relative}.companion-more summary{list-style:none;font-size:22px;line-height:32px;width:32px;text-align:center;cursor:pointer;color:#edb7e8}
    .companion-more details,.companion-more{margin:0}.companion-more summary::-webkit-details-marker{display:none}
    .companion-more-menu{position:absolute;right:0;top:38px;z-index:40;background:#302035;border:1px solid #664268;border-radius:8px;padding:5px;min-width:160px;box-shadow:0 6px 18px #0008}
    .companion-more-menu button{display:block;width:100%;text-align:left;white-space:nowrap;padding:10px}
    .companion-chips{display:flex;align-items:center;gap:6px;flex:0 0 100%;overflow-x:auto;scrollbar-width:none;padding:2px 0}
    .companion-chips::-webkit-scrollbar{display:none}
    .companion-chips>button{flex-shrink:0;font-size:11px;padding:7px 10px;border:1px solid #503454;background:#302035;border-radius:5px;color:#f4edf5;white-space:nowrap}
    .companion-chips>button:first-child{background:#8a2580;border-color:#a6409b}
    .companion-chips .head-right-row{display:flex;flex-shrink:0;align-items:center;gap:8px;margin-left:auto;padding-left:6px}
    .companion-chips .head-check{font-size:10px;white-space:nowrap;margin:0;color:#c9b9cf}
    .companion-chips .badge{font-size:8px;white-space:nowrap;color:#edb7e8;background:#352037;border-color:#644063}
    @media(max-width:380px){.companion-brand span{display:none}}
  `;
  document.head.append(style);
  const prefix=window.MCCODE_PHONE_PREFIX||'';
  const brand=document.createElement('div');brand.className='companion-brand';
  const icon=document.createElement('img');icon.src=prefix+'/static/mccode.svg';icon.alt='';
  const name=document.createElement('span');name.textContent='McCode²';brand.append(icon,name);
  const menu=document.getElementById('menuBtn');menu.after(brand);
  const more=document.createElement('details');more.className='companion-more';
  const summary=document.createElement('summary');summary.textContent='⋮';summary.setAttribute('aria-label','App options');more.append(summary);
  const options=document.createElement('div');options.className='companion-more-menu';more.append(options);
  for(const [label,action] of [['Refresh','refresh'],['Change server','server']]){
    const button=document.createElement('button');button.type='button';button.textContent=label;
    button.onclick=()=>{more.open=false;location.href='mccode://'+action};options.append(button);
  }
  header.append(more);
  const chips=document.createElement('nav');chips.className='companion-chips';chips.setAttribute('aria-label','Workspace tools');
  const closeNavigation=()=>document.querySelector('aside')?.classList.remove('open');
  const actions=[
    ['Workspace',()=>{document.querySelectorAll('dialog[open]').forEach(d=>d.close());closeNavigation()}],
    ['Browser',()=>document.getElementById('browserBtn')?.click()],
    ['New browser tab',()=>typeof openBrowser==='function'&&openBrowser(undefined,true)],
    ['Vault',()=>document.getElementById('vaultBtn')?.click()],
    ['MCP marketplaces',()=>document.getElementById('marketBtn')?.click()]
  ];
  for(const [label,action]of actions){const button=document.createElement('button');button.type='button';button.textContent=label;button.onclick=()=>{closeNavigation();action()};chips.append(button)}
  const status=header.querySelector('.head-right-row');if(status)chips.append(status);
  header.append(chips);
})();
