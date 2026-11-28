"""On-chain data from the CoinMetrics community API (free tier, no key).

Only metrics confirmed available on the free tier are requested. Values are
daily; a value dated t covers the UTC day t and is treated as known at the
close of t+1 (see participants.py).

Caveats that matter for honest use:
- Exchange metrics (SplyExNtv, FlowInExNtv, FlowOutExNtv) depend on address
  labels that CoinMetrics adds over time and applies to history. They are not
  point-in-time and can jump when coverage changes.
- Recent values can carry "flash" status and be revised.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

import pandas as pd

from .data import DATA_DIR

BASE = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
METRICS = [
    "PriceUSD", "CapMrktCurUSD", "CapMVRVCur", "SplyCur",
    "IssTotNtv", "FeeTotNtv", "HashRate", "BlkCnt",
    "AdrActCnt", "AdrBalCnt", "TxCnt",
    "SplyExNtv", "FlowInExNtv", "FlowOutExNtv",
]
SOURCE = "CoinMetrics community API v4 (asset-metrics, btc, 1d)"


def fetch_metrics(metrics: list[str], start: str) -> pd.DataFrame:
    """Daily values of the given free-tier metrics from `start`, indexed by UTC date."""
    params = {"assets": "btc", "metrics": ",".join(metrics), "frequency": "1d",
              "start_time": start, "page_size": 10000}
    url = f"{BASE}?{urllib.parse.urlencode(params)}"
    rows = []
    while url:
        req = urllib.request.Request(url, headers={"User-Agent": "btc-risk-lab"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.load(resp)
        rows += payload.get("data", [])
        url = payload.get("next_page_url")
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["time"]).dt.tz_localize(None).dt.normalize()
    cols = [m for m in metrics if m in df.columns]
    return df.set_index("date")[cols].apply(pd.to_numeric, errors="coerce").sort_index()


def load_onchain(start: str = "2010-07-18", refresh: bool = False) -> pd.DataFrame:
    """Daily BTC on-chain metrics. Cached to data/coinmetrics_btc.csv."""
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / "coinmetrics_btc.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    df = fetch_metrics(METRICS, start)
    if df.empty:
        raise RuntimeError("CoinMetrics returned no rows")
    df.to_csv(path)
    return df


def load_etf_flows() -> pd.DataFrame | None:
    """Optional, user-supplied spot ETF net flows: data/etf_flows.csv with columns date, net_flow_usd_m.

    There is no free API for this. If the file is absent, return None and the engine
    reports the ETF cohort as missing rather than guessing.
    """
    path = DATA_DIR / "etf_flows.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, parse_dates=["date"]).set_index("date").sort_index()
    return df[["net_flow_usd_m"]].astype(float)
