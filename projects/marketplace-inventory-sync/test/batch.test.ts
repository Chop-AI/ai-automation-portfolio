import assert from "node:assert/strict";
import test from "node:test";
import { chunk, putInBatches } from "../src/batch.js";
import { diffAmounts, dedupeStockRows, verifyWritten } from "../src/stocks.js";
import { remainingPauseMs, retryWaitMs } from "../src/ratelimit.js";

test("retries use the largest hinted delay plus a cushion", () => {
  const headers = {
    get(name: string) {
      if (name === "retry-after") return "2";
      if (name === "x-ratelimit-reset") return "1";
      return null;
    },
  };
  assert.equal(retryWaitMs(headers, 1, 0), 2750);
  assert.equal(remainingPauseMs({ get: (name) => name === "x-ratelimit-remaining" ? "0" : "1" }, 0), 1750);
});

test("splits a 400 batch down to the named size and stops on 401", async () => {
  const items = [
    { chrtId: "10", amount: 1 },
    { chrtId: "20", amount: 2 },
    { chrtId: "30", amount: 3 },
  ];
  const calls: string[][] = [];
  const split = await putInBatches(items, 3, async (batch) => {
    calls.push(batch.map((row) => row.chrtId));
    if (batch.length > 1) return { status: 400, body: "bad chrtId 20" };
    return { status: 204, body: "" };
  });
  assert.equal(split.stopped, null);
  assert.deepEqual(split.failed.map((row) => row.chrtId), ["20"]);
  assert.deepEqual(split.written.map((row) => row.chrtId).sort(), ["10", "30"]);

  const stopped = await putInBatches(items, 2, async () => ({ status: 401, body: "nope" }));
  assert.match(stopped.stopped ?? "", /401/);
  assert.equal(stopped.failed.length, 3);
  assert.equal(chunk([1, 2, 3], 2).length, 2);
});

test("does not update a size whose current rows disagree", () => {
  const current = dedupeStockRows([
    { chrtId: "10", amount: 1 },
    { chrtId: "10", amount: 2 },
    { chrtId: "11", amount: 4 },
  ]);
  const diff = diffAmounts([
    { chrtId: "10", amount: 9 },
    { chrtId: "11", amount: 4 },
  ], current);
  assert.deepEqual(diff.unreadable, ["10"]);
  assert.equal(diff.matched.length, 1);
  assert.equal(diff.updates.length, 0);
  const verified = verifyWritten([{ chrtId: "11", amount: 4 }], new Map([["11", 5]]));
  assert.equal(verified.mismatched[0]?.actual, 5);
});
