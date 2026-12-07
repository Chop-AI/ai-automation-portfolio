import assert from "node:assert/strict";
import test from "node:test";
import { decide } from "../src/gate.js";
import { AssessmentSchema } from "../src/schema.js";
import { draftFromScore, scoreLead } from "../src/score.js";
import { demoClient } from "../src/llm.js";
import type { Signals } from "../src/types.js";

const signals: Signals = { tech: ["hubspot"], hiring: ["RevOps Manager"], news: ["Opened a second pod"] };

test("scores a fit, a small agency, and a personal inbox differently", () => {
  const fit = scoreLead(lead("SaaS", 180, "a@northwind.example"), signals);
  const agency = scoreLead(lead("Agency", 8, "a@pebble.example"), { tech: ["notion"], hiring: [], news: ["small studio"] });
  const personal = scoreLead(lead("Media", 1, "a@gmail.example"), { tech: [], hiring: [], news: [] });
  assert.equal(fit.icpScore, 95);
  assert.equal(agency.icpScore, 15);
  assert.equal(personal.disqualifyReason, "Not a company buying team");
  assert.equal(decide({ ...draft(fit), icpScore: fit.icpScore, disqualifyReason: null }).status, "pending_approval");
  assert.equal(decide({ ...draft(agency), icpScore: agency.icpScore, disqualifyReason: null }).status, "rejected");
});

test("demo assessment matches the schema", async () => {
  const sample = lead("Logistics", 420, "j@lumenfreight.example");
  const book = { tech: ["salesforce"], hiring: ["Logistics Systems Lead"], news: ["Shared inbox"] };
  const raw = await demoClient.complete(sample, book);
  const parsed = AssessmentSchema.safeParse(raw);
  assert.equal(parsed.success, true);
  if (parsed.success) assert.equal(parsed.data.icpScore, 95);
});

function lead(industry: string, employees: number, email: string) {
  return {
    company: "Example Co",
    domain: email.split("@")[1] ?? "example.com",
    contactName: "Avery Stone",
    email,
    title: "VP",
    industry,
    employees,
    source: "test",
  };
}

function draft(score: ReturnType<typeof scoreLead>) {
  const text = draftFromScore(lead("SaaS", 180, "a@northwind.example"), score);
  return {
    pains: score.pains,
    tone: score.tone,
    subject: text.subject,
    body: text.body,
    disqualifyReason: score.disqualifyReason,
    icpScore: score.icpScore,
  };
}
