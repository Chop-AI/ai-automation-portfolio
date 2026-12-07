from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.engine import fingerprint, run_jobs, summarize
from pipeline.llm import TransientError, parse_chat_json
from pipeline.logutil import mask
from pipeline.qa import validate_plan


class FlakyLlm:
    def __init__(self, failures: int, plan: dict) -> None:
        self.failures = failures
        self.plan = plan
        self.calls = 0

    def complete_json(self, channel: str, job: dict) -> dict:
        self.calls += 1
        if self.calls <= self.failures:
            raise TransientError("upstream timeout")
        return self.plan


class BadLlm:
    def __init__(self) -> None:
        self.calls = 0

    def complete_json(self, channel: str, job: dict) -> dict:
        self.calls += 1
        return {"title": "Too short", "hook": "nope", "beats": [{"opens_with_hook": True}], "duration_sec": 10, "outputs": ["short"]}


ROOT = Path(__file__).resolve().parents[1]


class PipelineTests(unittest.TestCase):
    def test_demo_jobs_render_and_then_dedupe(self) -> None:
        from pipeline.llm import DemoLlm

        jobs = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((ROOT / "sample-data" / "jobs").glob("*.json"))]
        self.assertEqual(len(jobs), 3)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            state = Path(tmp) / "pipeline.db"
            client = DemoLlm()
            first = run_jobs(jobs, llm=client, out_dir=out, state_path=state)
            self.assertEqual(summarize(first)["done"], 3)
            for result in first:
                self.assertIsNotNone(result.manifest_path)
                manifest = json.loads(Path(result.manifest_path or "").read_text(encoding="utf-8"))
                self.assertEqual(manifest["render_mode"], "mock")
                self.assertTrue(manifest["files"])
            second = run_jobs(jobs, llm=client, out_dir=out, state_path=state)
            self.assertEqual(summarize(second)["duplicate"], 3)
            self.assertEqual(len((out / "queue.jsonl").read_text(encoding="utf-8").splitlines()), 3)

    def test_transient_planner_retries_then_rejects_a_bad_plan(self) -> None:
        job = {"id": "retry-1", "channel": "story", "segments": []}
        plan = {
            "title": "Usable cut",
            "hook": "The spare key was never where I left it.",
            "beats": [{"text": "open", "opens_with_hook": True}],
            "duration_sec": 72,
            "outputs": ["short"],
        }
        sleeps: list[float] = []
        client = FlakyLlm(2, plan)
        with tempfile.TemporaryDirectory() as tmp:
            results = run_jobs([job], llm=client, out_dir=Path(tmp) / "out", state_path=Path(tmp) / "state.db", sleep=sleeps.append)
        self.assertEqual(client.calls, 3)
        self.assertEqual(len(sleeps), 2)
        self.assertEqual(results[0].status, "done")

        bad = BadLlm()
        with tempfile.TemporaryDirectory() as tmp:
            rejected = run_jobs([job], llm=bad, out_dir=Path(tmp) / "out", state_path=Path(tmp) / "state.db")
            again = run_jobs([job], llm=bad, out_dir=Path(tmp) / "out", state_path=Path(tmp) / "state.db")
        self.assertEqual(rejected[0].status, "rejected")
        self.assertEqual(again[0].status, "duplicate")
        self.assertEqual(bad.calls, 1)

    def test_qa_rules_and_secret_mask(self) -> None:
        ok, reason = validate_plan("meme", {
            "title": "Cuts",
            "hook": "The turn lands in the first clip.",
            "beats": [{"id": "a"}, {"id": "b"}],
            "duration_sec": 36,
            "outputs": ["short"],
        })
        self.assertTrue(ok, reason)
        bad, why = validate_plan("narrative", {
            "title": "Short",
            "hook": "Too brief to keep.",
            "beats": [{"index": 1}],
            "duration_sec": 12,
            "outputs": ["short"],
        })
        self.assertFalse(bad)
        self.assertIn("45-180", why)
        shaped = "".join(["s", "k", "-"]) + "live-example-value"
        self.assertNotIn(shaped, mask(f"header {shaped}"))
        self.assertEqual(len(fingerprint({"id": "a"})) , 64)

    def test_live_response_parser(self) -> None:
        raw = json.dumps({"choices": [{"message": {"content": json.dumps({"title": "T", "hook": "A long enough hook"})}}]})
        parsed = parse_chat_json(raw)
        self.assertEqual(parsed["title"], "T")
        with self.assertRaises(ValueError):
            parse_chat_json("{}")


if __name__ == "__main__":
    unittest.main()
