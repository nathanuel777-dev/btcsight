"""Serve the web dashboard (web/) on this machine only. Standard library, no extra dependencies.

Run from the repo root:
    python scripts/serve_dashboard.py              # rebuild web/data.json from cached data, then serve
    python scripts/serve_dashboard.py --refresh    # download fresh prices and on-chain data first
    python scripts/serve_dashboard.py --port 8600

The page's "Update data" button calls POST /api/refresh, which downloads fresh data and rebuilds
web/data.json. Headlines also refresh on their own every 15 minutes (--news-every, 0 to turn off);
that only fetches RSS feeds and never calls Claude. The server binds to 127.0.0.1, so it is not
reachable from other machines.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import traceback
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from btc import web_export  # noqa: E402

WEB = ROOT / "web"
_lock = threading.Lock()
CONFIG = {"news_every_min": 15}


def news_loop(stop: threading.Event) -> None:
    """Refresh headlines on a timer. Skips a round if a full update holds the lock."""
    every = CONFIG["news_every_min"] * 60
    while not stop.wait(every):
        if not _lock.acquire(blocking=False):
            continue
        try:
            nw = web_export.write_news()
            print(f"news refreshed: {len(nw['items'])} stories")
        except Exception as exc:  # keep serving the last good headlines
            print(f"news refresh failed: {exc}")
        finally:
            _lock.release()


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        # local tool: always serve the current files and data
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path == "/api/config":
            self._json(200, CONFIG)
            return
        if self.path.split("?")[0] == "/config.json":  # a leftover static build file must not switch the page to static mode
            self._json(200, {"mode": "server", **CONFIG})
            return
        super().do_GET()

    def do_POST(self):
        if self.path != "/api/refresh":
            self.send_error(404)
            return
        if not _lock.acquire(blocking=False):
            self._json(409, {"ok": False, "error": "An update is already running."})
            return
        try:
            web_export.write_payload(refresh=True)
            asof = json.loads((WEB / "data.json").read_text(encoding="utf-8"))["meta"]["asof"]
            self._json(200, {"ok": True, "asof": asof})
        except Exception as exc:  # report the failure to the page instead of crashing the server
            traceback.print_exc()
            self._json(502, {"ok": False, "error": f"Data download failed: {exc}"})
        finally:
            _lock.release()

    def _json(self, code: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        # keep the console quiet: log API calls and errors only
        line = fmt % args if args else fmt
        if "/api/" in line or fmt.startswith("code"):
            super().log_message(fmt, *args)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="download fresh data before serving")
    ap.add_argument("--port", type=int, default=8600)
    ap.add_argument("--news-every", type=int, default=15, metavar="MIN",
                    help="minutes between automatic headline refreshes (0 turns it off)")
    args = ap.parse_args()
    CONFIG["news_every_min"] = max(0, args.news_every)
    print("building web/data.json ...")
    web_export.write_payload(refresh=args.refresh)
    stop = threading.Event()
    if CONFIG["news_every_min"]:
        web_export.write_news()  # start with fresh headlines even when prices come from cache
        threading.Thread(target=news_loop, args=(stop,), daemon=True).start()
        print(f"headlines refresh every {CONFIG['news_every_min']} min")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(WEB)))
    print(f"dashboard at http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()


if __name__ == "__main__":
    main()
