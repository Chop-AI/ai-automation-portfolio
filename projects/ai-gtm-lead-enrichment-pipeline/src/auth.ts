import { timingSafeEqual } from "node:crypto";

export function tokensMatch(expected: string, provided: string | undefined): boolean {
  if (!provided) return false;
  const left = Buffer.from(expected);
  const right = Buffer.from(provided.trim());
  if (left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}
