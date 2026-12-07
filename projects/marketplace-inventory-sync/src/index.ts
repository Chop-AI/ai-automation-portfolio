import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadConfig, type Config } from "./config.js";
import { openStore } from "./db.js";
import { HttpMarketplace } from "./http-api.js";
import { HttpLogger, logEvent } from "./log.js";
import { demoMarkingFile, demoState, startMock } from "./mock-server.js";
import { formatReport, runSync } from "./sync.js";
import { startStatusServer } from "./server.js";
import fs from "node:fs";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

async function main(): Promise<void> {
  const args = new Set(process.argv.slice(2));
  const demoMode = args.has("--mock") || process.env.DEMO_MODE === "true";
  const once = args.has("--once");
  const serve = args.has("--serve");
  let config = loadConfig(process.env, root, demoMode);
  let closeMock = async () => {};

  if (demoMode) {
    ensureDemoFiles(config);
    const mock = await startMock(demoState(config.token), 0);
    closeMock = mock.close;
    config = { ...config, contentApiUrl: mock.url, marketplaceApiUrl: mock.url };
    logEvent("info", "demo.ready", { marketplace: mock.url });
  }

  const store = openStore(config.dbPath);
  const logger = new HttpLogger(config.logFile, [config.token]);
  const api = new HttpMarketplace(config, logger);

  const run = async () => {
    const report = await runSync({ config, api, store });
    console.log(formatReport(report));
  };

  await run();
  if (once || !serve) {
    store.close();
    await closeMock();
    return;
  }

  const server = await startStatusServer(config.port, store);
  const address = server.address();
  const port = address && typeof address !== "string" ? address.port : config.port;
  logEvent("info", "status.listening", { url: `http://127.0.0.1:${port}/` });
  const timer = setInterval(() => {
    run().catch((error) => logEvent("error", "sync.failed", { message: error instanceof Error ? error.message : String(error) }));
  }, config.intervalSeconds * 1000);
  const shutdown = async () => {
    clearInterval(timer);
    server.close();
    store.close();
    await closeMock();
    process.exit(0);
  };
  process.on("SIGINT", () => void shutdown());
  process.on("SIGTERM", () => void shutdown());
}

function ensureDemoFiles(config: Config): void {
  if (!fs.existsSync(config.sgtinCodesPath)) {
    fs.mkdirSync(path.dirname(config.sgtinCodesPath), { recursive: true });
    fs.writeFileSync(config.sgtinCodesPath, demoMarkingFile(), "utf8");
  }
}

main().catch((error) => {
  logEvent("error", "process.failed", { message: error instanceof Error ? error.message : String(error) });
  process.exit(1);
});
