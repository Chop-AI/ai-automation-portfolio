from __future__ import annotations

import argparse
from datetime import datetime, timezone
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .model import load_workers, summarize
from .page import render


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the local pipeline health board.")
    parser.add_argument("--input", default="sample-data/workers.json")
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--once", action="store_true", help="Print the summary and exit.")
    args = parser.parse_args(argv)
    source = Path(args.input)
    if args.once:
        now = datetime.now(timezone.utc)
        summary = summarize(load_workers(source, now), now)
        for worker in summary["workers"]:
            print(f"{worker['status']:8} {worker['lane']:12} {worker['name']}")
        return 0

    handler = partial(Handler, source=source)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"http://127.0.0.1:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
    return 0


class Handler(BaseHTTPRequestHandler):
    source: Path

    def __init__(self, request, client_address, server, source: Path) -> None:
        self.source = source
        super().__init__(request, client_address, server)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            body = b'{"ok":true}'
            self._send(200, "application/json; charset=utf-8", body)
            return
        if parsed.path != "/":
            self._send(404, "text/plain; charset=utf-8", b"Not found")
            return
        query = parse_qs(parsed.query)
        now = datetime.now(timezone.utc)
        summary = summarize(
            load_workers(self.source, now),
            now,
            lane=(query.get("lane") or [""])[0],
            status=(query.get("status") or [""])[0],
        )
        html = render(summary, (query.get("lane") or [""])[0], (query.get("status") or [""])[0]).encode("utf-8")
        self._send(200, "text/html; charset=utf-8", html)

    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    raise SystemExit(main())
