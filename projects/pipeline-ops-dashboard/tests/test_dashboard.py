from __future__ import annotations

import json
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dashboard.__main__ import main
from dashboard.model import classify, load_workers, mask, summarize
from dashboard.page import render


ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc)


class DashboardTests(unittest.TestCase):
    def test_offsets_classify_and_mask(self) -> None:
        workers = load_workers(ROOT / "sample-data" / "workers.json", NOW)
        summary = summarize(workers, NOW)
        states = {row["name"]: row["status"] for row in summary["workers"]}
        self.assertEqual(states["narrative-pipeline"], "healthy")
        self.assertEqual(states["marketplace-sync"], "stalled")
        self.assertEqual(states["webhook-ingest"], "error")
        filtered = summarize(workers, NOW, lane="content")
        self.assertEqual(len(filtered["workers"]), 1)
        shaped = "".join(["s", "k", "-"]) + "live-example-value"
        hidden = mask(f"token={shaped}")
        self.assertNotIn(shaped, hidden)
        fresh = {"heartbeat_at": (NOW - timedelta(minutes=1)).isoformat(), "last_error": "boom"}
        self.assertEqual(classify(fresh, NOW), "error")

    def test_page_and_cli_summary(self) -> None:
        workers = load_workers(ROOT / "sample-data" / "workers.json", NOW)
        html = render(summarize(workers, NOW))
        self.assertIn("Pipeline ops", html)
        self.assertIn("webhook-ingest", html)
        self.assertIn("stalled", html)
        code = main(["--once", "--input", str(ROOT / "sample-data" / "workers.json")])
        self.assertEqual(code, 0)

    def test_http_filter(self) -> None:
        from functools import partial
        from http.server import ThreadingHTTPServer

        from dashboard.__main__ import Handler

        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, source=ROOT / "sample-data" / "workers.json"))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/?status=stalled", timeout=5) as response:
                body = response.read().decode("utf-8")
            self.assertIn("marketplace-sync", body)
            self.assertNotIn("narrative-pipeline", body)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as response:
                self.assertEqual(json.loads(response.read())["ok"], True)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
