from __future__ import annotations

from html import escape
from typing import Any


def render(summary: dict[str, Any], lane: str = "", status: str = "") -> str:
    counts = summary["counts"]
    rows = []
    for worker in summary["workers"]:
        logs = "<br>".join(escape(str(line)) for line in worker.get("log_tail") or [])
        error = escape(str(worker.get("last_error") or ""))
        rows.append(
            "<tr>"
            f"<td>{escape(str(worker.get('name')))}</td>"
            f"<td>{escape(str(worker.get('lane')))}</td>"
            f"<td class='{escape(str(worker['status']))}'>{escape(str(worker['status']))}</td>"
            f"<td>{escape(str(worker.get('queue_depth', 0)))}</td>"
            f"<td>{escape(str(worker.get('heartbeat_at')))}</td>"
            f"<td>{error}</td>"
            f"<td>{logs}</td>"
            "</tr>"
        )
    body = "\n".join(rows) or "<tr><td colspan='7'>No workers match this filter.</td></tr>"
    lanes = ["", "content", "integration", "support"]
    states = ["", "healthy", "stalled", "error"]
    lane_links = " ".join(_link("lane", value, lane, status) for value in lanes)
    state_links = " ".join(_link("status", value, lane, status) for value in states)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="10">
  <title>Pipeline ops</title>
  <style>
    body {{ margin: 0; font: 15px/1.45 "Segoe UI", sans-serif; background: #101418; color: #e6edf3; }}
    main {{ max-width: 1100px; margin: 0 auto; padding: 28px 18px 48px; }}
    h1 {{ font-size: 1.4rem; margin-bottom: 4px; }}
    a {{ color: #8fd0c6; margin-right: 10px; }}
    .cards {{ display: flex; gap: 10px; margin: 16px 0; }}
    .card {{ background: #1c242c; border-radius: 10px; padding: 12px 16px; min-width: 110px; }}
    .card b {{ display: block; font-size: 1.3rem; }}
    table {{ width: 100%; border-collapse: collapse; background: #1c242c; }}
    th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #2c3944; vertical-align: top; }}
    .healthy {{ color: #8fd0a8; }}
    .stalled {{ color: #e6c07b; }}
    .error {{ color: #f0a0a0; }}
    .muted {{ color: #93a3b3; }}
  </style>
</head>
<body>
  <main>
    <h1>Pipeline ops</h1>
    <p class="muted">Local worker health. Heartbeats older than 15 minutes are stalled. A recorded error wins over a fresh heartbeat.</p>
    <section class="cards">
      <div class="card"><b>{counts.get("healthy", 0)}</b>healthy</div>
      <div class="card"><b>{counts.get("stalled", 0)}</b>stalled</div>
      <div class="card"><b>{counts.get("error", 0)}</b>error</div>
    </section>
    <p>Lane: {lane_links}</p>
    <p>Status: {state_links}</p>
    <table>
      <tr><th>Worker</th><th>Lane</th><th>Status</th><th>Queue</th><th>Heartbeat</th><th>Last error</th><th>Log</th></tr>
      {body}
    </table>
  </main>
</body>
</html>"""


def _link(kind: str, value: str, lane: str, status: str) -> str:
    selected = {"lane": lane, "status": status}
    selected[kind] = value
    query = "&".join(f"{key}={item}" for key, item in selected.items() if item)
    label = value or "all"
    href = "/" if not query else f"/?{query}"
    return f"<a href='{escape(href)}'>{escape(label)}</a>"
