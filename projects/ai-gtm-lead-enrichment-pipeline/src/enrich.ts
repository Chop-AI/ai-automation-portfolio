import fs from "node:fs";
import { RetryableError } from "./retry.js";
import type { Lead, Signals } from "./types.js";

export type SignalBook = Record<string, Signals>;

export function loadSignalBook(filePath: string): SignalBook {
  const parsed = JSON.parse(fs.readFileSync(filePath, "utf8")) as Record<string, Partial<Signals>>;
  const book: SignalBook = {};
  for (const [domain, value] of Object.entries(parsed)) {
    book[domain.toLowerCase()] = normalizeSignals(value);
  }
  return book;
}

export function enrichLead(lead: Lead, book: SignalBook): Signals {
  const known = book[lead.domain.toLowerCase()];
  if (known) return known;
  return syntheticSignals(lead.domain);
}

export async function fetchRemoteSignals(
  baseUrl: string,
  domain: string,
  fetchImpl: typeof fetch = fetch,
  timeoutMs = 4000,
): Promise<Signals> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetchImpl(`${baseUrl.replace(/\/+$/, "")}/companies/${encodeURIComponent(domain)}`, {
      signal: controller.signal,
    });
    if (response.status === 429 || response.status >= 500) throw new RetryableError(`enrichment HTTP ${response.status}`);
    if (!response.ok) throw new Error(`enrichment HTTP ${response.status}`);
    return normalizeSignals(await response.json() as Partial<Signals>);
  } finally {
    clearTimeout(timer);
  }
}

export function syntheticSignals(domain: string): Signals {
  const hash = hashString(domain);
  const catalog = ["hubspot", "salesforce", "segment", "sheets"];
  const tech = [catalog[hash % catalog.length] ?? "sheets"];
  const hiring = hash % 2 === 0 ? ["Operations Manager"] : [];
  return {
    tech,
    hiring,
    news: [`Public site for ${domain} mentions a manual handoff`],
  };
}

function normalizeSignals(value: Partial<Signals> | null | undefined): Signals {
  return {
    tech: asStrings(value?.tech),
    hiring: asStrings(value?.hiring),
    news: asStrings(value?.news),
  };
}

function asStrings(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string" && item.trim().length > 0);
}

function hashString(value: string): number {
  let hash = 0;
  for (const char of value) hash = (hash * 33 + char.charCodeAt(0)) >>> 0;
  return hash;
}
