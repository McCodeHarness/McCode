"""Coordinate model traffic across chats, subagents, retries and compaction."""
import asyncio
import hashlib
import math
import time
import weakref
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit


def seconds(value, default, minimum=0):
    try:
        value=float(value)
        return max(minimum,min(3600,value)) if math.isfinite(value) else default
    except (TypeError,ValueError):return default


def policy(provider):
    inception=(urlsplit(provider.get('base_url','')).hostname or '').lower()=='api.inceptionlabs.ai'
    return (seconds(provider.get('request_interval_seconds'),10 if inception else 0),
            seconds(provider.get('rate_limit_cooldown_seconds'),60,1))


def _parse_duration_or_epoch(raw):
    text=str(raw or '').strip()
    if not text:return 0
    # Handle Go-style durations like "1m30s", "45s", "2h10m"
    import re
    m=re.fullmatch(r'(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?',text)
    if m and any(m.groups()):
        h,mn,s,ms=(float(x or 0) for x in m.groups())
        return max(0,h*3600+mn*60+s+ms/1000.0)
    try:
        number=float(text)
        if not math.isfinite(number):return 0
        # Epoch timestamp vs relative seconds
        if number>1_700_000_000:
            return max(0,number-time.time())
        return max(0,number)
    except (ValueError,TypeError):
        try:
            dt=datetime.fromisoformat(text.replace('Z','+00:00'))
            return max(0,(dt-datetime.now(timezone.utc)).total_seconds())
        except Exception:
            try:return max(0,(parsedate_to_datetime(text)-datetime.now(timezone.utc)).total_seconds())
            except Exception:return 0


def retry_after(headers):
    for key in ('retry-after','x-ratelimit-reset-requests','x-ratelimit-reset-tokens',
                'x-ratelimit-reset','anthropic-ratelimit-requests-reset','anthropic-ratelimit-tokens-reset'):
        value=headers.get(key)
        if value is not None:
            delay=_parse_duration_or_epoch(value)
            if delay>0:return delay
    return 0


class Gate:
    def __init__(self,clock=None,sleep=None):
        self.lock=asyncio.Lock()
        self.clock=clock or time.monotonic
        self.sleep=sleep or asyncio.sleep
        self.next_start=0
        self.cooldown_until=0
        self.failures=0
        self.serialize=False

    @asynccontextmanager
    async def session(self,interval,notify=None):
        # Requests to the same provider may overlap by default: the exclusive
        # lock that forced long streams to serialize was a guardrail against
        # firing concurrent model requests. Rate-limit cooldowns (see wait/
        # limited below) still apply, and a provider may opt back into
        # serialization with "serialize": true.
        if self.serialize and interval>0:
            if self.lock.locked() and notify:await notify(None,'provider_busy')
            async with self.lock:yield self
        else:yield self

    async def wait(self,interval,notify=None):
        while True:
            delay=max(self.next_start if interval else 0,self.cooldown_until)-self.clock()
            if delay<=0:break
            if notify:await notify(delay,'rate_limit_cooldown' if self.cooldown_until>self.clock() else 'request_interval')
            await self.sleep(delay)
        self.next_start=self.clock()+interval

    def limited(self,headers,cooldown):
        self.failures+=1
        delay=max(retry_after(headers),min(3600,cooldown*2**min(self.failures-1,6)))
        self.cooldown_until=max(self.cooldown_until,self.clock()+delay)
        return delay

    def success(self):self.failures=0


_LOOPS=weakref.WeakKeyDictionary()


def gate_for(provider,model=None):
    # Provider aliases/profiles sharing endpoint and credentials share a budget.
    # Digests stay in memory only; credentials never enter logs or status text.
    identity=provider.get('api_key','')+'\0'+str(sorted(provider.get('headers',{}).items()))
    scope=str(model or '') if provider.get('rate_limit_scope')=='model' else ''
    key=(provider.get('base_url','').rstrip('/').lower(),hashlib.sha256(identity.encode()).digest(),scope)
    gates=_LOOPS.setdefault(asyncio.get_running_loop(),{})
    g=gates.setdefault(key,Gate())
    g.serialize=bool(provider.get('serialize'))
    return g


def profile_cooldown_remaining(cfg,profile_id=None):
    """Return remaining rate-limit cooldown seconds for a profile, or 0 if ready."""
    try:
        from .agent import profile_config
        selected,provider=profile_config(cfg,profile_id)
        g=gate_for(provider,selected.get('model'))
        return max(0.0,g.cooldown_until-g.clock())
    except Exception:
        return 0.0
