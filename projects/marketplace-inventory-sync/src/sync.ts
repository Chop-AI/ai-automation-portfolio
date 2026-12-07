import type { MarketplaceApi } from "./api.js";
import { READ_BATCH, WRITE_BATCH, chunk, putInBatches } from "./batch.js";
import { readStocksCsv, type CsvParseResult } from "./csv.js";
import type { Config } from "./config.js";
import type { Store } from "./db.js";
import { logEvent } from "./log.js";
import { buildPlan, type SizeSku } from "./plan.js";
import { readSgtinFile } from "./sgtin.js";
import { dedupeStockRows, diffAmounts, verifyWritten, type StockRow } from "./stocks.js";
import { STOCK_WAREHOUSES, type WarehouseSpec } from "./warehouses.js";

export interface WarehouseReport {
  name: string;
  id: string;
  updated: number;
  matched: number;
  problems: number;
  errors: number;
  skipped: string | null;
}

export interface MarkingReport {
  orderId: string;
  sku: string;
  status: string;
  detail: string | null;
}

export interface SyncReport {
  runId: number;
  fileStatus: string;
  warning: string | null;
  warehouses: WarehouseReport[];
  marking: MarkingReport[];
  updated: number;
  matched: number;
  problems: number;
  errors: number;
}

export async function runSync(deps: { config: Config; api: MarketplaceApi; store: Store }): Promise<SyncReport> {
  const { config, api, store } = deps;
  const mode = config.demoMode ? "demo" : config.dryRun ? "dry-run" : "live";
  const runId = store.startRun(mode);
  const csv = readStocksCsv(config.stocksCsvPath);
  let updated = 0;
  let matched = 0;
  let problems = 0;
  let errors = 0;
  const warehouses: WarehouseReport[] = [];
  const marking: MarkingReport[] = [];

  try {
    const knownNames = new Set(STOCK_WAREHOUSES.map((item) => item.name));
    for (const problem of csv.problems) {
      if (knownNames.has(problem.warehouse)) continue;
      store.addProblem(runId, problem);
      problems += 1;
    }

    if (csv.status === "ok") {
      const cards = await api.listCards();
      const remote = await api.listWarehouses();
      for (const spec of STOCK_WAREHOUSES) {
        const result = await syncWarehouse({ config, api, store, runId, csv, cards, remote, spec });
        warehouses.push(result);
        store.addWarehouse(runId, {
          warehouseId: result.id,
          warehouseName: result.name,
          updated: result.updated,
          matched: result.matched,
          problems: result.problems,
          errors: result.errors,
          skipped: result.skipped,
        });
        updated += result.updated;
        matched += result.matched;
        problems += result.problems;
        errors += result.errors;
      }
    }

    const marked = await syncMarking({ config, api, store, runId });
    marking.push(...marked);
    const warning = buildWarning(csv, config);
    const status = errors > 0 ? "completed-with-errors" : "ok";
    store.finishRun(runId, status, {
      fileStatus: csv.status,
      warning,
      updated,
      matched,
      problems,
      errors,
    });
    logEvent("info", "sync.finished", { runId, status, updated, matched, problems, errors, fileStatus: csv.status });
    return { runId, fileStatus: csv.status, warning, warehouses, marking, updated, matched, problems, errors };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    store.addError(runId, null, message);
    store.finishRun(runId, "error", {
      fileStatus: csv.status,
      warning: message,
      updated,
      matched,
      problems,
      errors: errors + 1,
    });
    logEvent("error", "sync.failed", { runId, message });
    throw error;
  }
}

