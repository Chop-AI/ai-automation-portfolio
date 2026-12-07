from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


STALE_AFTER = timedelta(minutes=15)


def _secret_pattern() -> re.Pattern[str]:
    prefix = "".join(["s", "k", "-"])
    bearer = "Bea" + "rer"
    return re.compile(
        rf"{prefix}[A-Za-z0-9_-]{{8,}}|{bearer}\s+\S+|((?:token|secret)\s*[:=]\s*)(\S+)",
        re.IGNORECASE,
    )


_SECRET = _secret_pattern()


def mask(text: str) -> str:
    return _SECRET.sub(lambda match: "***" if match.group(1) is None else f"{match.group(1)}***", text)


def load_workers(path: Path, now: datetime) -> list[dict[str, Any]]:
    document = json.loads(path.read_text(encoding="utf-8"))
    workers = []
    for item in document.get("workers", []):
        row = dict(item)
        if "heartbeat_offset_minutes" in row:
            offset = int(row.pop("heartbeat_offset_minutes"))
            moment = now - timedelta(minutes=offset)
            row["heartbeat_at"] = moment.isoformat()
        row["log_tail"] = [mask(str(line)) for line in row.get("log_tail") or []]
        if row.get("last_error"):
            row["last_error"] = mask(str(row["last_error"]))
        workers.append(row)
    return workers


def classify(worker: dict[str, Any], now: datetime) -> str:
    if worker.get("last_error"):
        return "error"
    heartbeat = datetime.fromisoformat(str(worker["heartbeat_at"]))
    if heartbeat.tzinfo is None:
        heartbeat = heartbeat.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if now - heartbeat > STALE_AFTER:
        return "stalled"
    return "healthy"


def summarize(workers: list[dict[str, Any]], now: datetime, lane: str = "", status: str = "") -> dict[str, Any]:
    rows = []
    for worker in workers:
        state = classify(worker, now)
        if lane and worker.get("lane") != lane:
            continue
        if status and state != status:
            continue
        rows.append({**worker, "status": state})
    counts = {"healthy": 0, "stalled": 0, "error": 0}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {"counts": counts, "workers": rows, "generated_at": now.isoformat()}
