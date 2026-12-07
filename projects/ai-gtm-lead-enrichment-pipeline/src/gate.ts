import type { Assessment } from "./schema.js";

export const APPROVAL_THRESHOLD = 70;

export function decide(assessment: Assessment, threshold = APPROVAL_THRESHOLD): {
  status: "pending_approval" | "rejected";
  reason: string | null;
} {
  if (assessment.disqualifyReason) return { status: "rejected", reason: assessment.disqualifyReason };
  if (assessment.icpScore < threshold) {
    return { status: "rejected", reason: `ICP score ${assessment.icpScore} is below ${threshold}` };
  }
  return { status: "pending_approval", reason: null };
}
