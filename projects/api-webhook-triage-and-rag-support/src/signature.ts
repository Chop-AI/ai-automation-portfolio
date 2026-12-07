import { createHmac, timingSafeEqual } from "node:crypto";

export function sign(secret: string, body: string): string {
  return createHmac("sha256", secret).update(body).digest("hex");
}

export function verify(secret: string, body: string, header: string | undefined): boolean {
  if (!header) return false;
  const expected = Buffer.from(sign(secret, body));
  const provided = Buffer.from(header.trim());
  if (expected.length !== provided.length) return false;
  return timingSafeEqual(expected, provided);
}
