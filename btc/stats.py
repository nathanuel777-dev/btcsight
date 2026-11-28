"""Resampling and multiple-testing tools (docs/BACKTEST_SPEC.md section 6).

- Stationary block bootstrap (Politis and Romano 1994).
- Circular-shift null: same positions, random time offset.
- Deflated Sharpe ratio (Bailey and Lopez de Prado 2014).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .backtest import ANN, sharpe_calmar

EULER_GAMMA = 0.5772156649


def stationary_bootstrap_indices(n: int, mean_block: float, n_boot: int,
                                 rng: np.random.Generator) -> np.ndarray:
    """(n_boot, n) index matrix. Blocks have geometric length with the given mean and wrap around."""
    p = 1.0 / mean_block
    idx = np.empty((n_boot, n), dtype=np.int32)
    idx[:, 0] = rng.integers(0, n, n_boot)
    for t in range(1, n):
        new = rng.random(n_boot) < p
        idx[:, t] = np.where(new, rng.integers(0, n, n_boot), (idx[:, t - 1] + 1) % n)
    return idx


def _sharpe_rows(x: np.ndarray) -> np.ndarray:
    return x.mean(axis=1) / x.std(axis=1, ddof=1) * np.sqrt(ANN)


def bootstrap_vs_benchmark(strat: pd.Series, bench: pd.Series, mean_block: float = 30,
                           n_boot: int = 5000, ci: float = 0.90, seed: int = 0,
                           chunk: int = 500) -> dict:
    """CIs for annualized excess return (mean daily difference x 365) and the Sharpe difference.

    Strategy and benchmark are resampled with the same indices, so their dependence is kept.
    """
    s, b = strat.to_numpy(), bench.to_numpy()
    rng = np.random.default_rng(seed)
    ex, dsr = [], []
    for start in range(0, n_boot, chunk):
        idx = stationary_bootstrap_indices(len(s), mean_block, min(chunk, n_boot - start), rng)
        bs, bb = s[idx], b[idx]
        ex.append((bs - bb).mean(axis=1) * ANN)
        dsr.append(_sharpe_rows(bs) - _sharpe_rows(bb))
    ex, dsr = np.concatenate(ex), np.concatenate(dsr)
    a = (1 - ci) / 2
    return {
        "excess_ann": float((s - b).mean() * ANN),
        "excess_ci_lo": float(np.quantile(ex, a)), "excess_ci_hi": float(np.quantile(ex, 1 - a)),
        "sharpe_diff": float(_sharpe_rows(s[None, :])[0] - _sharpe_rows(b[None, :])[0]),
        "sharpe_diff_ci_lo": float(np.quantile(dsr, a)),
        "sharpe_diff_ci_hi": float(np.quantile(dsr, 1 - a)),
    }


def shifted_net(held: np.ndarray, ret: np.ndarray, cost_bps: float, offset: int) -> np.ndarray:
    """Net returns after rolling the held-weight series by `offset` days (circular).

    Turnover is the circular change in held weight, charged on the day before the new weight
    starts earning, which matches the fill-day convention in backtest.run.
    """
    h = np.roll(held, offset)
    turnover = np.abs(np.roll(h, -1) - h)
    return h * ret - turnover * cost_bps / 1e4


def circular_shift_null(held: pd.Series, ret: pd.Series, cost_bps: float, n_shifts: int = 2000,
                        min_shift: int = 30, seed: int = 0) -> dict:
    """p-values for Sharpe and Calmar against randomly time-shifted copies of the same positions.

    The real run is scored with the same circular cost formula so the comparison is like for like.
    p = share of shifted runs at least as good as the real run.
    """
    h, r = held.to_numpy(), ret.to_numpy()
    n = len(h)
    rng = np.random.default_rng(seed)
    real_sr, real_cal = sharpe_calmar(shifted_net(h, r, cost_bps, 0))
    offsets = rng.integers(min_shift, n - min_shift + 1, n_shifts)
    null = np.array([sharpe_calmar(shifted_net(h, r, cost_bps, int(o))) for o in offsets])
    return {
        "sharpe": real_sr, "calmar": real_cal,
        "p_sharpe": float(np.mean(null[:, 0] >= real_sr)),
        "p_calmar": float(np.nanmean(null[:, 1] >= real_cal)),
        "null_sharpe_median": float(np.median(null[:, 0])),
        "null_calmar_median": float(np.nanmedian(null[:, 1])),
    }


def expected_max_sharpe(n_trials: int, var_sr: float) -> float:
    """Expected maximum of n_trials Sharpe ratios under the null of zero skill (same units as var_sr)."""
    if n_trials < 2:
        return 0.0
    z1 = stats.norm.ppf(1 - 1 / n_trials)
    z2 = stats.norm.ppf(1 - 1 / (n_trials * np.e))
    return float(np.sqrt(var_sr) * ((1 - EULER_GAMMA) * z1 + EULER_GAMMA * z2))


def deflated_sharpe(net: pd.Series, n_trials: int, trial_sharpes_daily) -> dict:
    """Probability that the true Sharpe exceeds the best Sharpe expected from n_trials of luck.

    Works on daily (non-annualized) Sharpe. trial_sharpes_daily: daily Sharpes of every trial run.
    """
    x = net.to_numpy()
    sr = x.mean() / x.std(ddof=1)
    var_sr = float(np.var(trial_sharpes_daily, ddof=1)) if len(trial_sharpes_daily) > 1 else 0.0
    sr0 = expected_max_sharpe(n_trials, var_sr)
    skew = stats.skew(x)
    kurt = stats.kurtosis(x, fisher=False)
    denom = np.sqrt(1 - skew * sr + (kurt - 1) / 4 * sr**2)
    z = (sr - sr0) * np.sqrt(len(x) - 1) / denom
    return {"sr_daily": float(sr), "sr0_daily": sr0, "dsr": float(stats.norm.cdf(z))}


def bonferroni(p: float, n_trials: int) -> float:
    return float(min(1.0, p * n_trials))
