"""Slot-based quota scheduler with short+long package pairing."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class PublishJob:
    job_id: str
    channel: str
    kind: str  # "short" | "long"
    source_dir: str
    video_path: str
    title: str
    description: str = ""
    tags: list[str] = field(default_factory=list)
    thumbnail_path: str = ""


def pick_quota(jobs: list[PublishJob], per_channel: dict, channels: list[str]) -> list[PublishJob]:
    """Prefer paired short+long outputs from the same folder (oldest first), then fill leftovers."""
    by_channel: dict[str, list[PublishJob]] = defaultdict(list)
    for job in jobs:
        if job.channel in channels:
            by_channel[job.channel].append(job)

    picked: list[PublishJob] = []
    want_short = int(per_channel.get("short", 0))
    want_long = int(per_channel.get("long", 0))

    for channel in channels:
        items = sorted(by_channel.get(channel, []), key=lambda j: j.source_dir)
        by_dir: dict[str, dict[str, PublishJob]] = defaultdict(dict)
        for job in items:
            by_dir[job.source_dir][job.kind] = job

        taken_short = 0
        taken_long = 0
        used_dirs: set[str] = set()

        # Pass 1: pick matched short+long pairs from the same episode directory.
        if want_short and want_long:
            for folder, kinds in by_dir.items():
                if taken_short >= want_short and taken_long >= want_long:
                    break
                if "short" in kinds and "long" in kinds:
                    picked.append(kinds["short"])
                    picked.append(kinds["long"])
                    taken_short += 1
                    taken_long += 1
                    used_dirs.add(folder)

        # Pass 2: fill any remaining quota from unpaired folders.
        for folder, kinds in by_dir.items():
            if folder in used_dirs:
                continue
            if taken_short < want_short and "short" in kinds:
                picked.append(kinds["short"])
                taken_short += 1
            if taken_long < want_long and "long" in kinds:
                picked.append(kinds["long"])
                taken_long += 1

    return picked


def pick_slot_jobs(jobs: list[PublishJob], slot: dict) -> list[PublishJob]:
    """Apply slot-level quotas with optional per-channel quota overrides."""
    channels = list(slot.get("channels") or [])
    default_per = slot.get("per_channel") or {"short": 1, "long": 0}
    overrides = slot.get("per_channel_overrides") or {}

    by_quota: dict[tuple[int, int], list[str]] = defaultdict(list)
    for ch in channels:
        per = overrides.get(ch) or default_per
        key = (int(per.get("short", 0)), int(per.get("long", 0)))
        by_quota[key].append(ch)

    picked: list[PublishJob] = []
    for (want_s, want_l), ch_group in by_quota.items():
        picked.extend(pick_quota(jobs, {"short": want_s, "long": want_l}, ch_group))

    order = {ch: idx for idx, ch in enumerate(channels)}
    picked.sort(key=lambda j: (order.get(j.channel, 999), j.source_dir, j.kind))
    return picked
