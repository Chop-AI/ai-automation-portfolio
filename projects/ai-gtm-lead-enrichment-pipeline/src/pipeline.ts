import { enrichLead, fetchRemoteSignals, type SignalBook } from "./enrich.js";
import { decide } from "./gate.js";
import { assessLead, type LlmClient } from "./llm.js";
import { log } from "./log.js";
import type { Store, StoredLead } from "./store.js";
import type { Lead } from "./types.js";

export interface IngestResult {
  received: number;
  duplicates: number;
  created: StoredLead[];
}

export async function ingestLeads(leads: readonly Lead[], deps: {
  store: Store;
  book: SignalBook;
  client: LlmClient;
  enrichmentBaseUrl?: string;
  fetchImpl?: typeof fetch;
  sleep?: (ms: number) => Promise<void>;
  threshold?: number;
}): Promise<IngestResult> {
  const created: StoredLead[] = [];
  let duplicates = 0;
  for (const lead of leads) {
    const fingerprint = lead.email.trim().toLowerCase();
    if (deps.store.has(fingerprint)) {
      duplicates += 1;
      log("info", "lead.duplicate", { email: fingerprint });
      continue;
    }
    const signals = deps.enrichmentBaseUrl
      ? await fetchRemoteSignals(deps.enrichmentBaseUrl, lead.domain, deps.fetchImpl)
      : enrichLead(lead, deps.book);
    const assessment = await assessLead(lead, signals, deps.client, deps.sleep);
    const decision = decide(assessment, deps.threshold);
    const row = deps.store.insert({
      fingerprint,
      lead,
      signals,
      assessment,
      status: decision.status,
      reason: decision.reason,
    });
    created.push(row);
    log("info", "lead.scored", { id: row.id, company: lead.company, score: assessment.icpScore, status: decision.status });
  }
  return { received: leads.length, duplicates, created };
}
