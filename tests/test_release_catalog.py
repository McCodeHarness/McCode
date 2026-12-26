"""Offline smoke check for the release catalog and Claude adapter."""
import asyncio
import json
import httpx
from mccode import agent, private_solver, store


def test_claude_profiles(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    monkeypatch.setattr(private_solver, "module", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fixture-only")
    cfg = store.config()
    assert len(cfg["profiles"]) == 64
    assert len(cfg["providers"]) == 30
    assert all(p["provider"] in {x["id"] for x in cfg["providers"]} for p in cfg["profiles"])
    claude = [p for p in cfg["profiles"] if p["provider"] == "anthropic"]
    assert len(claude) >= 2

    async def respond(request):
        assert str(request.url) == "https://api.anthropic.com/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer fixture-only"
        body = json.loads(await request.aread())
        assert body["model"] in {p["model"] for p in claude}
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]})

    monkeypatch.setattr(agent, "model_http_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(agent, "log_model_request", lambda **kwargs: None)
    for profile in claude:
        reply, _ = asyncio.run(agent.completion(cfg, profile["id"], [{"role": "user", "content": "hello"}]))
        assert reply["content"] == "ok"
