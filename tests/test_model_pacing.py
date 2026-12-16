import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from mccode import agent, model_pacing, store


def configured(tmp_path, *, interval=0, cooldown=2, stream=False):
    return store.DEFAULT | {
        'workspace': str(tmp_path),
        'providers': [
            {'id': 'one', 'base_url': 'http://model.test/v1/', 'api_key': 'shared',
             'request_interval_seconds': interval, 'rate_limit_cooldown_seconds': cooldown},
            {'id': 'alias', 'base_url': 'http://model.test/v1', 'api_key': 'shared',
             'request_interval_seconds': interval, 'rate_limit_cooldown_seconds': cooldown},
            {'id': 'other', 'base_url': 'http://model.test/v1', 'api_key': 'different',
             'request_interval_seconds': interval, 'rate_limit_cooldown_seconds': cooldown},
        ],
        'profiles': [
            {'id': 'main', 'provider': 'one', 'model': 'main', 'stream': stream},
            {'id': 'alias-profile', 'provider': 'alias', 'model': 'alias', 'stream': stream},
            {'id': 'other-profile', 'provider': 'other', 'model': 'other', 'stream': stream},
        ],
        'default_profile': 'main',
    }


class FakeClock:
    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def test_shared_aliases_share_gate_but_distinct_credentials_do_not():
    async def work():
        providers = configured(None)['providers']
        assert model_pacing.gate_for(providers[0]) is model_pacing.gate_for(providers[1])
        assert model_pacing.gate_for(providers[0]) is not model_pacing.gate_for(providers[2])
    asyncio.run(work())


def test_gateway_can_isolate_model_cooldowns_without_splitting_same_model_aliases():
    async def work():
        provider=configured(None)['providers'][0]
        # Ordinary upstream accounts retain their shared request/token budget.
        assert model_pacing.gate_for(provider,'a') is model_pacing.gate_for(provider,'b')
        gateway=provider|{'rate_limit_scope':'model'}
        first=model_pacing.gate_for(gateway,'a')
        second=model_pacing.gate_for(gateway,'b')
        assert first is model_pacing.gate_for(gateway,'a')
        assert first is not second
        first.limited({'retry-after':'180'},5)
        assert first.cooldown_until>first.clock()
        assert second.cooldown_until==0
    asyncio.run(work())


def test_retry_after_accepts_numeric_and_http_date_and_progressive_cooldown():
    assert model_pacing.retry_after({'retry-after': '2.5'}) == 2.5
    future = (datetime.now(timezone.utc) + timedelta(seconds=5)).strftime('%a, %d %b %Y %H:%M:%S GMT')
    assert 2 <= model_pacing.retry_after({'retry-after': future}) <= 5

    clock = FakeClock()
    gate = model_pacing.Gate(clock=clock, sleep=clock.sleep)
    assert gate.limited({'retry-after': '9'}, 2) == 9
    assert gate.limited({}, 2) == 4
    assert gate.limited({}, 2) == 8
    # A last-attempt 429 still extends the shared gate for the next caller.
    assert gate.cooldown_until == 109


def test_cancelling_serialized_session_releases_provider_lock():
    async def work():
        gate = model_pacing.Gate()
        gate.serialize = True
        entered = asyncio.Event()
        release = asyncio.Event()

        async def holder():
            async with gate.session(.01):
                entered.set()
                await release.wait()

        first = asyncio.create_task(holder())
        await entered.wait()
        waiting = asyncio.create_task(gate.session(.01).__aenter__())
        await asyncio.sleep(0)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        release.set()
        await first
        async with gate.session(.01):
            pass

    asyncio.run(work())


def test_concurrent_completions_are_spaced_for_shared_profile_alias(tmp_path, monkeypatch):
    real_client = httpx.AsyncClient
    starts = []

    def respond(request):
        starts.append(asyncio.get_running_loop().time())
        return httpx.Response(200, json={'choices': [{'message': {'role': 'assistant', 'content': 'ok'}}]})

    monkeypatch.setattr(agent.httpx, 'AsyncClient', lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw))

    async def work():
        cfg = configured(tmp_path, interval=.025)
        await asyncio.gather(
            agent.completion(cfg, 'main', [{'role': 'user', 'content': 'one'}]),
            agent.completion(cfg, 'alias-profile', [{'role': 'user', 'content': 'two'}]),
        )

    asyncio.run(work())
    assert len(starts) == 2
    assert starts[1] - starts[0] >= .018


@pytest.mark.parametrize('stream', [False, True])
def test_429_retries_honor_shared_retry_after_for_streaming_and_nonstreaming(tmp_path, monkeypatch, stream):
    real_client = httpx.AsyncClient
    clock = FakeClock()
    gate = model_pacing.Gate(clock=clock, sleep=clock.sleep)
    requests = []

    def respond(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(429, headers={'retry-after': '7'}, text='slow down')
        if stream:
            return httpx.Response(200, headers={'content-type': 'text/event-stream'}, text='data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')
        return httpx.Response(200, json={'choices': [{'message': {'role': 'assistant', 'content': 'ok'}}]})

    monkeypatch.setattr(agent.httpx, 'AsyncClient', lambda **kw: real_client(transport=httpx.MockTransport(respond), **kw))
    monkeypatch.setattr(model_pacing, 'gate_for', lambda provider, model=None: gate)
    monkeypatch.setattr(agent.asyncio, 'sleep', clock.sleep)

    async def work():
        callback = (lambda text: asyncio.sleep(0)) if stream else None
        message, _ = await agent.completion(configured(tmp_path, stream=stream), 'main', [{'role': 'user', 'content': 'test'}], on_delta=callback)
        assert message['content'] == 'ok'

    asyncio.run(work())
    assert len(requests) == 2
    # Retry backoff advances one second, then the shared cooldown supplies the remaining six.
    assert clock.sleeps[:2] == [1, 6]
