import type { Config } from "./config.js";
import { formatHeaders, type HttpLogger } from "./log.js";
import { MAX_ATTEMPTS, remainingPauseMs, retryWaitMs } from "./ratelimit.js";
import { extractNewOrders, metaForOrder, type IncomingOrder, type OrderSgtinMeta } from "./sgtin.js";
import type { StockRow } from "./stocks.js";
import type { MarketplaceApi, RemoteWarehouse } from "./api.js";
import type { SizeSku } from "./plan.js";

type FetchImpl = typeof fetch;
type Sleeper = (ms: number) => Promise<void>;

interface HttpResult {
  status: number;
  body: string;
  headers: Headers;
}

export class HttpMarketplace implements MarketplaceApi {
  constructor(
    private readonly config: Pick<Config, "token" | "contentApiUrl" | "marketplaceApiUrl">,
    private readonly logger: HttpLogger | null = null,
    private readonly fetchImpl: FetchImpl = fetch,
    private readonly sleep: Sleeper = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
  ) {}

  async listCards(): Promise<SizeSku[]> {
    const sizes: SizeSku[] = [];
    let cursor: unknown = null;
    for (let page = 0; page < 50; page += 1) {
      const res = await this.request("POST", `${this.config.contentApiUrl}/content/v2/get/cards/list`, {
        settings: { cursor, limit: 100 },
      });
      if (res.status !== 200) throw new Error(`Catalog request failed with HTTP ${res.status}`);
      const json = parseJson(res.body);
      const cards = Array.isArray(json.cards) ? json.cards : [];
      for (const card of cards) {
        const record = asRecord(card);
        const cardSizes = Array.isArray(record?.sizes) ? record.sizes : [];
        for (const size of cardSizes) {
          const row = asRecord(size);
          if (!row) continue;
          const chrtId = asId(row.chrtID ?? row.chrtId);
          if (!chrtId) continue;
          const skus = Array.isArray(row.skus) ? row.skus.map((sku) => String(sku)) : [];
          sizes.push({ chrtId, skus });
        }
      }
      const total = Number(asRecord(json.cursor)?.total ?? 0);
      if (!Number.isFinite(total) || total < 100) break;
      cursor = json.cursor ?? null;
    }
    return sizes;
  }

  async listWarehouses(): Promise<RemoteWarehouse[]> {
    const res = await this.request("GET", `${this.config.marketplaceApiUrl}/api/v3/warehouses`);
    if (res.status !== 200) throw new Error(`Warehouse request failed with HTTP ${res.status}`);
    const json = parseJson(res.body);
    const list = Array.isArray(json) ? json : Array.isArray(json.warehouses) ? json.warehouses : [];
    const warehouses: RemoteWarehouse[] = [];
    for (const item of list) {
      const row = asRecord(item);
      if (!row) continue;
      const id = asId(row.id);
      const name = typeof row.name === "string" ? row.name.trim() : "";
      if (id && name) warehouses.push({ id, name });
    }
    return warehouses;
  }

  async getStocks(warehouseId: string, chrtIds: readonly string[]): Promise<StockRow[]> {
    if (chrtIds.length === 0) return [];
    const res = await this.request("POST", `${this.config.marketplaceApiUrl}/api/v3/stocks/${warehouseId}`, {
      chrtIds: chrtIds.map(asApiId),
    });
    if (res.status !== 200) throw new Error(`Stock read failed with HTTP ${res.status}`);
    const json = parseJson(res.body);
    const list = Array.isArray(json.stocks) ? json.stocks : [];
    const rows: StockRow[] = [];
    for (const item of list) {
      const row = asRecord(item);
      if (!row) continue;
      const chrtId = asId(row.chrtId);
      const amount = typeof row.amount === "number" ? row.amount : Number(row.amount);
      if (!chrtId || !Number.isInteger(amount)) continue;
      rows.push({ chrtId, amount });
    }
    return rows;
  }

  async putStocks(warehouseId: string, rows: readonly StockRow[]): Promise<{ status: number; body: string }> {
    const res = await this.request("PUT", `${this.config.marketplaceApiUrl}/api/v3/stocks/${warehouseId}`, {
      stocks: rows.map((row) => ({ chrtId: asApiId(row.chrtId), amount: row.amount })),
    });
    return { status: res.status, body: res.body };
  }

  async listNewOrders(): Promise<IncomingOrder[]> {
    const res = await this.request("GET", `${this.config.marketplaceApiUrl}/api/v3/orders/new`);
    if (res.status !== 200) throw new Error(`Order read failed with HTTP ${res.status}`);
    return extractNewOrders(parseJson(res.body));
  }

