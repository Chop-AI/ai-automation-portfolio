import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";
import type { CsvProblem } from "./csv.js";
import type { SgtinCode } from "./sgtin.js";

export interface ProblemInput {
  line: number;
  barcode: string;
  warehouse: string;
  value: string;
  reason: string;
  otherValue: string | null;
}

export interface WarehouseStatInput {
  warehouseId: string;
  warehouseName: string;
  updated: number;
  matched: number;
  problems: number;
  errors: number;
  skipped: string | null;
}

export interface MarkingInput {
  orderId: string;
  sku: string;
  status: string;
  detail: string | null;
}

export interface RunFinish {
  fileStatus: string;
  warning: string | null;
  updated: number;
  matched: number;
  problems: number;
  errors: number;
}

export interface Snapshot {
  run: {
    id: number;
    startedAt: string;
    finishedAt: string | null;
    status: string;
    fileStatus: string | null;
    warning: string | null;
    updated: number;
    matched: number;
    problems: number;
    errors: number;
    mode: string;
  } | null;
  warehouses: WarehouseStatInput[];
  problems: { warehouse: string; barcode: string; reason: string; detail: string | null }[];
  errors: { chrtId: string | null; message: string }[];
  marking: MarkingInput[];
  codePool: { total: number; free: number; sent: number };
}

export interface Store {
  startRun(mode: string): number;
  finishRun(runId: number, status: string, finish: RunFinish): void;
  addProblem(runId: number, problem: ProblemInput): void;
  addError(runId: number, chrtId: string | null, message: string): void;
  addWarehouse(runId: number, stat: WarehouseStatInput): void;
  addMarking(runId: number, row: MarkingInput): void;
  rememberSupply(warehouseId: string, supplyId: string): void;
  supplyFor(warehouseId: string): string | null;
  importCodes(codes: readonly SgtinCode[]): void;
  takeFreeCode(barcode: string, orderId: string): SgtinCode | null;
  markCodeSent(rawCode: string, orderId: string): void;
  releaseCode(rawCode: string): void;
  snapshot(): Snapshot;
  close(): void;
}

