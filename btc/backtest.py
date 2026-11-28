"""Execution model, costs, strategy signals, and metrics (docs/BACKTEST_SPEC.md sections 2, 3, 5).

Timing: a signal computed from the close of day t is filled at the close of
day t+1. The first return it earns is close t+1 to close t+2. So the weight
held on return day s is signal[s - 2]. Cost is charged on the fill day.
Long or flat, weight clipped to [0, 1]. Simple returns for compounding.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import risk

ANN = 365
BASE_COST_BPS = 10.0
LAG = 2


# --- Strategy signals. Each uses data up to the close of the day it is indexed by. ---

def signal_trend(close: pd.Series, ma: int = 200) -> pd.Series:
    """S1: 1 when close is above its simple moving average, else 0."""
    sma = close.rolling(ma).mean()
    return (close > sma).astype(float).where(sma.notna(), 0.0).rename("S1")


def signal_risk_score(close: pd.Series, threshold: float = 60) -> pd.Series:
    """S2: 1 when the risk score is below the threshold, else 0. Flat while the score is undefined."""
    score = risk.risk_score(close, risk.log_returns(close)).reindex(close.index)
    return (score < threshold).astype(float).where(score.notna(), 0.0).rename("S2")


def signal_vol_target(close: pd.Series, target: float = 0.40) -> pd.Series:
    """S3: min(1, target / EWMA vol), with EWMA vol already lagged one day inside risk.vol_target_weight."""
    w = risk.vol_target_weight(risk.log_returns(close), target_vol=target).reindex(close.index)
    return w.fillna(0.0).clip(0, 1).rename("S3")


SIGNALS = {"S1": signal_trend, "S2": signal_risk_score, "S3": signal_vol_target}
PRIMARY = {"S1": 200, "S2": 60, "S3": 0.40}
GRIDS = {"S1": [100, 150, 200, 250], "S2": [50, 60, 70], "S3": [0.30, 0.40, 0.50]}


# --- Execution ---

def run(signal: pd.Series, close: pd.Series, cost_bps: float = BASE_COST_BPS,
        lag: int = LAG) -> pd.DataFrame:
    """Daily P&L for a weight signal.

    held[s]     = signal[s - lag], the weight earning the return on day s
    turnover[s] = |held[s + 1] - held[s]|, traded at the close of day s (the fill day)
    net[s]      = held[s] * ret[s] - cost * turnover[s]
    """
    ret = close.pct_change().fillna(0.0)
    sig = signal.reindex(close.index).fillna(0.0).clip(0.0, 1.0)
    held = sig.shift(lag).fillna(0.0)
    filled = sig.shift(lag - 1).fillna(0.0)  # position after the fill at today's close
    turnover = filled.diff().abs()
    turnover.iloc[0] = abs(filled.iloc[0])
    cost = turnover * cost_bps / 1e4
    return pd.DataFrame({
        "ret": ret, "held": held, "turnover": turnover, "cost": cost,
        "net": held * ret - cost,
    })


def constant_exposure(close: pd.Series, weight: float) -> pd.Series:
    """B1 signal: a constant weight on every day (B0 is weight 1)."""
    return pd.Series(float(weight), index=close.index, name="B1")


# --- Metrics ---

def equity(net: pd.Series) -> pd.Series:
    return (1 + net).cumprod()


def _drawdown_stats(eq: pd.Series) -> tuple[float, int]:
    eq = pd.concat([pd.Series([1.0]), eq.reset_index(drop=True)])
    dd = eq / eq.cummax() - 1
    under = (dd < 0).to_numpy()
    longest = run = 0
    for u in under:
        run = run + 1 if u else 0
        longest = max(longest, run)
    return float(dd.min()), int(longest)


def metrics(bt: pd.DataFrame) -> dict:
    """Section 5 metrics on a slice of run() output."""
    net = bt["net"]
    years = len(net) / ANN
    eq = equity(net)
    cagr = eq.iloc[-1] ** (1 / years) - 1
    mdd, longest = _drawdown_stats(eq)
    monthly = (1 + net).resample("ME").prod() - 1
    tail = net[net <= net.quantile(0.05)]
    return {
        "CAGR": float(cagr),
        "Vol": float(net.std() * np.sqrt(ANN)),
        "Sharpe": risk.sharpe(net),
        "Sortino": risk.sortino(net),
        "Calmar": float(cagr / abs(mdd)) if mdd < 0 else np.nan,
        "MaxDD": mdd,
        "LongestDD_days": longest,
        "TimeInMarket": float((bt["held"] > 0).mean()),
        "AvgExposure": float(bt["held"].mean()),
        "AnnTurnover": float(bt["turnover"].sum() / years),
        "Trades": int((bt["turnover"] > 1e-12).sum()),
        "WorstMonth": float(monthly.min()),
        "CVaR95": float(-tail.mean()),
    }


def sharpe_calmar(net: np.ndarray) -> tuple[float, float]:
    """Fast Sharpe and Calmar from a numpy array of daily net returns."""
    sd = net.std(ddof=1)
    sr = net.mean() / sd * np.sqrt(ANN) if sd > 0 else np.nan
    eq = np.cumprod(1 + net)
    peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))[1:]
    mdd = (eq / peak - 1).min()
    cagr = eq[-1] ** (ANN / len(net)) - 1
    return float(sr), float(cagr / abs(mdd)) if mdd < 0 else np.nan


def evaluate(signal: pd.Series, close: pd.Series, start, end, cost_bps: float = BASE_COST_BPS,
             lag: int = LAG) -> tuple[pd.DataFrame, dict]:
    bt = run(signal, close, cost_bps, lag).loc[start:end]
    return bt, metrics(bt)


def with_b1(signal: pd.Series, close: pd.Series, start, end,
            cost_bps: float = BASE_COST_BPS) -> tuple[pd.DataFrame, pd.DataFrame, float]:
    """Run a strategy and its B1 twin (constant weight = the strategy's average exposure in the window)."""
    bt = run(signal, close, cost_bps).loc[start:end]
    w = float(bt["held"].mean())
    b1 = run(constant_exposure(close, w), close, cost_bps).loc[start:end]
    return bt, b1, w
