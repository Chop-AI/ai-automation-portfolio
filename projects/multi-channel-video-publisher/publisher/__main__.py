"""CLI entry point for multi-channel-video-publisher."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from publisher.runner import MockUploadClient, run_slot

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_demo() -> dict:
    out_root = PROJECT_ROOT / "out" / "demo_run"
    if out_root.exists():
        shutil.rmtree(out_root)
    work_packages = out_root / "packages"
    done_dir = out_root / "done"
    archive_dir = out_root / "archive"
    shutil.copytree(PROJECT_ROOT / "sample-data" / "packages", work_packages)
    config = json.loads((PROJECT_ROOT / "sample-data" / "config.json").read_text(encoding="utf-8"))

    first = run_slot(
        config,
        "nightly",
        work_packages,
        done_dir,
        archive_dir,
        client=MockUploadClient(),
    )
    second = run_slot(
        config,
        "volume",
        work_packages,
        done_dir,
        archive_dir,
        client=MockUploadClient(),
    )
    summary = {"nightly": first, "volume": second}
    summary_path = out_root / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Demo complete. Summary saved to: {summary_path}")
    print(f"  nightly: uploaded={len(first['uploaded'])} archived={len(first['archived'])} errors={len(first['errors'])}")
    print(f"  volume : uploaded={len(second['uploaded'])} archived={len(second['archived'])} errors={len(second['errors'])}")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m publisher")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="Run full local demo against synthetic channel packages")
    run_p = sub.add_parser("run", help="Run a single slot from sample-data/config.json")
    run_p.add_argument("--slot", required=True)
    run_p.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if args.cmd == "demo":
        run_demo()
        return 0
    config = json.loads((PROJECT_ROOT / "sample-data" / "config.json").read_text(encoding="utf-8"))
    res = run_slot(
        config,
        args.slot,
        PROJECT_ROOT / "sample-data" / "packages",
        PROJECT_ROOT / "out" / "done",
        dry_run=args.dry_run,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if not res["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
