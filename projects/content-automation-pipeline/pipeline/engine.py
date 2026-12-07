from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .llm import TransientError, LlmClient
from .logutil import log
from .qa import validate_plan


@dataclass
class JobResult:
    job_id: str
    channel: str
    status: str
    reason: str
    manifest_path: str | None


def fingerprint(job: dict[str, Any]) -> str:
    encoded = json.dumps(job, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def run_jobs(
    jobs: list[dict[str, Any]],
    *,
    llm: LlmClient,
    out_dir: Path,
    state_path: Path,
    sleep: Callable[[float], None] | None = None,
    attempts: int = 3,
) -> list[JobResult]:
    waiter = sleep or (lambda _seconds: None)
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(state_path)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
          fingerprint TEXT PRIMARY KEY,
          job_id TEXT NOT NULL,
          channel TEXT NOT NULL,
          status TEXT NOT NULL,
          reason TEXT NOT NULL DEFAULT '',
          manifest_path TEXT,
          updated_at TEXT NOT NULL
        )
        """
    )
    results = [_run_one(connection, job, llm, out_dir, waiter, attempts) for job in jobs]
    connection.commit()
    connection.close()
    return results


def summarize(results: list[JobResult]) -> dict[str, int]:
    summary = {"done": 0, "rejected": 0, "duplicate": 0, "error": 0}
    for result in results:
        summary[result.status] = summary.get(result.status, 0) + 1
    return summary


def _run_one(
    connection: sqlite3.Connection,
    job: dict[str, Any],
    llm: LlmClient,
    out_dir: Path,
    sleep: Callable[[float], None],
    attempts: int,
) -> JobResult:
    job_id = str(job.get("id") or "untitled")
    channel = str(job.get("channel") or "")
    digest = fingerprint(job)
    existing = connection.execute(
        "SELECT status, reason, manifest_path FROM jobs WHERE fingerprint = ?",
        (digest,),
    ).fetchone()
    if existing and existing[0] in {"done", "rejected"}:
        log("info", "job.duplicate", job_id=job_id, channel=channel, status=existing[0])
        return JobResult(job_id, channel, "duplicate", str(existing[1]), existing[2])

    try:
        plan = _plan(llm, channel, job, sleep, attempts)
    except (RuntimeError, ValueError) as exc:
        _save(connection, digest, job_id, channel, "error", str(exc), None)
        log("error", "job.failed", job_id=job_id, channel=channel, reason=str(exc))
        return JobResult(job_id, channel, "error", str(exc), None)

    ok, reason = validate_plan(channel, plan)
    if not ok:
        _save(connection, digest, job_id, channel, "rejected", reason, None)
        log("info", "job.rejected", job_id=job_id, channel=channel, reason=reason)
        return JobResult(job_id, channel, "rejected", reason, None)

    manifest_path = _render(out_dir, job_id, channel, digest, plan)
    _enqueue(out_dir, job_id, channel, manifest_path)
    _save(connection, digest, job_id, channel, "done", "ok", str(manifest_path))
    log("info", "job.done", job_id=job_id, channel=channel, manifest=str(manifest_path))
    return JobResult(job_id, channel, "done", "ok", str(manifest_path))


def _plan(
    llm: LlmClient,
    channel: str,
    job: dict[str, Any],
    sleep: Callable[[float], None],
    attempts: int,
) -> dict[str, Any]:
    last = "planner failed"
    for attempt in range(1, attempts + 1):
        try:
            raw = llm.complete_json(channel, job)
            if not isinstance(raw, dict):
                raise ValueError("model output was not an object")
            return raw
        except TransientError as exc:
            last = str(exc)
            if attempt == attempts:
                break
            sleep(0.05 * (2 ** (attempt - 1)))
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc
    raise RuntimeError(last)


def _render(out_dir: Path, job_id: str, channel: str, digest: str, plan: dict[str, Any]) -> Path:
    folder = out_dir / job_id
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for kind in plan.get("outputs") or []:
        name = f"{job_id}-{kind}.txt"
        (folder / name).write_text(
            f"mock {kind} render\nchannel: {channel}\ntitle: {plan.get('title')}\nhook: {plan.get('hook')}\n",
            encoding="utf-8",
        )
        files.append(name)
    manifest = {
        "job_id": job_id,
        "channel": channel,
        "fingerprint": digest,
        "render_mode": "mock",
        "files": files,
        "plan": plan,
    }
    path = folder / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _enqueue(out_dir: Path, job_id: str, channel: str, manifest_path: Path) -> None:
    line = json.dumps(
        {
            "job_id": job_id,
            "channel": channel,
            "manifest": str(manifest_path),
            "queued_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        ensure_ascii=False,
    )
    with (out_dir / "queue.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def _save(
    connection: sqlite3.Connection,
    digest: str,
    job_id: str,
    channel: str,
    status: str,
    reason: str,
    manifest_path: str | None,
) -> None:
    connection.execute(
        """
        INSERT INTO jobs (fingerprint, job_id, channel, status, reason, manifest_path, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(fingerprint) DO UPDATE SET
          status = excluded.status,
          reason = excluded.reason,
          manifest_path = excluded.manifest_path,
          updated_at = excluded.updated_at
        """,
        (digest, job_id, channel, status, reason, manifest_path, datetime.now(timezone.utc).isoformat(timespec="seconds")),
    )
