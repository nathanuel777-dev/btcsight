"""Scenario ranges for the next 12 months (docs/PLAN.md Phase 4).

Method: stationary block bootstrap of historical daily log returns. The first
block of every path starts on a historical day in the same volatility regime as
the as-of date, so the near term looks like today's regime; later blocks are
drawn from all history, so the regime fades the way it does in the data.

Overlays: historical returns are demeaned, rescaled to a target vol (a multiple
of recent realized vol by default), and given an assumed annual drift. The drift and vol numbers are assumptions, not
estimates. Every one lives in OVERLAYS and is printed in the report.

The output is a range of outcomes under stated assumptions. It is not a forecast.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import risk

HORIZON = 365
N_PATHS = 10_000
MEAN_BLOCK = 30
DD_LEVELS = (0.30, 0.50, 0.70)
PCTS = (5, 25, 50, 75, 95)

# Vol anchor: what vol_mult = 1.0 means.
# "recent_365d": annualized realized vol of the last 365 days (default).
# "full_history": vol of all history, which 2017-2021 dominate (about 1.5x recent vol in 2026).
VOL_ANCHOR = "recent_365d"
ANCHOR_DAYS = 365

# Every assumption for the three overlays. Edit here; the report prints this dict.
# annual_log_drift: expected 12-month log return added after demeaning history.
# vol_mult: target vol as a multiple of the vol anchor.
OVERLAYS = {
    "bear": {
        "annual_log_drift": -0.50,  # median path about -39% over 12 months
        "vol_mult": 1.25,
        "story": "Post-peak cycle bear like 2018 and 2022: ETF net outflows, risk-off macro, "
                 "tighter liquidity, miner selling. Volatility 25% above the anchor.",
    },
    "base": {
        "annual_log_drift": 0.15,  # median path about +16%
        "vol_mult": 1.0,
        "story": "Muddle-through: modest ETF inflows, neutral macro liquidity, issuance already "
                 "halved in 2024 and priced in. Volatility at the anchor.",
    },
    "bull": {
        "annual_log_drift": 0.50,  # median path about +65%
        "vol_mult": 1.0,
        "story": "Renewed demand: strong ETF and corporate treasury inflows, easing liquidity, "
                 "fixed supply meeting rising demand. Volatility at the anchor.",
    },
}


# Fundamentals case: the base case with its drift tilted by on-chain conditions.
# These weights are judgment calls, not fitted. Phase 6 found that none of these
# readings carried measurable information about 30 to 90 day returns on its own,
# so the tilts are deliberately small and capped.
FUNDAMENTAL_WEIGHTS = {
    "valuation": 0.30,   # drift change per unit of ln(MVRV / its long-run median), sign reversed
    "supply": 1.0,       # new coins must be absorbed: drift falls by the yearly issuance rate
    "flows": 2.0,        # per unit of annualized change in exchange balance (share of supply), sign reversed
    "miner_stress": 0.05,  # drift cut when hash rate is falling or miner revenue is far below normal
    "cap": 0.25,         # total tilt is clamped to plus or minus this much
}


def fundamental_overlay(desc: pd.DataFrame, base: dict | None = None,
                        weights: dict = FUNDAMENTAL_WEIGHTS) -> dict:
    """Base case with drift tilted by valuation, supply, exchange flows and miner stress.

    `desc` is participants.descriptive(onchain): already lagged one day, past data only.
    Returns an overlay dict like OVERLAYS entries plus a `components` list explaining each tilt.
    """
    base = base or OVERLAYS["base"]
    d = desc.dropna(subset=["mvrv"])
    last = d.iloc[-1]
    med_mvrv = float(d["mvrv"].median())
    val_gap = float(np.log(last["mvrv"] / med_mvrv))
    chg_ann = float(last["exchange_supply_chg30"]) * 365 / 30 if pd.notna(last["exchange_supply_chg30"]) else 0.0
    stressed = bool(last["hash_ribbon"] < 0 or last["puell"] < 0.7)

    comps = [
        {"name": "Valuation", "tilt": -weights["valuation"] * val_gap,
         "why": f"MVRV {last['mvrv']:.2f} vs long-run median {med_mvrv:.2f}: "
                + ("below its long-run median, small upward tilt." if val_gap < 0
                   else "above its long-run median, small downward tilt.")},
        {"name": "New supply", "tilt": -weights["supply"] * float(last["inflation_ann"]),
         "why": f"Issuance adds {last['inflation_ann']:.2%} a year that buyers must absorb."},
        {"name": "Exchange flows", "tilt": float(np.clip(-weights["flows"] * chg_ann, -0.1, 0.1)),
         "why": "Coins moving onto exchanges, a mild drag." if chg_ann > 0 else "Coins leaving exchanges, a mild support."},
        {"name": "Miner stress", "tilt": -weights["miner_stress"] if stressed else 0.0,
         "why": "Hash rate falling or revenue far below normal: forced selling risk." if stressed
                else "Miners are not under stress."},
    ]
    raw = sum(c["tilt"] for c in comps)
    tilt = float(np.clip(raw, -weights["cap"], weights["cap"]))
    for c in comps:
        c["tilt"] = round(float(c["tilt"]), 4)
    return {
        "annual_log_drift": round(base["annual_log_drift"] + tilt, 4),
        "vol_mult": base["vol_mult"] * (1.1 if stressed else 1.0),
        "story": "The base case adjusted for where holders, miners, exchange balances and new supply stand today. "
                 "Weights are assumptions; on-chain readings showed no tested timing edge on their own.",
        "components": comps, "tilt": round(tilt, 4), "tilt_uncapped": round(float(raw), 4),
        "base_drift": base["annual_log_drift"],
    }


def regime_pool(close: pd.Series, asof=None) -> tuple[str, np.ndarray, pd.Series]:
    """Current vol regime label at `asof` and the positions (in the return series) of past days
    with the same label. Uses only data up to `asof`.
    """
    close = close.loc[:asof] if asof is not None else close
    r = risk.log_returns(close)
    reg = risk.regime(close, r).reindex(r.index)
    label = reg["vol"].iloc[-1]
    if pd.isna(label):
        raise ValueError("vol regime undefined at the as-of date (not enough history)")
    # a block starting at position i uses returns i, i+1, ...; keep starts that leave a full block
    starts = np.flatnonzero((reg["vol"] == label).to_numpy()[:-MEAN_BLOCK])
    return label, starts, r


def bootstrap_paths(r: np.ndarray, first_starts: np.ndarray, n_paths: int = N_PATHS,
                    horizon: int = HORIZON, mean_block: float = MEAN_BLOCK,
                    seed: int = 0) -> np.ndarray:
    """(n_paths, horizon) matrix of resampled returns.

    Block starts for the first block come from `first_starts`; later blocks start anywhere.
    Block lengths are geometric with the given mean. Blocks that run off the end of history
    wrap to the start.
    """
    rng = np.random.default_rng(seed)
    n = len(r)
    p = 1.0 / mean_block
    idx = np.empty((n_paths, horizon), dtype=np.int64)
    idx[:, 0] = rng.choice(first_starts, n_paths)
    for t in range(1, horizon):
        new = rng.random(n_paths) < p
        idx[:, t] = np.where(new, rng.integers(0, n, n_paths), (idx[:, t - 1] + 1) % n)
    return r[idx]


def apply_overlay(paths: np.ndarray, hist_mean: float, annual_log_drift: float,
                  vol_mult: float, ann: int = 365) -> np.ndarray:
    """Demean with the historical mean, scale vol, add the assumed daily drift."""
    return (paths - hist_mean) * vol_mult + annual_log_drift / ann


def price_paths(log_ret: np.ndarray, s0: float) -> np.ndarray:
    """Price paths including the starting price as column 0."""
    cum = np.cumsum(log_ret, axis=1)
    return s0 * np.exp(np.hstack([np.zeros((len(cum), 1)), cum]))


def path_max_drawdown(prices: np.ndarray) -> np.ndarray:
    """Max drawdown of each path, measured from the running high that starts at today's price."""
    return (prices / np.maximum.accumulate(prices, axis=1) - 1).min(axis=1)