async function syncWarehouse(input: {
  config: Config;
  api: MarketplaceApi;
  store: Store;
  runId: number;
  csv: CsvParseResult;
  cards: SizeSku[];
  remote: { id: string; name: string }[];
  spec: WarehouseSpec;
}): Promise<WarehouseReport> {
  const { config, api, store, runId, csv, cards, remote, spec } = input;
  const blank = { name: spec.name, id: spec.id, updated: 0, matched: 0, problems: 0, errors: 0, skipped: null as string | null };
  const found = remote.find((item) => item.name === spec.name);
  if (!found) {
    store.addError(runId, null, `Warehouse ${spec.name} was not returned by the API. Nothing was written.`);
    return { ...blank, errors: 1, skipped: "missing" };
  }
  if (found.id !== spec.id) {
    store.addError(runId, null, `Warehouse ${spec.name} id mismatch: expected ${spec.id}, received ${found.id}. Nothing was written.`);
    return { ...blank, errors: 1, skipped: "id-mismatch" };
  }

  const plan = buildPlan(csv, cards, spec.name);
  for (const problem of plan.problems) store.addProblem(runId, problem);
  const desired: StockRow[] = plan.items.map((item) => ({ chrtId: item.chrtId, amount: item.amount }));
  const currentRows: StockRow[] = [];
  for (const group of chunk(desired, READ_BATCH)) {
    currentRows.push(...await api.getStocks(spec.id, group.map((row) => row.chrtId)));
  }
  const deduped = dedupeStockRows(currentRows);
  for (const chrtId of deduped.conflicts) {
    store.addError(runId, chrtId, "Current stock rows disagree; size was not updated.");
  }
  const diff = diffAmounts(desired, deduped);
  const readOnly = config.dryRun || (spec.gated && !config.syncNorthHub);
  let written: StockRow[] = [];
  let failed = 0;
  if (!readOnly && diff.updates.length > 0) {
    const report = await putInBatches(diff.updates, WRITE_BATCH, (batch) => api.putStocks(spec.id, batch));
    written = report.written;
    failed = report.failed.length;
    for (const failure of report.failed) store.addError(runId, failure.chrtId, failure.message);
    if (written.length > 0) {
      const actualRows = await api.getStocks(spec.id, written.map((row) => row.chrtId));
      const actual = dedupeStockRows(actualRows).amounts;
      for (const mismatch of verifyWritten(written, actual).mismatched) {
        failed += 1;
        store.addError(runId, mismatch.chrtId, `Verify mismatch: target ${mismatch.target}, actual ${mismatch.actual ?? "missing"}.`);
      }
    }
  }
  return {
    name: spec.name,
    id: spec.id,
    updated: written.length,
    matched: diff.matched.length,
    problems: plan.problems.length,
    errors: failed + deduped.conflicts.length,
    skipped: config.dryRun ? "dry-run" : spec.gated && !config.syncNorthHub ? "gated" : null,
  };
}

async function syncMarking(input: {
  config: Config;
  api: MarketplaceApi;
  store: Store;
  runId: number;
}): Promise<MarkingReport[]> {
  const { config, api, store, runId } = input;
  const file = readSgtinFile(config.sgtinCodesPath);
  if (!file.missing) store.importCodes(file.codes);
  const orders = await api.listNewOrders();
  const results: MarkingReport[] = [];
  for (const order of orders) {
    if (!order.requiresSgtin) continue;
    try {
      const warehouseId = order.warehouseId ?? "unknown";
      let supplyId = store.supplyFor(warehouseId);
      if (!supplyId) {
        supplyId = await api.createSupply(warehouseId);
        store.rememberSupply(warehouseId, supplyId);
      }
      await api.addOrderToSupply(supplyId, order.orderId);
      const meta = await api.getOrderMeta(order.orderId);
      if (meta.attached) {
        const row = { orderId: order.orderId, sku: order.sku, status: "already_attached", detail: null };
        store.addMarking(runId, row);
        results.push(row);
        continue;
      }
      const code = store.takeFreeCode(order.sku, order.orderId);
      if (!code) {
        const row = { orderId: order.orderId, sku: order.sku, status: "waiting_code", detail: "No free code for this barcode" };
        store.addMarking(runId, row);
        results.push(row);
        continue;
      }
      if (config.dryRun) {
        store.releaseCode(code.rawCode);
        const row = { orderId: order.orderId, sku: order.sku, status: "dry_run", detail: "Code was not sent" };
        store.addMarking(runId, row);
        results.push(row);
        continue;
      }
      try {
        await api.putSgtin(order.orderId, code.rawCode);
      } catch (error) {
        store.releaseCode(code.rawCode);
        throw error;
      }
      store.markCodeSent(code.rawCode, order.orderId);
      const row = { orderId: order.orderId, sku: order.sku, status: "sent", detail: `supply ${supplyId}` };
      store.addMarking(runId, row);
      results.push(row);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      const row = { orderId: order.orderId, sku: order.sku, status: "error", detail: message };
      store.addMarking(runId, row);
      results.push(row);
    }
  }
  return results;
}

function buildWarning(csv: CsvParseResult, config: Config): string | null {
  if (csv.warning) return csv.warning;
  if (config.dryRun) return "DRY_RUN: stocks were read and not written.";
  if (!config.syncNorthHub) return "North Hub was read and not written (SYNC_NORTH_HUB=false).";
  return null;
}

export function formatReport(report: SyncReport): string {
  const lines = [
    `Sync ${report.fileStatus} | updated ${report.updated} | matched ${report.matched} | problems ${report.problems} | errors ${report.errors}`,
  ];
  if (report.warning) lines.push(`Warning: ${report.warning}`);
  for (const warehouse of report.warehouses) {
    const skip = warehouse.skipped ? ` | ${warehouse.skipped}` : "";
    lines.push(
      `${warehouse.name} (${warehouse.id}): updated ${warehouse.updated}, matched ${warehouse.matched}, problems ${warehouse.problems}, errors ${warehouse.errors}${skip}`,
    );
  }
  if (report.marking.length === 0) lines.push("Marking: no traceability orders");
  for (const row of report.marking) lines.push(`Marking ${row.orderId} ${row.sku}: ${row.status}${row.detail ? ` (${row.detail})` : ""}`);
  return lines.join("\n");
}
