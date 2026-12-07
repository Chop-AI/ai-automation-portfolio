import assert from "node:assert/strict";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { answerTicket } from "../src/assistant.js";
import { classify } from "../src/classify.js";
import { openStore } from "../src/db.js";
import { ingestRaw } from "../src/ingest.js";
import { mask } from "../src/log.js";
import { loadDocs, search } from "../src/rag.js";
import { startServer } from "../src/server.js";
import { sign, verify } from "../src/signature.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const secret = "demo-webhook-secret";

test("signature check rejects a missing or altered header", () => {
  const body = "{\"ok\":true}";
  const header = sign(secret, body);
  assert.equal(verify(secret, body, header), true);
  assert.equal(verify(secret, body, undefined), false);
  assert.equal(verify(secret, body, "abcd"), false);
  assert.equal(verify(secret, body + " ", header), false);
});

test("classifier covers auth, rate limit, timeout, and bad payloads", () => {
  assert.equal(classify({ status: 401, message: "", payloadValid: true }).failureClass, "auth");
  assert.equal(classify({ status: 429, message: "slow down", payloadValid: true }).failureClass, "rate_limit");
  assert.equal(classify({ status: 504, message: "gateway", payloadValid: true }).failureClass, "timeout");
  assert.equal(classify({ status: 200, message: "client timeout", payloadValid: true }).failureClass, "timeout");
  assert.equal(classify({ status: 400, message: "nope", payloadValid: false }).failureClass, "bad_payload");
  assert.equal(classify({ status: 500, message: "down", payloadValid: true }).failureClass, "upstream");
});

test("runbook search cites the rate-limit section and an example", async () => {
  const chunks = loadDocs(path.join(root, "docs"));
  const hits = search(chunks, "HTTP 429 Retry-After remaining budget", 3);
  assert.match(hits[0]?.chunk.path ?? "", /rate-limits/);
  const answer = await answerTicket("Customer webhook returns HTTP 429 and Retry-After.", chunks);
  assert.match(answer.answer, /docs\/rate-limits.md/);
  assert.match(answer.example ?? "", /curl/);
  const ignored = await answerTicket("HTTP 429", chunks, {
    live: true,
    apiKey: ["unit", "test"].join("-"),
    fetchImpl: async () => new Response(JSON.stringify({ choices: [{ message: { content: "Try again later with no source." } }] }), { status: 200 }),
  });
  assert.match(ignored.answer, /docs\/rate-limits.md/);
  assert.equal(mask(["s", "k", "-"].join("") + "live-example-value").includes("live-example"), false);
});

test("signed events are stored and a bad signature is dropped", async () => {
  const store = openStore(":memory:");
  const chunks = loadDocs(path.join(root, "docs"));
  const raw = JSON.stringify({ source: "billing-sync", status: 429, message: "HTTP 429 retry-after 2", payload: { op: "import" } });
  const rejected = ingestRaw(raw, "not-a-signature", secret, store);
  assert.equal(rejected.status, 401);
  assert.equal(store.list().length, 0);
  const accepted = ingestRaw(raw, sign(secret, raw), secret, store);
  assert.equal(accepted.status, 202);
  assert.equal(store.list()[0]?.failureClass, "rate_limit");
  const broken = ingestRaw("{", sign(secret, "{"), secret, store);
  assert.equal(broken.status, 400);
  assert.equal(store.list({ failureClass: "bad_payload" }).length, 1);

  const server = await startServer(0, { store, chunks, secret, live: false });
  const address = server.address();
  const port = address && typeof address !== "string" ? address.port : 0;
  try {
    const page = await fetch(`http://127.0.0.1:${port}/?class=rate_limit`);
    const html = await page.text();
    assert.match(html, /billing-sync/);
    assert.doesNotMatch(html, /The body was not JSON/);
    const health = await fetch(`http://127.0.0.1:${port}/health`);
    assert.equal((await health.json()).ok, true);
    const assistant = await fetch(`http://127.0.0.1:${port}/api/assistant`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticket: "signature mismatch on the webhook" }),
    });
    const body = await assistant.json() as { answer: string };
    assert.match(body.answer, /docs\/webhooks.md/);
  } finally {
    await new Promise<void>((resolve, reject) => server.close((error) => (error ? reject(error) : resolve())));
    store.close();
  }
});
