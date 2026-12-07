import { classify } from "./classify.js";
import { clip } from "./log.js";
import { verify } from "./signature.js";
import type { Store } from "./db.js";

export function ingestRaw(raw: string, signature: string | undefined, secret: string, store: Store): {
  status: number;
  body: Record<string, unknown>;
} {
  if (!verify(secret, raw, signature)) {
    return { status: 401, body: { error: "signature was rejected" } };
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    const incident = store.insert({
      source: "unknown",
      statusCode: 400,
      failureClass: "bad_payload",
      summary: "The body was not JSON.",
      message: "invalid json",
      payloadExcerpt: clip(raw),
    });
    return { status: 400, body: { error: "invalid json", incident } };
  }
  const record = asRecord(parsed);
  const status = typeof record?.status === "number" ? record.status : null;
  const message = typeof record?.message === "string" ? record.message : "";
  const source = typeof record?.source === "string" && record.source.trim() ? record.source.trim() : "unknown";
  const classified = classify({ status, message, payloadValid: true });
  const incident = store.insert({
    source,
    statusCode: status,
    failureClass: classified.failureClass,
    summary: classified.summary,
    message: message || classified.summary,
    payloadExcerpt: clip(JSON.stringify(record?.payload ?? {})),
  });
  return { status: 202, body: { incident } };
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
}
