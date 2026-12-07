# Content automation pipeline

One orchestrator for three short-form production profiles: a narrative that becomes a long cut and a short, a meme compilation, and a story cutdown. The workstation originals were six separate lines with local media, model keys, and publisher tokens. This folder keeps the stage machine and drops the media, accounts, and secrets.

Demo mode plans every job with a deterministic stand-in for the model and writes a mock render. No video binary and no API key are required.

## Before → after

| Before | After |
| --- | --- |
| Each line had its own inbox, hardcoded paths, and a manual restart after a failed stage. | One job file moves through plan → QA → mock render → local publish queue. |
| A model timeout or a bad JSON plan could be pasted forward into a render. | Transient failures retry with backoff. A plan that misses the channel rules is rejected and is not rendered. |
| The same package could be rendered twice after a restart. | A SHA-256 fingerprint of the job is stored. Finished and rejected jobs are not planned again. |
| Publisher credentials lived next to the editor. | The queue is a local JSONL file. A live model is optional and reads `LLM_API_KEY` from the environment. |

## Architecture

```mermaid
flowchart LR
  inbox[Job JSON] --> fp[Fingerprint]
  fp --> plan[Structured plan]
  plan --> qa[Channel QA gate]
  qa -->|pass| render[Mock render manifest]
  qa -->|fail| reject[Rejected, reason stored]
  render --> queue[Local publish queue]
  fp --> db[(SQLite job state)]
  reject --> db
  queue --> db
```

Channel rules:

- **narrative** — duration 45–180 seconds, and both a `long` and a `short` output.
- **meme** — compiled duration 20–50 seconds, at least two clips.
- **story** — one 60–90 second window that opens on the hook. Later segments stay out of the cut.

## Stack

- Python 3.11+ standard library (`sqlite3`, `json`, `hashlib`, `urllib`)
- Optional OpenAI-compatible `POST /chat/completions` when you pass `--live`

## Edge cases

- Unknown channel, missing fields, a short hook, or a duration outside the channel window stops the job before render.
- `TransientError` retries up to 3 times. A schema or value error does not retry.
- Rejected and completed fingerprints are terminal. An `error` status is retried on the next run.
- Logs pass through a masker for key-shaped and bearer-shaped strings.
- The live client sends the key in a header and expects a JSON object in `choices[0].message.content`.

## Run it

From this folder:

```bash
python -m unittest discover -s tests -v
python -m pipeline demo
```

Artifacts land in `out/<job-id>/manifest.json` plus a one-line `out/queue.jsonl`. State is `data/pipeline.db`. Those paths are gitignored.

Live model, after copying `.env.example` into the environment:

```bash
python -m pipeline run --live
```

Sample jobs are in `sample-data/jobs/`. They are original demo copy, not a client export.
