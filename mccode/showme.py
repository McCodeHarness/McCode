"""Show Me: a disposable browser for demonstrating a local development site.
Only explicit interactions inside the preview are recorded. No desktop, saved
profile, background input listener or access to an existing user's browser.
"""
import asyncio
import base64
import time
import uuid
from urllib.parse import urlsplit
from fastapi import APIRouter, HTTPException, Request

router=APIRouter(prefix='/api/show-me')
DEMO='http://show-me.invalid/'
SAMPLE="""<!doctype html><meta charset=utf-8><style>
body{background:#17152b;color:#faf8ff;font:22px system-ui;margin:8%;max-width:740px}
article{padding:38px;background:#28223d;border-radius:22px}b{color:#edb9ff}button,input{border-radius:10px;padding:14px 22px;font:inherit;border:0;margin:10px 6px}
button{background:#bde9b6;color:#172717;cursor:pointer}p{color:#bfb3d5}
</style><b>CREW / 01</b><h1>Plan the next release</h1><article>
<p>Invite a teammate to this workspace.</p>
<button id="invite" onclick="this.hidden=true;document.querySelector('section').hidden=false">Add teammate</button>
<section hidden><input id="alias" aria-label="Demo name" placeholder="Demo name"><button id="confirm" onclick="this.parentNode.hidden=true;document.querySelector('h2').hidden=false">Send invite</button></section>
<h2 hidden>Invite sent ✓</h2></article>"""
_sessions={}
_lock=asyncio.Lock()


def origin(raw):
    if raw==DEMO:
        return DEMO[:-1]
    p=urlsplit(raw)
    if (p.scheme not in ('http','https') or p.hostname not in ('localhost','127.0.0.1')
            or p.username is not None or p.password is not None or not p.port
            or p.port in (5123,9223) or '\\' in raw or p.query or p.fragment):
        raise ValueError('Choose a loopback development URL with an explicit port and no credentials, query or fragment.')
    return f'{p.scheme}://{p.hostname}:{p.port}'


INSPECT=r"""([x,y])=>{
 const e=document.elementFromPoint(x*innerWidth,y*innerHeight);
 const t=e?.closest('button,a,input,textarea,select,[role=button],[data-testid]')||e;
 if(!t||t.closest('iframe,[contenteditable=true],input[type=password],input[type=file],[autocomplete*=password],[autocomplete*=cc-],[autocomplete=one-time-code]'))return null;
 const tag=t.localName, parts=[];
 let selector='';
 for(let p=t;p&&parts.length<10;p=p.parentElement){
   let part=p.localName;
   if(p.id&&/^[A-Za-z][\w-]{0,60}$/.test(p.id)){parts.unshift('#'+CSS.escape(p.id));break}
   if(p.parentElement)part+=':nth-child('+([...p.parentElement.children].indexOf(p)+1)+')';
   parts.unshift(part)
 }
 selector=parts.join(' > ');
 if(t.dataset.testid&&/^[\w-]{1,80}$/.test(t.dataset.testid))selector='[data-testid="'+t.dataset.testid+'"]';
 const r=t.getBoundingClientRect();
 return {selector,label:(t.getAttribute('aria-label')||t.getAttribute('placeholder')||t.innerText||tag).slice(0,100),
  kind:tag==='select'?'select':tag==='input'&&['checkbox','radio'].includes(t.type)?'check':
  tag==='textarea'||tag==='input'&&!['button','submit','reset'].includes(t.type)?'fill':'click',
  bounds:[r.x/innerWidth,r.y/innerHeight,r.width/innerWidth,r.height/innerHeight],
  options:tag==='select'?[...t.options].slice(0,80).map(o=>o.label):[]}
}"""


