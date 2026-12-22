"""Queue scanner, idempotent upload markers, mock resumable client, and post-upload archiving."""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from publisher.metadata import parse_metadata_file
from publisher.scheduler import PublishJob, pick_slot_jobs


class UploadApiError(RuntimeError):
    """Simulated or real upstream publisher API failure."""


class UploadClient(Protocol):
    def upload(self, job: PublishJob, privacy: str, category_id: str) -> str:
        ...


class MockUploadClient:
    """Deterministic local publisher API stand-in for demo runs and tests."""

    def __init__(self, fail_channels: set[str] | None = None):
        self.fail_channels = set(fail_channels or ())
        self.calls: list[dict] = []

    def upload(self, job: PublishJob, privacy: str, category_id: str) -> str:
        if job.channel in self.fail_channels:
            raise UploadApiError(f"quotaExceeded (403) on channel {job.channel}")
        digest = hashlib.sha256(job.job_id.encode("utf-8")).hexdigest()[:11]
        video_id = f"demo_{digest[:6]}"
        self.calls.append(
            {
                "job_id": job.job_id,
                "channel": job.channel,
                "kind": job.kind,
                "title": job.title,
                "privacy": privacy,
                "category_id": category_id,
                "video_id": video_id,
            }
        )
        return video_id


def done_marker_path(done_dir: Path, job: PublishJob) -> Path:
    safe = job.job_id.replace("|", "__").replace("/", "_").replace("\\", "_")
    return done_dir / f"{safe}.json"


def already_done(done_dir: Path, job: PublishJob) -> bool:
    return done_marker_path(done_dir, job).exists()


def mark_done(done_dir: Path, job: PublishJob, video_id: str) -> Path:
    path = done_marker_path(done_dir, job)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "job_id": job.job_id,
        "video_id": video_id,
        "url": f"https://youtu.be/{video_id}",
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "title": job.title,
        "channel": job.channel,
        "kind": job.kind,
    }
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def scan_packages(packages_root: Path) -> list[PublishJob]:
    """Scan `<packages_root>/<channel>/<episode>/` for short/long video assets and metadata."""
    jobs: list[PublishJob] = []
    if not packages_root.exists():
        return jobs
    for channel_dir in sorted(p for p in packages_root.iterdir() if p.is_dir()):
        channel = channel_dir.name
        for episode_dir in sorted(p for p in channel_dir.iterdir() if p.is_dir()):
            meta_long = episode_dir / "metadata.txt"
            meta_short = episode_dir / "shorts_metadata.txt"
            long_video = episode_dir / "long.mp4"
            short_video = episode_dir / "short.mp4"
            thumb = episode_dir / "thumbnail.jpg"

            if long_video.exists():
                parsed = parse_metadata_file(meta_long) if meta_long.exists() else {"title": episode_dir.name, "description": "", "tags": []}
                jobs.append(
                    PublishJob(
                        job_id=f"{channel}|long|{episode_dir.name}",
                        channel=channel,
                        kind="long",
                        source_dir=str(episode_dir),
                        video_path=str(long_video),
                        title=parsed["title"] or episode_dir.name,
                        description=parsed["description"],
                        tags=parsed["tags"],
                        thumbnail_path=str(thumb) if thumb.exists() else "",
                    )
                )
            if short_video.exists():
                meta_file = meta_short if meta_short.exists() else meta_long
                parsed = parse_metadata_file(meta_file) if meta_file.exists() else {"title": f"{episode_dir.name} Short", "description": "", "tags": []}
                jobs.append(
                    PublishJob(
                        job_id=f"{channel}|short|{episode_dir.name}",
                        channel=channel,
                        kind="short",
                        source_dir=str(episode_dir),
                        video_path=str(short_video),
                        title=parsed["title"] or f"{episode_dir.name} Short",
                        description=parsed["description"],
                        tags=parsed["tags"],
                    )
                )
    return jobs


def maybe_archive_episode(episode_dir: Path, done_dir: Path, archive_root: Path, channel: str) -> bool:
    """Archive an episode folder once every present asset (short/long) has a done marker."""
    expected_kinds = []
    if (episode_dir / "long.mp4").exists():
        expected_kinds.append("long")
    if (episode_dir / "short.mp4").exists():
        expected_kinds.append("short")
    if not expected_kinds:
        return False
    for kind in expected_kinds:
        probe = PublishJob(
            job_id=f"{channel}|{kind}|{episode_dir.name}",
            channel=channel,
            kind=kind,
            source_dir=str(episode_dir),
            video_path="",
            title="",
        )
        if not already_done(done_dir, probe):
            return False
    target = archive_root / channel / episode_dir.name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target)
    shutil.move(str(episode_dir), str(target))
    return True


def run_slot(
    config: dict,
    slot_name: str,
    packages_root: Path,
    done_dir: Path,
    archive_root: Path | None = None,
    *,
    client: UploadClient | None = None,
    dry_run: bool = False,
) -> dict:
    """Execute one scheduled slot with idempotent markers, error isolation, and optional archiving."""
    slot = (config.get("schedule") or {}).get(slot_name)
    if not slot:
        raise ValueError(f"Unknown slot: {slot_name}")
    if slot.get("enabled") is False:
        return {"slot": slot_name, "enabled": False, "selected": 0, "uploaded": [], "errors": [], "archived": []}

    all_jobs = scan_packages(packages_root)
    pending = [job for job in all_jobs if not already_done(done_dir, job)]
    selected = pick_slot_jobs(pending, slot)

    privacy = slot.get("privacy") or config.get("default_privacy", "public")
    category_id = str(config.get("default_category_id", "22"))
    uploader = client or MockUploadClient()

    uploaded: list[dict] = []
    errors: list[dict] = []
    archived: list[str] = []

    for job in selected:
        if dry_run:
            uploaded.append({"job_id": job.job_id, "channel": job.channel, "kind": job.kind, "title": job.title, "dry_run": True})
            continue
        try:
            video_id = uploader.upload(job, privacy=privacy, category_id=category_id)
            mark_done(done_dir, job, video_id)
            uploaded.append({"job_id": job.job_id, "channel": job.channel, "kind": job.kind, "video_id": video_id, "title": job.title})
            if archive_root is not None:
                ep_dir = Path(job.source_dir)
                if ep_dir.exists() and maybe_archive_episode(ep_dir, done_dir, archive_root, job.channel):
                    archived.append(f"{job.channel}/{ep_dir.name}")
        except Exception as exc:
            errors.append({"job_id": job.job_id, "channel": job.channel, "error": str(exc)})
            continue

    return {
        "slot": slot_name,
        "enabled": True,
        "privacy": privacy,
        "pending_before": len(pending),
        "selected": len(selected),
        "uploaded": uploaded,
        "errors": errors,
        "archived": archived,
    }
