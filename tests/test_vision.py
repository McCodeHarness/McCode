import asyncio
import base64
import copy
import io
import json

import pytest
from PIL import Image

from mccode import agent, vision


def config():
    return {
        "providers": [{"id": "test", "base_url": "http://unused", "api_key": "unused"}],
        "profiles": [
            {"id": "main", "provider": "test", "model": "mercury-3"},
            {"id": "eyes", "provider": "test", "model": "verified-vision", "vision": True},
        ],
        "default_profile": "main",
        "_vision_cache": {},
    }


def image(color="blue"):
    data = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(data, format="PNG")
    return {"type": "image_url", "image_url": {
        "url": "data:image/png;base64," + base64.b64encode(data.getvalue()).decode(),
    }}


def messages():
    return [
        {"role": "user", "content": "Find the blue square"},
        {"role": "assistant", "reasoning_content": "Need a current image", "tool_calls": [
            {"id": "screen", "type": "function", "function": {
                "name": "computer", "arguments": '{"action":"screenshot"}',
            }},
        ]},
        {"role": "tool", "tool_call_id": "screen", "content": "Screenshot captured."},
        {"role": "user", "content": [
            {"type": "text", "text": "Tool screenshot(s):"}, image(),
        ]},
    ]


def has_images(items):
    return any(isinstance(m.get("content"), list) and
               any(vision._is_image(p) for p in m["content"]) for m in items)


def test_bridge_routes_images_only_to_explicit_vision_preserves_main_and_grouping(monkeypatch):
    cfg = config() | {"vision_profile": "eyes"}
    original = messages()
    saved = copy.deepcopy(original)
    calls, events = [], []

    async def complete(cfg, profile, items):
        calls.append((profile, items))
        if profile == "eyes":
            assert has_images(items)
            assert [m["role"] for m in items] == ["system", "user"]
            prompt = items[1]["content"][0]["text"]
            assert "Find the blue square" in prompt
            assert "computer" in prompt and "screenshot" in prompt
            assert "40 x 30 pixels" in prompt
            return {"content": "Blue square; center (20,15). Other text uncertain."}, {}
        assert profile is None
        assert not has_images(items)
        return {"content": "Observed blue square"}, {}

    monkeypatch.setattr(agent, "completion", complete)

    async def run():
        async def emit(event):
            events.append(event)
        prepared = await vision.prepare_messages(cfg, None, original, emit)
        assert prepared[:3] == original[:3]
        assert "Vision observation data" in prepared[3]["content"][1]["text"]
        assert "uncertain" in prepared[3]["content"][1]["text"]
        await agent.completion(cfg, None, prepared)
        prepared[1]["tool_calls"][0]["id"] = "changed"

    asyncio.run(run())
    assert original == saved
    assert [p for p, _ in calls] == ["eyes", None]
    assert cfg["default_profile"] == "main"
    assert events[0]["phase"] == "vision" and events[0]["status"] == "complete"


@pytest.mark.parametrize("bridge", [None, "missing", "main"])
def test_missing_invalid_or_same_bridge_gives_explicit_failure(monkeypatch, bridge):
    cfg = config() | {"vision_profile": bridge}
    events = []

    async def forbidden(*args, **kwargs):
        pytest.fail("Must not call any model for an invalid bridge")

    monkeypatch.setattr(agent, "completion", forbidden)

    async def run():
        async def emit(event):
            events.append(event)
        output = await vision.prepare_messages(cfg, None, messages(), emit)
        assert not has_images(output)
        text = json.dumps(output)
        assert "NOT inspected" in text and "snapshot" in text
        assert "vision_profile" in text and "Do NOT claim" in text
    asyncio.run(run())
    assert events[0]["status"] == "error"


@pytest.mark.parametrize("model", [
    "mercury-3", "mercury-2.5", "mercury-2", "mercury-edit-2",
    "inception/mercury-3", "mercury-3-latest",
])
def test_official_text_only_models_are_not_sent_images(model):
    cfg = config()
    cfg["profiles"][0]["model"] = model
    assert not has_images(asyncio.run(vision.prepare_messages(cfg, "main", messages())))


@pytest.mark.parametrize("extra,model", [
    ({"vision": True}, "mercury-3"),
    ({"supports_images": True}, "mercury-3"),
    ({}, "unknown-model"),
    ({}, "mercury-decide"),
])
def test_native_and_unknown_profiles_keep_image_behavior(monkeypatch, extra, model):
    cfg = config() | {"vision_profile": "eyes"}
    cfg["profiles"][0].update(extra | {"model": model})

    async def forbidden(*args, **kwargs):
        pytest.fail("Native/unknown profiles should bypass bridge")

    monkeypatch.setattr(agent, "completion", forbidden)
    original = messages()
    output = asyncio.run(vision.prepare_messages(cfg, None, original))
    assert output == original and output is not original and has_images(output)


@pytest.mark.parametrize("flag", ["vision", "supports_images"])
def test_explicit_false_requires_bridge_for_unknown_model(flag):
    cfg = config()
    cfg["profiles"][0].update({"model": "unknown", flag: False})
    assert not has_images(asyncio.run(vision.prepare_messages(cfg, None, messages())))


def test_bridge_cannot_itself_be_known_text_only():
    cfg = config() | {"vision_profile": "eyes"}
    cfg["profiles"][1] = {"id": "eyes", "provider": "test", "model": "mercury-2.5"}
    output = asyncio.run(vision.prepare_messages(cfg, None, messages()))
    assert "itself text-only" in json.dumps(output)


