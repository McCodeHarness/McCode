(()=>{
 const mode=new URLSearchParams(location.search).get('right');
 if(mode!=='chats')return;
 const summary=document.querySelector('#changeSummary'),events=document.querySelector('#events');
 if(!summary||!events)return;
 summary.replaceChildren();events.replaceChildren();
 const title=document.createElement('div');title.className='right-column-title';title.textContent='Chats';
 const hint=document.createElement('p');hint.className='right-column-hint';hint.textContent='Most recently worked on';
 const tools=document.createElement('div');tools.className='right-column-tools';
 const search=document.createElement('input');search.type='search';search.placeholder='Find a chat';search.setAttribute('aria-label','Find a chat');
 const refresh=document.createElement('button');refresh.type='button';refresh.textContent='↻';refresh.title='Refresh chat list';refresh.setAttribute('aria-label','Refresh chat list');tools.append(search,refresh);
 const list=document.createElement('div');list.className='right-chat-list';events.append(title,hint,tools,list);
 let items=[];
 const render=()=>{list.replaceChildren();const term=search.value.trim().toLocaleLowerCase();const visible=items.filter(x=>((x.title||x.id)+' '+(window.mcChatWorkspaceFor?.(x.id)||'')).toLocaleLowerCase().includes(term));if(!visible.length){const empty=document.createElement('p');empty.className='activity-empty';empty.textContent=term?'No chats match that search.':'No chats yet.';list.append(empty);return}
  for(const item of visible){const button=document.createElement('button');button.type='button';button.className='right-chat-item';button.dataset.chatId=item.id;const name=document.createElement('span');name.className='right-chat-name';name.textContent=item.title||item.id;const when=document.createElement('time');when.className='right-chat-date';when.dateTime=(item.updated||'').replace(' ','T')+'Z';const date=new Date(when.dateTime);when.textContent=Number.isNaN(date.valueOf())?'':new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}).format(date);button.title=(item.title||item.id)+' · '+(when.textContent||'');button.append(name,when);const project=window.mcChatWorkspaceFor?.(item.id);if(project){const scope=document.createElement('span');scope.className='right-chat-project';scope.textContent='Project · '+project.split(/[\\/]+/).filter(Boolean).pop();scope.title='Project folder: '+project;button.append(scope);button.title+=' · '+project}if(item.id===localStorage.getItem('mccode-chat'))button.classList.add('current');button.onclick=()=>localStorage.setItem('mccode-open-chat-request',JSON.stringify({id:item.id,at:Date.now()}));list.append(button)}
 };
 const load=async()=>{refresh.disabled=true;try{const response=await fetch('/api/chats',{headers:{'X-McCode':'1'}});if(!response.ok)throw Error('Could not load chats ('+response.status+').');items=await response.json();render()}catch(e){list.replaceChildren();const error=document.createElement('p');error.className='error';error.textContent=e.message;list.append(error)}finally{refresh.disabled=false}};
 window.addEventListener('storage',event=>{if(event.key==='mccode-chat'||event.key==='mccode-chat-list-updated'||event.key==='mccode-chat-workspaces-v1')load()});
 search.addEventListener('input',render);refresh.addEventListener('click',load);window.addEventListener('focus',load);load();
})();
