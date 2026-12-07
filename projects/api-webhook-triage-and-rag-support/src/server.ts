import http from "node:http";
import { answerTicket } from "./assistant.js";
import type { Store } from "./db.js";
import { ingestRaw } from "./ingest.js";
import type { Chunk } from "./rag.js";
import { sign } from "./signature.js";

export interface ServerDeps {
  store: Store;
  chunks: Chunk[];
  secret: string;
  live: boolean;
  apiKey?: string;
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
  if (req.method === "GET" && url.pathname === "/api/incidents") {
    send(res, 200, {
      incidents: deps.store.list({
        failureClass: url.searchParams.get("class") ?? undefined,
        source: url.searchParams.get("source") ?? undefined,
      }),
    });
    return;
  }
  if (req.method === "GET" && url.pathname === "/") {
    const html = renderPage(deps, url.searchParams.get("class") ?? "", url.searchParams.get("source") ?? "");
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" });
    res.end(html);
    return;
  }
  if (req.method === "POST" && url.pathname === "/api/webhooks") {
    const raw = await readBody(req);
    const result = ingestRaw(raw, req.headers["x-signature"]?.toString(), deps.secret, deps.store);
    send(res, result.status, result.body);
    return;
  }
  if (req.method === "POST" && url.pathname === "/api/assistant") {
    const body = asRecord(JSON.parse(await readBody(req) || "{}"));
    const ticket = String(body?.ticket ?? "").trim();
    if (!ticket) {
      send(res, 400, { error: "ticket is required" });
      return;
    }
    const answer = await answerTicket(ticket, deps.chunks, { live: deps.live, apiKey: deps.apiKey });
    send(res, 200, answer);
    return;
  }
  if (req.method === "POST" && url.pathname === "/api/test-event") {
    const body = asRecord(JSON.parse(await readBody(req) || "{}"));
    const event = {
      source: String(body?.source ?? "manual"),
      status: Number(body?.status ?? 500),
      message: String(body?.message ?? ""),
      payload: { note: "dashboard test" },
    };
    const raw = JSON.stringify(event);
    const result = ingestRaw(raw, sign(deps.secret, raw), deps.secret, deps.store);
    send(res, result.status, result.body);
    return;
  }
  send(res, 404, { error: "not found" });
}

function renderPage(deps: ServerDeps, failureClass: string, source: string): string {
  const incidents = deps.store.list({ failureClass: failureClass || undefined, source: source || undefined });
  const rows = incidents.map((incident) => `<tr>
    <td>${incident.id}</td>
    <td>${escapeHtml(incident.source)}</td>
    <td>${incident.statusCode ?? ""}</td>
    <td>${escapeHtml(incident.failureClass)}</td>
    <td>${escapeHtml(incident.summary)}</td>
    <td>${escapeHtml(incident.payloadExcerpt)}</td>
  </tr>`).join("");
  const classes = ["", "auth", "rate_limit", "timeout", "bad_payload", "conflict", "upstream", "unknown"];
  const links = classes.map((name) => {
    const query = new URLSearchParams();
    if (name) query.set("class", name);
    if (source) query.set("source", source);
    const href = query.size ? `/?${query.toString()}` : "/";
    return `<a href="${href}">${escapeHtml(name || "all")}</a>`;
  }).join(" ");
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Webhook triage</title>
  <style>
    body { margin: 0; font: 15px/1.45 "Segoe UI", sans-serif; background: #101418; color: #e7eef5; }
    main { max-width: 980px; margin: 0 auto; padding: 28px 18px 64px; }
    a { color: #8fd0c6; margin-right: 10px; }
    table { width: 100%; border-collapse: collapse; background: #1b242d; }
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #2d3b48; vertical-align: top; }
    form, textarea, input, button { font: inherit; }
    textarea { width: 100%; min-height: 90px; }
    pre { white-space: pre-wrap; background: #1b242d; padding: 12px; border-radius: 8px; }
  </style>
</head>
<body>
  <main>
    <h1>Webhook triage</h1>
    <p>Signed events are stored and classified. The assistant answers from the local runbooks.</p>
    <p>Class: ${links}</p>
    <table>
      <tr><th>Id</th><th>Source</th><th>Status</th><th>Class</th><th>Summary</th><th>Excerpt</th></tr>
      ${rows || "<tr><td colspan='6'>No incidents.</td></tr>"}
    </table>
    <h2>Send a test event</h2>
    <form id="event">
      <input name="source" value="manual-check" required>
      <input name="status" value="429" required>
      <input name="message" value="HTTP 429 retry-after 2 seconds" required>
      <button type="submit">Ingest</button>
    </form>
    <h2>Ask the runbook assistant</h2>
    <form id="ask">
      <textarea name="ticket" required>Customer webhook returns HTTP 429 and Retry-After. What should we change?</textarea>
      <button type="submit">Ask</button>
    </form>
    <pre id="answer"></pre>
  </main>
  <script>
    document.getElementById("event").addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(event.target).entries());
      data.status = Number(data.status);
      const response = await fetch("/api/test-event", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
      if (!response.ok) alert(await response.text());
      else location.reload();
    });
    document.getElementById("ask").addEventListener("submit", async (event) => {
      event.preventDefault();
      const ticket = new FormData(event.target).get("ticket");
      const response = await fetch("/api/assistant", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ticket }) });
      const body = await response.json();
      document.getElementById("answer").textContent = body.answer || body.error;
    });
  </script>
</body>
</html>`;
}

function send(res: http.ServerResponse, status: number, body: unknown): void {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify(body));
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
