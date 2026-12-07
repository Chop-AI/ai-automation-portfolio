import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { loadConfig } from "../src/config.js";
import { openStore } from "../src/db.js";
import { HttpMarketplace } from "../src/http-api.js";
import { demoMarkingFile, demoState, startMock } from "../src/mock-server.js";
import { formatReport, runSync } from "../src/sync.js";
import { startStatusServer } from "../src/server.js";

test("demo mode syncs the sample file against the local mock seller API", async () => {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
  const csvPath = path.join(root, "sample-data", "stocks.csv");
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sync-http-"));
  const codes = path.join(dir, "codes.txt");
  fs.writeFileSync(codes, demoMarkingFile(), "utf8");
  const token = "demo-marketplace-token";
  const state = demoState(token);
  const mock = await startMock(state, 0);
  const config = loadConfig({ DEMO_MODE: "true" }, root, true);
  const store = openStore(path.join(dir, "sync.db"));
  try {
    const report = await runSync({
      config: {
        ...config,
        token,
        contentApiUrl: mock.url,
        marketplaceApiUrl: mock.url,
        stocksCsvPath: csvPath,
        sgtinCodesPath: codes,
        dbPath: path.join(dir, "sync.db"),
        logFile: path.join(dir, "http.log"),
      },
      api: new HttpMarketplace(
        { token, contentApiUrl: mock.url, marketplaceApiUrl: mock.url },
        null,
        fetch,
        async () => {},
      ),
      store,
    });
    assert.equal(report.updated, 3);
    assert.equal(report.matched, 1);
    assert.equal(state.stocks["910001"]?.["501"], 15);
    assert.equal(state.stocks["910002"]?.["503"], 8);
    assert.equal(state.stocks["910002"]?.["502"], 6);
    assert.equal(state.sgtins["9001"]?.includes("DEMO000001"), true);
    assert.equal(state.sgtins["9002"], undefined);
    assert.equal(report.marking.find((row) => row.orderId === "9002")?.status, "waiting_code");
    assert.match(formatReport(report), /Main DC/);
    const server = await startStatusServer(0, store);
    const address = server.address();
    const port = address && typeof address !== "string" ? address.port : 0;
    const page = await fetch(`http://127.0.0.1:${port}/`);
    const html = await page.text();
    assert.equal(page.status, 200);
    assert.match(html, /Marketplace inventory sync/);
    assert.match(html, /waiting_code/);
    const health = await fetch(`http://127.0.0.1:${port}/health`);
    assert.equal((await health.json()).ok, true);
    await new Promise<void>((resolve, reject) => server.close((error) => (error ? reject(error) : resolve())));
  } finally {
    store.close();
    await mock.close();
  }
});
