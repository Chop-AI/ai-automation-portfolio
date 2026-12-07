# API webhook triage and RAG support

A local support tool for integration failures. It checks a webhook signature, stores the incident, classifies the failure, and answers a ticket from a small markdown runbook. Demo mode does not call a model. The answer is extracted from the matching section, including the `curl` example in that section.

## Before → after

| Before | After |
| --- | --- |
| 401, 429, and timeouts were all retried the same way. | Each class has a different next step. 401 is not retried. 429 waits. A timeout is treated as “maybe already applied”. |
| Unsigned bodies were parsed and stored. | A bad HMAC is rejected and the body is not stored. |
| The runbook lived in chat history. | A ticket is matched to `docs/` with BM25. The reply cites the file and heading. |
| A model could invent a fix with no source. | Live mode is kept only when the phrased answer still contains a retrieved `docs/` path. Otherwise the extractive answer is used. |

## Architecture

```mermaid
flowchart LR
  hook[Webhook body] --> sig{HMAC}
  sig -->|reject| drop[401, not stored]
  sig -->|accept| class[Classify 4xx / 5xx / timeout]
  class --> db[(SQLite incidents)]
  db --> page[Local dashboard]
  ticket[Ticket text] --> rag[BM25 over docs]
  rag --> draft[Steps plus example]
  draft --> page
```

## Stack

- Node.js 22.18+ and TypeScript
- `node:crypto` HMAC-SHA256, `node:sqlite`, `node:http`, `node:test`
- Optional OpenAI-compatible chat completion for phrasing

## Edge cases

- Missing signature, wrong length, and a body that was changed after signing all fail closed.
- Invalid JSON is stored as `bad_payload` only after the signature matches.
- Classification order matters: 504 is a timeout, not a generic 5xx. A message that says “timeout” is a timeout even when the status is 200.
- 409, 404, 400, and other 5xx have their own classes.
- Payload excerpts are clipped and passed through the same masker as the logs.
- The dashboard filter is a query string: `/?class=rate_limit`.
- The test-event form signs the body on the server so a reviewer can try a status code without handling the HMAC by hand.
- The public webhook remains `POST /api/webhooks` with header `X-Signature`.

## Run it

```bash
npm install
npm test
npm run demo
npm start
```

`npm run demo` loads three sample incidents, prints a 429 answer with the runbook path, and exits. `npm start` serves `http://127.0.0.1:8790/`.

Live phrasing:

```bash
npm run live
```

Set `OPENAI_API_KEY` first. If the model omits the source path, the local draft is kept.

Runbooks are in `docs/`. Sample events are in `sample-data/events.json`. The demo signing string is local to this app and is not a production credential. Copy `.env.example` if you want to replace it with `WEBHOOK_SECRET`.
