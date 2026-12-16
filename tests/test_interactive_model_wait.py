import asyncio

import httpx
import pytest

from mccode import agent, model_pacing, store


def configured(tmp_path, **extra):
    return store.DEFAULT|{
        'workspace':str(tmp_path), 'providers':[{'id':'test','base_url':'http://model.test/v1','api_key':'key',
                                                  'rate_limit_cooldown_seconds':60}],
        'profiles':[{'id':'main','provider':'test','model':'model','stream':False}],
        'default_profile':'main', **extra,
    }


class Clock:
    def __init__(self):
        self.now=0;self.sleeps=[]
    def __call__(self): return self.now
    async def sleep(self, seconds):
        self.sleeps.append(seconds);self.now+=seconds


def test_interactive_wait_budget_yields_before_cooldown_sleep(tmp_path, monkeypatch):
    clock=Clock();gate=model_pacing.Gate(clock=clock,sleep=clock.sleep);gate.cooldown_until=60
    monkeypatch.setattr(model_pacing,'gate_for',lambda provider,model=None:gate)
    real_client=httpx.AsyncClient
    monkeypatch.setattr(agent.httpx,'AsyncClient',lambda **kwargs:real_client(
        transport=httpx.MockTransport(lambda request: pytest.fail('request must not start after wait budget')), **kwargs))
    async def work():
        with pytest.raises(RuntimeError,match='60 second cooldown'):
            await agent.completion(configured(tmp_path,_model_wait_budget=5),'main',
                                   [{'role':'user','content':'short judge'}])
    asyncio.run(work())
    assert clock.sleeps==[]


def test_interactive_single_attempt_does_not_retry_429(tmp_path, monkeypatch):
    requests=[];real_client=httpx.AsyncClient
    def respond(request):
        requests.append(request)
        return httpx.Response(429,headers={'retry-after':'60'},text='slow down')
    monkeypatch.setattr(agent.httpx,'AsyncClient',lambda **kwargs:real_client(
        transport=httpx.MockTransport(respond),**kwargs))
    async def work():
        with pytest.raises(RuntimeError,match='Model API 429'):
            await agent.completion(configured(tmp_path,_model_attempts=1),'main',
                                   [{'role':'user','content':'one try'}])
    asyncio.run(work())
    assert len(requests)==1
