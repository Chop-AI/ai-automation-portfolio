from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .engine import run_jobs, summarize
from .llm import DemoLlm, LiveLlm
from .logutil import log


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the multi-channel content orchestrator.")
    parser.add_argument("command", choices=["demo", "run"])
    parser.add_argument("--input", default="sample-data/jobs")
    parser.add_argument("--out", default="out")
    parser.add_argument("--state", default="data/pipeline.db")
    parser.add_argument("--live", action="store_true", help="Call an OpenAI-compatible model. Requires LLM_BASE_URL and LLM_API_KEY.")
    args = parser.parse_args(argv)

    root = Path.cwd()
    jobs = load_jobs(root / args.input)
    if args.command == "demo" or not args.live:
        client = DemoLlm()
    else:
        base = os.environ.get("LLM_BASE_URL", "").strip()
        key = os.environ.get("LLM_API_KEY", "").strip()
        model = os.environ.get("LLM_MODEL", "gpt-4.1-mini").strip()
        if not base or not key:
            raise SystemExit("Live mode needs LLM_BASE_URL and LLM_API_KEY. Use demo mode instead.")
        client = LiveLlm(base, model, key)

    results = run_jobs(jobs, llm=client, out_dir=root / args.out, state_path=root / args.state)
    summary = summarize(results)
    log("info", "batch.finished", **summary, jobs=len(results))
    for result in results:
        print(f"{result.status:10} {result.channel:10} {result.job_id}  {result.reason}")
    return 0 if summary.get("error", 0) == 0 else 1


def load_jobs(folder: Path) -> list[dict]:
    if not folder.is_dir():
        raise SystemExit(f"Job folder not found: {folder}")
    jobs = []
    for path in sorted(folder.glob("*.json")):
        jobs.append(json.loads(path.read_text(encoding="utf-8")))
    if not jobs:
        raise SystemExit(f"No JSON jobs in {folder}")
    return jobs


if __name__ == "__main__":
    raise SystemExit(main())
