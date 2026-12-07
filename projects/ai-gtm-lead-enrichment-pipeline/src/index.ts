import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadSignalBook } from "./enrich.js";
import { readLeadsCsv } from "./csv.js";
import { completeWithProvider, demoClient, type LlmClient, type Provider } from "./llm.js";
import { log } from "./log.js";
import { ingestLeads } from "./pipeline.js";
import { buildReport, formatReport } from "./report.js";
import { startServer } from "./server.js";
import { openStore } from "./store.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const DEMO_WEBHOOK_TOKEN = "demo-webhook-token";

async function main(): Promise<void> {
  const args = new Set(process.argv.slice(2));
  const live = args.has("--live");
  const serve = args.has("--serve");
  const client = live ? liveClient() : demoClient;
  const store = openStore(path.join(root, "data", "leads.db"));
  const book = loadSignalBook(path.join(root, "sample-data", "signals.json"));
  if (store.list().length === 0) {
    const csv = readLeadsCsv(path.join(root, "sample-data", "leads.csv"));
    if (csv.errors.length > 0) throw new Error(csv.errors.join("; "));
    await ingestLeads(csv.leads, { store, book, client });
  }
  console.log(formatReport(buildReport(store)));
  if (!serve) {
    store.close();
    return;
  }
  const port = Number(process.env.PORT || 8788);
  const server = await startServer(port, {
    store,
    book,
    client,
    webhookToken: process.env.WEBHOOK_TOKEN || DEMO_WEBHOOK_TOKEN,
    enrichmentBaseUrl: process.env.ENRICHMENT_BASE_URL || undefined,
  });
  const address = server.address();
  const bound = address && typeof address !== "string" ? address.port : port;
  log("info", "review.listening", { url: `http://127.0.0.1:${bound}/` });
}

function liveClient(): LlmClient {
  const choices: { provider: Provider; key: string | undefined; model: string }[] = [
    { provider: "openai", key: process.env.OPENAI_API_KEY, model: process.env.OPENAI_MODEL || "gpt-4.1-mini" },
    { provider: "anthropic", key: process.env.ANTHROPIC_API_KEY, model: process.env.ANTHROPIC_MODEL || "claude-sonnet-4-5" },
    { provider: "gemini", key: process.env.GEMINI_API_KEY, model: process.env.GEMINI_MODEL || "gemini-2.5-flash" },
  ];
  const selected = choices.find((item) => item.key && item.key.trim());
  if (!selected?.key) {
    throw new Error("Live mode needs OPENAI_API_KEY, ANTHROPIC_API_KEY, or GEMINI_API_KEY. Use npm run demo without a key.");
  }
  return {
    async complete(lead, signals) {
      return completeWithProvider({
        provider: selected.provider,
        apiKey: selected.key as string,
        model: selected.model,
        prompt: JSON.stringify({ lead, signals }),
      });
    },
  };
}

main().catch((error) => {
  log("error", "process.failed", { message: error instanceof Error ? error.message : String(error) });
  process.exit(1);
});
