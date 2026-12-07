import http from "node:http";
import { tokensMatch } from "./auth.js";
import { ingestLeads } from "./pipeline.js";
import { buildReport, formatReport } from "./report.js";
import type { SignalBook } from "./enrich.js";
import type { LlmClient } from "./llm.js";
import type { Store } from "./store.js";
import type { Lead } from "./types.js";

export interface ServerDeps {
  store: Store;
  book: SignalBook;
  client: LlmClient;
  webhookToken: string;
  enrichmentBaseUrl?: string;
}

export function startServer(port: number, deps: ServerDeps): Promise<http.Server> {
  const server = http.createServer((req, res) => {
    void handle(req, res, deps).catch((error) => {
      const message = error instanceof Error ? error.message : "request failed";
      send(res, 500, { error: message });
    });
  });
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => resolve(server));
  });
}

async function handle(req: http.IncomingMessage, res: http.ServerResponse, deps: ServerDeps): Promise<void> {
  const url = new URL(req.url ?? "/", "http://127.0.0.1");
  if (req.method === "GET" && url.pathname === "/health") {
    send(res, 200, { ok: true });
    return;
  }
  if (req.method === "GET" && url.pathname === "/api/report") {
    send(res, 200, buildReport(deps.store));
    return;
  }
  if (req.method === "GET" && url.pathname === "/api/leads") {
    send(res, 200, { leads: deps.store.list() });
    return;
  }
  if (req.method === "GET" && url.pathname === "/") {
    const html = renderPage(deps.store);
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" });
    res.end(html);
    return;
  }
  const decision = url.pathname.match(/^\/api\/leads\/(\d+)\/decision$/);
  if (req.method === "POST" && decision) {
    const body = asRecord(JSON.parse(await readBody(req) || "{}"));
    const action = body?.action === "approve" ? "approved" : body?.action === "reject" ? "rejected" : null;
    if (!action) {
      send(res, 400, { error: "action must be approve or reject" });
      return;
    }
    const updated = deps.store.decide(Number(decision[1]), action, action === "approved" ? "approved by reviewer" : "rejected by reviewer");
    if (!updated) {
      send(res, 409, { error: "lead is not waiting for approval" });
      return;
    }
    send(res, 200, updated);
    return;
  }
  if (req.method === "POST" && (url.pathname === "/api/leads" || url.pathname === "/api/manual")) {
    if (url.pathname === "/api/leads" && !tokensMatch(deps.webhookToken, req.headers["x-webhook-token"]?.toString())) {
      send(res, 401, { error: "webhook token was rejected" });
      return;
    }
    const parsed = JSON.parse(await readBody(req) || "{}") as unknown;
    const leads = normalizeIncoming(parsed);
    if (leads.length === 0) {
      send(res, 400, { error: "no leads in the body" });
      return;
    }
    const result = await ingestLeads(leads, deps);
    send(res, 202, { ...result, report: buildReport(deps.store) });
    return;
  }
  send(res, 404, { error: "not found" });
}

function normalizeIncoming(value: unknown): Lead[] {
  const record = asRecord(value);
  const list = Array.isArray(value) ? value : Array.isArray(record?.leads) ? record.leads : record ? [record] : [];
  const leads: Lead[] = [];
  for (const item of list) {
    const row = asRecord(item);
    if (!row) continue;
    const email = String(row.email ?? "").trim().toLowerCase();
    const employees = Number(row.employees);
    if (!email.includes("@") || !Number.isInteger(employees)) continue;
    leads.push({
      company: String(row.company ?? ""),
      domain: String(row.domain ?? "").trim().toLowerCase(),
      contactName: String(row.contactName ?? row.contact_name ?? ""),
      email,
      title: String(row.title ?? ""),
      industry: String(row.industry ?? ""),
      employees,
      source: String(row.source ?? "webhook"),
    });
  }
  return leads;
}

function renderPage(store: Store): string {
  const report = buildReport(store);
  const rows = store.list().map((lead) => {
    const actions = lead.status === "pending_approval"
      ? `<button data-id="${lead.id}" data-action="approve">Approve</button> <button data-id="${lead.id}" data-action="reject">Reject</button>`
      : "";
    return `<tr>
      <td>${escapeHtml(lead.lead.company)}</td>
      <td>${lead.assessment.icpScore}</td>
      <td>${escapeHtml(lead.status)}</td>
      <td>${escapeHtml(lead.reason ?? "")}</td>
      <td>${escapeHtml(lead.assessment.subject)}</td>
      <td>${actions}</td>
    </tr>`;
  }).join("");
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>GTM lead review</title>
  <style>
    body { margin: 0; font: 15px/1.45 "Segoe UI", sans-serif; background: #101418; color: #e7eef5; }
    main { max-width: 980px; margin: 0 auto; padding: 28px 18px 64px; }
    table { width: 100%; border-collapse: collapse; background: #1b242d; }
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #2d3b48; vertical-align: top; }
    button, input, select { font: inherit; }
    .cards { display: flex; gap: 10px; margin: 12px 0 18px; }
    .card { background: #1b242d; border-radius: 10px; padding: 12px 14px; min-width: 120px; }
    .card b { display: block; font-size: 1.3rem; }
    form { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
    pre { white-space: pre-wrap; color: #b7c6d4; }
  </style>
</head>
<body>
  <main>
    <h1>GTM lead review</h1>
    <p>High scores wait here. Rejected leads stay in the log with a reason.</p>
    <section class="cards">
      <div class="card"><b>${report.pending}</b>pending</div>
      <div class="card"><b>${report.rejected}</b>rejected</div>
      <div class="card"><b>${report.approved}</b>approved</div>
      <div class="card"><b>${Math.round(report.gatePassRate * 100)}%</b>gate pass</div>
    </section>
    <pre>${escapeHtml(formatReport(report))}</pre>
    <h2>Add a lead</h2>
    <form id="manual">
      <input name="company" placeholder="Company" required>
      <input name="domain" placeholder="domain.example" required>
      <input name="email" placeholder="person@domain.example" required>
      <input name="contactName" placeholder="Contact name" required>
      <input name="industry" placeholder="SaaS" required>
      <input name="employees" placeholder="120" required>
      <button type="submit">Score</button>
    </form>
    <table>
      <tr><th>Company</th><th>ICP</th><th>Status</th><th>Reason</th><th>Subject</th><th></th></tr>
      ${rows || "<tr><td colspan='6'>No leads yet.</td></tr>"}
    </table>
  </main>
  <script>
    async function send(url, body) {
      const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!response.ok) alert(await response.text());
      else location.reload();
    }
    document.getElementById("manual").addEventListener("submit", (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(event.target).entries());
      data.employees = Number(data.employees);
      data.title = "Reviewer entry";
      data.source = "manual";
      send("/api/manual", data);
    });
    document.body.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-id]");
      if (!button) return;
      send("/api/leads/" + button.dataset.id + "/decision", { action: button.dataset.action });
    });
  </script>
</body>
</html>`;
}

function send(res: http.ServerResponse, status: number, body: unknown): void {
  const payload = JSON.stringify(body);
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(payload);
}

function readBody(req: http.IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk) => chunks.push(Buffer.from(chunk)));
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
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
