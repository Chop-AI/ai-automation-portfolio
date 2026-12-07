import assert from "node:assert/strict";
import test from "node:test";
import { GS, extractNewOrders, parseSgtinLine, parseSgtinText } from "../src/sgtin.js";

test("keeps the GS separator and ignores duplicates", () => {
  const line = `0104602222222222${GS}21DEMO000001`;
  const parsed = parseSgtinLine(line);
  assert.equal(parsed?.barcode, "4602222222222");
  assert.equal(parsed?.gtin, "04602222222222");
  assert.equal(parseSgtinLine("not-a-code"), null);
  const codes = parseSgtinText(`${line}\n${line}\n`);
  assert.equal(codes.length, 1);
  assert.equal(codes[0]?.rawCode.includes(GS), true);
});

test("reads only orders that require a traceability code", () => {
  const orders = extractNewOrders({
    orders: [
      { id: 7, warehouseId: 910001, skus: ["4602222222222"], requiredMeta: ["sgtin"] },
      { id: 8, sku: "1", requiredMeta: [] },
    ],
  });
  assert.equal(orders.length, 2);
  assert.equal(orders[0]?.requiresSgtin, true);
  assert.equal(orders[0]?.sku, "4602222222222");
  assert.equal(orders[1]?.requiresSgtin, false);
});
