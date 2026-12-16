/* Let the conversation and composer take the full desktop when the user wants focus. */
(()=>{
 const button=document.querySelector('#focusModeBtn');
 if(!button)return;
 const storageKey='mccode-focus-mode-v1';
 function render(){
  const active=document.body.classList.contains('focus-mode');
  button.innerHTML=active?'⛶ <span>Exit focus</span>':'⛶ <span>Focus</span>';
  button.setAttribute('aria-pressed',String(active));
  button.setAttribute('aria-label',active?'Exit focus layout':'Enter focus layout');
  button.title=active?'Show navigation and activity panels (Alt+Shift+F)':'Hide side panels and focus on your work (Alt+Shift+F)';
 }
 function set(active){
  document.body.classList.toggle('focus-mode',active);
  try{localStorage.setItem(storageKey,active?'1':'0')}catch{}
  render();
 }
 window.mcToggleFocusMode=()=>set(!document.body.classList.contains('focus-mode'));
 button.addEventListener('click',window.mcToggleFocusMode);
 document.addEventListener('keydown',event=>{
  const target=event.target;
  const typing=target?.matches?.('input,textarea,select,[contenteditable="true"]');
  if(event.altKey&&event.shiftKey&&!event.ctrlKey&&event.key.toLowerCase()==='f'&&!typing){event.preventDefault();window.mcToggleFocusMode()}
 });
 let saved=false;try{saved=localStorage.getItem(storageKey)==='1'}catch{}
 set(saved);
})();
