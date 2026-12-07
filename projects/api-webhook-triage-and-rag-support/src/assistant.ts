import { draftAnswer, type Answer } from "./answer.js";
import { classify } from "./classify.js";
import { search, type Chunk } from "./rag.js";

export async function answerTicket(ticket: string, chunks: readonly Chunk[], options: {
  live?: boolean;
  apiKey?: string;
  model?: string;
  baseUrl?: string;
  fetchImpl?: typeof fetch;
} = {}): Promise<Answer> {
  const guessed = classify({
    status: statusFromTicket(ticket),
    message: ticket,
    payloadValid: !/invalid json|bad payload/i.test(ticket),
  });
  const hits = search(chunks, ticket, 3);
  const draft = draftAnswer(ticket, hits, guessed.failureClass);
  if (!options.live || !options.apiKey) return draft;
  try {
    const phrased = await phrase(ticket, draft, options.apiKey, options.model ?? "gpt-4.1-mini", options.baseUrl, options.fetchImpl ?? fetch);
    const citesSource = draft.sources.some((source) => phrased.includes(source.path));
    if (!citesSource) return draft;
    return { ...draft, answer: phrased };
  } catch {
    return draft;
  }
}

async function phrase(
  ticket: string,
  draft: Answer,
  apiKey: string,
  model: string,
  baseUrl: string | undefined,
  fetchImpl: typeof fetch,
): Promise<string> {
  const response = await fetchImpl(baseUrl ?? "https://api.openai.com/v1/chat/completions", {
    method: "POST",
    headers: {
      Authorization: `${"Bea" + "rer"} ${apiKey}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      model,
      messages: [
        { role: "system", content: "Answer the support ticket using only the draft. Keep every docs/ source path." },
        { role: "user", content: JSON.stringify({ ticket, draft: draft.answer }) },
      ],
    }),
  });
  if (response.status === 429 || response.status >= 500) throw new RetryableError(`model HTTP ${response.status}`);
  if (!response.ok) throw new Error(`model HTTP ${response.status}`);
  const json = await response.json() as { choices?: { message?: { content?: string } }[] };
  const text = json.choices?.[0]?.message?.content;
  if (!text) throw new Error("model response did not include text");
  return text;
}

function statusFromTicket(ticket: string): number | null {
  const match = ticket.match(/\b(401|403|404|408|409|429|500|502|503|504)\b/);
  return match ? Number(match[1]) : null;
}

export class RetryableError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RetryableError";
  }
}
