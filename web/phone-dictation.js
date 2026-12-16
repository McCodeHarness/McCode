(()=>{
 let target=null,enabled=false;
 window.mcEnableNativeDictation=()=>{
  if(enabled)return;const mic=document.querySelector('#mic');if(!mic)return;enabled=true;
  mic.title='Dictate using your phone microphone';
  mic.addEventListener('click',event=>{
   event.preventDefault();event.stopImmediatePropagation();
   const prompt=document.querySelector('#prompt');
   target={chatId,start:prompt.selectionStart,end:prompt.selectionEnd};
   window.mcDictationActive=true;mic.classList.add('recording');mic.textContent='Listening…';
   location.href='mccode://dictate';
  },true);
 };
 window.mcReceiveDictation=text=>{
  window.mcDictationActive=false;const mic=document.querySelector('#mic');mic.classList.remove('recording');mic.textContent='♩ Voice';
  if(!text||!target){target=null;return}
  const prompt=document.querySelector('#prompt');
  if(chatId!==target.chatId){
   const key=draftKey(target.chatId),old=localStorage.getItem(key)||'';localStorage.setItem(key,old+(old?' ':'')+text);toast('Dictation saved to the original chat draft');
  }else{
   const start=Math.min(target.start,prompt.value.length),end=Math.min(target.end,prompt.value.length),space=start>0&&!/\s$/.test(prompt.value.slice(0,start))?' ':'';
   prompt.setRangeText(space+text,start,end,'end');prompt.dispatchEvent(new Event('input',{bubbles:true}));prompt.focus();
  }
  target=null;
 };
})();
