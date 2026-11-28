"""Halving-cycle analysis. This is the Bitcoin-specific part of the model.

Each cycle starts on a halving date. Prices are rebased to 1.0 on that date so
cycles are comparable. Only 3 full cycles exist in Yahoo data (2016, 2020, 2024),
so treat every cycle statistic as an anecdote, not a law.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import HALVINGS


def days_since_halving(index: pd.DatetimeIndex) -> pd.Series:
    """Days since the most recent halving for each date (NaN before the first halving)."""
    out = pd.Series(np.nan, index=index)
    for h in HALVINGS:
        mask = index >= h
        out[mask] = (index[mask] - h).days
    return out


def cycle_paths(close: pd.Series) -> pd.DataFrame:
    """Price rebased to 1.0 at each halving, indexed by days since that halving.

    One column per halving that has price data on or after its date.
    """
    paths = {}
    for i, h in enumerate(HALVINGS):
        if close.index[0] > h:
            continue
        end = HALVINGS[i + 1] if i + 1 < len(HALVINGS) else close.index[-1] + pd.Timedelta(days=1)
        seg = close[(close.index >= h) & (close.index < end)]
        if seg.empty:
            continue
        seg = seg / seg.iloc[0]
        seg.index = (seg.index - seg.index[0]).days
        paths[str(h.year)] = seg
    return pd.DataFrame(paths)


def cycle_stats(close: pd.Series) -> pd.DataFrame:
    """Per-cycle facts: peak multiple, days to peak, drawdown after peak, current status."""
    rows = []
    for i, h in enumerate(HALVINGS):
        if close.index[0] > h:
            continue
        end = HALVINGS[i + 1] if i + 1 < len(HALVINGS) else close.index[-1] + pd.Timedelta(days=1)
        seg = close[(close.index >= h) & (close.index < end)]
        if seg.empty:
            continue
        base = seg.iloc[0]
        peak_date = seg.idxmax()
        after = seg[seg.index >= peak_date]
        rows.append({
            "halving": h.date(),
            "price_at_halving": base,
            "peak_multiple": seg.max() / base,
            "days_to_peak": (peak_date - h).days,
            "drawdown_from_peak": after.min() / seg.max() - 1,
            "last_vs_halving": seg.iloc[-1] / base,
            "days_in_cycle": (seg.index[-1] - h).days,
            "complete": i + 1 < len(HALVINGS),
        })
    return pd.DataFrame(rows).set_index("halving")


def current_position(close: pd.Series) -> dict:
    """Where today sits in the current cycle, and how past cycles looked at the same day."""
    h = HALVINGS[HALVINGS <= close.index[-1]][-1]
    day = (close.index[-1] - h).days
    paths = cycle_paths(close)
    this = str(h.year)
    same_day = {}
    for col in paths.columns:
        if col == this:
            continue
        s = paths[col].dropna()
        if day in s.index:
            same_day[col] = float(s.loc[day])
    return {
        "halving": h.date(),
        "day_in_cycle": day,
        "this_cycle_multiple": float(paths[this].dropna().iloc[-1]),
        "prior_cycles_same_day": same_day,
    }