export function openStore(dbPath: string): Store {
  if (dbPath !== ":memory:") fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  if (dbPath !== ":memory:") db.exec("PRAGMA journal_mode = WAL;");
  db.exec(`
    CREATE TABLE IF NOT EXISTS runs (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      started_at TEXT NOT NULL,
      finished_at TEXT,
      status TEXT NOT NULL,
      file_status TEXT,
      warning TEXT,
      updated INTEGER NOT NULL DEFAULT 0,
      matched INTEGER NOT NULL DEFAULT 0,
      problems INTEGER NOT NULL DEFAULT 0,
      errors INTEGER NOT NULL DEFAULT 0,
      mode TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS problems (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      run_id INTEGER NOT NULL,
      line INTEGER,
      warehouse TEXT,
      barcode TEXT,
      reason TEXT,
      detail TEXT
    );
    CREATE TABLE IF NOT EXISTS errors (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      run_id INTEGER NOT NULL,
      chrt_id TEXT,
      message TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS warehouse_stats (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      run_id INTEGER NOT NULL,
      warehouse_id TEXT NOT NULL,
      warehouse_name TEXT NOT NULL,
      updated INTEGER NOT NULL,
      matched INTEGER NOT NULL,
      problems INTEGER NOT NULL,
      errors INTEGER NOT NULL,
      skipped TEXT
    );
    CREATE TABLE IF NOT EXISTS marking (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      run_id INTEGER NOT NULL,
      order_id TEXT NOT NULL,
      sku TEXT,
      status TEXT NOT NULL,
      detail TEXT
    );
    CREATE TABLE IF NOT EXISTS open_supplies (
      warehouse_id TEXT PRIMARY KEY,
      supply_id TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sgtin_codes (
      raw_code TEXT PRIMARY KEY,
      gtin TEXT NOT NULL,
      barcode TEXT NOT NULL,
      status TEXT NOT NULL,
      order_id TEXT
    );
  `);

  return {
    startRun(mode) {
      const result = db.prepare("INSERT INTO runs (started_at, status, mode) VALUES (?, 'running', ?)").run(new Date().toISOString(), mode);
      return Number(result.lastInsertRowid);
    },
    finishRun(runId, status, finish) {
      db.prepare(`UPDATE runs
        SET finished_at = ?, status = ?, file_status = ?, warning = ?, updated = ?, matched = ?, problems = ?, errors = ?
        WHERE id = ?`).run(
        new Date().toISOString(),
        status,
        finish.fileStatus,
        finish.warning,
        finish.updated,
        finish.matched,
        finish.problems,
        finish.errors,
        runId,
      );
    },
    addProblem(runId, problem) {
      db.prepare("INSERT INTO problems (run_id, line, warehouse, barcode, reason, detail) VALUES (?, ?, ?, ?, ?, ?)").run(
        runId,
        problem.line,
        problem.warehouse,
        problem.barcode,
        problem.reason,
        problem.otherValue ?? problem.value,
      );
    },
    addError(runId, chrtId, message) {
      db.prepare("INSERT INTO errors (run_id, chrt_id, message) VALUES (?, ?, ?)").run(runId, chrtId, message);
    },
    addWarehouse(runId, stat) {
      db.prepare(`INSERT INTO warehouse_stats
        (run_id, warehouse_id, warehouse_name, updated, matched, problems, errors, skipped)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)`).run(
        runId,
        stat.warehouseId,
        stat.warehouseName,
        stat.updated,
        stat.matched,
        stat.problems,
        stat.errors,
        stat.skipped,
      );
    },
    addMarking(runId, row) {
      db.prepare("INSERT INTO marking (run_id, order_id, sku, status, detail) VALUES (?, ?, ?, ?, ?)").run(
        runId,
        row.orderId,
        row.sku,
        row.status,
        row.detail,
      );
    },
    rememberSupply(warehouseId, supplyId) {
      db.prepare("INSERT INTO open_supplies (warehouse_id, supply_id) VALUES (?, ?) ON CONFLICT(warehouse_id) DO UPDATE SET supply_id = excluded.supply_id").run(warehouseId, supplyId);
    },
    supplyFor(warehouseId) {
      const row = db.prepare("SELECT supply_id FROM open_supplies WHERE warehouse_id = ?").get(warehouseId) as { supply_id: string } | undefined;
      return row?.supply_id ?? null;
    },
    importCodes(codes) {
      const insert = db.prepare("INSERT OR IGNORE INTO sgtin_codes (raw_code, gtin, barcode, status, order_id) VALUES (?, ?, ?, 'free', NULL)");
      for (const code of codes) insert.run(code.rawCode, code.gtin, code.barcode);
    },
    takeFreeCode(barcode, orderId) {
      const row = db.prepare("SELECT raw_code, gtin, barcode FROM sgtin_codes WHERE barcode = ? AND status = 'free' ORDER BY raw_code LIMIT 1").get(barcode) as
        | { raw_code: string; gtin: string; barcode: string }
        | undefined;
      if (!row) return null;
      const updated = db.prepare("UPDATE sgtin_codes SET status = 'reserved', order_id = ? WHERE raw_code = ? AND status = 'free'").run(orderId, row.raw_code);
      if (Number(updated.changes) !== 1) return null;
      return { rawCode: row.raw_code, gtin: row.gtin, barcode: row.barcode };
    },
    markCodeSent(rawCode, orderId) {
      db.prepare("UPDATE sgtin_codes SET status = 'sent', order_id = ? WHERE raw_code = ?").run(orderId, rawCode);
    },
    releaseCode(rawCode) {
      db.prepare("UPDATE sgtin_codes SET status = 'free', order_id = NULL WHERE raw_code = ? AND status = 'reserved'").run(rawCode);
    },
    snapshot() {
      const run = db.prepare("SELECT * FROM runs ORDER BY id DESC LIMIT 1").get() as Record<string, unknown> | undefined;
      const runId = run ? Number(run.id) : 0;
      const warehouses = db.prepare("SELECT * FROM warehouse_stats WHERE run_id = ? ORDER BY id").all(runId) as Record<string, unknown>[];
      const problems = db.prepare("SELECT warehouse, barcode, reason, detail FROM problems WHERE run_id = ? ORDER BY id").all(runId) as Record<string, unknown>[];
      const errors = db.prepare("SELECT chrt_id, message FROM errors WHERE run_id = ? ORDER BY id").all(runId) as Record<string, unknown>[];
      const marking = db.prepare("SELECT order_id, sku, status, detail FROM marking WHERE run_id = ? ORDER BY id").all(runId) as Record<string, unknown>[];
      const pool = db.prepare("SELECT status, COUNT(*) AS n FROM sgtin_codes GROUP BY status").all() as { status: string; n: number }[];
      const counts = { total: 0, free: 0, sent: 0 };
      for (const row of pool) {
        counts.total += Number(row.n);
        if (row.status === "free") counts.free += Number(row.n);
        if (row.status === "sent") counts.sent += Number(row.n);
      }
      return {
        run: run
          ? {
              id: Number(run.id),
              startedAt: String(run.started_at),
              finishedAt: run.finished_at ? String(run.finished_at) : null,
              status: String(run.status),
              fileStatus: run.file_status ? String(run.file_status) : null,
              warning: run.warning ? String(run.warning) : null,
              updated: Number(run.updated),
              matched: Number(run.matched),
              problems: Number(run.problems),
              errors: Number(run.errors),
              mode: String(run.mode),
            }
          : null,
        warehouses: warehouses.map((row) => ({
          warehouseId: String(row.warehouse_id),
          warehouseName: String(row.warehouse_name),
          updated: Number(row.updated),
          matched: Number(row.matched),
          problems: Number(row.problems),
          errors: Number(row.errors),
          skipped: row.skipped ? String(row.skipped) : null,
        })),
        problems: problems.map((row) => ({
          warehouse: String(row.warehouse ?? ""),
          barcode: String(row.barcode ?? ""),
          reason: String(row.reason ?? ""),
          detail: row.detail ? String(row.detail) : null,
        })),
        errors: errors.map((row) => ({
          chrtId: row.chrt_id ? String(row.chrt_id) : null,
          message: String(row.message),
        })),
        marking: marking.map((row) => ({
          orderId: String(row.order_id),
          sku: String(row.sku ?? ""),
          status: String(row.status),
          detail: row.detail ? String(row.detail) : null,
        })),
        codePool: counts,
      };
    },
    close() {
      db.close();
    },
  };
}

export function problemFromCsv(problem: CsvProblem): ProblemInput {
  return problem;
}
