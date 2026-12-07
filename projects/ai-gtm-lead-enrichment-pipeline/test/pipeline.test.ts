import assert from "node:assert/strict";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { parseLeadsCsv, readLeadsCsv } from "../src/csv.js";
import { loadSignalBook } from "../src/enrich.js";
import { demoClient } from "../src/llm.js";
import { ingestLeads } from "../src/pipeline.js";
import { buildReport } from "../src/report.js";
import { startServer } from "../src/server.js";
import { openStore } from "../src/store.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("sample csv is scored, deduped, and reviewed over HTTP", async () => {
  const csv = readLeadsCsv(path.join(root, "sample-data", "leads.csv"));
  assert.deepEqual(csv.errors, []);
  const broken = parseLeadsCsv("company,domain,contact_name,email,title,industry,employees,source\nA,a.example,Ann,not-an-email,VP,SaaS,10,x\n");
  assert.equal(broken.leads.length, 0);
  assert.equal(broken.errors.length, 1);

  const book = loadSignalBook(path.join(root, "sample-data", "signals.json"));
  const store = openStore(":memory:");
  const first = await ingestLeads(csv.leads, { store, book, client: demoClient });
  const second = await ingestLeads(csv.leads, { store, book, client: demoClient });
  assert.equal(first.created.length, 6);
  assert.equal(second.duplicates, 6);
  const report = buildReport(store);
  assert.equal(report.pending, 3);
  assert.equal(report.rejected, 3);
  assert.equal(report.gatePassRate, 0.5);
  const pending = store.list().find((lead) => lead.status === "pending_approval");
  assert.ok(pending);

  const server = await startServer(0, { store, book, client: demoClient, webhookToken: "demo-webhook-token" });
  const address = server.address();
  const port = address && typeof address !== "string" ? address.port : 0;
  const base = `http://127.0.0.1:${port}`;
  try {
    const denied = await fetch(`${base}/api/leads`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Webhook-Token": "nope" },
      body: JSON.stringify({ company: "Nope", domain: "nope.example", email: "a@nope.example", contactName: "Ann", industry: "SaaS", employees: 80, title: "VP", source: "webhook" }),
    });
    assert.equal(denied.status, 401);

    const accepted = await fetch(`${base}/api/leads`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Webhook-Token": "demo-webhook-token" },
      body: JSON.stringify({
        company: "Bright Ledger",
        domain: "bright.example",
        email: "lea@bright.example",
        contactName: "Lea Ortiz",
        industry: "SaaS",
        employees: 120,
        title: "VP Sales",
        source: "webhook",
      }),
    });
    assert.equal(accepted.status, 202);
    const created = store.list().find((lead) => lead.lead.email === "lea@bright.example");
    assert.equal(created?.status, "pending_approval");

    const approved = await fetch(`${base}/api/leads/${created?.id}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "approve" }),
    });
    assert.equal(approved.status, 200);
    const again = await fetch(`${base}/api/leads/${created?.id}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "reject" }),
    });
    assert.equal(again.status, 409);

    const page = await fetch(`${base}/`);
    const html = await page.text();
    assert.match(html, /Bright Ledger/);
    assert.match(html, /GTM lead review/);
    assert.equal((await (await fetch(`${base}/health`)).json()).ok, true);
    assert.equal(buildReport(store).approved, 1);
  } finally {
    await new Promise<void>((resolve, reject) => server.close((error) => (error ? reject(error) : resolve())));
    store.close();
  }
});
