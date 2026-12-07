import fs from "node:fs";
import type { Lead } from "./types.js";

export interface CsvRead {
  leads: Lead[];
  errors: string[];
}

const COLUMNS = ["company", "domain", "contact_name", "email", "title", "industry", "employees", "source"] as const;

export function readLeadsCsv(filePath: string): CsvRead {
  return parseLeadsCsv(fs.readFileSync(filePath, "utf8"));
}

export function parseLeadsCsv(text: string): CsvRead {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter((line) => line.trim() !== "");
  const leads: Lead[] = [];
  const errors: string[] = [];
  if (lines.length === 0) return { leads, errors: ["CSV is empty"] };
  const header = splitCsvLine(lines[0] ?? "").map((cell) => cell.trim().toLowerCase());
  if (header.join(",") !== COLUMNS.join(",")) {
    return { leads, errors: [`Unexpected header: ${header.join(",")}`] };
  }
  for (let index = 1; index < lines.length; index += 1) {
    const cells = splitCsvLine(lines[index] ?? "");
    const line = index + 1;
    if (cells.length !== COLUMNS.length) {
      errors.push(`line ${line}: expected ${COLUMNS.length} columns`);
      continue;
    }
    const employees = Number(cells[6]);
    const email = (cells[3] ?? "").trim().toLowerCase();
    if (!email.includes("@") || !Number.isInteger(employees) || employees < 0) {
      errors.push(`line ${line}: invalid email or employee count`);
      continue;
    }
    leads.push({
      company: cells[0]?.trim() ?? "",
      domain: (cells[1] ?? "").trim().toLowerCase(),
      contactName: cells[2]?.trim() ?? "",
      email,
      title: cells[4]?.trim() ?? "",
      industry: cells[5]?.trim() ?? "",
      employees,
      source: cells[7]?.trim() ?? "",
    });
  }
  return { leads, errors };
}

function splitCsvLine(line: string): string[] {
  const cells: string[] = [];
  let current = "";
  let quoted = false;
  for (let index = 0; index < line.length; index += 1) {
    const char = line[index];
    if (char === "\"") {
      if (quoted && line[index + 1] === "\"") {
        current += "\"";
        index += 1;
      } else {
        quoted = !quoted;
      }
      continue;
    }
    if (char === "," && !quoted) {
      cells.push(current);
      current = "";
      continue;
    }
    current += char;
  }
  cells.push(current);
  return cells;
}
