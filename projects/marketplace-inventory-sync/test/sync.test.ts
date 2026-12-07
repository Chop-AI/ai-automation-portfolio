import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import type { MarketplaceApi } from "../src/api.js";
import type { Config } from "../src/config.js";
import { openStore } from "../src/db.js";
import { GS } from "../src/sgtin.js";
import { runSync } from "../src/sync.js";
import type { StockRow } from "../src/stocks.js";

function config(dir: string, patch: Partial<Config> = {}): Config {
  return {
    token: "demo-marketplace-token",
    contentApiUrl: "http://content.example",
    marketplaceApiUrl: "http://market.example",
    stocksCsvPath: path.join(dir, "stocks.csv"),
    sgtinCodesPath: path.join(dir, "codes.txt"),
    dryRun: false,
    syncNorthHub: true,
    port: 0,
    intervalSeconds: 60,
    logFile: path.join(dir, "http.log"),
    dbPath: ":memory:",
    demoMode: true,
    ...patch,
  };
}

function api(seed?: { corrupt?: boolean; warehouseId?: string }): MarketplaceApi & { puts: string[] } {
  const stocks = new Map<string, Map<string, number>>([
    ["910001", new Map([["501", 0], ["502", 4]])],
    ["910002", new Map([["503", 8]])],
  ]);
  const puts: string[] = [];
  const attached = new Set<string>();
  return {
    puts,
    async listCards() {
      return [
        { chrtId: "501", skus: ["111", "112"] },
        { chrtId: "502", skus: ["222"] },
        { chrtId: "503", skus: ["333"] },
      ];
    },
    async listWarehouses() {
      return [
        { id: seed?.warehouseId ?? "910001", name: "Main DC" },
        { id: "910002", name: "North Hub" },
      ];
    },
    async getStocks(warehouseId, chrtIds) {
      const table = stocks.get(warehouseId) ?? new Map<string, number>();
      return chrtIds.filter((id) => table.has(id)).map((id) => ({ chrtId: id, amount: table.get(id) ?? 0 }));
    },
    async putStocks(warehouseId, rows) {
      puts.push(warehouseId);
      const table = stocks.get(warehouseId) ?? new Map<string, number>();
      for (const row of rows) table.set(row.chrtId, seed?.corrupt ? row.amount + 1 : row.amount);
      stocks.set(warehouseId, table);
      return { status: 204, body: "" };
    },
    async listNewOrders() {
      return [
        { orderId: "1", warehouseId: "910001", sku: "4600000000222", article: "TEE", requiresSgtin: true },
        { orderId: "2", warehouseId: "910001", sku: "4600000000333", article: "MUG", requiresSgtin: true },
      ];
    },
    async createSupply() {
      return "SUP-1";
    },
    async addOrderToSupply() {},
    async getOrderMeta(orderId) {
      return { orderId, attached: attached.has(orderId), values: attached.has(orderId) ? ["set"] : [] };
    },
    async putSgtin(orderId) {
      attached.add(orderId);
    },
  };
}

test("writes only the delta, keeps an open supply, and waits when a code is missing", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sync-"));
  fs.writeFileSync(path.join(dir, "stocks.csv"), [
    "barcode;warehouse;amount",
    "111;Main;10",
    "112;Main;5",
    "222;Main;4",
    "333;North;8",
    "444;Side;1",
  ].join("\n"));
  fs.writeFileSync(path.join(dir, "codes.txt"), `0104600000000222${GS}21SERIAL0001\n`);
  const client = api();
  const store = openStore(":memory:");
  const report = await runSync({ config: config(dir), api: client, store });
  assert.deepEqual(client.puts, ["910001"]);
  assert.equal(report.updated, 1);
  assert.equal(report.matched, 2);
  assert.equal(report.marking.find((row) => row.orderId === "1")?.status, "sent");
  assert.equal(report.marking.find((row) => row.orderId === "2")?.status, "waiting_code");
  assert.equal(store.supplyFor("910001"), "SUP-1");
  const again = await runSync({ config: config(dir), api: client, store });
  assert.equal(again.updated, 0);
  assert.equal(again.marking.find((row) => row.orderId === "1")?.status, "already_attached");
  store.close();
});

test("dry-run and an id mismatch do not write stock", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sync-dry-"));
  fs.writeFileSync(path.join(dir, "stocks.csv"), "barcode;warehouse;amount\n111;Main;10\n112;Main;5\n");
  fs.writeFileSync(path.join(dir, "codes.txt"), "");
  const dry = api();
  const dryStore = openStore(":memory:");
  const dryReport = await runSync({ config: config(dir, { dryRun: true }), api: dry, store: dryStore });
  assert.deepEqual(dry.puts, []);
  assert.equal(dryReport.warehouses[0]?.skipped, "dry-run");
  dryStore.close();

  const mismatched = api({ warehouseId: "999999" });
  const store = openStore(":memory:");
  const report = await runSync({ config: config(dir), api: mismatched, store });
  assert.equal(mismatched.puts.includes("910001"), false);
  assert.equal(report.warehouses[0]?.skipped, "id-mismatch");
  store.close();
});

test("a missing file does not zero the cabinet", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sync-miss-"));
  const client = api();
  const store = openStore(":memory:");
  const report = await runSync({
    config: config(dir, { stocksCsvPath: path.join(dir, "missing.csv") }),
    api: client,
    store,
  });
  assert.equal(report.fileStatus, "missing");
  assert.deepEqual(client.puts, []);
  assert.match(report.warning ?? "", /not changed/);
  store.close();
});

test("verify mismatches are recorded and the code is released when the write throws", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sync-bad-"));
  fs.writeFileSync(path.join(dir, "stocks.csv"), "barcode;warehouse;amount\n222;Main;9\n");
  fs.writeFileSync(path.join(dir, "codes.txt"), `0104600000000222${GS}21SERIAL0009\n`);
  const client = api({ corrupt: true });
  const original = client.putSgtin.bind(client);
  client.putSgtin = async () => {
    throw new Error("meta down");
  };
  const store = openStore(":memory:");
  const report = await runSync({ config: config(dir), api: client, store });
  assert.ok(report.errors > 0);
  assert.equal(report.marking[0]?.status, "error");
  const freed = store.takeFreeCode("4600000000222", "retry");
  assert.ok(freed);
  store.releaseCode(freed.rawCode);
  void original;
  const rows: StockRow[] = [];
  void rows;
  store.close();
});
