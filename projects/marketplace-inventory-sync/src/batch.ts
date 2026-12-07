import type { StockRow } from "./stocks.js";

export const READ_BATCH = 1000;
export const WRITE_BATCH = 300;

export function chunk<T>(items: readonly T[], size: number): T[][] {
  if (size < 1) throw new Error("batch size must be at least 1");
  const out: T[][] = [];
  for (let index = 0; index < items.length; index += size) out.push(items.slice(index, index + size));
  return out;
}

export interface WriteFailure {
  chrtId: string;
  amount: number;
  message: string;
}

export interface WriteReport {
  written: StockRow[];
  failed: WriteFailure[];
  stopped: string | null;
}

export async function putInBatches(
  items: readonly StockRow[],
  batchSize: number,
  put: (batch: readonly StockRow[]) => Promise<{ status: number; body: string }>,
): Promise<WriteReport> {
  const written: StockRow[] = [];
  const failed: WriteFailure[] = [];
  for (const batch of chunk(items, batchSize)) {
    const stopped = await putBatch(batch, put, written, failed);
    if (stopped) {
      const seen = new Set([...written, ...failed].map((row) => row.chrtId));
      for (const item of items) {
        if (seen.has(item.chrtId)) continue;
        failed.push({ ...item, message: stopped });
      }
      return { written, failed, stopped };
    }
  }
  return { written, failed, stopped: null };
}

async function putBatch(
  batch: readonly StockRow[],
  put: (batch: readonly StockRow[]) => Promise<{ status: number; body: string }>,
  written: StockRow[],
  failed: WriteFailure[],
): Promise<string | null> {
  const result = await put(batch);
  if (result.status === 204 || result.status === 200) {
    written.push(...batch);
    return null;
  }
  if (result.status === 401 || result.status === 403) {
    const message = `HTTP ${result.status}: ${clip(result.body)}`;
    for (const item of batch) failed.push({ ...item, message });
    return `Access denied, HTTP ${result.status}. Remaining batches were not sent.`;
  }
  if (result.status === 400 || result.status === 409) {
    const named = mentionedChrtIds(result.body, batch);
    if (named.length > 0 && named.length < batch.length) {
      const namedSet = new Set(named);
      for (const item of batch) {
        if (!namedSet.has(item.chrtId)) continue;
        failed.push({ ...item, message: `HTTP ${result.status}: ${clip(result.body)}` });
      }
      return putBatch(batch.filter((item) => !namedSet.has(item.chrtId)), put, written, failed);
    }
    if (batch.length <= 1) {
      for (const item of batch) failed.push({ ...item, message: `HTTP ${result.status}: ${clip(result.body)}` });
      return null;
    }
    const mid = Math.ceil(batch.length / 2);
    const left = await putBatch(batch.slice(0, mid), put, written, failed);
    if (left) return left;
    return putBatch(batch.slice(mid), put, written, failed);
  }
  const message = `HTTP ${result.status}: ${clip(result.body)}`;
  for (const item of batch) failed.push({ ...item, message });
  return null;
}

function mentionedChrtIds(body: string, batch: readonly StockRow[]): string[] {
  return batch
    .filter((item) => new RegExp(`(^|[^\\d])${item.chrtId}([^\\d]|$)`).test(body))
    .map((item) => item.chrtId);
}

function clip(value: string): string {
  const text = value.trim();
  if (text.length <= 500) return text || "empty body";
  return `${text.slice(0, 500)}…`;
}
