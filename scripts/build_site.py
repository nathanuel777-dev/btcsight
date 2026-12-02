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
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from btc import web_export  # noqa: E402

WEB = ROOT / "web"
OUTPUTS = ROOT / "outputs"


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


def og_lines(d: dict) -> list[str]:
    """Text for the share image. The rule count appears only when test results are present."""
    when = datetime.strptime(d["meta"]["asof"], "%Y-%m-%d").strftime("%d %b %Y").lstrip("0")
    lines = [f"${d['now']['price']:,.0f}", f"Daily close, {when}",
             f"{d['now']['drawdown'] * 100:.1f}% from the highest close".replace("-", "−")]
    strategies = d.get("evidence", {}).get("strategies", [])
    if strategies:
        passed = sum(1 for s in strategies if str(s.get("verdict", "")).startswith("PASS"))
        lines.append(f"{passed} of {len(strategies)} rules passed in testing")
    return lines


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
    price, when_line, dd_line, *rules = og_lines(d)
    fig.text(0.05, 0.86, "BTCSIGHT", color=amber, fontsize=26, fontweight="bold")
    fig.text(0.05, 0.71, price, color=ink, fontsize=44, fontweight="bold")
    fig.text(0.42, 0.74, f"{when_line}\n{dd_line}", color=muted, fontsize=17, linespacing=1.5)
    if rules:
        fig.text(0.95, 0.86, rules[0], color=ink, fontsize=17, ha="right")
    fig.savefig(out, dpi=100, facecolor=bg)
    plt.close(fig)


LANDING_ASSETS = ("styles.css", "landing.css", "landing.js")


def waitlist_url(value: str | None) -> str | None:
    """The Buttondown form address from the BUTTONDOWN_FORM_URL repo variable, or None.

    Only a plain https://buttondown.com/ address is accepted, so a typo or a pasted snippet can
    never put another site, or markup, into the page."""
    v = (value or "").strip()
    return v if re.fullmatch(r"https://buttondown\.com/[A-Za-z0-9/_.\-]+", v) else None


def stamp_assets(index: Path = WEB / "index.html", assets: tuple[str, ...] = ASSETS) -> None:
    """Add a content hash to each CSS/JS link (styles.css?v=1a2b3c4d5e) so browsers never pair a
    new page with an old cached file after a deploy. Run only in the deploy job (--stamp)."""
    html = index.read_text(encoding="utf-8")
    for name in assets:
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
    cfg = {"mode": "static", "auto_every_min": every}
    raw = os.environ.get("BUTTONDOWN_FORM_URL", "").strip()
    wl = waitlist_url(raw)
    if wl:
        cfg["waitlist_url"] = wl
    elif raw:
        print("waitlist: BUTTONDOWN_FORM_URL rejected, it must be a plain https://buttondown.com/... address")
    else:
        print("waitlist: BUTTONDOWN_FORM_URL not set, the landing page shows 'opens soon'")
    web_export._write_json(WEB / "config.json", cfg)
    v = d.get("valuation") or {}
    if not v.get("cards"):
        print(f"valuation unavailable: {v.get('error', 'missing')}")
    else:
        try:
            web_export.bitview.write_manifest(OUTPUTS / "DATA_MANIFEST_BITVIEW.md")
        except Exception as exc:  # provenance file only; never blocks the data update
            print(f"bitview manifest skipped: {exc}")
    try:
        draw_og(d, WEB / "og.png")
    except Exception as exc:  # a missing share image must not block the data update
        print(f"share image skipped: {exc}")
    if stamp:
        stamp_assets()
        stamp_assets(WEB / "landing.html", LANDING_ASSETS)
    a = d["analysis"]
    print(f"built: prices to {meta['asof']}, {len(d['news']['items'])} headlines, analysis by {a['source']}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=30, help="minutes between scheduled builds, shown on the page")
    ap.add_argument("--stamp", action="store_true", help="add content hashes to CSS/JS links (deploy only)")
    args = ap.parse_args()
    sys.exit(main(args.every, args.stamp))
