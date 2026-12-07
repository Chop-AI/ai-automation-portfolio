import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const skipDirs = new Set([".git", "node_modules", "dist", "data", "logs", "out", "__pycache__", ".venv", "venv"]);
const allowedEmails = new Set(["tamerlanhapaev08@gmail.com"]);
const textName = /\.(md|ts|tsx|js|mjs|cjs|py|json|csv|txt|yml|yaml|html|example)$/i;

const shapedPrefix = ["s", "k", "-"].join("");
const bearer = "Bea" + "rer";
const jwt = "ey" + "J";
const rules = [
  { name: "key-prefix", re: new RegExp(`${shapedPrefix}[A-Za-z0-9_-]{8,}`) },
  { name: "bearer", re: new RegExp(`${bearer}\\s+[A-Za-z0-9._-]{12,}`) },
  { name: "jwt", re: new RegExp(`${jwt}[A-Za-z0-9_-]{20,}\\.[A-Za-z0-9_-]+`) },
  { name: "github-token", re: /(?:gho|ghp|github_pat)_[A-Za-z0-9_]{10,}/ },
  { name: "aws-key", re: /AKIA[0-9A-Z]{16}/ },
  { name: "slack-token", re: /xox[baprs]-[A-Za-z0-9-]{10,}/ },
  { name: "private-key", re: /-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----/ },
  { name: "assigned-secret", re: /(?:api[_-]?key|password)\s*[:=]\s*['"](?=[^'"]*\d)[^'"]{12,}['"]/i },
];
const emailRe = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi;

const findings = [];

function walk(dir) {
  for (const name of readdirSync(dir)) {
    if (skipDirs.has(name)) continue;
    const full = path.join(dir, name);
    const info = statSync(full);
    if (info.isDirectory()) {
      walk(full);
      continue;
    }
    const relative = path.relative(root, full);
    if (name === ".env") findings.push(`${relative}: env file`);
    if (/\.(db|sqlite|sqlite3)$/i.test(name)) findings.push(`${relative}: database file`);
    if (!textName.test(name) && !name.endsWith(".example")) continue;
    const text = readFileSync(full, "utf8");
    for (const rule of rules) {
      if (rule.re.test(text)) findings.push(`${relative}: ${rule.name}`);
      rule.re.lastIndex = 0;
    }
    for (const match of text.matchAll(emailRe)) {
      const email = match[0].toLowerCase();
      if (allowedEmails.has(email)) continue;
      const host = email.split("@")[1] ?? "";
      if (host === "example.com" || host === "example.org" || host === "example.net" || host.endsWith(".example")) continue;
      findings.push(`${relative}: email ${email}`);
    }
  }
}

walk(root);
if (findings.length > 0) {
  console.error(findings.join("\n"));
  process.exit(1);
}
console.log("security scan: no tokens, private databases, or unexpected emails");
