import { MAX_AMOUNT, type CsvParseResult, type CsvProblem } from "./csv.js";

export interface SizeSku {
  chrtId: string;
  skus: string[];
}

export interface PlanProblem extends CsvProblem {
  chrtId: string | null;
}

export interface PlanPart {
  barcode: string;
  amount: number;
  line: number;
}

export interface PlanItem {
  chrtId: string;
  amount: number;
  parts: PlanPart[];
}

export interface StockPlan {
  items: PlanItem[];
  multis: PlanItem[];
  problems: PlanProblem[];
}

export function buildPlan(csv: CsvParseResult, sizes: readonly SizeSku[], warehouse: string): StockPlan {
  const skuToChrt = new Map<string, string[]>();
  const skusByChrt = new Map<string, string[]>();
  for (const size of sizes) {
    const skus = [...new Set(size.skus.map((sku) => sku.trim()).filter(Boolean))];
    skusByChrt.set(size.chrtId, skus);
    for (const sku of skus) {
      const list = skuToChrt.get(sku) ?? [];
      if (!list.includes(size.chrtId)) list.push(size.chrtId);
      skuToChrt.set(sku, list);
    }
  }

  const known = new Set<string>();
  for (const row of csv.barcodes) known.add(row.barcode);
  for (const row of csv.problems) if (row.barcode) known.add(row.barcode);

  const localProblems = csv.problems.filter((row) => row.warehouse === warehouse);
  const problems: PlanProblem[] = localProblems.map((row) => ({ ...row, chrtId: singleChrt(skuToChrt, row.barcode) }));
  const poisoned = new Map<string, CsvProblem[]>();
  for (const row of localProblems) {
    const chrtId = singleChrt(skuToChrt, row.barcode);
    if (!chrtId) continue;
    const list = poisoned.get(chrtId) ?? [];
    list.push(row);
    poisoned.set(chrtId, list);
  }

  const grouped = new Map<string, PlanPart[]>();
  for (const row of csv.barcodes) {
    if (row.warehouse !== warehouse) continue;
    const chrts = skuToChrt.get(row.barcode) ?? [];
    if (chrts.length === 0) {
      problems.push({
        line: row.line,
        barcode: row.barcode,
        warehouse,
        value: String(row.amount),
        reason: "not in catalog",
        otherLine: null,
        otherValue: null,
        chrtId: null,
      });
      continue;
    }
    if (chrts.length > 1) {
      problems.push({
        line: row.line,
        barcode: row.barcode,
        warehouse,
        value: String(row.amount),
        reason: "barcode maps to several chrtIds",
        otherLine: null,
        otherValue: chrts.join(", "),
        chrtId: null,
      });
      continue;
    }
    const chrtId = chrts[0];
    if (!chrtId) continue;
    const list = grouped.get(chrtId) ?? [];
    list.push({ barcode: row.barcode, amount: row.amount, line: row.line });
    grouped.set(chrtId, list);
  }

  const items: PlanItem[] = [];
  for (const [chrtId, parts] of grouped) {
    const poison = poisoned.get(chrtId) ?? [];
    if (poison.length > 0) {
      problems.push({
        line: poison[0]?.line ?? parts[0]?.line ?? 0,
        barcode: unique([...parts.map((part) => part.barcode), ...poison.map((row) => row.barcode)]).join(", "),
        warehouse,
        value: parts.map((part) => String(part.amount)).join("+"),
        reason: "size skipped: a barcode on this chrtId is invalid or conflicting",
        otherLine: poison[0]?.otherLine ?? null,
        otherValue: poison.map((row) => `${row.barcode}=${row.value}`).join("; "),
        chrtId,
      });
      continue;
    }
    const outside = (skusByChrt.get(chrtId) ?? []).filter((sku) => !known.has(sku));
    if (outside.length > 0) {
      problems.push({
        line: parts[0]?.line ?? 0,
        barcode: parts.map((part) => part.barcode).join(", "),
        warehouse,
        value: String(parts.reduce((sum, part) => sum + part.amount, 0)),
        reason: "size skipped: catalog barcode is missing from the file",
        otherLine: null,
        otherValue: outside.join(", "),
        chrtId,
      });
      continue;
    }
    const amount = parts.reduce((sum, part) => sum + part.amount, 0);
    if (amount > MAX_AMOUNT) {
      problems.push({
        line: parts[0]?.line ?? 0,
        barcode: parts.map((part) => part.barcode).join(", "),
        warehouse,
        value: String(amount),
        reason: "size skipped: summed amount is above 100000",
        otherLine: null,
        otherValue: null,
        chrtId,
      });
      continue;
    }
    items.push({ chrtId, amount, parts });
  }

  items.sort((a, b) => a.chrtId.localeCompare(b.chrtId, "en"));
  problems.sort((a, b) => a.line - b.line || a.barcode.localeCompare(b.barcode, "en"));
  return { items, multis: items.filter((item) => item.parts.length > 1), problems };
}

function singleChrt(skuToChrt: Map<string, string[]>, barcode: string): string | null {
  if (!barcode) return null;
  const chrts = skuToChrt.get(barcode) ?? [];
  return chrts.length === 1 ? chrts[0] ?? null : null;
}

function unique(values: string[]): string[] {
  return [...new Set(values.filter(Boolean))];
}
