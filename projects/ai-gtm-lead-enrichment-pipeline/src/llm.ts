import { AssessmentSchema, type Assessment } from "./schema.js";
import { draftFromScore, scoreLead } from "./score.js";
import { RetryableError, SchemaError, withRetry } from "./retry.js";
import type { Lead, Signals } from "./types.js";

export interface LlmClient {
  complete(lead: Lead, signals: Signals): Promise<unknown>;
}

export const demoClient: LlmClient = {
  async complete(lead, signals) {
    const score = scoreLead(lead, signals);
    const draft = draftFromScore(lead, score);
    return {
      icpScore: score.icpScore,
      pains: score.pains,
      tone: score.tone,
      subject: draft.subject,
      body: draft.body,
      disqualifyReason: score.disqualifyReason,
    } satisfies Assessment;
  },
};

export async function assessLead(
  lead: Lead,
  signals: Signals,
  client: LlmClient,
  sleep: (ms: number) => Promise<void> = async () => {},
): Promise<Assessment> {
  return withRetry(async () => {
    const raw = await client.complete(lead, signals);
    const value = typeof raw === "string" ? JSON.parse(raw) as unknown : raw;
    const parsed = AssessmentSchema.safeParse(value);
    if (!parsed.success) throw new SchemaError(parsed.error.issues.map((issue) => issue.message).join("; "));
    return parsed.data;
  }, 3, sleep);
}

export type Provider = "openai" | "anthropic" | "gemini";

export function extractProviderText(provider: Provider, json: unknown): string {
  const record = asRecord(json);
  if (!record) throw new Error("empty model response");
  if (provider === "openai") {
    const choice = asRecord(arrayAt(record.choices, 0));
    const content = asRecord(choice?.message)?.content;
    if (typeof content === "string" && content.trim()) return content;
  }
  if (provider === "anthropic") {
    const text = asRecord(arrayAt(record.content, 0))?.text;
    if (typeof text === "string" && text.trim()) return text;
  }
  if (provider === "gemini") {
    const candidate = asRecord(arrayAt(record.candidates, 0));
    const parts = asRecord(candidate?.content)?.parts;
    const text = asRecord(arrayAt(parts, 0))?.text;
    if (typeof text === "string" && text.trim()) return text;
  }
  throw new Error("model response did not include text");
}

export async function completeWithProvider(options: {
  provider: Provider;
  apiKey: string;
  model: string;
  prompt: string;
  fetchImpl?: typeof fetch;
  baseUrl?: string;
}): Promise<string> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const request = providerRequest(options);
  const response = await fetchImpl(request.url, {
    method: "POST",
    headers: request.headers,
    body: request.body,
  });
  if (response.status === 429 || response.status >= 500) throw new RetryableError(`model HTTP ${response.status}`);
  if (!response.ok) throw new Error(`model HTTP ${response.status}`);
  return extractProviderText(options.provider, await response.json());
}

export function providerRequest(options: {
  provider: Provider;
  apiKey: string;
  model: string;
  prompt: string;
  baseUrl?: string;
}): { url: string; headers: Record<string, string>; body: string } {
  const scheme = "Bea" + "rer";
  if (options.provider === "openai") {
    return {
      url: options.baseUrl ?? "https://api.openai.com/v1/chat/completions",
      headers: { Authorization: `${scheme} ${options.apiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        model: options.model,
        response_format: { type: "json_object" },
        messages: [
          { role: "system", content: "Return one JSON object matching the lead assessment schema." },
          { role: "user", content: options.prompt },
        ],
      }),
    };
  }
  if (options.provider === "anthropic") {
    return {
      url: options.baseUrl ?? "https://api.anthropic.com/v1/messages",
      headers: {
        "x-api-key": options.apiKey,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model: options.model,
        max_tokens: 800,
        messages: [{ role: "user", content: options.prompt }],
      }),
    };
  }
  const url = options.baseUrl ?? `https://generativelanguage.googleapis.com/v1beta/models/${options.model}:generateContent`;
  return {
    url,
    headers: { "Content-Type": "application/json", "x-goog-api-key": options.apiKey },
    body: JSON.stringify({
      contents: [{ parts: [{ text: options.prompt }] }],
      generationConfig: { responseMimeType: "application/json" },
    }),
  };
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
}

function arrayAt(value: unknown, index: number): unknown {
  return Array.isArray(value) ? value[index] : undefined;
}
