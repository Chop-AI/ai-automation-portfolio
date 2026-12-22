# Multi-channel video publisher

Scheduled multi-channel publishing runner for automated video pipelines: scans ready episode folders, parses metadata within YouTube limits, pairs `short` + `long` assets from the same episode, enforces per-channel slot quotas, writes idempotent completion markers, isolates upstream API failures per channel, and archives completed episodes.

The workstation original integrates with YouTube Data API v3 (`MediaFileUpload` resumable chunks + per-channel OAuth2 tokens). This shareable version keeps the scheduling, parsing, idempotency, and archiving engine while replacing live OAuth tokens and real channels with synthetic packages and a deterministic mock publisher API.

## Before → after

| Before | After |
| --- | --- |
| Multiple channels published out of sync or uploaded unpaired shorts without their matching long cut. | `pick_quota()` prioritizes matched `short + long` episode packages (oldest folder first) before filling remaining quota. |
| A restart after a mid-batch network error risked re-uploading already published videos. | Each completed asset writes a deterministic JSON marker (`done/`). Re-runs skip finished jobs and retry only failed channels. |
| One channel hitting a daily quota error aborted the rest of the publishing slot. | Upstream errors are isolated per channel; healthy channels finish and archive cleanly. |
| Raw producer text files broke YouTube limits (100-char title, 500-char tag budget, duplicated hashtags). | `parse_metadata_file()` deduplicates tags/hashtags, caps lengths cleanly, and supports both key-value and template layouts. |

## Architecture

```mermaid
flowchart LR
  pkg[Ready Episode Folders] --> scan[Package Scanner + Metadata Parser]
  scan --> filter[Filter by Idempotent Done Markers]
  filter --> sched[Slot Quota & Short+Long Pairing]
  sched --> api[Resumable Upload Client / Mock API]
  api -->|ok| done[(Done Marker JSON)]
  done --> arch[Archive Completed Episode]
  api -->|error| iso[Log Error & Continue Other Channels]
```

## Stack

- Python 3.11+ standard library (`dataclasses`, `json`, `hashlib`, `pathlib`, `shutil`, `argparse`)
- Zero third-party dependencies for demo mode and tests

## Edge cases

- Disabled schedule slots (`enabled: false`) exit cleanly without touching the queue.
- Per-channel quota overrides (`per_channel_overrides`) allow mixed cadences inside one slot (e.g., `1 short + 1 long` on one channel, `1 short` only on another).
- Episodes are archived only when **every** asset present in the folder (`short.mp4`, `long.mp4`) has a completion marker.
- `--dry-run` prints the exact slot selection without calling the upload client or writing markers.

## Run it

From this folder:

```bash
python -m unittest discover -s tests -v
python -m publisher demo
```

Demo output and summary JSON land in `out/demo_run/` (`out/` is gitignored).
