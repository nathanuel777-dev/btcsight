"""Build the public BTCSIGHT site in web/ for static hosting (GitHub Pages).

Run from the repo root (the scheduled GitHub Actions workflow does this every 30 minutes):
    python scripts/build_site.py

Downloads fresh prices, on-chain data and news, rebuilds the analysis (Claude at most once per
daily close when ANTHROPIC_API_KEY is set, rules otherwise), then checks the result. It exits
with an error instead of writing a broken site, so the live site keeps its last good version.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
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


ASSETS = ("styles.css", "live.js", "app.js")


def draw_og(d: dict, out: Path) -> None:
    """1200x630 share image: last year of daily closes, price, date and the test result."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    amber, ink, muted, bg = "#ffa028", "#e6e8eb", "#8892a0", "#0a0e14"
    fig = plt.figure(figsize=(12, 6.3), dpi=100, facecolor=bg)
    ax = fig.add_axes([0.05, 0.08, 0.9, 0.5], facecolor=bg)
    px = [p for p in d["market"]["price"][-365:] if p is not None]
    ax.plot(range(len(px)), px, color=amber, linewidth=2.2)
    ax.axis("off")
    strategies = d.get("evidence", {}).get("strategies", [])
    passed = sum(1 for s in strategies if str(s.get("verdict", "")).startswith("PASS"))
    when = datetime.strptime(d["meta"]["asof"], "%Y-%m-%d").strftime("%d %b %Y").lstrip("0")
    fig.text(0.05, 0.86, "BTCSIGHT", color=amber, fontsize=26, fontweight="bold")
    fig.text(0.05, 0.71, f"${d['now']['price']:,.0f}", color=ink, fontsize=44, fontweight="bold")
    fig.text(0.42, 0.74, f"Daily close, {when}\n{d['now']['drawdown'] * 100:.1f}% from the highest close".replace("-", "−"),
             color=muted, fontsize=17, linespacing=1.5)
    fig.text(0.95, 0.86, f"{passed} of {len(strategies) or 3} rules passed in testing", color=ink,
             fontsize=17, ha="right")
    fig.savefig(out, dpi=100, facecolor=bg)
    plt.close(fig)


def stamp_assets(index: Path = WEB / "index.html") -> None:
    """Add a content hash to each CSS/JS link (styles.css?v=1a2b3c4d5e) so browsers never pair a
    new page with an old cached file after a deploy. Run only in the deploy job (--stamp)."""
    html = index.read_text(encoding="utf-8")
    for name in ASSETS:
        digest = hashlib.sha1((WEB / name).read_bytes()).hexdigest()[:10]
        html = re.sub(rf'(["\']){re.escape(name)}(\?v=[0-9a-f]+)?\1', rf"\g<1>{name}?v={digest}\g<1>", html)
    index.write_text(html, encoding="utf-8")


def main(every: int, stamp: bool = False) -> int:
    now = datetime.now(timezone.utc)
    web_export.write_payload(refresh=True, reuse_ai_same_day=True)
    d = json.loads((WEB / "data.json").read_text(encoding="utf-8"))
    problems = validate(d, now)
    if problems:
        print("build rejected:\n- " + "\n- ".join(problems))
        return 1
    # setup hints (missing API key and so on) go to the build log, never to the public page
    reason = d.get("analysis", {}).pop("fallback_reason", None)
    if reason:
        print(f"analysis note for maintainers: {reason}")
        web_export._write_json(WEB / "data.json", d)
    meta = {"generated": d["meta"]["generated"], "asof": d["meta"]["asof"]}
    web_export._write_json(WEB / "version.json", meta)
    web_export._write_json(WEB / "config.json", {"mode": "static", "auto_every_min": every})
    try:
        draw_og(d, WEB / "og.png")
    except Exception as exc:  # a missing share image must not block the data update
        print(f"share image skipped: {exc}")
    if stamp:
        stamp_assets()
    a = d["analysis"]
    print(f"built: prices to {meta['asof']}, {len(d['news']['items'])} headlines, analysis by {a['source']}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=30, help="minutes between scheduled builds, shown on the page")
    ap.add_argument("--stamp", action="store_true", help="add content hashes to CSS/JS links (deploy only)")
    args = ap.parse_args()
    sys.exit(main(args.every, args.stamp))
