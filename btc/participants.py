"""What each participant group is doing (docs/BACKTEST_SPEC.md section 10).

Groups and what we can see with free data:
- miners: revenue vs its yearly norm (Puell), hash-rate trend (hash ribbon)
- exchange balances: coins moving onto exchanges (distribution) or off them (accumulation)
- holders: unrealized profit of the average coin (MVRV, realized price)
- network demand: active addresses, addresses holding a balance

Timing: a CoinMetrics value dated t is treated as known at the close of t+1,
so every series here is shifted by one day before any rolling statistic.
Percentile ranks are expanding (past data only, minimum 365 days).
"""
from __future__ import annotations

import pandas as pd

PCT_MIN = 365

# id -> (participant, description, hypothesis for a higher value). Mirrors spec section 10.
SIGNALS = {
    "M1": ("miners", "Puell multiple (miner revenue / 365d mean)", "miners flush, more selling"),
    "M2": ("miners", "minus hash ribbon (-(30d/60d hash rate SMA - 1))", "miner capitulation"),
    "E1": ("exchanges", "30d change in exchange supply, share of total supply", "coins moving to exchanges"),
    "H1": ("holders", "MVRV (market cap / realized cap)", "holders in large profit"),
    "N1": ("network", "minus active-address growth (30d / 365d SMA - 1)", "falling activity"),
    "N2": ("network", "minus 90d growth in addresses with a balance", "slowing adoption"),
    "P0": ("composite", "mean of the six expanding percentile ranks", "combined participant risk"),
}


def known(oc: pd.DataFrame) -> pd.DataFrame:
    """Shift by one day: the value for day t is usable from the close of t+1."""
    return oc.shift(1)


def descriptive(oc: pd.DataFrame) -> pd.DataFrame:
    """Readable participant measures in natural units, past-only (already shifted)."""
    k = known(oc)
    rev_btc = k["IssTotNtv"] + k["FeeTotNtv"]
    rev_usd = rev_btc * k["PriceUSD"]
    out = pd.DataFrame(index=oc.index)
    out["price"] = k["PriceUSD"]
    out["miner_revenue_usd"] = rev_usd
    out["puell"] = rev_usd / rev_usd.rolling(365).mean()
    out["fee_share"] = (k["FeeTotNtv"] / rev_btc).rolling(30).mean()
    out["hash_rate"] = k["HashRate"]
    out["hash_ribbon"] = k["HashRate"].rolling(30).mean() / k["HashRate"].rolling(60).mean() - 1
    out["hashprice_usd_per_eh"] = (rev_usd / k["HashRate"]).rolling(7).mean() * 1e6  # HashRate is TH/s
    out["exchange_supply_btc"] = k["SplyExNtv"]
    out["exchange_share"] = k["SplyExNtv"] / k["SplyCur"]
    out["exchange_supply_chg30"] = k["SplyExNtv"].diff(30) / k["SplyCur"]
    out["exchange_netflow30_btc"] = (k["FlowInExNtv"] - k["FlowOutExNtv"]).rolling(30).sum()
    out["mvrv"] = k["CapMVRVCur"]
    out["realized_price"] = k["PriceUSD"] / k["CapMVRVCur"]
    out["active_addr_growth"] = k["AdrActCnt"].rolling(30).mean() / k["AdrActCnt"].rolling(365).mean() - 1
    out["funded_addr_growth90"] = k["AdrBalCnt"].pct_change(90, fill_method=None)
    out["inflation_ann"] = k["IssTotNtv"].rolling(30).mean() * 365 / k["SplyCur"]
    out["supply"] = k["SplyCur"]
    return out


