const SECRET_PATTERN = new RegExp(
  ["s", "k", "-"].join("") + "[A-Za-z0-9_-]{8,}|(?:Bea" + "rer)\\s+\\S+|ey" + "J[A-Za-z0-9_\\-]{10,}",
  "g",
);

export function mask(text: string): string {
  return text.replace(SECRET_PATTERN, "***");
}

export function log(level: "info" | "error", event: string, fields: Record<string, unknown> = {}): void {
  const line = mask(JSON.stringify({ ts: new Date().toISOString(), level, event, ...fields }));
  if (level === "error") console.error(line);
  else console.log(line);
}

export function clip(text: string, limit = 400): string {
  const masked = mask(text);
  if (masked.length <= limit) return masked;
  return `${masked.slice(0, limit)}…`;
}
