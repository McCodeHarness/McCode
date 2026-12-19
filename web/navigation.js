(()=>{
 const tools=document.querySelector('#sidebarTools');
 if(!tools||tools.querySelector('.tool-filter'))return;
 const search=document.createElement('input');
 search.className='tool-filter';search.type='search';search.placeholder='Find a tool';
 search.setAttribute('aria-label','Find a tool by name or purpose');
 tools.prepend(search);
 const groups=[
 ['Create and review',{innovations:'Search every creation, proof, planning and release tool.',files:'Find and edit project files.',git:'Review changes before saving them to version control.',history:'Inspect and restore earlier versions.',securityReview:'Check your project for security concerns.'}],
 ['Automate',{schedules:'Choose when a task should run.',skills:'Give models reusable instructions.',memory:'View what the assistant remembers between chats.',activity:'Review recent tasks and their results.'}],
 ['Connect',{devices:'Compare linked McCode installations.',phone:'Connect your phone to this computer.',ssh:'Save a secure connection to another computer.',market:'Find services that give the assistant more tools.',browser:'Browse a site beside your chat.'}],
 ['Manage',{settings:'Choose models and adjust how McCode works.',vault:'Manage saved passwords and connections.',terminal:'Run commands in the project folder.',kill:'Stop development processes. This can interrupt other applications.'}]
 ];
 const headings=groups.map(([name],i)=>{
   const h=document.createElement('div');h.className='tool-section';h.textContent=name;h.style.order=String(i*100);tools.append(h);return h;
 });
 function filter(){
  const query=search.value.trim().toLowerCase(),shown=new Set();
  for(const b of tools.querySelectorAll(':scope>button')){
   const key=b.id.replace(/Btn$/,'');
   let i=groups.findIndex(([,m])=>Object.hasOwn(m,key));
   if(i<0)i=groups.length-1;
   const text=groups[i][1][key]||b.title||b.textContent.trim();
   if(!b.title)b.title=text;
   const match=(groups[i][0]+' '+text+' '+b.textContent).toLowerCase().includes(query);
   b.classList.toggle('tool-filtered',!match);
   b.style.order=String(i*100+2+Object.keys(groups[i][1]).indexOf(key));
   if(match)shown.add(i);
  }
  headings.forEach((h,i)=>h.hidden=!shown.has(i));
 }
 search.addEventListener('input',filter);filter();
 new MutationObserver(filter).observe(tools,{childList:true});
})();