def test_cache_covers_image_context_and_bridge_and_is_run_local(monkeypatch):
    calls = []

    async def complete(cfg, profile, items):
        calls.append((profile, items))
        return {"content": "A blue square"}, {}

    monkeypatch.setattr(agent, "completion", complete)

    async def run():
        cfg = config() | {"vision_profile": "eyes"}
        history = messages()
        first = await vision.prepare_messages(cfg, None, history)
        assert await vision.prepare_messages(cfg, None, history) == first
        # Appended turns must not re-observe historical screenshots.
        await vision.prepare_messages(cfg, None, history + [{"role": "assistant", "content": "Next"}])
        assert len(calls) == 1
        changed = copy.deepcopy(history)
        changed[0]["content"] = "Read any visible labels instead"
        await vision.prepare_messages(cfg, None, changed)
        assert len(calls) == 2
        changed[-1]["content"][-1] = image("red")
        await vision.prepare_messages(cfg, None, changed)
        assert len(calls) == 3
        cfg["profiles"].append({"id": "other-eyes", "provider": "test", "model": "vision"})
        cfg["vision_profile"] = "other-eyes"
        await vision.prepare_messages(cfg, None, changed)
        assert len(calls) == 4
        await vision.prepare_messages(config() | {"vision_profile": "eyes"}, None, history)
        assert len(calls) == 5
    asyncio.run(run())


def test_optional_cache_and_attachment_instruction_one_request_per_message(monkeypatch):
    calls = []

    async def complete(cfg, profile, items):
        calls.append(items)
        assert len(items) == 2
        assert sum(vision._is_image(p) for p in items[1]["content"]) == 2
        assert "Compare these attached charts" in items[1]["content"][0]["text"]
        assert "user attachments" in items[0]["content"]
        return {"content": [{"type": "text", "text": "Chart labels are unreadable."}]}, {}

    monkeypatch.setattr(agent, "completion", complete)

    async def run():
        cfg = config() | {"vision_profile": "eyes"}
        del cfg["_vision_cache"]
        cache = {}
        history = [{"role": "user", "content": [
            {"type": "text", "text": "Compare these attached charts"}, image(), image("red"),
        ]}]
        output = await vision.prepare_messages(cfg, None, history, cache=cache)
        await vision.prepare_messages(cfg, None, history, cache=cache)
        assert not has_images(output) and len(output[0]["content"]) == 2
        assert len(calls) == 1 and "_vision_cache" not in cfg
    asyncio.run(run())


@pytest.mark.parametrize("empty", [False, True])
def test_bridge_failures_are_explicit_and_cached(monkeypatch, empty):
    calls = []

    async def complete(*args, **kwargs):
        calls.append(1)
        if empty:
            return {"content": None}, {}
        raise RuntimeError("Synthetic provider failure")

    monkeypatch.setattr(agent, "completion", complete)

    async def run():
        cfg = config() | {"vision_profile": "eyes"}
        result = await vision.prepare_messages(cfg, None, messages())
        await vision.prepare_messages(cfg, None, messages())
        assert not has_images(result)
        text = json.dumps(result)
        assert "NOT inspected" in text and "failed" in text
        assert "center (" not in text
        assert len(calls) == 1
    asyncio.run(run())


def test_cancellation_propagates_and_is_not_cached(monkeypatch):
    async def cancelled(*args, **kwargs):
        raise asyncio.CancelledError()

    monkeypatch.setattr(agent, "completion", cancelled)
    cfg = config() | {"vision_profile": "eyes"}
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(vision.prepare_messages(cfg, None, messages()))
    assert cfg["_vision_cache"] == {}


def test_no_images_needs_no_profile_configuration():
    original = [{"role": "user", "content": "Hello"}]
    assert asyncio.run(vision.prepare_messages({}, None, original)) == original


def test_only_new_image_is_sent_on_later_turn_and_context_is_nearest(monkeypatch):
    calls = []

    async def complete(cfg, profile, items):
        calls.append(items)
        assert sum(vision._is_image(p) for p in items[1]["content"]) == 1
        return {"content": "Visible image"}, {}

    monkeypatch.setattr(agent, "completion", complete)

    async def run():
        cfg = config() | {"vision_profile": "eyes"}
        history = messages()
        await vision.prepare_messages(cfg, None, history)
        history.append({"role": "user", "content": [
            {"type": "text", "text": "Now examine this red image"}, image("red"),
        ]})
        result = await vision.prepare_messages(cfg, None, history)
        assert not has_images(result)
        assert len(calls) == 2
        assert "Now examine this red image" in calls[1][1]["content"][0]["text"]
        assert calls[1][1]["content"][1] == image("red")
    asyncio.run(run())


def test_remote_image_dimensions_remain_unknown_without_local_fetch(monkeypatch):
    async def complete(cfg, profile, items):
        assert "unknown; do not invent dimensions" in items[1]["content"][0]["text"]
        assert items[1]["content"][1]["image_url"]["url"] == "https://unused.invalid/a.png"
        return {"content": "Details uncertain"}, {}

    monkeypatch.setattr(agent, "completion", complete)
    cfg = config() | {"vision_profile": "eyes"}
    history = [{"role": "user", "content": [
        {"type": "text", "text": "What is visible?"},
        {"type": "image_url", "image_url": {"url": "https://unused.invalid/a.png"}},
    ]}]
    assert not has_images(asyncio.run(vision.prepare_messages(cfg, None, history)))