class Preview:
    def __init__(self):
        self.id=uuid.uuid4().hex
        self.last=time.monotonic()
        self.pw=self.browser=self.page=None
        self.seq=0

    async def close(self):
        if self.browser:
            try:await self.browser.close()
            finally:self.browser=None
        if self.pw:
            await self.pw.stop()
            self.pw=None

    async def open(self,url,width):
        from playwright.async_api import async_playwright
        self.base=origin(url)
        self.pw=await async_playwright().start()
        for channel in ('msedge','chrome',None):
            try:
                self.browser=await self.pw.chromium.launch(channel=channel,headless=True,chromium_sandbox=True)
                break
            except Exception:
                continue
        if not self.browser:
            from .runtime_setup import preview_browser
            try:
                await asyncio.to_thread(preview_browser)
                self.browser=await self.pw.chromium.launch(headless=True,chromium_sandbox=True)
            except Exception as exc:
                await self.close()
                raise ValueError('Could not prepare the preview browser. Check connectivity and disk space or install Edge or Chrome.') from exc
        context=await self.browser.new_context(viewport={'width':width,'height':760},
            service_workers='block',accept_downloads=False)
        async def guard(route):
            p=urlsplit(route.request.url)
            if f'{p.scheme}://{p.netloc}'!=self.base:
                return await route.abort()
            if url==DEMO:
                return await route.fulfill(content_type='text/html; charset=utf-8',body=SAMPLE)
            await route.continue_()
        await context.route('**/*',guard)
        if hasattr(context,'route_web_socket'):
            await context.route_web_socket('**/*',lambda ws:ws.close())
        self.page=await context.new_page()
        self.page.set_default_timeout(4000)
        context.on('page',lambda tab:asyncio.create_task(tab.close()))
        await self.page.goto(url,wait_until='domcontentloaded',timeout=12000)
        self.started=time.monotonic()
        return await self.screen()

    async def screen(self):
        await asyncio.sleep(.25)
        if not self.page.url.startswith(self.base+'/'):
            raise ValueError('Preview left the development origin. Close the session.')
        mask=self.page.locator('input,textarea,[contenteditable=true],iframe,[data-private],[data-sensitive]')
        data=await self.page.screenshot(type='jpeg',quality=78,animations='disabled',mask=[mask],mask_color='#685975')
        self.seq+=1
        return dict(id=self.id,seq=self.seq,path=urlsplit(self.page.url).path,
                    frame='data:image/jpeg;base64,'+base64.b64encode(data).decode(),
                    time=int((time.monotonic()-self.started)*1000))

    async def act(self,a):
        if a.get('seq')!=self.seq:
            raise ValueError('Preview changed. Refresh before continuing.')
        self.last=time.monotonic()
        action=a['action']
        if action=='screen':
            return await self.screen()
        if action=='resize':
            await self.page.set_viewport_size({'width':width_of(a),'height':760})
            return await self.screen()
        if action=='inspect':
            x,y=a.get('x'),a.get('y')
            if not all(isinstance(v,(float,int)) and 0<=v<1 for v in (x,y)):
                raise ValueError('Click inside the preview.')
            target=await self.page.evaluate(INSPECT,[x,y])
            if not target:
                raise ValueError('Choose a visible control outside private fields and frames.')
            return target
        if action=='assert':
            expected=a.get('expected')
            if not isinstance(expected,str) or not 1<=len(expected)<=200:
                raise ValueError('Enter a visible phrase.')
            await self.page.get_by_text(expected,exact=False).first.wait_for(state='visible',timeout=3500)
        elif action=='scroll':
            await self.page.mouse.wheel(0,520 if a.get('value')=='down' else -520)
            await asyncio.sleep(.3)
        elif action=='navigate':
            p=a.get('path','')
            if not p.startswith('/') or p.startswith('//') or any(c in p for c in '\\?#'):
                raise ValueError('Use a relative path on this site.')
            await self.page.goto(self.base+p,wait_until='domcontentloaded')
        elif action in ('click','fill','select','check'):
            selector=a.get('selector')
            if not isinstance(selector,str) or not 1<=len(selector)<=512 or '>>' in selector:
                raise ValueError('Choose one CSS target.')
            target=self.page.locator('css='+selector)
            if await target.count()!=1:
                raise ValueError('Target missing or ambiguous. Rebind it in the preview.')
            if await target.evaluate("""e=>!!e.closest('iframe,input[type=password],input[type=file],[autocomplete*=password],[autocomplete*=cc-],[autocomplete=one-time-code],[contenteditable=true]')"""):
                raise ValueError('Private controls cannot be recorded.')
            value=a.get('value','')
            if not isinstance(value,str) or len(value)>2000:
                raise ValueError('Use short synthetic input values.')
            if action=='click':
                await target.click()
            elif action=='fill':
                await target.fill(value)
            elif action=='select':
                await target.select_option(label=value)
            else:
                await target.set_checked(value!='false')
        else:
            raise ValueError('Unknown preview action.')
        return await self.screen()


def width_of(a):
    w=a.get('width',1080)
    if type(w)!=int or not 320<=w<=1600:
        raise ValueError('Use a viewport width of 320–1600.')
    return w


async def expire(key):
    while key in _sessions:
        await asyncio.sleep(30)
        async with _lock:
            session=_sessions.get(key)
            if session and time.monotonic()-session.last>=600:
                await _sessions.pop(key).close()


async def shutdown():
    for key in list(_sessions):
        await _sessions.pop(key).close()


@router.post('')
async def interact(request:Request):
    a=await request.json()
    if not isinstance(a,dict) or not isinstance(a.get('action'),str):
        raise HTTPException(400,'Invalid interaction.')
    async with _lock:
        try:
            if a['action']=='open':
                if len(_sessions)>=3:
                    raise ValueError('Close an existing preview before starting another.')
                session=Preview()
                try:
                    frame=await session.open(a.get('url') or DEMO,width_of(a))
                except BaseException:
                    await session.close()
                    raise
                _sessions[session.id]=session
                asyncio.create_task(expire(session.id))
                return frame
            sid=a.get('id')
            if not isinstance(sid,str) or sid not in _sessions:
                raise ValueError('Preview expired. Open a new take.')
            if a['action']=='close':
                await _sessions.pop(sid).close()
                return {'closed':True}
            return await _sessions[sid].act(a)
        except (TypeError,ValueError) as e:
            raise HTTPException(400,str(e)) from e
        except Exception as e:
            raise HTTPException(400,'Preview could not complete this action. Verify the local server, target and expected state, then refresh.') from e

