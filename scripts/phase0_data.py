"""Phase 0: download real BTC data, run data checks, write outputs/DATA_MANIFEST.md.

Run from the repo root:
    python scripts/phase0_data.py --refresh
Exits non-zero if any data check fails.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from btc import data  # noqa: E402

OUT = ROOT / "outputs"


def checks(df: pd.DataFrame, today: pd.Timestamp) -> list[tuple[str, bool, str]]:
    close = df["Close"]
    idx = df.index
    gaps = idx.to_series().diff().dt.days.dropna()
    calendar_days = (idx[-1] - idx[0]).days + 1
    return [
        ("First date is 2014-09-17", idx[0] == pd.Timestamp("2014-09-17"), str(idx[0].date())),
        ("First close near 457", abs(close.iloc[0] - 457) < 5, f"{close.iloc[0]:.2f}"),
        ("Last date within 2 days of today (UTC)", (today - idx[-1]).days <= 2,
         f"{idx[-1].date()} vs today {today.date()}"),
        ("No gap longer than 1 day", bool((gaps <= 1).all()), f"max gap {int(gaps.max())} days"),
        ("No zero or negative prices", bool((df[["Open", "High", "Low", "Close"]] > 0).all().all()),
         f"min close {close.min():.2f}"),
        ("Row count matches calendar days", len(df) == calendar_days,
         f"{len(df)} rows vs {calendar_days} calendar days"),
        ("No duplicate dates", not idx.duplicated().any(), f"{int(idx.duplicated().sum())} duplicates"),
    ]


def main(refresh: bool) -> int:
    OUT.mkdir(exist_ok=True)
    df = data.load_btc(refresh=refresh)
    path = data.DATA_DIR / "btc_usd_daily.csv"
    src_file = data.DATA_DIR / "btc_source.txt"
    source = src_file.read_text() if src_file.exists() else "Yahoo Finance (yfinance, BTC-USD)"
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    res = checks(df, today)

    lines = [
        "# Data manifest",
        "",
        f"- Source: {source}",
        "- File: data/btc_usd_daily.csv",
        f"- First date: {df.index[0].date()}",
        f"- Last date: {df.index[-1].date()} (latest complete UTC day; the partial current day is dropped)",
        f"- Row count: {len(df)}",
        f"- SHA256: `{sha}`",
        f"- Generated: {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC",
        "",
        "## Checks",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {'PASS' if ok else 'FAIL'} | {detail} |" for name, ok, detail in res]
    (OUT / "DATA_MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for name, ok, detail in res:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    print("wrote outputs/DATA_MANIFEST.md")
    return 0 if all(ok for _, ok, _ in res) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download price data")
    sys.exit(main(ap.parse_args().refresh))
