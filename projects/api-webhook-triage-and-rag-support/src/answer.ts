import type { ScoredChunk } from "./rag.js";

export interface Answer {
  answer: string;
  sources: { path: string; heading: string; score: number }[];
  example: string | null;
}

export function draftAnswer(ticket: string, hits: readonly ScoredChunk[], failureClass: string | null): Answer {
  const sources = hits.map((hit) => ({ path: hit.chunk.path, heading: hit.chunk.heading, score: Number(hit.score.toFixed(3)) }));
  if (hits.length === 0) {
    return {
      answer: `No runbook section matched this ticket: ${ticket}`,
      sources,
      example: null,
    };
  }
  const top = hits[0]?.chunk;
  if (!top) return { answer: "No runbook section matched.", sources, example: null };
  const steps = top.text
    .split(/\n/)
    .map((line) => line.trim())
    .filter((line) => /^\d+\.\s+/.test(line) || line.startsWith("- "))
    .slice(0, 6);
  const fence = /```(?:bash|sh)?\n([\s\S]*?)```/.exec(top.text);
  const example = fence?.[1]?.trim() ?? null;
  const lines = [
    failureClass ? `Likely class: ${failureClass}.` : "Likely class: look at the closest runbook section.",
    `Start with ${top.path} (${top.heading}).`,
    steps.length > 0 ? `Steps:\n${steps.join("\n")}` : top.text.slice(0, 500),
    example ? `Example:\n${example}` : "",
    `Sources: ${sources.map((source) => `${source.path}#${source.heading}`).join(", ")}`,
  ];
  return { answer: lines.filter(Boolean).join("\n\n"), sources, example };
}
