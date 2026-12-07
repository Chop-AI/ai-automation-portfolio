import type { LeadCounts, Store } from "./store.js";

export interface PipelineReport extends LeadCounts {
  gatePassRate: number;
}

export function buildReport(store: Store): PipelineReport {
  const counts = store.counts();
  const considered = counts.pending + counts.rejected + counts.approved;
  const passed = counts.pending + counts.approved;
  return {
    ...counts,
    gatePassRate: considered === 0 ? 0 : Number((passed / considered).toFixed(3)),
  };
}

export function formatReport(report: PipelineReport): string {
  const rate = `${Math.round(report.gatePassRate * 100)}%`;
  return [
    `Pending approval: ${report.pending}`,
    `Rejected: ${report.rejected}`,
    `Approved: ${report.approved}`,
    `Gate pass rate: ${rate}`,
  ].join("\n");
}
