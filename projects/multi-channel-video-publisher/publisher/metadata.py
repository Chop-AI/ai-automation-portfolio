"""Parse producer metadata files into normalized YouTube upload payloads."""
from __future__ import annotations

import re
from pathlib import Path


def _split_list(raw: str) -> list[str]:
    parts = re.split(r"[,;\n]+", raw)
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        cleaned = part.strip().lstrip("#")
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(cleaned)
    return out


def parse_metadata_file(path: Path) -> dict:
    """Parse structured Title/Description/Keywords/Tags/Hashtags metadata."""
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    lines = text.split("\n")

    title = ""
    description_lines: list[str] = []
    keywords: list[str] = []
    tags: list[str] = []
    hashtags: list[str] = []

    mode: str | None = None
    for line in lines:
        stripped = line.strip()
        low = stripped.lower()

        if low.startswith("title:"):
            title = stripped.split(":", 1)[1].strip()
            mode = None
            continue
        if low.startswith("channel:"):
            mode = None
            continue
        if low.startswith("description:"):
            rest = stripped.split(":", 1)[1].strip()
            description_lines = [rest] if rest else []
            mode = "desc"
            continue
        if low.startswith("keywords:"):
            keywords = _split_list(stripped.split(":", 1)[1])
            mode = None
            continue
        if low.startswith("tags:"):
            tags = _split_list(stripped.split(":", 1)[1])
            mode = None
            continue
        if low.startswith("hashtags:"):
            hashtags = _split_list(stripped.split(":", 1)[1])
            mode = None
            continue

        if mode == "desc":
            description_lines.append(line.rstrip())

    description = "\n".join(description_lines).strip()
    if hashtags:
        tag_line = " ".join(f"#{tag.lstrip('#')}" for tag in hashtags)
        if tag_line.lower() not in description.lower():
            description = (description + "\n\n" + tag_line).strip()

    # Prefer Tags, fall back to Keywords; enforce YouTube's ~500-char total tag budget.
    source_tags = tags or keywords
    cleaned_tags: list[str] = []
    total_chars = 0
    for tag in source_tags:
        trimmed = tag[:30]
        added = len(trimmed) + (1 if cleaned_tags else 0)
        if total_chars + added > 450:
            break
        cleaned_tags.append(trimmed)
        total_chars += added

    return {
        "title": title[:100],
        "description": description[:4900],
        "tags": cleaned_tags,
    }


def parse_template_metadata(path: Path, fallback_title: str) -> dict:
    """Parse section-delimited metadata templates (--- TITLE --- / --- DESCRIPTION --- / --- TAGS ---)."""
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    title = fallback_title[:100]
    m_title = re.search(r"--- TITLE.*?---\s*\n+(.+)", text, flags=re.IGNORECASE | re.DOTALL)
    if m_title:
        first = m_title.group(1).strip().splitlines()[0].strip()
        if first and not first.startswith("---"):
            title = first[:100]

    desc = ""
    m_desc = re.search(r"--- DESCRIPTION ---\s*\n+(.*?)(?:\n---|\Z)", text, flags=re.IGNORECASE | re.DOTALL)
    if m_desc:
        block = m_desc.group(1).strip()
        desc = re.split(r"\nTags:\s*", block, maxsplit=1, flags=re.IGNORECASE)[0].strip()

    tags: list[str] = []
    m_tags = re.search(r"--- TAGS.*?---\s*\n+(.+?)(?:\n---|\Z)", text, flags=re.IGNORECASE | re.DOTALL)
    if m_tags:
        raw_tags = m_tags.group(1).strip()
        tags = _split_list(raw_tags.splitlines()[0] if raw_tags else "") or _split_list(raw_tags)

    return {
        "title": title,
        "description": desc[:4900],
        "tags": tags[:20],
    }
