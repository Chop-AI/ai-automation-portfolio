import fs from "node:fs";
import path from "node:path";
import { warehouseByCsvName } from "./warehouses.js";

export const MAX_AMOUNT = 100_000;

export type FileStatus = "missing" | "empty" | "no-valid" | "ok";

export interface CsvProblem {
  line: number;
  barcode: string;
  warehouse: string;
  value: string;
  reason: string;
  otherLine: number | null;
  otherValue: string | null;
}

export interface CsvBarcode {
  barcode: string;
  warehouse: string;
  amount: number;
  line: number;
}

export interface CsvParseResult {
  status: FileStatus;
  warning: string | null;
  barcodes: CsvBarcode[];
  problems: CsvProblem[];
}

const EMPTY_WARNING = "The stock file is empty. Marketplace stock was not changed.";
const NO_VALID_WARNING = "The stock file has no valid rows. Marketplace stock was not changed.";

export function readStocksCsv(filePath: string): CsvParseResult {
  if (!fs.existsSync(filePath)) {
    const name = path.basename(filePath) || "stocks.csv";
    return {
      status: "missing",
      warning: `File ${name} was not found. Marketplace stock was not changed.`,
      barcodes: [],
      problems: [],
    };
  }
  const text = new TextDecoder("utf-8", { fatal: false }).decode(fs.readFileSync(filePath));
  if (text.replace(/^\uFEFF/, "").trim() === "") {
    return { status: "empty", warning: EMPTY_WARNING, barcodes: [], problems: [] };
  }
  return parseStocksCsv(text);
}

export function parseStocksCsv(text: string): CsvParseResult {
  const source = text.replace(/^\uFEFF/, "");
  const physical: { line: number; text: string }[] = [];
  for (const [index, line] of source.split(/\r\n|\n|\r/).entries()) {
    if (line.trim() === "") continue;
    physical.push({ line: index + 1, text: line });
  }
  if (physical.length === 0) {
    return { status: "empty", warning: EMPTY_WARNING, barcodes: [], problems: [] };
  }

  let start = 0;
  if (isHeader(splitCells(physical[0]?.text ?? ""))) start = 1;
  if (start >= physical.length) {
    return { status: "empty", warning: EMPTY_WARNING, barcodes: [], problems: [] };
  }

  const problems: CsvProblem[] = [];
  const validByPair = new Map<string, { line: number; value: string; amount: number; barcode: string; warehouse: string }[]>();

  for (const row of physical.slice(start)) {
    const cells = splitCells(row.text);
    if (cells.length !== 3) {
      problems.push(problem(row.line, cells[0] ?? "", cells[1] ?? "", cells.slice(2).join(";") || cells[1] || "", cells.length < 3 ? "too few columns" : "too many columns"));
      continue;
    }
    const barcode = cells[0] ?? "";
    const warehouseRaw = cells[1] ?? "";
    const amountRaw = cells[2] ?? "";
    if (!barcode) {
      problems.push(problem(row.line, "", warehouseRaw, amountRaw, "empty barcode"));
      continue;
    }
    if (!/^\d+$/.test(barcode)) {
      problems.push(problem(row.line, barcode, warehouseRaw, amountRaw, "barcode is not numeric"));
      continue;
    }
    if (!warehouseRaw) {
      problems.push(problem(row.line, barcode, "", amountRaw, "empty warehouse"));
      continue;
    }
    const mapped = warehouseByCsvName(warehouseRaw);
    if (!mapped) {
      problems.push(problem(row.line, barcode, warehouseRaw, amountRaw, "unknown warehouse"));
      continue;
    }
    const checked = classifyAmount(amountRaw);
    if (checked.reason || checked.amount === null) {
      problems.push(problem(row.line, barcode, mapped.name, amountRaw, checked.reason ?? "invalid amount"));
      continue;
    }
    const key = `${barcode}\u0000${mapped.name}`;
    const list = validByPair.get(key) ?? [];
    list.push({ line: row.line, value: amountRaw, amount: checked.amount, barcode, warehouse: mapped.name });
    validByPair.set(key, list);
  }

  const barcodes: CsvBarcode[] = [];
  for (const rows of validByPair.values()) {
    const amounts = new Set(rows.map((row) => row.amount));
    const first = rows[0];
    if (!first) continue;
    if (amounts.size === 1) {
      barcodes.push({ barcode: first.barcode, warehouse: first.warehouse, amount: first.amount, line: first.line });
      continue;
    }
    const rest = rows.slice(1);
    problems.push({
      line: first.line,
      barcode: first.barcode,
      warehouse: first.warehouse,
      value: first.value,
      reason: "conflicting duplicate",
      otherLine: rest[0]?.line ?? null,
      otherValue: rest.map((row) => `line ${row.line}: ${row.value}`).join(", "),
    });
  }

  problems.sort((a, b) => a.line - b.line || a.barcode.localeCompare(b.barcode, "en") || a.warehouse.localeCompare(b.warehouse, "en"));
  if (barcodes.length === 0) {
    return { status: "no-valid", warning: NO_VALID_WARNING, barcodes, problems };
  }
  return { status: "ok", warning: null, barcodes, problems };
}

export function classifyAmount(raw: string): { amount: number | null; reason: string | null } {
  if (raw === "") return { amount: null, reason: "empty amount" };
  if (/^-?\d+([.,])\d+$/.test(raw)) return { amount: null, reason: "fractional amount" };
  if (raw.startsWith("-")) return { amount: null, reason: "negative amount" };
  if (/^0\d+$/.test(raw)) return { amount: null, reason: "leading zero" };
  if (!/^(0|[1-9]\d*)$/.test(raw)) return { amount: null, reason: "not an integer" };
  const amount = Number(raw);
  if (amount > MAX_AMOUNT) return { amount: null, reason: "amount above 100000" };
  return { amount, reason: null };
}

function splitCells(line: string): string[] {
  return line.split(";").map((cell) => cell.trim());
}

function isHeader(cells: string[]): boolean {
  return cells.length === 3
    && cells[0]?.toLowerCase() === "barcode"
    && cells[1]?.toLowerCase() === "warehouse"
    && cells[2]?.toLowerCase() === "amount";
}

function problem(line: number, barcode: string, warehouse: string, value: string, reason: string): CsvProblem {
  return { line, barcode, warehouse, value, reason, otherLine: null, otherValue: null };
}
