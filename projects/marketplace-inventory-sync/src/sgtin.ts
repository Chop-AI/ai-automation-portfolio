import fs from "node:fs";

export interface SgtinCode {
  rawCode: string;
  gtin: string;
  barcode: string;
}

export interface IncomingOrder {
  orderId: string;
  warehouseId: string | null;
  sku: string;
  article: string | null;
  requiresSgtin: boolean;
}

export interface OrderSgtinMeta {
  orderId: string | null;
  attached: boolean;
  values: string[];
}

export const GS = "\u001d";

export function parseSgtinText(text: string): SgtinCode[] {
  const source = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
  const seen = new Set<string>();
  const codes: SgtinCode[] = [];
  for (const raw of source.split("\n")) {
    const line = raw.endsWith("\r") ? raw.slice(0, -1) : raw;
    if (!line) continue;
    const parsed = parseSgtinLine(line);
    if (!parsed || seen.has(parsed.rawCode)) continue;
    seen.add(parsed.rawCode);
    codes.push(parsed);
  }
  return codes;
}

export function parseSgtinLine(line: string): SgtinCode | null {
  if (!line.startsWith("01")) return null;
  const gtin = line.slice(2, 16);
  if (!/^\d{14}$/.test(gtin)) return null;
  if (line.indexOf(GS) < 16) return null;
  const barcode = gtin.startsWith("0") ? gtin.slice(1) : gtin;
  return { rawCode: line, gtin, barcode };
}

export function readSgtinFile(filePath: string): { codes: SgtinCode[]; missing: boolean } {
  if (!fs.existsSync(filePath)) return { codes: [], missing: true };
  return { codes: parseSgtinText(fs.readFileSync(filePath).toString("utf8")), missing: false };
}

export function extractNewOrders(json: unknown): IncomingOrder[] {
  const list = asObject(json)?.orders;
  if (!Array.isArray(list)) return [];
  const orders: IncomingOrder[] = [];
  for (const item of list) {
    const record = asObject(item);
    if (!record) continue;
    const orderId = asId(record.id ?? record.orderId);
    if (!orderId) continue;
    const required = Array.isArray(record.requiredMeta) ? record.requiredMeta : [];
    orders.push({
      orderId,
      warehouseId: asId(record.warehouseId),
      sku: readSku(record),
      article: typeof record.article === "string" && record.article.trim() ? record.article.trim() : null,
      requiresSgtin: required.some((meta) => meta === "sgtin"),
    });
  }
  return orders;
}

export function metaForOrder(json: unknown, orderId: string): OrderSgtinMeta {
  const rows = extractOrderMeta(json);
  const found = rows.find((row) => row.orderId === orderId) ?? (rows.length === 1 ? rows[0] : undefined);
  if (!found) return { orderId, attached: false, values: [] };
  return { orderId, attached: found.attached, values: found.values };
}

export function demoMarkingText(): string {
  const line = (serial: string) => `0104602222222222${GS}21${serial}`;
  return `${line("DEMO000001")}\n${line("DEMO000002")}\n`;
}

function extractOrderMeta(json: unknown): OrderSgtinMeta[] {
  const root = asObject(json);
  if (!root) return [];
  if (Array.isArray(root.orders)) {
    const rows: OrderSgtinMeta[] = [];
    for (const item of root.orders) {
      const record = asObject(item);
      if (!record) continue;
      const values = sgtinValues(record);
      rows.push({
        orderId: asId(record.id ?? record.orderId),
        attached: values.length > 0,
        values,
      });
    }
    return rows;
  }
  const values = sgtinValues(root);
  return [{ orderId: null, attached: values.length > 0, values }];
}

function readSku(record: Record<string, unknown>): string {
  if (typeof record.sku === "string" && record.sku.trim()) return record.sku.trim();
  if (!Array.isArray(record.skus)) return "";
  const sku = record.skus.find((item): item is string => typeof item === "string" && item.trim().length > 0);
  return sku?.trim() ?? "";
}

function sgtinValues(record: Record<string, unknown>): string[] {
  const meta = asObject(record.meta);
  if (meta && "sgtin" in meta) return textValues(asObject(meta.sgtin)?.value);
  const details = record.metaDetails;
  if (Array.isArray(details)) {
    for (const item of details) {
      const detail = asObject(item);
      if (detail?.key === "sgtin") return textValues(detail.value);
    }
  }
  if ("sgtin" in record) return textValues(record.sgtin);
  return [];
}

function textValues(value: unknown): string[] {
  if (typeof value === "string") return value.length > 0 ? [value] : [];
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string" && item.length > 0);
}

function asObject(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
}

function asId(value: unknown): string | null {
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  if (typeof value === "string" && value.trim()) return value.trim();
  return null;
}
