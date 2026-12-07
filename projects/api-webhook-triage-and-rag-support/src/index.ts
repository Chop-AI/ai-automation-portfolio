import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { answerTicket } from "./assistant.js";
import { openStore } from "./db.js";
import { ingestRaw } from "./ingest.js";
import { log } from "./log.js";
import { loadDocs } from "./rag.js";
import { startServer } from "./server.js";
import { sign } from "./signature.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const DEMO_SECRET = "demo-webhook-secret";

async function main(): Promise<void> {
  const args = new Set(process.argv.slice(2));
  const live = args.has("--live");
  const serve = args.has("--serve");
  const secret = process.env.WEBHOOK_SECRET || DEMO_SECRET;
  const apiKey = process.env.OPENAI_API_KEY || "";
  if (live && !apiKey) throw new Error("Live mode needs OPENAI_API_KEY. Use npm run demo.");
  const chunks = loadDocs(path.join(root, "docs"));
  const store = openStore(path.join(root, "data", "incidents.db"));
  if (store.list().length === 0) seed(store, secret);
  const sample = await answerTicket("Customer webhook returns HTTP 429 and Retry-After. What should we change?", chunks, {
    live,
    apiKey,
    baseUrl: process.env.LLM_BASE_URL,
  });
  console.log(sample.answer);
  if (!serve) {
    store.close();
    return;
  }
  const port = Number(process.env.PORT || 8790);
  const server = await startServer(port, { store, chunks, secret, live, apiKey });
  const address = server.address();
  const bound = address && typeof address !== "string" ? address.port : port;
  log("info", "triage.listening", { url: `http://127.0.0.1:${bound}/` });
}

function seed(store: ReturnType<typeof openStore>, secret: string): void {
  const file = path.join(root, "sample-data", "events.json");
  const events = JSON.parse(fs.readFileSync(file, "utf8")) as unknown[];
  for (const event of events) {
    const raw = JSON.stringify(event);
    const result = ingestRaw(raw, sign(secret, raw), secret, store);
    if (result.status !== 202) throw new Error(`sample event was not accepted: ${result.status}`);
  }
}

main().catch((error) => {
  log("error", "process.failed", { message: error instanceof Error ? error.message : String(error) });
  process.exit(1);
});
