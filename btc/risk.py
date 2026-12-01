"""Risk metrics for Bitcoin. All functions take plain pandas Series.

Conventions:
- Returns are log returns unless noted.
- Annualization uses 365 days because BTC trades every day.
- VaR and CVaR are reported as positive loss numbers (0.05 means a 5% loss).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

ANN = 365


def log_returns(close: pd.Series) -> pd.Series:
    return np.log(close / close.shift(1)).dropna()


def realized_vol(r: pd.Series, window: int = 30, ann: int = ANN) -> pd.Series:
    """Rolling annualized volatility."""
    return r.rolling(window).std() * np.sqrt(ann)


def ewma_vol(r: pd.Series, lam: float = 0.94, ann: int = ANN) -> pd.Series:
    """RiskMetrics EWMA volatility. Reacts faster to shocks than rolling vol."""
    var = r.pow(2).ewm(alpha=1 - lam, adjust=False).mean()
    return np.sqrt(var) * np.sqrt(ann)


def drawdown(close: pd.Series) -> pd.Series:
    """Drawdown from the running all-time high. Values are 0 or negative."""
    return close / close.cummax() - 1.0


def max_drawdown(close: pd.Series) -> float:
    return float(drawdown(close).min())


def var_historical(r: pd.Series, level: float = 0.95) -> float:
    return float(-np.quantile(r.dropna(), 1 - level))


def cvar_historical(r: pd.Series, level: float = 0.95) -> float:
    """Expected loss on days worse than the VaR threshold."""
    r = r.dropna()
    cutoff = np.quantile(r, 1 - level)
    tail = r[r <= cutoff]
    return float(-tail.mean())


def to_simple_loss(log_loss: float) -> float:
    """Turn a loss measured in log returns into the matching fall in price (0.0957 -> 0.0913)."""
    return float(1 - np.exp(-log_loss))


def exceedances(r: pd.Series, var_log: float) -> int:
    """Days whose log return was worse than -var_log. Missing days are ignored."""
    return int((r.dropna() < -var_log).sum())


def var_cornish_fisher(r: pd.Series, level: float = 0.95) -> float:
    """VaR adjusted for skew and excess kurtosis. Normal VaR understates BTC tails."""
    r = r.dropna()
    z = stats.norm.ppf(1 - level)
    s, k = stats.skew(r), stats.kurtosis(r)
    z_cf = z + (z**2 - 1) * s / 6 + (z**3 - 3 * z) * k / 24 - (2 * z**3 - 5 * z) * s**2 / 36
    return float(-(r.mean() + z_cf * r.std()))


def sharpe(r: pd.Series, rf: float = 0.0, ann: int = ANN) -> float:
    ex = r - rf / ann
    return float(ex.mean() / ex.std() * np.sqrt(ann))


def sortino(r: pd.Series, rf: float = 0.0, ann: int = ANN) -> float:
    ex = r - rf / ann
    downside = ex[ex < 0].std()
    return float(ex.mean() / downside * np.sqrt(ann))


def cagr(close: pd.Series) -> float:
    years = (close.index[-1] - close.index[0]).days / 365.25
    return float((close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1)


def rolling_corr(btc_r: pd.Series, other_r: pd.Series, window: int = 90) -> pd.Series:
    """Rolling correlation of BTC with another asset. Aligns on shared dates only."""
    df = pd.concat([btc_r, other_r], axis=1, join="inner").dropna()
    return df.iloc[:, 0].rolling(window).corr(df.iloc[:, 1])


def regime(close: pd.Series, r: pd.Series, ma: int = 200, vol_window: int = 30,
           vol_lookback: int = 730, hi: float = 0.8) -> pd.DataFrame:
    """Label each day by trend and volatility.

    trend: 'up' if close is above its 200-day MA, else 'down'.
    vol:   'high' if 30-day vol is above the 80th percentile of the past 2 years.
    The percentile uses only past data, so there is no lookahead.
    """
    vol = realized_vol(r, vol_window)
    pct = vol.rolling(vol_lookback, min_periods=180).apply(
        lambda x: (x[:-1] < x[-1]).mean(), raw=True
    )
    out = pd.DataFrame(index=close.index)
    out["close"] = close
    out["ma"] = close.rolling(ma).mean()
    out["trend"] = np.where(close > out["ma"], "up", "down")
    out["vol_pct"] = pct.reindex(close.index)
    out["vol"] = np.where(out["vol_pct"] > hi, "high", "normal")
    out.loc[out["ma"].isna(), "trend"] = np.nan
    out.loc[out["vol_pct"].isna(), "vol"] = np.nan
    return out


def risk_parts(close: pd.Series, r: pd.Series) -> pd.DataFrame:
    """The three 0-to-1 parts of the risk score: vol percentile, drawdown depth, trend break."""
    reg = regime(close, r)
    dd = (-drawdown(close)).clip(upper=0.6) / 0.6
    trend = (reg["trend"] == "down").astype(float)
    parts = pd.concat([reg["vol_pct"], dd, trend], axis=1)
    parts.columns = ["vol_pct", "dd", "trend"]
    return parts.dropna()


def risk_score(close: pd.Series, r: pd.Series) -> pd.Series:
    """Composite 0 to 100 score. Higher means riskier right now.

    Equal-weight average of three parts, each scaled 0 to 1:
    1. Vol percentile vs the past 2 years (past data only).
    2. Current drawdown depth, capped at 60% (0 at the high, 1 at -60%).
    3. Trend break: 1 if below the 200-day MA, else 0.
    This is a transparent heuristic, not a forecast. Backtest it before trusting it.
    """
    return (risk_parts(close, r).mean(axis=1) * 100).rename("risk_score")


def vol_target_weight(r: pd.Series, target_vol: float = 0.40, cap: float = 1.0) -> pd.Series:
    """Position size as a fraction of capital so that expected vol is near target.

    Uses EWMA vol shifted by one day, so today's weight only sees yesterday's data.
    """
    sigma = ewma_vol(r).shift(1)
    return (target_vol / sigma).clip(upper=cap)


def summary(close: pd.Series) -> pd.Series:
    """One-table risk summary for a price series."""
    r = log_returns(close)
    return pd.Series({
        "CAGR": cagr(close),
        "Ann vol": r.std() * np.sqrt(ANN),
        "Sharpe": sharpe(r),
        "Sortino": sortino(r),
        "Max drawdown": max_drawdown(close),
        "VaR 95% (1d)": var_historical(r, 0.95),
        "CVaR 95% (1d)": cvar_historical(r, 0.95),
        "VaR 99% (1d)": var_historical(r, 0.99),
        "CF VaR 99% (1d)": var_cornish_fisher(r, 0.99),
        "Skew": float(stats.skew(r)),
        "Excess kurtosis": float(stats.kurtosis(r)),
    })
