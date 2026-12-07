import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { HttpLogger, maskText } from "../src/log.js";

test("masks authorization headers and inline credentials", () => {
  const secret = "demo-marketplace-token";
  const shaped = ["s", "k", "-"].join("") + "live-example-value";
  const masked = maskText(`Authorization: ${secret} ${shaped}`, [secret]);
  assert.equal(masked.includes(secret), false);
  assert.equal(masked.includes(shaped), false);

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sync-log-"));
  const file = path.join(dir, "http.log");
  const logger = new HttpLogger(file, [secret]);
  const headers = new Headers({ Authorization: secret });
  logger.exchange({
    method: "PUT",
    url: "http://127.0.0.1/stocks",
    requestHeaders: `authorization: ${secret}`,
    requestBody: "{}",
    status: 204,
    responseHeaders: "",
    responseBody: "",
    durationMs: 3,
  });
  const written = fs.readFileSync(file, "utf8");
  assert.equal(written.includes(secret), false);
  assert.equal(headers.get("authorization"), secret);
});
