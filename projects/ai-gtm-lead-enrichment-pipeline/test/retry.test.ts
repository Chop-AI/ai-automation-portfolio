import assert from "node:assert/strict";
import http from "node:http";
import test from "node:test";
import { fetchRemoteSignals } from "../src/enrich.js";
import { assessLead, completeWithProvider, demoClient, extractProviderText } from "../src/llm.js";
import { SchemaError, withRetry } from "../src/retry.js";
import type { Lead, Signals } from "../src/types.js";

const lead: Lead = {
  company: "Example Co",
  domain: "northwind.example",
  contactName: "Avery Stone",
  email: "avery@northwind.example",
  title: "VP",
  industry: "SaaS",
  employees: 180,
  source: "test",
};
const signals: Signals = { tech: ["hubspot"], hiring: ["RevOps Manager"], news: ["Second pod"] };

test("invalid model JSON is retried and a hard 400 is not", async () => {
  let calls = 0;
  const sleeps: number[] = [];
  const assessment = await assessLead(lead, signals, {
    async complete() {
      calls += 1;
      if (calls === 1) return "not-json";
      return demoClient.complete(lead, signals);
    },
  }, async (ms) => {
    sleeps.push(ms);
  });
  assert.equal(calls, 2);
  assert.equal(sleeps.length, 1);
  assert.equal(assessment.icpScore, 95);

  await assert.rejects(
    () => withRetry(async () => {
      throw new Error("model HTTP 400");
    }, 3, async () => {}),
    /400/,
  );
});

test("provider text extraction and a 429 retry stay off the network", async () => {
  assert.equal(extractProviderText("openai", { choices: [{ message: { content: "{\"ok\":true}" } }] }), "{\"ok\":true}");
  assert.equal(extractProviderText("anthropic", { content: [{ text: "hello" }] }), "hello");
  assert.equal(extractProviderText("gemini", { candidates: [{ content: { parts: [{ text: "gem" }] } }] }), "gem");

  let calls = 0;
  const text = await withRetry(() => completeWithProvider({
    provider: "openai",
    apiKey: ["unit", "test"].join("-"),
    model: "demo",
    prompt: "score",
    baseUrl: "http://model.example/v1/chat/completions",
    fetchImpl: async () => {
      calls += 1;
      if (calls === 1) return new Response("slow", { status: 429 });
      return new Response(JSON.stringify({ choices: [{ message: { content: "{\"icpScore\":80}" } }] }), { status: 200 });
    },
  }), 3, async () => {});
  assert.equal(calls, 2);
  assert.match(text, /icpScore/);
});

test("remote enrichment reads a local fixture server", async () => {
  const server = http.createServer((req, res) => {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ tech: ["segment"], hiring: ["RevOps Manager"], news: ["local"] }));
    void req;
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  const port = address && typeof address !== "string" ? address.port : 0;
  try {
    const found = await fetchRemoteSignals(`http://127.0.0.1:${port}`, "northwind.example");
    assert.deepEqual(found.tech, ["segment"]);
  } finally {
    await new Promise<void>((resolve, reject) => server.close((error) => (error ? reject(error) : resolve())));
  }
});

void SchemaError;
