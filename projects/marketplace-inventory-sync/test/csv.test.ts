import assert from "node:assert/strict";
import test from "node:test";
import { classifyAmount, parseStocksCsv } from "../src/csv.js";

test("parses a BOM, CRLF, and an exact duplicate pair", () => {
  const parsed = parseStocksCsv("\uFEFFbarcode;warehouse;amount\r\n111;Main;5\r\n222;North;0\r\n111;Main;5\r\n");
  assert.equal(parsed.status, "ok");
  assert.deepEqual(parsed.barcodes, [
    { barcode: "111", warehouse: "Main DC", amount: 5, line: 2 },
    { barcode: "222", warehouse: "North Hub", amount: 0, line: 3 },
  ]);
  assert.deepEqual(parsed.problems, []);
});

test("rejects bad amounts, unknown warehouses, and conflicting duplicates", () => {
  const parsed = parseStocksCsv([
    "barcode;warehouse;amount",
    "111;Main;01",
    "222;Main;-1",
    "333;Main;1.5",
    "444;Main;100001",
    "555;Side;2",
    "666;Main;3",
    "666;Main;4",
    "777;Main;",
  ].join("\n"));
  assert.equal(parsed.status, "no-valid");
  assert.deepEqual(parsed.barcodes, []);
  const reasons = parsed.problems.map((problem) => problem.reason);
  assert.deepEqual(reasons, [
    "leading zero",
    "negative amount",
    "fractional amount",
    "amount above 100000",
    "unknown warehouse",
    "conflicting duplicate",
    "empty amount",
  ]);
});

test("does not invent a zero-out when the file has no valid rows", () => {
  const parsed = parseStocksCsv("barcode;warehouse;amount\nnope;Main;1\n");
  assert.equal(parsed.status, "no-valid");
  assert.match(parsed.warning ?? "", /not changed/);
  assert.equal(classifyAmount("0").amount, 0);
});
