"""Persistent rest tool and pause checkpoint support for McCode."""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Callable, Mapping
from typing import Any

_MAX_REASON_LENGTH = 500

TOOL = {
    "type": "function",
    "function": {
        "name": "persistent_rest",
        "description": (
            "Wait without using the model until a timeout elapses or real steering "
            "input arrives. Use only for an explicit user wait/monitoring request "
            "or a concrete external dependency."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "seconds": {
                    "type": "integer",
                    "minimum": 5,
                    "maximum": 86400,
                    "description": "Number of seconds to wait, from 5 to 86400 inclusive.",
                },
                "reason": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": _MAX_REASON_LENGTH,
                    "description": "Short reason for waiting.",
                },
            },
            "required": ["seconds", "reason"],
            "additionalProperties": False,
        },
    },
}

PROMPT = (
    "Work the current task through each stage in a single run until verified, then "
    "call goal_done. Use persistent_rest only when the user explicitly requests "
    "monitoring/waiting or a concrete external dependency must finish. Do not "
    "expand scope, never busy-loop, and respect stop requests and permission "
    "boundaries."
)

__all__ = ["TOOL", "PROMPT", "rest", "checkpoint"]


def _now() -> float:
    return time.time()


async def _emit(event: Callable[..., Any], name: str, **payload: Any) -> None:
    emitted = event(name, **payload)
    if inspect.isawaitable(emitted):
        await emitted


def _validate_args(args: Any) -> tuple[int | None, str | None, str | None]:
    try:
        if not isinstance(args, Mapping):
            return None, None, "arguments must be a JSON object"

        keys = list(args.keys())
        if "seconds" not in keys:
            return None, None, "missing required argument: seconds"
        if "reason" not in keys:
            return None, None, "missing required argument: reason"
        if any(key not in ("seconds", "reason") for key in keys):
            return None, None, "unknown argument"

        seconds = args["seconds"]
        reason = args["reason"]

        if isinstance(seconds, bool) or not isinstance(seconds, int):
            return None, None, "seconds must be an integer"
        if seconds < 5 or seconds > 86400:
            return None, None, "seconds must be between 5 and 86400 inclusive"
        if not isinstance(reason, str):
            return None, None, "reason must be a string"
        if len(reason) == 0:
            return None, None, "reason must not be empty"
        if len(reason) > _MAX_REASON_LENGTH:
            return None, None, f"reason must be at most {_MAX_REASON_LENGTH} characters"

        return seconds, reason, None
    except Exception:
        return None, None, "arguments must be valid JSON values"


async def _wait_for_change(control: Any, timeout: float) -> bool:
    if control is None:
        await asyncio.sleep(timeout)
        return False

    try:
        async with asyncio.timeout(timeout):
            await control.changed.wait()
    except TimeoutError:
        return False
    return True


async def _wait_until(control: Any, until: float) -> bool:
    while True:
        if control is not None and control.pending():
            return True

        remaining = until - _now()
        if remaining <= 0:
            return False

        if control is not None and control.changed.is_set():
            control.changed.clear()
            if control.pending():
                control.changed.set()
                return True

        await _wait_for_change(control, remaining)


async def checkpoint(control: Any, event: Callable[..., Any]) -> None:
    """Block the next model request while goal execution is paused."""
    if control is None or not getattr(control, "goal_paused", False):
        return

    await _emit(event, "goal_paused")
    while getattr(control, "goal_paused", False):
        resume = control.resume
        if resume.is_set():
            resume.clear()
        await resume.wait()
    await _emit(event, "goal_resumed")


async def rest(args: Any, control: Any, event: Callable[..., Any]) -> dict[str, Any]:
    seconds, reason, error = _validate_args(args)
    if error is not None:
        return {"ok": False, "error": error}

    assert isinstance(seconds, int)
    assert isinstance(reason, str)

    until = _now() + seconds
    await _emit(event, "status", message=f"Resting for {seconds} seconds: {reason}")
    await _emit(event, "persistent_rest", seconds=seconds, reason=reason, until=until)

    interrupted = await _wait_until(control, until)
    await checkpoint(control, event)
    await _emit(event, "persistent_awake")

    return {
        "ok": True,
        "completed": not interrupted,
        "interrupted": interrupted,
        "seconds": seconds,
        "reason": reason,
        "until": until,
    }
