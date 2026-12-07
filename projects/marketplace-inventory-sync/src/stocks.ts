export interface StockRow {
  chrtId: string;
  amount: number;
}

export interface DedupeResult {
  amounts: Map<string, number>;
  conflicts: string[];
}

export function dedupeStockRows(rows: readonly StockRow[]): DedupeResult {
  const amounts = new Map<string, number>();
  const conflicts = new Set<string>();
  for (const row of rows) {
    if (conflicts.has(row.chrtId)) continue;
    const previous = amounts.get(row.chrtId);
    if (previous === undefined) {
      amounts.set(row.chrtId, row.amount);
      continue;
    }
    if (previous !== row.amount) {
      conflicts.add(row.chrtId);
      amounts.delete(row.chrtId);
    }
  }
  return { amounts, conflicts: [...conflicts] };
}

export interface AmountDiff {
  matched: StockRow[];
  updates: StockRow[];
  unreadable: string[];
}

export function diffAmounts(desired: readonly StockRow[], current: DedupeResult): AmountDiff {
  const conflict = new Set(current.conflicts);
  const matched: StockRow[] = [];
  const updates: StockRow[] = [];
  const unreadable: string[] = [];
  for (const row of desired) {
    if (conflict.has(row.chrtId)) {
      unreadable.push(row.chrtId);
      continue;
    }
    if (current.amounts.get(row.chrtId) === row.amount) matched.push(row);
    else updates.push(row);
  }
  return { matched, updates, unreadable };
}

export interface VerifyMismatch {
  chrtId: string;
  target: number;
  actual: number | null;
}

export function verifyWritten(written: readonly StockRow[], actual: ReadonlyMap<string, number>): {
  ok: StockRow[];
  mismatched: VerifyMismatch[];
} {
  const ok: StockRow[] = [];
  const mismatched: VerifyMismatch[] = [];
  for (const row of written) {
    const seen = actual.get(row.chrtId);
    if (seen === row.amount) ok.push(row);
    else mismatched.push({ chrtId: row.chrtId, target: row.amount, actual: seen ?? null });
  }
  return { ok, mismatched };
}
