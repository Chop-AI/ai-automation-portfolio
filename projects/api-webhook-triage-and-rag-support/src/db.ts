import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";
import type { FailureClass } from "./classify.js";

export interface Incident {
  id: number;
  receivedAt: string;
  source: string;
  statusCode: number | null;
  failureClass: FailureClass;
  summary: string;
  message: string;
  payloadExcerpt: string;
}

export interface NewIncident {
  source: string;
  statusCode: number | null;
  failureClass: FailureClass;
  summary: string;
  message: string;
  payloadExcerpt: string;
}

export interface Store {
  insert(row: NewIncident): Incident;
  list(filter?: { failureClass?: string; source?: string }): Incident[];
  close(): void;
}

export function openStore(dbPath: string): Store {
  if (dbPath !== ":memory:") fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec(`
    CREATE TABLE IF NOT EXISTS incidents (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      received_at TEXT NOT NULL,
      source TEXT NOT NULL,
      status_code INTEGER,
      failure_class TEXT NOT NULL,
      summary TEXT NOT NULL,
      message TEXT NOT NULL,
      payload_excerpt TEXT NOT NULL
    );
  `);
  const map = (row: Record<string, unknown>): Incident => ({
    id: Number(row.id),
    receivedAt: String(row.received_at),
    source: String(row.source),
    statusCode: row.status_code === null || row.status_code === undefined ? null : Number(row.status_code),
    failureClass: String(row.failure_class) as FailureClass,
    summary: String(row.summary),
    message: String(row.message),
    payloadExcerpt: String(row.payload_excerpt),
  });
  return {
    insert(row) {
      const result = db.prepare(`INSERT INTO incidents
        (received_at, source, status_code, failure_class, summary, message, payload_excerpt)
        VALUES (?, ?, ?, ?, ?, ?, ?)`).run(
        new Date().toISOString(),
        row.source,
        row.statusCode,
        row.failureClass,
        row.summary,
        row.message,
        row.payloadExcerpt,
      );
      const saved = db.prepare("SELECT * FROM incidents WHERE id = ?").get(Number(result.lastInsertRowid)) as Record<string, unknown>;
      return map(saved);
    },
    list(filter = {}) {
      const rows = db.prepare("SELECT * FROM incidents ORDER BY id DESC").all() as Record<string, unknown>[];
      return rows.map(map).filter((row) => {
        if (filter.failureClass && row.failureClass !== filter.failureClass) return false;
        if (filter.source && row.source !== filter.source) return false;
        return true;
      });
    },
    close() {
      db.close();
    },
  };
}
