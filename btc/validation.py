"""Out-of-sample checks for the risk module.

Every forecast is built from data up to the close of day t and compared with
what happened after t. Forecast series are indexed by the day they forecast,
so `forecast.loc[s]` uses data up to s-1 only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from scipy.special import xlogy

from .risk import ANN, ewma_vol, realized_vol

VAR_METHODS = ("historical", "ewma_normal", "cornish_fisher")


def rolling_var(r: pd.Series, level: float, method: str, window: int = 365,
                lam: float = 0.94) -> pd.Series:
    """Next-day VaR as a positive loss, indexed by the day it forecasts.

    historical: empirical quantile over the trailing `window` days.
    ewma_normal: zero-mean normal with RiskMetrics EWMA sigma.
    cornish_fisher: trailing mean, std, skew, and excess kurtosis.
    """
    z = stats.norm.ppf(1 - level)
    if method == "historical":
        var = -r.rolling(window).quantile(1 - level)
    elif method == "ewma_normal":
        sigma = ewma_vol(r, lam, ann=1)
        var = -z * sigma
    elif method == "cornish_fisher":
        roll = r.rolling(window)
        s, k = roll.skew(), roll.kurt()
        z_cf = z + (z**2 - 1) * s / 6 + (z**3 - 3 * z) * k / 24 - (2 * z**3 - 5 * z) * s**2 / 36
        var = -(roll.mean() + z_cf * roll.std())
    else:
        raise ValueError(f"unknown method {method}")
    return var.shift(1).rename(f"{method}_{level}")


def exceedances(r: pd.Series, var: pd.Series) -> pd.Series:
    """1 on days the loss exceeded the forecast VaR, 0 otherwise. Drops days with no forecast."""
    df = pd.concat([r, var], axis=1, join="inner").dropna()
    return (df.iloc[:, 0] < -df.iloc[:, 1]).astype(int)


def kupiec_pof(hits: pd.Series, p: float) -> tuple[float, float]:
    """Kupiec proportion-of-failures LR test. Returns (LR statistic, p-value)."""
    n, x = len(hits), int(hits.sum())
    pi = x / n
    lr = -2 * (xlogy(n - x, 1 - p) + xlogy(x, p) - xlogy(n - x, 1 - pi) - xlogy(x, pi))
    return float(lr), float(stats.chi2.sf(lr, 1))


def christoffersen_ind(hits: pd.Series) -> tuple[float, float]:
    """Christoffersen independence LR test on the hit sequence. Returns (LR, p-value)."""
    h = hits.to_numpy()
    prev, cur = h[:-1], h[1:]
    n00 = int(((prev == 0) & (cur == 0)).sum())
    n01 = int(((prev == 0) & (cur == 1)).sum())
    n10 = int(((prev == 1) & (cur == 0)).sum())
    n11 = int(((prev == 1) & (cur == 1)).sum())
    pi0 = n01 / max(n00 + n01, 1)
    pi1 = n11 / max(n10 + n11, 1)
    pi = (n01 + n11) / max(n00 + n01 + n10 + n11, 1)
    ll_null = xlogy(n00 + n10, 1 - pi) + xlogy(n01 + n11, pi)
    ll_alt = xlogy(n00, 1 - pi0) + xlogy(n01, pi0) + xlogy(n10, 1 - pi1) + xlogy(n11, pi1)
    lr = -2 * (ll_null - ll_alt)
    return float(lr), float(stats.chi2.sf(lr, 1))


def var_backtest(r: pd.Series, start: str, end: str | None = None,
                 levels=(0.95, 0.99), methods=VAR_METHODS) -> pd.DataFrame:
    """Exceedance counts and coverage tests for every method and level over [start, end]."""
    rows = []
    for m in methods:
        for lvl in levels:
            hits = exceedances(r, rolling_var(r, lvl, m)).loc[start:end]
            p = 1 - lvl
            lr_uc, p_uc = kupiec_pof(hits, p)
            lr_ind, p_ind = christoffersen_ind(hits)
            rows.append({
                "method": m, "level": lvl, "days": len(hits),
                "exceedances": int(hits.sum()), "expected": len(hits) * p,
                "rate": hits.mean(), "kupiec_p": p_uc, "christoffersen_p": p_ind,
                "adequate": p_uc > 0.05 and p_ind > 0.05,
            })
    return pd.DataFrame(rows)


def forward_realized_vol(r: pd.Series, horizon: int = 30, ann: int = ANN) -> pd.Series:
    """Realized vol over days t+1..t+horizon, indexed by t. Uses the future by design (target)."""
    return r.rolling(horizon).std().shift(-horizon) * np.sqrt(ann)


def vol_forecasts(r: pd.Series) -> pd.DataFrame:
    """Vol forecasts made at the close of t, indexed by t. Each uses data up to t only.

    naive: expanding standard deviation of all returns seen so far (the full sample
    available at t; a true full-sample number would use the future).
    """
    return pd.DataFrame({
        "ewma": ewma_vol(r),
        "trailing_30d": realized_vol(r, 30),
        "naive_expanding": r.expanding(min_periods=365).std() * np.sqrt(ANN),
    })


def qlike(realized: pd.Series, forecast: pd.Series) -> float:
    """Mean QLIKE loss on variances. Lower is better. Robust to noise in the realized proxy."""
    ratio = realized**2 / forecast**2
    return float((ratio - np.log(ratio) - 1).mean())


def vol_forecast_eval(r: pd.Series, start: str, end: str | None = None,
                      horizon: int = 30) -> pd.DataFrame:
    target = forward_realized_vol(r, horizon)
    fc = vol_forecasts(r)
    df = pd.concat([fc, target.rename("realized")], axis=1).loc[start:end].dropna()
    rows = []
    for col in fc.columns:
        rows.append({
            "forecast": col, "days": len(df),
            "corr": df[col].corr(df["realized"]),
            "qlike": qlike(df["realized"], df[col]),
            "mean_forecast": df[col].mean(), "mean_realized": df["realized"].mean(),
        })
    return pd.DataFrame(rows)


def forward_outcomes(close: pd.Series, horizon: int = 30) -> pd.DataFrame:
    """Forward return and forward max drawdown over t..t+horizon, indexed by t.

    Drawdown is measured from the running high that starts at close t.
    """
    c = close.to_numpy()
    n = len(c)
    fwd_ret = np.full(n, np.nan)
    fwd_dd = np.full(n, np.nan)
    for i in range(n - horizon):
        w = c[i:i + horizon + 1]
        fwd_ret[i] = w[-1] / w[0] - 1
        fwd_dd[i] = (w / np.maximum.accumulate(w) - 1).min()
    return pd.DataFrame({"fwd_ret": fwd_ret, "fwd_dd": fwd_dd}, index=close.index)


def _boot_mean_ci(x: np.ndarray, rng, n_boot: int, ci: float) -> tuple[float, float]:
    if len(x) < 2:
        return np.nan, np.nan
    means = rng.choice(x, size=(n_boot, len(x)), replace=True).mean(axis=1)
    a = (1 - ci) / 2
    return float(np.quantile(means, a)), float(np.quantile(means, 1 - a))


def score_information(score: pd.Series, close: pd.Series, start: str, end: str | None = None,
                      horizon: int = 30, n_boot: int = 5000, ci: float = 0.90,
                      seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Bucket the score into quintiles and summarize non-overlapping forward windows.

    `end` is the last date whose forward window must also finish by `end`.
    Returns (per-quintile table, Q5 minus Q1 differences with bootstrap CIs).
    Quintile breakpoints use the whole evaluation sample. That is fine for a
    descriptive information test but would be lookahead in a trading rule.
    """
    rng = np.random.default_rng(seed)
    fwd = forward_outcomes(close.loc[:end] if end else close, horizon)
    df = pd.concat([score.rename("score"), fwd], axis=1).loc[start:end].dropna()
    df = df.iloc[::horizon]  # non-overlapping windows
    df["q"] = pd.qcut(df["score"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    df["dd20"] = (df["fwd_dd"] <= -0.20).astype(float)

    rows = []
    for q, g in df.groupby("q"):
        lo_r, hi_r = _boot_mean_ci(g["fwd_ret"].to_numpy(), rng, n_boot, ci)
        lo_d, hi_d = _boot_mean_ci(g["fwd_dd"].to_numpy(), rng, n_boot, ci)
        rows.append({
            "quintile": q, "windows": len(g),
            "score_min": g["score"].min(), "score_max": g["score"].max(),
            "mean_fwd_ret": g["fwd_ret"].mean(), "ret_ci_lo": lo_r, "ret_ci_hi": hi_r,
            "mean_fwd_dd": g["fwd_dd"].mean(), "dd_ci_lo": lo_d, "dd_ci_hi": hi_d,
            "share_dd20": g["dd20"].mean(),
        })
    table = pd.DataFrame(rows).set_index("quintile")

    q1, q5 = df[df["q"] == 1], df[df["q"] == 5]
    diffs = []
    a = (1 - ci) / 2
    for col in ["fwd_ret", "fwd_dd", "dd20"]:
        x1, x5 = q1[col].to_numpy(), q5[col].to_numpy()
        b1 = rng.choice(x1, size=(n_boot, len(x1))).mean(axis=1)
        b5 = rng.choice(x5, size=(n_boot, len(x5))).mean(axis=1)
        d = b5 - b1
        diffs.append({
            "metric": f"Q5 minus Q1: {col}", "estimate": x5.mean() - x1.mean(),
            "ci_lo": float(np.quantile(d, a)), "ci_hi": float(np.quantile(d, 1 - a)),
            "p_value": np.nan,
        })
    for col in ["fwd_ret", "fwd_dd"]:
        rho, p = stats.spearmanr(df["score"], df[col])
        diffs.append({"metric": f"Spearman score vs {col}", "estimate": rho,
                      "ci_lo": np.nan, "ci_hi": np.nan, "p_value": p})
    return table, pd.DataFrame(diffs).set_index("metric")
