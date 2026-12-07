import assert from "node:assert/strict";
import test from "node:test";
import { parseStocksCsv } from "../src/csv.js";
import { buildPlan } from "../src/plan.js";

const sizes = [
  { chrtId: "501", skus: ["111", "112"] },
  { chrtId: "502", skus: ["222"] },
  { chrtId: "504", skus: ["444", "445"] },
];

test("sums barcodes that share a chrtId on one warehouse only", () => {
  const csv = parseStocksCsv("barcode;warehouse;amount\n111;Main;10\n112;Main;5\n111;North;2\n");
  const main = buildPlan(csv, sizes, "Main DC");
  assert.deepEqual(main.items, [{
    chrtId: "501",
    amount: 15,
    parts: [
      { barcode: "111", amount: 10, line: 2 },
      { barcode: "112", amount: 5, line: 3 },
    ],
  }]);
  assert.equal(main.multis.length, 1);
  const north = buildPlan(csv, sizes, "North Hub");
  assert.equal(north.items[0]?.amount, 2);
});

test("skips a size when a sibling barcode is missing or another row is invalid", () => {
  const csv = parseStocksCsv("barcode;warehouse;amount\n444;Main;2\n222;Main;x\n999;Main;1\n");
  const plan = buildPlan(csv, sizes, "Main DC");
  assert.equal(plan.items.length, 0);
  const reasons = plan.problems.map((problem) => problem.reason);
  assert.ok(reasons.some((reason) => reason.includes("missing from the file")));
  assert.ok(reasons.includes("not in catalog"));
});
