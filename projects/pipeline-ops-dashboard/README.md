# Pipeline ops dashboard

A local health board for the automation workers in this portfolio. It turns a JSON snapshot into healthy, stalled, and error rows, masks secrets in log tails, and serves a filterable page on localhost.

The original workstation board shelled out to process lists and read live logs that could contain tokens. This version only reads a snapshot you point it at.

## Before → after

| Before | After |
| --- | --- |
| Health meant opening several log files and guessing which process was stuck. | One page shows heartbeat age, queue depth, and the last error. |
| A fresh heartbeat hid a recorded failure. | A non-empty `last_error` is shown as `error` even when the heartbeat is new. |
| Log lines sometimes included credentials. | Token-shaped and key-shaped strings are masked before render. |

## Architecture

```mermaid
flowchart LR
  snap[workers.json] --> load[Apply heartbeat offsets]
  load --> mask[Mask log lines]
  mask --> class[healthy / stalled / error]
  class --> page[Local HTML board]
```

A worker is stalled when its heartbeat is older than 15 minutes and it has no recorded error.

## Stack

- Python 3.11+ standard library
- `ThreadingHTTPServer` bound to `127.0.0.1`

## Edge cases

- Heartbeat offsets in the sample file are relative to “now”, so the demo does not go stale.
- Lane and status filters are query parameters and also plain links.
- Naive timestamps are treated as UTC.
- The process does not read the parent workspace, process list, or environment secrets.

## Run it

```bash
python -m unittest discover -s tests -v
python -m dashboard --once
python -m dashboard
```

The page is `http://127.0.0.1:8799/`. `--once` prints the three demo rows and exits. Edit `sample-data/workers.json` to point the same board at another snapshot. Use `heartbeat_at` as an ISO timestamp, or `heartbeat_offset_minutes` for a demo that stays current.
