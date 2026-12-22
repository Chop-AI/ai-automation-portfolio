import json
import shutil
import tempfile
import unittest
from pathlib import Path

from publisher.metadata import parse_metadata_file, parse_template_metadata
from publisher.runner import MockUploadClient, run_slot
from publisher.scheduler import PublishJob, pick_quota, pick_slot_jobs

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class PublisherTests(unittest.TestCase):
    def test_metadata_deduplicates_tags_and_appends_hashtags_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp) / "metadata.txt"
            meta.write_text(
                "Title: Test Episode\n"
                "Description:\nLine 1\nLine 2\n"
                "Tags: alpha, Beta, ALPHA, gamma\n"
                "Hashtags: #one, #two\n",
                encoding="utf-8",
            )
            parsed = parse_metadata_file(meta)
            self.assertEqual(parsed["title"], "Test Episode")
            self.assertEqual(parsed["tags"], ["alpha", "Beta", "gamma"])
            self.assertIn("#one #two", parsed["description"])

    def test_template_metadata_parser(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp) / "tpl.txt"
            meta.write_text(
                "--- TITLE ---\n"
                "Top Engineering Facts\n"
                "--- DESCRIPTION ---\n"
                "Short body here.\n"
                "Tags: ignore me\n"
                "--- TAGS (YouTube) ---\n"
                "facts, engineering, history\n",
                encoding="utf-8",
            )
            parsed = parse_template_metadata(meta, "Fallback")
            self.assertEqual(parsed["title"], "Top Engineering Facts")
            self.assertEqual(parsed["description"], "Short body here.")
            self.assertEqual(parsed["tags"], ["facts", "engineering", "history"])

    def test_scheduler_prefers_paired_short_and_long_package(self):
        jobs = [
            PublishJob("c|short|01_only_short", "ChA", "short", "01_only_short", "s1.mp4", "S1"),
            PublishJob("c|short|02_paired", "ChA", "short", "02_paired", "s2.mp4", "S2"),
            PublishJob("c|long|02_paired", "ChA", "long", "02_paired", "l2.mp4", "L2"),
        ]
        picked = pick_quota(jobs, {"short": 1, "long": 1}, ["ChA"])
        self.assertEqual([j.source_dir for j in picked], ["02_paired", "02_paired"])
        self.assertEqual({j.kind for j in picked}, {"short", "long"})

    def test_slot_overrides_and_stable_order(self):
        jobs = [
            PublishJob("a|short|ep1", "ChA", "short", "ep1", "a.mp4", "A1"),
            PublishJob("a|long|ep1", "ChA", "long", "ep1", "a2.mp4", "A2"),
            PublishJob("b|short|ep1", "ChB", "short", "ep1", "b1.mp4", "B1"),
            PublishJob("b|long|ep1", "ChB", "long", "ep1", "b2.mp4", "B2"),
        ]
        slot = {
            "channels": ["ChA", "ChB"],
            "per_channel": {"short": 1, "long": 1},
            "per_channel_overrides": {"ChB": {"short": 1, "long": 0}},
        }
        picked = pick_slot_jobs(jobs, slot)
        self.assertEqual([j.job_id for j in picked], ["a|long|ep1", "a|short|ep1", "b|short|ep1"])

    def test_end_to_end_slot_idempotency_archiving_and_error_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packages = root / "packages"
            done = root / "done"
            archive = root / "archive"
            shutil.copytree(PROJECT_ROOT / "sample-data" / "packages", packages)
            config = json.loads((PROJECT_ROOT / "sample-data" / "config.json").read_text(encoding="utf-8"))

            # Fail ChannelBeta only; ChannelAlpha must still succeed and archive cleanly.
            client = MockUploadClient(fail_channels={"ChannelBeta"})
            res1 = run_slot(config, "nightly", packages, done, archive, client=client)
            self.assertEqual(len(res1["uploaded"]), 2)
            self.assertEqual(len(res1["errors"]), 1)
            self.assertEqual(res1["archived"], ["ChannelAlpha/ep01_voyager"])

            # Re-running with healthy client skips already-done ChannelAlpha and uploads only ChannelBeta.
            res2 = run_slot(config, "nightly", packages, done, archive, client=MockUploadClient())
            self.assertEqual(len(res2["uploaded"]), 1)
            self.assertEqual(res2["uploaded"][0]["channel"], "ChannelBeta")
            self.assertEqual(res2["archived"], ["ChannelBeta/ep01_cables"])

            # Disabled slot does nothing.
            paused = run_slot(config, "paused_slot", packages, done, archive, client=MockUploadClient())
            self.assertFalse(paused["enabled"])
            self.assertEqual(paused["selected"], 0)


if __name__ == "__main__":
    unittest.main()
