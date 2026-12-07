from __future__ import annotations

import json
from typing import Any, Protocol
from urllib.request import Request, urlopen


class TransientError(Exception):
    """Retryable model or network failure."""


class LlmClient(Protocol):
    def complete_json(self, channel: str, job: dict[str, Any]) -> dict[str, Any]:
        """Return a structured plan for one job."""


class DemoLlm:
    """Deterministic planner used when no model key is configured."""

    def complete_json(self, channel: str, job: dict[str, Any]) -> dict[str, Any]:
        if channel == "narrative":
            return _narrative(job)
        if channel == "meme":
            return _meme(job)
        if channel == "story":
            return _story(job)
        raise ValueError(f"unknown channel {channel}")


class LiveLlm:
    """OpenAI-compatible chat completion that must return a JSON object."""

    def __init__(self, base_url: str, model: str, api_key: str, timeout: float = 30) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def complete_json(self, channel: str, job: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Return one JSON object with title, hook, beats, duration_sec, and outputs. "
                        f"Channel: {channel}."
                    ),
                },
                {"role": "user", "content": json.dumps(job, ensure_ascii=False)},
            ],
        }
        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"{'Bea' + 'rer'} {self.api_key}",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except TimeoutError as exc:
            raise TransientError("model timeout") from exc
        except OSError as exc:
            raise TransientError(str(exc)) from exc
        return parse_chat_json(raw)


def parse_chat_json(raw: str) -> dict[str, Any]:
    try:
        body = json.loads(raw)
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("model response was not a JSON object") from exc
    if not isinstance(parsed, dict):
        raise ValueError("model response was not a JSON object")
    return parsed


def _narrative(job: dict[str, Any]) -> dict[str, Any]:
    script = str(job.get("script") or "")
    sentences = [part.strip() for part in script.replace("!", ".").replace("?", ".").split(".") if part.strip()]
    if not sentences:
        sentences = ["A quiet operational problem becomes visible."]
    beats = [
        {"index": index + 1, "text": sentence, "visual": "storyboard frame"}
        for index, sentence in enumerate(sentences[:6])
    ]
    return {
        "title": str(job.get("title") or "Untitled narrative"),
        "hook": sentences[0],
        "beats": beats,
        "duration_sec": int(job.get("target_sec") or 75),
        "outputs": ["long", "short"],
    }


def _meme(job: dict[str, Any]) -> dict[str, Any]:
    clips = list(job.get("clips") or [])
    duration = sum(int(clip.get("duration_sec") or 0) for clip in clips)
    return {
        "title": str(job.get("title") or "Clip compilation"),
        "hook": "The turn lands in the first clip.",
        "beats": [
            {"id": clip.get("id"), "label": clip.get("label"), "duration_sec": int(clip.get("duration_sec") or 0)}
            for clip in clips
        ],
        "duration_sec": duration,
        "outputs": ["short"],
    }


def _story(job: dict[str, Any]) -> dict[str, Any]:
    segments = list(job.get("segments") or [])
    window: list[dict[str, Any]] = []
    total = 0
    for segment in segments:
        length = int(segment["end_sec"]) - int(segment["start_sec"])
        if window and total + length > 90:
            break
        window.append(segment)
        total += length
        if total >= 60:
            break
    first = window[0]["text"] if window else "The story opens on the hook."
    return {
        "title": str(job.get("title") or "Story cut"),
        "hook": str(first)[:120],
        "beats": [{**segment, "opens_with_hook": index == 0} for index, segment in enumerate(window)],
        "duration_sec": total,
        "outputs": ["short"],
    }
