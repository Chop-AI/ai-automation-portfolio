import fs from "node:fs";
import path from "node:path";

const SECRET_HEADERS = new Set(["authorization", "cookie", "set-cookie", "proxy-authorization", "x-api-key"]);

const SECRET_PATTERN = new RegExp(
  ["s", "k", "-"].join("") + "[A-Za-z0-9_-]{8,}|(?:Bea" + "rer)\\s+[A-Za-z0-9._\\-]+|ey" + "J[A-Za-z0-9_\\-]{10,}",
  "g",
);

export function maskText(text: string, secrets: readonly string[] = []): string {
  let out = text.replace(SECRET_PATTERN, "***");
  for (const secret of secrets) {
    if (secret.length < 8 || !out.includes(secret)) continue;
    out = out.split(secret).join("***");
  }
  return out;
}

export function formatHeaders(headers: Headers, secrets: readonly string[]): string {
  const lines: string[] = [];
  headers.forEach((value, key) => {
    const shown = SECRET_HEADERS.has(key.toLowerCase()) ? "***" : value;
    lines.push(`${key}: ${shown}`);
  });
  return maskText(lines.join("\n"), secrets);
}

export interface HttpExchange {
  method: string;
  url: string;
  requestHeaders: string;
  requestBody: string | null;
  status: number | null;
  responseHeaders: string;
  responseBody: string;
  durationMs: number;
  error?: string;
}

export class HttpLogger {
  private readonly secrets: readonly string[];

  constructor(
    private readonly filePath: string,
    secrets: readonly string[],
  ) {
    this.secrets = secrets.filter((secret) => secret.length >= 8);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
  }

  exchange(entry: HttpExchange): void {
    const lines = [
      `${new Date().toISOString()} ${entry.method} ${maskText(entry.url, this.secrets)}`,
      "request-headers:",
      entry.requestHeaders || "(none)",
      "request-body:",
      entry.requestBody ?? "(empty)",
      `status: ${entry.status ?? "network"}`,
      "response-headers:",
      entry.responseHeaders || "(none)",
      "response-body:",
      clip(entry.responseBody),
      `duration-ms: ${entry.durationMs}`,
    ];
    if (entry.error) lines.push(`error: ${entry.error}`);
    lines.push("---", "");
    fs.appendFileSync(this.filePath, maskText(lines.join("\n"), this.secrets), "utf8");
  }
}

export function logEvent(level: "info" | "error", event: string, fields: Record<string, unknown> = {}): void {
  const payload = maskText(JSON.stringify({ ts: new Date().toISOString(), level, event, ...fields }));
  if (level === "error") console.error(payload);
  else console.log(payload);
}

function clip(value: string): string {
  if (value.length <= 200_000) return value;
  return `${value.slice(0, 200_000)}\n…truncated, total characters ${value.length}`;
}