def signals(oc: pd.DataFrame) -> pd.DataFrame:
    """The pre-registered signals, signed so that higher means higher hypothesized risk, plus P0."""
    d = descriptive(oc)
    sig = pd.DataFrame({
        "M1": d["puell"],
        "M2": -d["hash_ribbon"],
        "E1": d["exchange_supply_chg30"],
        "H1": d["mvrv"],
        "N1": -d["active_addr_growth"],
        "N2": -d["funded_addr_growth90"],
    }, index=oc.index)
    ranks = percentile_ranks(sig)
    sig["P0"] = ranks.mean(axis=1, skipna=False)
    return sig


def percentile_ranks(df: pd.DataFrame, min_periods: int = PCT_MIN) -> pd.DataFrame:
    """Expanding percentile rank of each value among all values up to and including that day."""
    return df.apply(lambda s: s.dropna().expanding(min_periods).rank(pct=True).reindex(s.index))


def _label_holders(mvrv: float) -> str:
    if mvrv < 1:
        return "underwater: average coin below its cost basis"
    if mvrv < 2:
        return "moderate profit"
    if mvrv < 3.5:
        return "large profit"
    return "extreme profit"


def state(oc: pd.DataFrame) -> dict:
    """Latest reading for each participant group, with its percentile versus history."""
    d = descriptive(oc).dropna(subset=["mvrv"])
    sig = signals(oc)
    ranks = percentile_ranks(sig.drop(columns="P0"))
    last = d.iloc[-1]
    r = ranks.loc[d.index[-1]]
    asof = d.index[-1]
    return {
        "asof": asof,
        "data_through": oc.index[-1],
        "miners": {
            "puell": float(last["puell"]), "puell_pct": float(r["M1"]),
            "hash_ribbon": float(last["hash_ribbon"]),
            "hash_state": "capitulation (30d hash rate below 60d)" if last["hash_ribbon"] < 0 else "expanding",
            "fee_share": float(last["fee_share"]),
            "hashprice_usd_per_eh_day": float(last["hashprice_usd_per_eh"]),
            "label": ("revenue well above its yearly norm, selling pressure likely higher"
                      if last["puell"] > 1.5 else
                      "revenue below its yearly norm, miners under stress" if last["puell"] < 0.7 else
                      "revenue near its yearly norm"),
        },
        "exchanges": {
            "exchange_supply_btc": float(last["exchange_supply_btc"]),
            "exchange_share": float(last["exchange_share"]),
            "chg30_share_of_supply": float(last["exchange_supply_chg30"]),
            "netflow30_btc": float(last["exchange_netflow30_btc"]),
            "pct": float(r["E1"]),
            "label": ("coins leaving exchanges over 30 days (accumulation)"
                      if last["exchange_supply_chg30"] < 0 else
                      "coins moving onto exchanges over 30 days (distribution)"),
        },
        "holders": {
            "mvrv": float(last["mvrv"]), "mvrv_pct": float(r["H1"]),
            "realized_price": float(last["realized_price"]),
            "price_vs_realized": float(last["price"] / last["realized_price"] - 1),
            "label": _label_holders(float(last["mvrv"])),
        },
        "network": {
            "active_addr_growth": float(last["active_addr_growth"]),
            "funded_addr_growth90": float(last["funded_addr_growth90"]),
            "pct_N1": float(r["N1"]), "pct_N2": float(r["N2"]),
            "label": ("activity above its yearly average" if last["active_addr_growth"] > 0
                      else "activity below its yearly average"),
        },
        "supply": {
            "supply_btc": float(last["supply"]), "inflation_ann": float(last["inflation_ann"]),
            "remaining_to_cap_btc": float(21e6 - last["supply"]),
        },
        "composite_P0": float(sig["P0"].dropna().iloc[-1]),
    }


def align(sig: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Reindex signals onto a price calendar (no forward fill beyond 3 days of missing data)."""
    return sig.reindex(sig.index.union(index)).ffill(limit=3).reindex(index)


def summary_names() -> pd.DataFrame:
    return pd.DataFrame([{"id": k, "participant": v[0], "metric": v[1], "higher_means": v[2]}
                         for k, v in SIGNALS.items()]).set_index("id")
