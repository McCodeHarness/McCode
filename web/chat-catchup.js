/* Keep reading position while providing an explicit way back to live output. */
(()=>{
 const conversation=document.querySelector('#conversation');if(!conversation)return;
 const button=document.createElement('button');button.type='button';button.id='chatCatchup';button.className='chat-catchup';button.hidden=true;button.setAttribute('aria-label','Jump to the latest conversation activity');
 (conversation.closest('main')||document.body).append(button);let unread=false,pending=false;
 const bottom=()=>conversation.scrollHeight-conversation.scrollTop-conversation.clientHeight<64;
 function update(){pending=false;const rect=conversation.getBoundingClientRect(),atBottom=bottom();if(atBottom||!conversation.querySelector('.message'))unread=false;button.hidden=atBottom||rect.height<60||!conversation.querySelector('.message');button.textContent=unread?'New response below ↓':'Jump to latest ↓';button.classList.toggle('has-unread',unread);button.style.left=(rect.left+rect.width/2)+'px';button.style.top=(rect.bottom-44)+'px';button.style.maxWidth=Math.max(100,rect.width-24)+'px'}
 function schedule(){if(pending)return;pending=true;requestAnimationFrame(update)}
 button.onclick=()=>{conversation.scrollTop=conversation.scrollHeight;unread=false;update()};
 conversation.addEventListener('scroll',schedule,{passive:true});window.addEventListener('resize',schedule);
 new MutationObserver(records=>{if(!bottom()&&typeof busy!=='undefined'&&busy){for(const record of records){const target=record.target.nodeType===1?record.target:record.target.parentElement;if(target?.closest('.message.assistant')||[...record.addedNodes].some(node=>node.nodeType===1&&(node.matches('.message.assistant')||node.querySelector('.message.assistant')))){unread=true;break}}}schedule()}).observe(conversation,{childList:true,subtree:true,characterData:true});
 if(window.ResizeObserver)new ResizeObserver(schedule).observe(conversation);update();
})();
