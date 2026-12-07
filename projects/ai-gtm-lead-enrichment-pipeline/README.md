# AI GTM lead enrichment pipeline

An autonomous pass that turns a CSV or a webhook into an ICP score, a short list of pains, and a first-touch draft. High scores wait for a person. Low scores are stored with the reason they were rejected.

Demo mode uses a deterministic scorer and a local signal book. It does not call OpenAI, Anthropic, or Gemini.

## Before → after

| Before | After |
| --- | --- |
| A rep copied company names into a model chat and pasted whatever came back. | Every lead is enriched, scored 0–100, and checked against a JSON schema before it can be queued. |
| A bad fit still received a polished email. | Scores under 70, and any explicit disqualify reason, are rejected and logged. |
| Nobody could see how much of the list was worth a human review. | The report shows pending, rejected, approved, and the gate pass rate. |
| The same address could be enrolled twice. | The email is the idempotency key. |

## Architecture

```mermaid
flowchart LR
  csv[CSV or webhook] --> enrich[Signal book or enrichment API]
  enrich --> llm[Schema-checked assessment]
  llm --> gate{Score and disqualify rules}
  gate -->|pass| queue[Approval queue]
  gate -->|fail| reject[Rejected with reason]
  queue --> ui[Local review page]
  reject --> db[(SQLite)]
  ui --> db
```

The demo client fills the same schema a live model must return: `icpScore`, `pains`, `tone`, `subject`, `body`, `disqualifyReason`. Zod rejects a score outside 0–100, an empty pain list, or a draft that is too short. Invalid JSON is retried. An HTTP 400 from a provider is not.

## Stack

- Node.js 22.18+ and TypeScript
- Zod 4 for the assessment schema
- `node:sqlite`, `node:http`, `node:test`
- Optional live calls to OpenAI, Anthropic, or Gemini

## Edge cases

- CSV header must be `company,domain,contact_name,email,title,industry,employees,source`. A bad email or employee count is skipped and reported.
- Unknown domains get a stable synthetic signal so the demo still runs. A configured enrichment URL is used instead when `ENRICHMENT_BASE_URL` is set. HTTP 429 and 5xx from that URL are retryable.
- Personal and tiny inboxes in the sample (`@gmail.example`, under 5 employees) are disqualified.
- A small agency is scored and then rejected for a low ICP, not deleted.
- Webhook requests must send `X-Webhook-Token`. The compare is constant-time. The review form uses `/api/manual` on localhost and does not require the caller to paste the token.
- Approve and reject only apply to `pending_approval`. A second decision returns 409.
- Logs pass through a masker for key-shaped strings. The provider key is sent as a header and is not written into the prompt body.

## Run it

```bash
npm install
npm test
npm run demo
npm start
```

`npm run demo` prints the gate report and exits. `npm start` serves the review page at `http://127.0.0.1:8788/`. Both bind to `127.0.0.1`.

Live model, after you export a provider key:

```bash
npm run live
```

The first non-empty key among `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and `GEMINI_API_KEY` is used. Copy `.env.example` for the names. Sample companies in `sample-data/` are fictional and use `.example` addresses.
