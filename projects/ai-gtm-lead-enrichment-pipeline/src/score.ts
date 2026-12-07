import type { Lead, Score, Signals } from "./types.js";

const ICP_TECH = new Set(["hubspot", "salesforce", "segment"]);

export function scoreLead(lead: Lead, signals: Signals): Score {
  if (lead.employees < 5 || lead.email.endsWith("@gmail.example")) {
    return {
      icpScore: 12,
      pains: ["No buying team or system of record"],
      tone: "friendly",
      disqualifyReason: "Not a company buying team",
    };
  }
  let score = 35;
  if (lead.employees >= 50 && lead.employees <= 500) score += 20;
  else if (lead.employees > 500) score += 10;
  if (lead.industry === "SaaS" || lead.industry === "Logistics" || lead.industry === "Finance") score += 15;
  if (signals.hiring.length > 0) score += 15;
  if (signals.tech.some((item) => ICP_TECH.has(item.toLowerCase()))) score += 10;
  if (lead.industry === "Agency" && lead.employees < 20) score -= 20;
  const tone = lead.industry === "SaaS" ? "consultative" : lead.industry === "Logistics" ? "direct" : "friendly";
  return {
    icpScore: clamp(score),
    pains: painsFor(lead, signals),
    tone,
    disqualifyReason: null,
  };
}

export function draftFromScore(lead: Lead, score: Score): {
  subject: string;
  body: string;
} {
  const first = lead.contactName.split(" ")[0] || "there";
  const pain = score.pains[0] ?? "the handoff into the first meeting";
  const lowered = pain.charAt(0).toLowerCase() + pain.slice(1);
  return {
    subject: `${lead.company}: a tighter first meeting`,
    body: `Hi ${first}, ${lead.company} looks close to the teams we help when ${lowered}. I can show the queue that keeps a high-score lead from going out unreviewed. Worth 15 minutes?`,
  };
}

function painsFor(lead: Lead, signals: Signals): string[] {
  const pains: string[] = [];
  if (signals.hiring[0]) pains.push(`Open role: ${signals.hiring[0]}`);
  if (signals.news[0]) pains.push(signals.news[0]);
  if (signals.tech.length === 0) pains.push("No shared view of which inbound leads deserve a meeting");
  else pains.push(`Stack ${signals.tech.join(", ")} still needs a human gate before the first email`);
  if (pains.length === 0) pains.push(`${lead.company} has no recorded buying signal`);
  return pains.slice(0, 4);
}

function clamp(value: number): number {
  return Math.max(0, Math.min(100, value));
}
