from __future__ import annotations

from typing import Any


def validate_plan(channel: str, plan: dict[str, Any]) -> tuple[bool, str]:
    for key in ("title", "hook", "beats", "duration_sec", "outputs"):
        if key not in plan:
            return False, f"missing {key}"
    beats = plan["beats"]
    outputs = plan["outputs"]
    duration = plan["duration_sec"]
    if not isinstance(beats, list) or not beats:
        return False, "beats must be a non-empty list"
    if not isinstance(duration, int):
        return False, "duration_sec must be an integer"
    if not isinstance(outputs, list):
        return False, "outputs must be a list"
    if len(str(plan["hook"]).strip()) < 8:
        return False, "hook is too short"
    if channel == "narrative":
        if not 45 <= duration <= 180:
            return False, "narrative duration must be 45-180 seconds"
        if "long" not in outputs or "short" not in outputs:
            return False, "narrative plan needs long and short outputs"
        return True, "ok"
    if channel == "meme":
        if not 20 <= duration <= 50:
            return False, "meme compilation must be 20-50 seconds"
        if len(beats) < 2:
            return False, "meme compilation needs at least two clips"
        return True, "ok"
    if channel == "story":
        if not 60 <= duration <= 90:
            return False, "story cut must be 60-90 seconds"
        first = beats[0]
        if not isinstance(first, dict) or not first.get("opens_with_hook"):
            return False, "story cut must open on the hook"
        return True, "ok"
    return False, f"unknown channel {channel}"
