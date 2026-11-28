"""Bitcoin data loading. One source for prices, macro series, and halving dates.

BTC trades 24/7, so every annualization here uses 365 days, not 252.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ANN = 365
HALVINGS = pd.to_datetime(["2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20"])
DATA_DIR = Path(__file__).resolve().parents[1] / "data"

# Sample split from docs/BACKTEST_SPEC.md section 1.
EVAL_START = pd.Timestamp("2015-09-17")
HOLDOUT_DAYS = 365


# The holdout was run once on 2026-10-25 over 2025-10-25 to 2026-10-24 (outputs/HOLDOUT_LOCK.txt).
# Pinned so that refreshing prices later cannot move the in-sample window.
FROZEN_HOLDOUT_START = pd.Timestamp("2025-10-25")


def holdout_start(index: pd.DatetimeIndex) -> pd.Timestamp:
    """First day of the holdout: the pinned date if the data reaches it, else the final 365 days."""
    if FROZEN_HOLDOUT_START is not None and index[-1] >= FROZEN_HOLDOUT_START:
        return FROZEN_HOLDOUT_START
    return index[-HOLDOUT_DAYS]


def eval_end(index: pd.DatetimeIndex) -> pd.Timestamp:
    """Last day of the in-sample evaluation period (the day before the holdout)."""
    return index[index < holdout_start(index)][-1]

# Free macro benchmarks from Yahoo Finance.
MACRO = {"SPX": "^GSPC", "NASDAQ": "QQQ", "GOLD": "GC=F", "DXY": "DX-Y.NYB"}


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df.index.name = "date"
    return df.sort_index()


def load_btc(start: str = "2014-09-17", refresh: bool = False) -> pd.DataFrame:
    """Daily BTC-USD OHLCV. Yahoo history starts 2014-09-17.

    Cached to data/btc_usd_daily.csv. Pass refresh=True to re-download.
    """
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / "btc_usd_daily.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)

    # Yahoo first; CoinMetrics and Binance as fallbacks (Yahoo often rate-limits cloud servers).
    errors = []
    for source, loader in (("Yahoo Finance (yfinance, BTC-USD)", _load_yahoo),
                           ("CoinMetrics community reference rate (PriceUSD, close only)", _load_coinmetrics),
                           ("Binance public klines (BTCUSDT 1d)", _load_binance)):
        try:
            df = drop_incomplete_day(loader(start))
            check_fresh(df)
            break
        except Exception as exc:
            errors.append(f"{source}: {exc}")
            print(f"price source failed, trying next: {errors[-1]}")
    else:
        raise RuntimeError("every price source failed: " + " | ".join(errors))
    df.to_csv(path)
    (DATA_DIR / "btc_source.txt").write_text(source)
    return df


def check_fresh(df: pd.DataFrame, max_lag_days: int = 3, today: pd.Timestamp | None = None) -> None:
    """Reject empty or stale downloads so a broken source never replaces good data silently."""
    if df.empty:
        raise RuntimeError("no rows")
    today = today or pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    lag = (today - df.index[-1]).days
    if lag > max_lag_days:
        raise RuntimeError(f"latest row is {lag} days old")


def _load_yahoo(start: str) -> pd.DataFrame:
    import yfinance as yf

    raw = yf.download("BTC-USD", start=start, auto_adjust=True, progress=False)
    return _clean(raw)[["Open", "High", "Low", "Close", "Volume"]].dropna()


def _load_coinmetrics(start: str) -> pd.DataFrame:
    """Daily reference rate. Only a close is published, so Open/High/Low/Volume are left empty."""
    from .onchain import fetch_metrics

    px = fetch_metrics(["PriceUSD"], start)["PriceUSD"].dropna()
    nan = float("nan")
    return pd.DataFrame({"Open": nan, "High": nan, "Low": nan, "Close": px, "Volume": nan}, index=px.index)


def drop_incomplete_day(df: pd.DataFrame, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Drop rows for the current UTC day, which has no final close yet."""
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    if now.tzinfo is not None:
        now = now.tz_convert("UTC").tz_localize(None)
    return df[df.index < now.normalize()]


def _load_binance(start: str) -> pd.DataFrame:
    """Fallback loader. Binance BTCUSDT history starts 2017-08-17, so early years are missing."""
    import json
    import urllib.request

    rows, t = [], int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    while True:
        url = f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1d&startTime={t}&limit=1000"
        with urllib.request.urlopen(url, timeout=30) as resp:
            batch = json.load(resp)
        if not batch:
            break
        rows += batch
        t = batch[-1][0] + 86_400_000
        if len(batch) < 1000:
            break
    df = pd.DataFrame(rows).iloc[:, :6]
    df.columns = ["date", "Open", "High", "Low", "Close", "Volume"]
    df["date"] = pd.to_datetime(df["date"], unit="ms")
    return df.set_index("date").astype(float).sort_index()


def load_macro(start: str = "2014-09-17", refresh: bool = False) -> pd.DataFrame:
    """Daily closes for SPX, NASDAQ (QQQ), GOLD, DXY. Cached to data/macro_daily.csv."""
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / "macro_daily.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)

    import yfinance as yf

    out = {}
    for name, ticker in MACRO.items():
        raw = yf.download(ticker, start=start, auto_adjust=True, progress=False)
        out[name] = _clean(raw)["Close"]
    df = pd.DataFrame(out).sort_index()
    df.to_csv(path)
    return df
