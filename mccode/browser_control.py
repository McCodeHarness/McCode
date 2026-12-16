import asyncio
from . import desktop_state,vault

class EmbeddedBrowser:
    def __init__(self):self.pw=None;self.browser=None

    async def page(self,target=None):
        if not desktop_state.available():raise RuntimeError('Launch McCode from its desktop shortcut to use its in-app Chromium browser.')
        if self.pw is None:
            from playwright.async_api import async_playwright
            self.pw=await async_playwright().start()
        # Qt owns profiles/downloads; Chromium's Browser.setDownloadBehavior
        # context management is unsupported by Qt WebEngine.
        if self.browser is None or not self.browser.is_connected():self.browser=await self.pw.chromium.connect_over_cdp('http://127.0.0.1:9223',no_defaults=True,timeout=15000)
        wanted=target or desktop_state.STATE['active_target']
        for context in self.browser.contexts:
            for page in context.pages:
                session=await context.new_cdp_session(page)
                try:info=await session.send('Target.getTargetInfo')
                finally:await session.detach()
                if info['targetInfo']['targetId']==wanted:return page
        raise RuntimeError('Browser tab is opening. Retry shortly.')

    async def act(self,a):
        act=a['action']
        if act=='tabs':
            if not desktop_state.available():
                raise RuntimeError('Open McCode desktop to use its Chromium Browser.')
            return desktop_state.STATE['tabs']
        if act in ('navigate','new_tab') and a.get('url'):
            from urllib.parse import urlsplit, unquote
            host = urlsplit(a['url'].replace(chr(92),'/')).hostname or ''
            if unquote(host).casefold().rstrip('.').endswith('.onion'):
                raise ValueError('Use tor_browser(action="open_url") for .onion URLs. No Chromium navigation occurred.')
        if act in ('new_tab','switch_tab','close_tab'):
            result=await desktop_state.command(act,**{k:v for k,v in a.items() if k!='action'})
            if act=='switch_tab' and result.get('target') != a['target']:
                raise ValueError('That Chromium tab is no longer available. Refresh browser tabs.')
            await asyncio.sleep(.2)
            p=await self.page(result.get('target'))
        else:
            result=await desktop_state.command('show')
            p=await self.page(result.get('target'))
        if act=='navigate':await p.goto(a['url'],wait_until='domcontentloaded',timeout=60000)
        elif act=='click':await p.locator(a['selector']).click()
        elif act=='fill':await p.locator(a['selector']).fill(a['text'])
        elif act=='press':await p.locator(a.get('selector','body')).press(a['text'])
        elif act=='evaluate':return await p.evaluate(a['script'])
        elif act=='screenshot':
            import base64
            return {'image_url':'data:image/png;base64,'+base64.b64encode(await p.screenshot()).decode()}
        elif act not in ('snapshot','new_tab','switch_tab','close_tab'):raise ValueError('Unknown browser action')
        return {'url':p.url,'title':await p.title(),'content':(await p.locator('body').aria_snapshot())[:50000]}

    async def autofill(self,id,selectors=None):
        item=vault.get(id)
        if item['kind'] not in ('password','address','card'):raise ValueError('This vault item cannot be autofilled.')
        if not item:raise ValueError('Vault item not found')
        p=await self.page();expected=vault.origin(p.url)
        if item['kind']=='password' and vault.origin(item['url'])!=expected:raise ValueError('Saved login does not match this website origin. Open its saved website before autofilling.')
        values={}
        if item['kind']=='password':
            values={'username':item.get('username',''),'password':item['password']}
            defaults={'username':'input[autocomplete="username"],input[type="email"],input[name*="user" i],input[name*="email" i]','password':'input[type="password"]'}
        elif item['kind']=='address':
            mapping={'name':'name','given_name':'given-name','family_name':'family-name','email':'email','phone':'tel','organization':'organization','line1':'address-line1','line2':'address-line2','city':'address-level2','state':'address-level1','postal_code':'postal-code','country':'country'}
            values={k:item.get(k,'') for k in mapping};defaults={k:f'[autocomplete="{v}"]' for k,v in mapping.items()}
        else:
            mapping={'name':'cc-name','number':'cc-number','exp_month':'cc-exp-month','exp_year':'cc-exp-year'}
            values={k:item.get(k,'') for k in mapping};defaults={k:f'[autocomplete="{v}"]' for k,v in mapping.items()}
            values['expiry']=item['exp_month'].zfill(2)+'/'+item['exp_year'][-2:];defaults['expiry']='[autocomplete="cc-exp"]'
        chosen=defaults|(selectors or {})
        # Each frame verifies its current origin in the same JS turn as the fill.
        filled=[]
        script='''({expected,values,selectors})=>{if(location.origin!==expected)throw Error('Origin changed before autofill');const filled=[];for(const [key,value]of Object.entries(values)){if(!value||!selectors[key])continue;const el=[...document.querySelectorAll(selectors[key])].find(e=>e.getClientRects().length&&!e.disabled);if(!el)continue;const prototype=el.tagName==='SELECT'?HTMLSelectElement.prototype:el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;const setter=Object.getOwnPropertyDescriptor(prototype,'value').set;setter.call(el,value);el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));el.dataset.mccodePrivate='true';filled.push(key)}return filled}'''
        for frame in p.frames:
            try:
                if vault.origin(frame.url)!=expected:continue
            except ValueError:continue
            filled+=await frame.evaluate(script,{'expected':expected,'values':values,'selectors':chosen})
        return {'filled':sorted(set(filled)),'kind':item['kind'],'label':item['label'],'site':expected}

    async def close(self):
        # Disconnect our automation client without closing the user's tabs/window.
        if self.pw:await self.pw.stop()
        self.browser=self.pw=None
