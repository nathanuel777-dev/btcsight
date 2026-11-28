"""Build the public BTCSIGHT site in web/ for static hosting (GitHub Pages).

Run from the repo root (the scheduled GitHub Actions workflow does this every 30 minutes):
    python scripts/build_site.py

Downloads fresh prices, on-chain data and news, rebuilds the analysis (Claude at most once per
daily close when ANTHROPIC_API_KEY is set, rules otherwise), then checks the result. It exits
with an error instead of writing a broken site, so the live site keeps its last good version.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from btc import web_export  # noqa: E402

WEB = ROOT / "web"


def validate(d: dict, now: datetime) -> list[str]:
    """Problems that should stop a deploy. An empty list means the build is safe to publish."""
    problems = []
    n = d.get("now", {})
    if not (n.get("price") or 0) > 0:
        problems.append("price missing or not positive")
    asof = datetime.strptime(d["meta"]["asof"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    if (now - asof).days > 3:
        problems.append(f"price data is {(now - asof).days} days old")
    if len(d.get("market", {}).get("price", [])) < 3000:
        problems.append("price history too short")
    if "error" in d.get("participants", {}):
        problems.append("on-chain data failed: " + d["participants"]["error"])
    if not d.get("scenarios", {}).get("fans"):
        problems.append("scenario simulation missing")
    if not d.get("analysis"):
        problems.append("analysis missing")
    return problems


def main(every: int) -> int:
    now = datetime.now(timezone.utc)
    web_export.write_payload(refresh=True, reuse_ai_same_day=True)
    d = json.loads((WEB / "data.json").read_text(encoding="utf-8"))
    problems = validate(d, now)
    if problems:
        print("build rejected:\n- " + "\n- ".join(problems))
        return 1
    meta = {"generated": d["meta"]["generated"], "asof": d["meta"]["asof"]}
    web_export._write_json(WEB / "version.json", meta)
    web_export._write_json(WEB / "config.json", {"mode": "static", "auto_every_min": every})
    a = d["analysis"]
    print(f"built: prices to {meta['asof']}, {len(d['news']['items'])} headlines, "
          f"analysis by {a['source']}" + (f" ({a.get('fallback_reason')})" if a.get("fallback_reason") else ""))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=30, help="minutes between scheduled builds, shown on the page")
    sys.exit(main(ap.parse_args().every))
