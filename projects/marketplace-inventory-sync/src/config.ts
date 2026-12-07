import fs from "node:fs";
import path from "node:path";

export interface Config {
  token: string;
  contentApiUrl: string;
  marketplaceApiUrl: string;
  stocksCsvPath: string;
  sgtinCodesPath: string;
  dryRun: boolean;
  syncNorthHub: boolean;
  port: number;
  intervalSeconds: number;
  logFile: string;
  dbPath: string;
  demoMode: boolean;
}

const DEMO_TOKEN = "demo-marketplace-token";

export function parseEnvFile(text: string): Record<string, string> {
  const values: Record<string, string> = {};
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const body = line.startsWith("export ") ? line.slice("export ".length).trim() : line;
    const eq = body.indexOf("=");
    if (eq <= 0) continue;
    const key = body.slice(0, eq).trim();
    let value = body.slice(eq + 1).trim();
    if (
      (value.startsWith("\"") && value.endsWith("\"")) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    if (key) values[key] = value;
  }
  return values;
}

export function loadConfig(env: NodeJS.ProcessEnv, cwd: string, demoMode: boolean): Config {
  const filePath = path.join(cwd, ".env");
  const fromFile = !demoMode && fs.existsSync(filePath) ? parseEnvFile(fs.readFileSync(filePath, "utf8")) : {};
  const pick = (name: string): string | undefined => {
    if (env[name] !== undefined && env[name] !== "") return env[name];
    if (fromFile[name] !== undefined && fromFile[name] !== "") return fromFile[name];
    return undefined;
  };

  const token = (pick("MARKETPLACE_TOKEN") ?? "").replace(/^Bearer\s+/i, "").trim();
  if (!demoMode && !token) {
    throw new Error("MARKETPLACE_TOKEN is missing. Copy .env.example to .env or run npm run demo.");
  }

  return {
    token: token || DEMO_TOKEN,
    contentApiUrl: trimUrl(pick("CONTENT_API_URL") ?? "https://content-api.example.com"),
    marketplaceApiUrl: trimUrl(pick("MARKETPLACE_API_URL") ?? "https://marketplace-api.example.com"),
    stocksCsvPath: path.resolve(cwd, pick("STOCKS_CSV_PATH") ?? "./sample-data/stocks.csv"),
    sgtinCodesPath: path.resolve(cwd, pick("SGTIN_CODES_PATH") ?? "./sample-data/marking-codes.txt"),
    dryRun: flag("DRY_RUN", pick("DRY_RUN"), false),
    syncNorthHub: flag("SYNC_NORTH_HUB", pick("SYNC_NORTH_HUB"), true),
    port: integer("PORT", pick("PORT"), 8787, 0, 65535),
    intervalSeconds: integer("SYNC_INTERVAL_SECONDS", pick("SYNC_INTERVAL_SECONDS"), 60, 1, 86_400),
    logFile: path.resolve(cwd, "logs", "http.log"),
    dbPath: path.resolve(cwd, "data", "sync.db"),
    demoMode,
  };
}

function flag(name: string, raw: string | undefined, fallback: boolean): boolean {
  if (raw === undefined) return fallback;
  const value = raw.trim().toLowerCase();
  if (value === "1" || value === "true" || value === "yes" || value === "on") return true;
  if (value === "0" || value === "false" || value === "no" || value === "off") return false;
  throw new Error(`${name} must be true or false`);
}

function integer(name: string, raw: string | undefined, fallback: number, min: number, max: number): number {
  if (raw === undefined) return fallback;
  if (!/^\d+$/.test(raw)) throw new Error(`${name} must be an integer`);
  const value = Number(raw);
  if (value < min || value > max) throw new Error(`${name} must be from ${min} to ${max}`);
  return value;
}

function trimUrl(url: string): string {
  return url.replace(/\/+$/, "");
}
