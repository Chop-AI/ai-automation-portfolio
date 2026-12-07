import fs from "node:fs";
import path from "node:path";

export interface Chunk {
  id: string;
  path: string;
  heading: string;
  text: string;
}

export interface ScoredChunk {
  chunk: Chunk;
  score: number;
}

const STOP = new Set(["the", "and", "for", "with", "this", "that", "from", "are", "was", "you", "your", "not", "into", "http", "https", "com"]);

export function loadDocs(dir: string): Chunk[] {
  const chunks: Chunk[] = [];
  for (const name of fs.readdirSync(dir).filter((file) => file.endsWith(".md")).sort()) {
    const filePath = path.posix.join("docs", name);
    chunks.push(...splitMarkdown(filePath, fs.readFileSync(path.join(dir, name), "utf8")));
  }
  return chunks;
}

export function splitMarkdown(filePath: string, markdown: string): Chunk[] {
  const chunks: Chunk[] = [];
  let heading = "Overview";
  let buffer: string[] = [];
  const flush = () => {
    const text = buffer.join("\n").trim();
    if (text) chunks.push({ id: `${filePath}#${heading}`, path: filePath, heading, text });
    buffer = [];
  };
  for (const line of markdown.split(/\r?\n/)) {
    if (line.startsWith("## ")) {
      flush();
      heading = line.slice(3).trim();
      continue;
    }
    buffer.push(line);
  }
  flush();
  return chunks;
}

export function search(chunks: readonly Chunk[], query: string, limit = 3): ScoredChunk[] {
  const docs = chunks.map((chunk) => tokenize(`${chunk.heading}\n${chunk.text}`));
  const tokens = tokenize(query);
  const total = chunks.length;
  const average = docs.reduce((sum, doc) => sum + doc.length, 0) / Math.max(1, total);
  const df = new Map<string, number>();
  for (const doc of docs) {
    for (const token of new Set(doc)) df.set(token, (df.get(token) ?? 0) + 1);
  }
  const k1 = 1.2;
  const b = 0.75;
  const ranked = chunks.map((chunk, index) => {
    const doc = docs[index] ?? [];
    const tf = new Map<string, number>();
    for (const token of doc) tf.set(token, (tf.get(token) ?? 0) + 1);
    let score = 0;
    for (const token of tokens) {
      const freq = tf.get(token) ?? 0;
      if (!freq) continue;
      const docsWith = df.get(token) ?? 0;
      const idf = Math.log(1 + (total - docsWith + 0.5) / (docsWith + 0.5));
      const denom = freq + k1 * (1 - b + (b * doc.length) / Math.max(1, average));
      score += idf * ((freq * (k1 + 1)) / denom);
    }
    return { chunk, score };
  });
  return ranked.filter((row) => row.score > 0).sort((left, right) => right.score - left.score).slice(0, limit);
}

export function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .split(/\s+/)
    .filter((token) => token.length > 2 && !STOP.has(token));
}
