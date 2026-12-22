# Tamerlan Khapaev — AI Automation, Integrations & Internal Tools


> **Live Interactive Demo (no install required):** [https://chop-ai.github.io/ai-automation-portfolio/](https://chop-ai.github.io/ai-automation-portfolio/)  
> All 7 systems can be tested directly in the browser on real sample datasets without running code locally.

Portfolio of small, runnable systems for the work I want to keep doing: LLM workflows with a schema and a human gate, API integrations that survive rate limits, and internal tools that make failures diagnosable.

Every project runs locally in demo mode. No paid API key, no client export, and no production token is required.

## Projects

| Project | Business problem | Stack | What to look at | Folder |
| --- | --- | --- | --- | --- |
| YouTube niche research agent | Automate European YouTube niche & subniche discovery without manual channel spreadsheets | Python, Playwright, Vision LLM, openpyxl | Localized queries, parallel HTTP prefetch, 9-frame visual QA, single-tab watch training, semantic clustering, 4-sheet Excel report | [projects/youtube-niche-research-agent](projects/youtube-niche-research-agent) |
| Marketplace inventory sync | Stop hand-editing a seller cabinet and stop zeroing stock when the warehouse file is bad | TypeScript, SQLite, HTTP | CSV validation, conditional batches, 429 retry, 400 split, traceability codes, status page | [projects/marketplace-inventory-sync](projects/marketplace-inventory-sync) |
| Content automation pipeline | Turn three short-form lines into one plan → QA → render → queue path | Python, SQLite | Structured plans, channel rules, retries, fingerprint dedupe, mock render | [projects/content-automation-pipeline](projects/content-automation-pipeline) |
| Multi-channel video publisher | Pace scheduled multi-channel uploads without duplicate posts or broken episode pairs | Python | Slot quotas, short+long package pairing, metadata caps, idempotent done markers, error isolation, archiving | [projects/multi-channel-video-publisher](projects/multi-channel-video-publisher) |
| Pipeline ops dashboard | See which worker is healthy, stalled, or already in error | Python, local HTTP | Heartbeat rules, log masking, filters | [projects/pipeline-ops-dashboard](projects/pipeline-ops-dashboard) |
| GTM lead enrichment | Score a lead list and hold the first email until a person approves it | TypeScript, Zod, SQLite | ICP score, schema retries, webhook auth, review UI | [projects/ai-gtm-lead-enrichment-pipeline](projects/ai-gtm-lead-enrichment-pipeline) |
| Webhook triage and RAG support | Classify integration failures and answer from a runbook with sources | TypeScript, SQLite, BM25 | HMAC, incident classes, cited answers, dashboard | [projects/api-webhook-triage-and-rag-support](projects/api-webhook-triage-and-rag-support) |

The content pipeline and the ops board are the shareable form of six workstation lines (narrative long-form plus short, meme compilation, story cutdown) and the health page that watched them. Media files, account exports, and publisher tokens stayed on the workstation.

The inventory sync is the shareable form of an FBS stock service: same ideas (diff, batches, retries, codes, a status page), synthetic warehouses, and a mock seller API.

## Quick start

Clone the repo, then run one project. Each folder has its own tests.

```bash
cd projects/youtube-niche-research-agent
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/demo.py
```

```bash
cd projects/multi-channel-video-publisher
python -m unittest discover -s tests -v
python -m publisher demo
```

```bash
cd projects/marketplace-inventory-sync
npm install
npm test
npm run demo
```

```bash
cd projects/content-automation-pipeline
python -m unittest discover -s tests -v
python -m pipeline demo
```

```bash
cd projects/pipeline-ops-dashboard
python -m unittest discover -s tests -v
python -m dashboard --once
```

```bash
cd projects/ai-gtm-lead-enrichment-pipeline
npm install
npm test
npm run demo
```

```bash
cd projects/api-webhook-triage-and-rag-support
npm install
npm test
npm run demo
```

Node.js 22.18 or newer (Node 24 is what I use) and Python 3.11 or newer. Demo servers bind to `127.0.0.1`.

A security scan over the tree lives at `scripts/security-scan.mjs`. The same checks are written up for GitHub Actions in `scripts/github-actions-example.yml`. Copy that file to `.github/workflows/test.yml` when you want them to run on every push.

## Contact

Tamerlan Khapaev  
Email: tamerlanhapaev08@gmail.com  
Telegram: [@ufpng](https://t.me/ufpng)
