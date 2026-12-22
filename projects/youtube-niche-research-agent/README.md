# YouTube niche research agent

Desktop Python application that automates YouTube niche and subniche discovery across four European markets (Germany, Poland, France, Spain): localized query generation, live YouTube search, channel and 5-video metric screening, 9-frame multimodal vision QA, single-session recommendation training, semantic subniche clustering, and a styled 4-sheet Excel report.

Demo mode runs the real scoring, screening, and Excel report generator against deterministic synthetic fixtures. No API key and no live browser launch are required.

## Before → after

| Before | After |
| --- | --- |
| Analysts manually translated queries, checked dozens of channels, counted views vs. subscribers, and copied links into spreadsheets for hours. | One Tkinter run adapts queries to the target country, filters 8–60 min videos from the last 92 days, verifies 5 recent videos, and outputs a styled 4-sheet `.xlsx` report. |
| Sequential Playwright page loads took ~25 minutes per run and polled DOM/ARIA selectors on every frame of playback. | Thread-safe HTTP prefetch with synced browser cookies, parallel 5-video fetching, background lookahead during the 40-second training watch, and instant ad-check exit cut end-to-end runtime by **3.2×** while keeping one clean YouTube session. |
| LLM phrasing drift split identical niches into separate singletons and rejected strong channels on noisy visual heuristics. | Conservative semantic clustering (`group_subniches.md`) merges synonymous specializations using sample titles, while `face_on_thumbnail` acts as a soft score penalty (`-1.5`) rather than a hard fail. |
| A single playback stall or unavailable video could drop an otherwise passing channel or mark the whole run failed. | Passing channels are preserved with explicit status flags; unavailable videos, hidden subscribers, method rejections, and technical errors are cleanly separated. |

## Architecture

```mermaid
flowchart LR
  ui[Tkinter UI / CLI] --> q[LLM Query Localization]
  q --> yt[Single-Tab Chromium YouTube]
  yt --> pre[Parallel HTTP Prefetch Pool]
  pre --> num[Numeric Gate: >=10k subs, 5 videos, views > subs]
  num --> ai[LLM Subniche & Language Judge]
  ai --> vis[9-Frame Vision QA: slideshow/kids/lang/face]
  vis --> watch[40s Single-Tab Watch + Background Lookahead]
  watch --> rec[Similar Sidebar + Home Recommendations]
  rec --> grp[Semantic Subniche Grouping]
  grp --> xlsx[4-Sheet Styled Excel Report]
```

Hard selection rules (never overridden by average scores):
- **Videos:** 8–60 minutes, published within 92 days (search), 5 qualifying non-Shorts videos per channel.
- **Growth signal:** `>= 10,000` subscribers (`> 100k` or verified routed to manual review) and at least 1 thematic video strictly exceeding subscriber count.
- **Visual QA:** 9 frames (3 start / 3 middle / 3 end) + thumbnail; hard fail on `slideshow_share > 0.33`, kids content, or language mismatch; `face_on_thumbnail` lowers the 1–10 score by `1.5` points without hard-rejecting.

## Stack

- Python 3.11+, Playwright (Chromium), `requests` connection pool + `ThreadPoolExecutor`
- OpenAI-compatible multimodal Chat Completions (`jetapi_client.py`)
- `openpyxl` (4-sheet color-coded `.xlsx` with numeric clickable hyperlinks), Pillow, Tkinter

## Edge cases

- Localized YouTube counts and dates across German, Polish, French, and Spanish (`yt_parse.py`), including dot-abbreviations (`tys.`, `Tsd.`, `Mio.`) and non-breaking spaces.
- Off-topic YouTube recommendation shelves (`shelfRenderer` / `ytd-shelf-renderer`) excluded from search results so foreign or unrelated viral cards cannot pollute the channel queue.
- `_play_seconds_once()` separates `last_progress` from `last_resume`, checks stream stall before retrying, ignores pause/ad/seek jumps, and falls back cleanly on reload if an MSE buffer stalls after 9-frame capture.
- Hidden subscriber counts are distinguished from header parse failures using structured `pageHeaderViewModel` metadata merged with live DOM.

## Run it

From this folder:

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/demo.py
```

The offline demo writes a styled 4-sheet workbook to `out/demo_youtube_niche_report.xlsx` (`out/` is gitignored).

For live YouTube + LLM mode, copy `.env.example` to `.env`, set `JETAPI_API_KEY`, install Playwright Chromium (`playwright install chromium`), and launch:

```bash
python scripts/app.py
```
