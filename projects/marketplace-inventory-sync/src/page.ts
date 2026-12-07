import type { Snapshot } from "./db.js";

export function renderPage(snapshot: Snapshot): string {
  const run = snapshot.run;
  const title = run ? `Run #${run.id} · ${escapeHtml(run.status)}` : "No runs yet";
  const warning = run?.warning ? `<p class="warn">${escapeHtml(run.warning)}</p>` : "";
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="8">
  <title>Marketplace inventory sync</title>
  <style>
    :root { color-scheme: dark; }
    body { margin: 0; font: 15px/1.45 "Segoe UI", sans-serif; background: #0f1419; color: #e7ecf1; }
    main { max-width: 980px; margin: 0 auto; padding: 28px 20px 64px; }
    h1 { font-size: 1.4rem; margin: 0 0 6px; }
    h2 { font-size: 1rem; margin: 28px 0 8px; }
    p, td, th { color: #c5d0da; }
    .muted { color: #8ea0b0; }
    .warn { background: #3a2a12; color: #f3d7a1; padding: 10px 12px; border-radius: 8px; }
    .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-top: 16px; }
    .card { background: #1a232d; border-radius: 10px; padding: 12px; }
    .card b { display: block; font-size: 1.3rem; color: white; }
    table { width: 100%; border-collapse: collapse; background: #1a232d; border-radius: 10px; overflow: hidden; }
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #2a3846; vertical-align: top; }
    th { color: #9fb0c0; font-weight: 600; }
    code { color: #9ad7c4; }
  </style>
</head>
<body>
  <main>
    <h1>Marketplace inventory sync</h1>
    <p class="muted">${title}${run ? ` · mode ${escapeHtml(run.mode)} · file ${escapeHtml(run.fileStatus ?? "-")}` : ""}</p>
    ${warning}
    <section class="cards">
      <div class="card"><b>${run?.updated ?? 0}</b>updated</div>
      <div class="card"><b>${run?.matched ?? 0}</b>already matched</div>
      <div class="card"><b>${run?.problems ?? 0}</b>rejected rows</div>
      <div class="card"><b>${run?.errors ?? 0}</b>write errors</div>
      <div class="card"><b>${snapshot.codePool.free}/${snapshot.codePool.total}</b>free traceability codes</div>
    </section>
    <h2>Warehouses</h2>
    ${table(
      ["Warehouse", "Updated", "Matched", "Problems", "Errors", "Note"],
      snapshot.warehouses.map((row) => [row.warehouseName, row.updated, row.matched, row.problems, row.errors, row.skipped ?? "written"]),
    )}
    <h2>Rejected rows</h2>
    ${table(
      ["Warehouse", "Barcode", "Reason", "Detail"],
      snapshot.problems.map((row) => [row.warehouse, row.barcode, row.reason, row.detail ?? ""]),
    )}
    <h2>Traceability</h2>
    ${table(
      ["Order", "Barcode", "Status", "Detail"],
      snapshot.marking.map((row) => [row.orderId, row.sku, row.status, row.detail ?? ""]),
    )}
    <h2>Errors</h2>
    ${table(
      ["Size", "Message"],
      snapshot.errors.map((row) => [row.chrtId ?? "-", row.message]),
    )}
    <p class="muted">Bound to 127.0.0.1. Refresh shows the latest pass. Codes and tokens are not printed in full.</p>
  </main>
</body>
</html>`;
}

function table(headers: string[], rows: (string | number | null)[][]): string {
  const head = headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("");
  if (rows.length === 0) return `<table><tr>${head}</tr><tr><td colspan="${headers.length}">None</td></tr></table>`;
  const body = rows
    .map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(String(cell ?? ""))}</td>`).join("")}</tr>`)
    .join("");
  return `<table><tr>${head}</tr>${body}</table>`;
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => {
    if (char === "&") return "&amp;";
    if (char === "<") return "&lt;";
    if (char === ">") return "&gt;";
    if (char === "\"") return "&quot;";
    return "&#39;";
  });
}
