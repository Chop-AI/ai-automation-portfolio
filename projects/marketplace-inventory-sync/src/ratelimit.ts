export const RETRY_CUSHION_MS = 750;
export const MAX_ATTEMPTS = 5;

type HeaderSource = { get(name: string): string | null };

export function parseRetryAfterMs(headers: HeaderSource, now: number): number | null {
  const candidates: number[] = [];
  for (const name of ["x-ratelimit-retry", "retry-after", "x-ratelimit-reset"]) {
    const raw = headers.get(name)?.trim();
    if (!raw) continue;
    if (/^\d+(\.\d+)?$/.test(raw)) {
      candidates.push(Math.round(Number(raw) * 1000));
      continue;
    }
    const date = Date.parse(raw);
    if (!Number.isNaN(date)) candidates.push(Math.max(0, date - now));
  }
  if (candidates.length === 0) return null;
  return Math.max(...candidates);
}

export function retryWaitMs(headers: HeaderSource, attempt: number, now: number): number {
  const hinted = parseRetryAfterMs(headers, now);
  const backoff = Math.min(60_000, 500 * 2 ** Math.max(0, attempt - 1));
  return (hinted ?? backoff) + RETRY_CUSHION_MS;
}

export function remainingPauseMs(headers: HeaderSource, now: number): number {
  if (headers.get("x-ratelimit-remaining")?.trim() !== "0") return 0;
  return (parseRetryAfterMs(headers, now) ?? 1000) + RETRY_CUSHION_MS;
}
