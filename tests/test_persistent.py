import asyncio
import json
from contextlib import suppress

import pytest

try:
    import mccode.persistent as persistent
    from mccode.persistent import PROMPT, TOOL, checkpoint, rest
except ModuleNotFoundError:
    import persistent
    from persistent import PROMPT, TOOL, checkpoint, rest


class Events:
    def __init__(self):
        self.items = []

    async def __call__(self, name, **payload):
        self.items.append((name, payload))


class FastClock:
    def __init__(self, start=1000.0):
        self.now = start

    def time(self):
        return self.now

    async def wait(self, control, timeout):
        self.now += timeout
        return False


class FakeSteering:
    def __init__(self):
        self.changed = asyncio.Event()
        self.resume = asyncio.Event()
        self.resume.set()
        self.goal_paused = False
        self.steering = False
        self.pending_checks = 0

    def pending(self):
        self.pending_checks += 1
        return self.steering

    def signal(self):
        self.changed.set()

    def pause(self):
        self.goal_paused = True
        self.resume.clear()

    def unpause(self):
        self.goal_paused = False
        self.resume.set()


def event_names(events):
    return [name for name, _payload in events.items]


def patch_fast_clock(monkeypatch):
    clock = FastClock()
    monkeypatch.setattr(persistent, "_now", clock.time)
    monkeypatch.setattr(persistent, "_wait_for_change", clock.wait)
    return clock


def test_tool_schema_and_prompt():
    assert TOOL["type"] == "function"
    function = TOOL["function"]
    assert function["name"] == "persistent_rest"

    schema = function["parameters"]
    assert schema["type"] == "object"
    assert schema["required"] == ["seconds", "reason"]
    assert schema["additionalProperties"] is False

    seconds = schema["properties"]["seconds"]
    assert seconds["type"] == "integer"
    assert seconds["minimum"] == 5
    assert seconds["maximum"] == 86400
    assert schema["properties"]["reason"]["type"] == "string"

    prompt = PROMPT.lower()
    assert "goal_done" in prompt
    assert "verified" in prompt
    assert "persistent_rest" in prompt
    assert "scope" in prompt
    assert "busy" in prompt
    assert "stop" in prompt
    assert "permission" in prompt


def test_invalid_arguments_return_json_errors_without_events():
    max_reason_length = TOOL["function"]["parameters"]["properties"]["reason"]["maxLength"]
    invalid = [
        None,
        [],
        {},
        {"seconds": 5},
        {"reason": "ready"},
        {"seconds": 4, "reason": "too short"},
        {"seconds": 86401, "reason": "too long"},
        {"seconds": 5.0, "reason": "not an integer"},
        {"seconds": True, "reason": "not an integer"},
        {"seconds": 5, "reason": ""},
        {"seconds": 5, "reason": "x" * (max_reason_length + 1)},
        {"seconds": 5, "reason": "ready", "extra": True},
    ]

    async def run():
        events = Events()
        for args in invalid:
            result = await rest(args, None, events)
            assert isinstance(result, dict)
            assert result["ok"] is False
            assert isinstance(result["error"], str)
            assert json.dumps(result)
        assert events.items == []

    asyncio.run(run())


def test_rest_completion_emits_events_and_returns_json(monkeypatch):
    patch_fast_clock(monkeypatch)

    async def run():
        events = Events()
        result = await asyncio.wait_for(
            rest({"seconds": 5, "reason": "database migration"}, None, events),
            0.5,
        )

        assert result["ok"] is True
        assert result["completed"] is True
        assert result["interrupted"] is False
        assert result["seconds"] == 5
        assert result["reason"] == "database migration"
        assert result["until"] == 1005
        assert json.dumps(result)

        assert event_names(events) == ["status", "persistent_rest", "persistent_awake"]
        assert "database migration" in events.items[0][1]["message"]
        assert events.items[1][1] == {
            "seconds": 5,
            "reason": "database migration",
            "until": 1005,
        }

    asyncio.run(run())


def test_pending_steering_wakes_without_consuming_it():
    async def run():
        control = FakeSteering()
        control.steering = True
        control.signal()
        events = Events()

        result = await asyncio.wait_for(
            rest({"seconds": 5, "reason": "watch deployment"}, control, events),
            0.5,
        )

        assert result["ok"] is True
        assert result["completed"] is False
        assert result["interrupted"] is True
        assert control.pending_checks > 0
        assert control.changed.is_set()
        assert event_names(events) == ["status", "persistent_rest", "persistent_awake"]

    asyncio.run(run())


def test_normal_signal_without_steering_does_not_wake(monkeypatch):
    clock = FastClock()
    monkeypatch.setattr(persistent, "_now", clock.time)
    calls = 0

    async def wait(control, timeout):
        nonlocal calls
        calls += 1
        if calls == 1:
            control.signal()
            return True
        clock.now += timeout
        return False

    monkeypatch.setattr(persistent, "_wait_for_change", wait)

    async def run():
        control = FakeSteering()
        control.signal()
        events = Events()

        result = await asyncio.wait_for(
            rest({"seconds": 5, "reason": "watch deployment"}, control, events),
            0.5,
        )

        assert result["completed"] is True
        assert result["interrupted"] is False
        assert calls == 2
        assert not control.changed.is_set()

    asyncio.run(run())


def test_pause_blocks_wake_until_resume(monkeypatch):
    patch_fast_clock(monkeypatch)

    async def run():
        control = FakeSteering()
        control.pause()
        events = Events()
        task = asyncio.create_task(
            rest({"seconds": 5, "reason": "watch deployment"}, control, events)
        )

        for _ in range(20):
            if "goal_paused" in event_names(events):
                break
            await asyncio.sleep(0.005)
        else:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            pytest.fail("rest did not emit goal_paused")

        await asyncio.sleep(0)
        assert not task.done()

        control.unpause()
        result = await asyncio.wait_for(task, 0.5)
        assert result["completed"] is True
        assert event_names(events) == [
            "status",
            "persistent_rest",
            "goal_paused",
            "goal_resumed",
            "persistent_awake",
        ]

    asyncio.run(run())


def test_checkpoint_blocks_during_pause_without_rest():
    async def run():
        control = FakeSteering()
        control.pause()
        events = Events()
        task = asyncio.create_task(checkpoint(control, events))

        for _ in range(20):
            if event_names(events) == ["goal_paused"]:
                break
            await asyncio.sleep(0.005)
        else:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            pytest.fail("checkpoint did not emit goal_paused")

        assert not task.done()
        control.unpause()
        await asyncio.wait_for(task, 0.5)
        assert event_names(events) == ["goal_paused", "goal_resumed"]

        events.items.clear()
        await asyncio.wait_for(checkpoint(control, events), 0.2)
        assert events.items == []

    asyncio.run(run())


def test_rest_can_be_cancelled_without_dangling_tasks():
    async def run():
        events = Events()
        task = asyncio.create_task(rest({"seconds": 5, "reason": "backup"}, None, events))

        for _ in range(20):
            if "persistent_rest" in event_names(events):
                break
            await asyncio.sleep(0.005)

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert "persistent_awake" not in event_names(events)
        unfinished = [
            other
            for other in asyncio.all_tasks()
            if other is not asyncio.current_task() and not other.done()
        ]
        assert unfinished == []

    asyncio.run(run())
