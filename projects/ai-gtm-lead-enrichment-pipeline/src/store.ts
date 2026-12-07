import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";
import type { Assessment } from "./schema.js";
import type { Lead, Signals } from "./types.js";

export interface StoredLead {
  id: number;
  fingerprint: string;
  lead: Lead;
  signals: Signals;
  assessment: Assessment;
  status: "pending_approval" | "rejected" | "approved";
  reason: string | null;
}

export interface LeadCounts {
  pending: number;
  rejected: number;
  approved: number;
}

export interface Store {
  has(fingerprint: string): boolean;
  insert(row: Omit<StoredLead, "id">): StoredLead;
  list(): StoredLead[];
  decide(id: number, status: "approved" | "rejected", reason: string | null): StoredLead | null;
  counts(): LeadCounts;
  close(): void;
}

export function openStore(dbPath: string): Store {
  if (dbPath !== ":memory:") fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec(`
    CREATE TABLE IF NOT EXISTS leads (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      fingerprint TEXT NOT NULL UNIQUE,
      company TEXT NOT NULL,
      domain TEXT NOT NULL,
      contact_name TEXT NOT NULL,
      email TEXT NOT NULL,
      title TEXT NOT NULL,
      industry TEXT NOT NULL,
      employees INTEGER NOT NULL,
      source TEXT NOT NULL,
      signals_json TEXT NOT NULL,
      assessment_json TEXT NOT NULL,
      status TEXT NOT NULL,
      reject_reason TEXT,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
  `);

  const read = (row: Record<string, unknown>): StoredLead => ({
    id: Number(row.id),
    fingerprint: String(row.fingerprint),
    lead: {
      company: String(row.company),
      domain: String(row.domain),
      contactName: String(row.contact_name),
      email: String(row.email),
      title: String(row.title),
      industry: String(row.industry),
      employees: Number(row.employees),
      source: String(row.source),
    },
    signals: JSON.parse(String(row.signals_json)) as Signals,
    assessment: JSON.parse(String(row.assessment_json)) as Assessment,
    status: String(row.status) as StoredLead["status"],
    reason: row.reject_reason ? String(row.reject_reason) : null,
  });

  return {
    has(fingerprint) {
      const row = db.prepare("SELECT id FROM leads WHERE fingerprint = ?").get(fingerprint) as { id: number } | undefined;
      return Boolean(row);
    },
    insert(row) {
      const now = new Date().toISOString();
      const result = db.prepare(`INSERT INTO leads (
        fingerprint, company, domain, contact_name, email, title, industry, employees, source,
        signals_json, assessment_json, status, reject_reason, created_at, updated_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`).run(
        row.fingerprint,
        row.lead.company,
        row.lead.domain,
        row.lead.contactName,
        row.lead.email,
        row.lead.title,
        row.lead.industry,
        row.lead.employees,
        row.lead.source,
        JSON.stringify(row.signals),
        JSON.stringify(row.assessment),
        row.status,
        row.reason,
        now,
        now,
      );
      return { ...row, id: Number(result.lastInsertRowid) };
    },
    list() {
      const rows = db.prepare("SELECT * FROM leads ORDER BY id").all() as Record<string, unknown>[];
      return rows.map(read);
    },
    decide(id, status, reason) {
      const current = db.prepare("SELECT * FROM leads WHERE id = ?").get(id) as Record<string, unknown> | undefined;
      if (!current) return null;
      if (String(current.status) !== "pending_approval") return null;
      db.prepare("UPDATE leads SET status = ?, reject_reason = ?, updated_at = ? WHERE id = ?").run(
        status,
        reason,
        new Date().toISOString(),
        id,
      );
      const updated = db.prepare("SELECT * FROM leads WHERE id = ?").get(id) as Record<string, unknown>;
      return read(updated);
    },
    counts() {
      const rows = db.prepare("SELECT status, COUNT(*) AS n FROM leads GROUP BY status").all() as { status: string; n: number }[];
      const counts = { pending: 0, rejected: 0, approved: 0 };
      for (const row of rows) {
        if (row.status === "pending_approval") counts.pending += Number(row.n);
        if (row.status === "rejected") counts.rejected += Number(row.n);
        if (row.status === "approved") counts.approved += Number(row.n);
      }
      return counts;
    },
    close() {
      db.close();
    },
  };
}