def summarize(prices: np.ndarray) -> dict:
    s0, end = prices[0, 0], prices[:, -1]
    mdd = path_max_drawdown(prices)
    out = {f"p{q}_price": float(np.percentile(end, q)) for q in (5, 50, 95)}
    out.update({f"p{q}_return": float(np.percentile(end, q) / s0 - 1) for q in (5, 50, 95)})
    out.update({f"prob_dd_{int(d * 100)}": float((mdd <= -d).mean()) for d in DD_LEVELS})
    out["prob_below_start"] = float((end < s0).mean())
    return out


def anchor_vol(r: pd.Series, anchor: str = VOL_ANCHOR, ann: int = 365) -> float:
    """Annualized vol that vol_mult = 1.0 refers to. Uses only the returns passed in."""
    if anchor == "recent_365d":
        return float(r.iloc[-ANCHOR_DAYS:].std() * np.sqrt(ann))
    if anchor == "full_history":
        return float(r.std() * np.sqrt(ann))
    raise ValueError(f"unknown vol anchor {anchor}")


def run_scenarios(close: pd.Series, asof=None, overlays: dict = OVERLAYS, n_paths: int = N_PATHS,
                  horizon: int = HORIZON, mean_block: float = MEAN_BLOCK, seed: int = 0,
                  vol_anchor: str = VOL_ANCHOR, include_historical: bool = True) -> dict:
    """Simulate every overlay from the same bootstrap draws so differences come only from assumptions.

    Each overlay's target vol is vol_mult x anchor vol; demeaned bootstrap returns are scaled by
    target vol / full-history vol of the return series.
    Returns {"asof", "s0", "regime", "pool_size", "hist_ann_log_drift", "hist_vol", "anchor_vol",
    "results": {name: {...}}}.
    'historical (reference)' replays raw returns (historical drift and vol); it is not an overlay.
    """
    close = close.loc[:asof] if asof is not None else close
    label, starts, r = regime_pool(close)
    rv = r.to_numpy()
    hist_vol = float(rv.std(ddof=1) * np.sqrt(365))
    anchor = anchor_vol(r, vol_anchor)
    raw = bootstrap_paths(rv, starts, n_paths, horizon, mean_block, seed)
    s0 = float(close.iloc[-1])
    results = {}
    for name, cfg in overlays.items():
        mult = cfg["vol_mult"] * anchor / hist_vol
        lr = apply_overlay(raw, rv.mean(), cfg["annual_log_drift"], mult)
        pp = price_paths(lr, s0)
        results[name] = {"prices": pp, "summary": summarize(pp),
                         "target_vol": cfg["vol_mult"] * anchor}
    if include_historical:
        pp = price_paths(raw, s0)
        results["historical (reference)"] = {"prices": pp, "summary": summarize(pp),
                                             "target_vol": hist_vol}
    return {"asof": close.index[-1], "s0": s0, "regime": label, "pool_size": len(starts),
            "hist_ann_log_drift": float(rv.mean() * 365), "hist_vol": hist_vol,
            "anchor_vol": anchor, "vol_anchor": vol_anchor, "results": results}


def fan(prices: np.ndarray, pcts=PCTS) -> pd.DataFrame:
    """Percentile bands by day ahead."""
    return pd.DataFrame(np.percentile(prices, pcts, axis=0).T, columns=[f"p{q}" for q in pcts])
