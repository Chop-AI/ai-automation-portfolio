import http from "node:http";
import { GS, type IncomingOrder } from "./sgtin.js";

export interface MockState {
  token: string;
  cards: { chrtId: number; skus: string[] }[];
  warehouses: { id: number; name: string }[];
  stocks: Record<string, Record<string, number>>;
  orders: IncomingOrder[];
  supplies: { id: string; name: string; orders: string[] }[];
  sgtins: Record<string, string | null>;
  supplySeq: number;
  rateLimitRemaining: string | null;
}

export function demoState(token: string): MockState {
  return {
    token,
    cards: [
      { chrtId: 501, skus: ["4601111111111", "4601111111118"] },
      { chrtId: 502, skus: ["4602222222222"] },
      { chrtId: 503, skus: ["4603333333333"] },
      { chrtId: 504, skus: ["4604444444444", "4604444444451"] },
    ],
    warehouses: [
      { id: 910001, name: "Main DC" },
      { id: 910002, name: "North Hub" },
    ],
    stocks: {
      "910001": { "501": 0, "502": 4, "504": 9 },
      "910002": { "502": 0, "503": 1 },
    },
    orders: [
      { orderId: "9001", warehouseId: "910001", sku: "4602222222222", article: "DEMO-TEE", requiresSgtin: true },
      { orderId: "9002", warehouseId: "910001", sku: "4603333333333", article: "DEMO-MUG", requiresSgtin: true },
      { orderId: "9003", warehouseId: "910001", sku: "4601111111111", article: "DEMO-CAP", requiresSgtin: false },
    ],
    supplies: [],
    sgtins: {},
    supplySeq: 1,
    rateLimitRemaining: null,
  };
}

export function demoMarkingFile(): string {
  return `0104602222222222${GS}21DEMO000001\n0104602222222222${GS}21DEMO000002\n`;
}

export function startMock(state: MockState, port = 0): Promise<{ url: string; close: () => Promise<void> }> {
  const server = http.createServer((req, res) => {
    void handle(req, res, state);
  });
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => {
      const address = server.address();
      if (!address || typeof address === "string") {
        reject(new Error("Mock server failed to bind"));
        return;
      }
      resolve({
        url: `http://127.0.0.1:${address.port}`,
        close: () => new Promise((done, fail) => server.close((error) => (error ? fail(error) : done()))),
      });
    });
  });
}

async function handle(req: http.IncomingMessage, res: http.ServerResponse, state: MockState): Promise<void> {
  const url = new URL(req.url ?? "/", "http://127.0.0.1");
  const body = await readBody(req);
  if ((req.headers.authorization ?? "") !== state.token) {
    send(res, 401, { error: "unauthorized" }, state);
    return;
  }
  try {
    route(state, req.method ?? "GET", url.pathname, body, res);
  } catch (error) {
    const message = error instanceof Error ? error.message : "mock error";
    send(res, 500, { error: message }, state);
  }
}

function route(state: MockState, method: string, pathname: string, body: string, res: http.ServerResponse): void {
  if (method === "POST" && pathname === "/content/v2/get/cards/list") {
    send(res, 200, {
      cards: state.cards.map((card) => ({ sizes: [{ chrtID: card.chrtId, skus: card.skus }] })),
      cursor: { total: state.cards.length },
    }, state);
    return;
  }
  if (method === "GET" && pathname === "/api/v3/warehouses") {
    send(res, 200, state.warehouses, state);
    return;
  }
  const stocks = pathname.match(/^\/api\/v3\/stocks\/(\d+)$/);
  if (stocks && method === "POST") {
    const warehouseId = stocks[1] ?? "";
    const requested = asRecord(JSON.parse(body || "{}"));
    const ids = Array.isArray(requested?.chrtIds) ? requested.chrtIds.map((id) => String(id)) : [];
    const table = state.stocks[warehouseId] ?? {};
    send(res, 200, {
      stocks: ids.filter((id) => table[id] !== undefined).map((id) => ({ chrtId: Number(id), amount: table[id] })),
    }, state);
    return;
  }
  if (stocks && method === "PUT") {
    const warehouseId = stocks[1] ?? "";
    const parsed = asRecord(JSON.parse(body || "{}"));
    const rows = Array.isArray(parsed?.stocks) ? parsed.stocks : [];
    const table = state.stocks[warehouseId] ?? {};
    for (const item of rows) {
      const row = asRecord(item);
      if (!row) continue;
      table[String(row.chrtId)] = Number(row.amount);
    }
    state.stocks[warehouseId] = table;
    send(res, 204, null, state);
    return;
  }
  if (method === "GET" && pathname === "/api/v3/orders/new") {
    send(res, 200, {
      orders: state.orders.map((order) => ({
        id: Number(order.orderId),
        warehouseId: Number(order.warehouseId),
        sku: order.sku,
        article: order.article,
        requiredMeta: order.requiresSgtin ? ["sgtin"] : [],
      })),
    }, state);
    return;
  }
  if (method === "POST" && pathname === "/api/v3/supplies") {
    const parsed = asRecord(JSON.parse(body || "{}"));
    const id = `SUP-${state.supplySeq}`;
    state.supplySeq += 1;
    state.supplies.push({ id, name: String(parsed?.name ?? "marked"), orders: [] });
    send(res, 201, { id }, state);
    return;
  }
  const supplyOrders = pathname.match(/^\/api\/marketplace\/v3\/supplies\/([^/]+)\/orders$/);
  if (supplyOrders && method === "PATCH") {
    const supply = state.supplies.find((item) => item.id === supplyOrders[1]);
    if (!supply) {
      send(res, 404, { error: "supply not found" }, state);
      return;
    }
    const parsed = asRecord(JSON.parse(body || "{}"));
    const ids = Array.isArray(parsed?.orders) ? parsed.orders.map((id) => String(id)) : [];
    supply.orders.push(...ids);
    send(res, 204, null, state);
    return;
  }
  if (method === "POST" && pathname === "/api/marketplace/v3/orders/meta") {
    const parsed = asRecord(JSON.parse(body || "{}"));
    const ids = Array.isArray(parsed?.orders) ? parsed.orders.map((id) => String(id)) : [];
    send(res, 200, {
      orders: ids.map((id) => ({
        id: Number(id),
        metaDetails: [{ key: "sgtin", value: state.sgtins[id] ?? null }],
      })),
    }, state);
    return;
  }
  const sgtin = pathname.match(/^\/api\/v3\/orders\/(\d+)\/meta\/sgtin$/);
  if (sgtin && method === "PUT") {
    const parsed = asRecord(JSON.parse(body || "{}"));
    const codes = Array.isArray(parsed?.sgtins) ? parsed.sgtins.map((code) => String(code)) : [];
    state.sgtins[sgtin[1] ?? ""] = codes[0] ?? null;
    send(res, 204, null, state);
    return;
  }
  send(res, 404, { error: "not found", method, pathname }, state);
}

function send(res: http.ServerResponse, status: number, body: unknown, state: MockState): void {
  const headers: Record<string, string> = {};
  if (state.rateLimitRemaining !== null) {
    headers["X-RateLimit-Remaining"] = state.rateLimitRemaining;
    headers["X-RateLimit-Retry"] = "0";
  }
  if (body === null) {
    res.writeHead(status, headers);
    res.end();
    return;
  }
  headers["Content-Type"] = "application/json; charset=utf-8";
  res.writeHead(status, headers);
  res.end(JSON.stringify(body));
}

function readBody(req: http.IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk) => chunks.push(Buffer.from(chunk)));
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
}