  async createSupply(warehouseId: string): Promise<string> {
    const res = await this.request("POST", `${this.config.marketplaceApiUrl}/api/v3/supplies`, {
      name: `marked-fbs-${warehouseId}`,
    });
    if (res.status !== 200 && res.status !== 201) {
      throw new Error(`Supply create failed with HTTP ${res.status}`);
    }
    const id = asId(parseJson(res.body).id);
    if (!id) throw new Error("Supply create response has no id");
    return id;
  }

  async addOrderToSupply(supplyId: string, orderId: string): Promise<void> {
    const res = await this.request(
      "PATCH",
      `${this.config.marketplaceApiUrl}/api/marketplace/v3/supplies/${supplyId}/orders`,
      { orders: [asApiId(orderId)] },
    );
    if (res.status !== 200 && res.status !== 204) throw new Error(`Add order failed with HTTP ${res.status}`);
  }

  async getOrderMeta(orderId: string): Promise<OrderSgtinMeta> {
    const res = await this.request("POST", `${this.config.marketplaceApiUrl}/api/marketplace/v3/orders/meta`, {
      orders: [asApiId(orderId)],
    });
    if (res.status !== 200) throw new Error(`Order meta failed with HTTP ${res.status}`);
    return metaForOrder(parseJson(res.body), orderId);
  }

  async putSgtin(orderId: string, rawCode: string): Promise<void> {
    const res = await this.request(
      "PUT",
      `${this.config.marketplaceApiUrl}/api/v3/orders/${orderId}/meta/sgtin`,
      { sgtins: [rawCode] },
    );
    if (res.status !== 200 && res.status !== 204) throw new Error(`Traceability code write failed with HTTP ${res.status}`);
  }

  private async request(method: string, url: string, body?: unknown): Promise<HttpResult> {
    const payload = body === undefined ? null : JSON.stringify(body);
    let lastError = "request failed";
    for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt += 1) {
      const started = Date.now();
      try {
        const headers = new Headers({ Authorization: this.config.token, Accept: "application/json" });
        if (payload !== null) headers.set("Content-Type", "application/json");
        const response = await this.fetchImpl(url, { method, headers, body: payload });
        const text = await response.text();
        this.logger?.exchange({
          method,
          url,
          requestHeaders: formatHeaders(headers, [this.config.token]),
          requestBody: payload,
          status: response.status,
          responseHeaders: formatHeaders(response.headers, [this.config.token]),
          responseBody: text,
          durationMs: Date.now() - started,
        });
        if (response.status === 429 || response.status >= 500) {
          lastError = `HTTP ${response.status}`;
          if (attempt === MAX_ATTEMPTS) return { status: response.status, body: text, headers: response.headers };
          await this.sleep(retryWaitMs(response.headers, attempt, Date.now()));
          continue;
        }
        const pause = remainingPauseMs(response.headers, Date.now());
        if (pause > 0) await this.sleep(pause);
        return { status: response.status, body: text, headers: response.headers };
      } catch (error) {
        lastError = error instanceof Error ? error.message : String(error);
        this.logger?.exchange({
          method,
          url,
          requestHeaders: "authorization: ***",
          requestBody: payload,
          status: null,
          responseHeaders: "",
          responseBody: "",
          durationMs: Date.now() - started,
          error: lastError,
        });
        if (attempt === MAX_ATTEMPTS) break;
        await this.sleep(retryWaitMs(emptyHeaders(), attempt, Date.now()));
      }
    }
    throw new Error(`Marketplace request failed after ${MAX_ATTEMPTS} attempts: ${lastError}`);
  }
}

function parseJson(text: string): Record<string, unknown> & { cards?: unknown; cursor?: unknown; stocks?: unknown; warehouses?: unknown } {
  if (!text.trim()) return {};
  const value = JSON.parse(text) as unknown;
  if (Array.isArray(value)) return { warehouses: value } as Record<string, unknown> & { warehouses: unknown };
  if (value && typeof value === "object") return value as Record<string, unknown>;
  return {};
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
}

function asId(value: unknown): string | null {
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  if (typeof value === "string" && value.trim()) return value.trim();
  return null;
}

function asApiId(id: string): string | number {
  return /^\d+$/.test(id) ? Number(id) : id;
}

function emptyHeaders(): { get(name: string): string | null } {
  return { get: () => null };
}
