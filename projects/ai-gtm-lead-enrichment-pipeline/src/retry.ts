export class RetryableError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RetryableError";
  }
}

export class SchemaError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SchemaError";
  }
}

export function isRetryable(error: unknown): boolean {
  if (error instanceof RetryableError || error instanceof SchemaError || error instanceof SyntaxError) return true;
  return error instanceof Error && error.name === "AbortError";
}

export async function withRetry<T>(
  fn: () => Promise<T>,
  attempts: number,
  sleep: (ms: number) => Promise<void>,
): Promise<T> {
  let last: unknown;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      return await fn();
    } catch (error) {
      last = error;
      if (attempt === attempts || !isRetryable(error)) throw error;
      await sleep(25 * 2 ** (attempt - 1));
    }
  }
  throw last;
}
