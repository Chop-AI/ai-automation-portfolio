import base64
import json
import threading
import time
from pathlib import Path

import requests

from envutil import load_settings

_HTTP_LOCK = threading.Lock()
_HTTP_SESSION = None


def _http_session():
    global _HTTP_SESSION
    with _HTTP_LOCK:
        if _HTTP_SESSION is None:
            session = requests.Session()
            adapter = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16)
            session.mount("https://", adapter)
            session.mount("http://", adapter)
            _HTTP_SESSION = session
        return _HTTP_SESSION


class CancelledRequest(Exception):
    pass


def _headers(api_key):
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def image_part(path):
    raw = Path(path).read_bytes()
    suffix = Path(path).suffix.lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(suffix)
    if not mime:
        raise ValueError(f"Неподдерживаемый формат картинки: {path}")
    encoded = base64.b64encode(raw).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}}


def chat(messages, timeout=120, reasoning_effort="low", cancel_event=None):
    settings = load_settings()
    if not settings["api_key"]:
        raise RuntimeError("В файле .env пустой JETAPI_API_KEY. Вставьте ключ и запустите снова.")
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledRequest()
    payload = {
        "model": settings["model"],
        "messages": messages,
        "reasoning_effort": reasoning_effort,
    }
    box = {}

    def worker():
        try:
            box["response"] = _http_session().post(
                f"{settings['base_url']}/chat/completions",
                headers=_headers(settings["api_key"]),
                json=payload,
                timeout=timeout,
            )
        except Exception as exc:
            box["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    while thread.is_alive():
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledRequest()
        thread.join(0.3)
    if "error" in box:
        raise box["error"]
    response = box.get("response")
    if response is None:
        raise RuntimeError("JetAPI не вернул ответ.")
    if response.status_code >= 400:
        raise RuntimeError(f"JetAPI ответил {response.status_code}: {response.text[:500]}")
    data = response.json()
    content = data["choices"][0]["message"].get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    if not content:
        raise RuntimeError("JetAPI вернул пустой ответ модели.")
    return content, data.get("usage")


def chat_json(system_prompt, user_text, image_paths=None, timeout=120, reasoning_effort="low", cancel_event=None):
    content = [{"type": "text", "text": user_text}]
    for path in image_paths or []:
        content.append(image_part(path))
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": content},
    ]
    last = None
    for attempt in range(3):
        try:
            text, usage = chat(
                messages,
                timeout=timeout,
                reasoning_effort=reasoning_effort,
                cancel_event=cancel_event,
            )
            cleaned = text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`")
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.strip()
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start >= 0 and end > start:
                cleaned = cleaned[start:end + 1]
            return json.loads(cleaned), usage
        except CancelledRequest:
            raise
        except Exception as exc:
            last = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("ИИ не вернул понятный ответ после трёх попыток.") from last
