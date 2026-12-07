export type FailureClass =
  | "auth"
  | "rate_limit"
  | "timeout"
  | "bad_payload"
  | "conflict"
  | "not_found"
  | "upstream"
  | "unknown";

export function classify(input: {
  status: number | null;
  message: string;
  payloadValid: boolean;
}): { failureClass: FailureClass; summary: string } {
  const message = input.message.toLowerCase();
  if (input.status === 408 || input.status === 504 || message.includes("timeout") || message.includes("timed out")) {
    return { failureClass: "timeout", summary: "The call exceeded the time limit." };
  }
  if (input.status === 401 || input.status === 403) {
    return { failureClass: "auth", summary: "The credential was rejected." };
  }
  if (input.status === 429 || message.includes("rate limit")) {
    return { failureClass: "rate_limit", summary: "The provider asked us to slow down." };
  }
  if (input.status === 409) return { failureClass: "conflict", summary: "The write collided with current state." };
  if (input.status === 404) return { failureClass: "not_found", summary: "The resource was not found." };
  if (input.status === 400 || !input.payloadValid) {
    return { failureClass: "bad_payload", summary: "The payload failed validation." };
  }
  if (input.status !== null && input.status >= 500) {
    return { failureClass: "upstream", summary: "The upstream service failed." };
  }
  return { failureClass: "unknown", summary: "The failure did not match a known class." };
}
