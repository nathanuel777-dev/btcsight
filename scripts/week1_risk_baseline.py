"""Week 1: Bitcoin risk baseline.

Run from the repo root:
    python scripts/week1_risk_baseline.py            # uses cached data if present
    python scripts/week1_risk_baseline.py --refresh  # re-download prices

Prints a risk summary, halving-cycle stats, and today's regime. Saves charts and CSVs to outputs/.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from btc import cycles, data, risk  # noqa: E402

OUT = ROOT / "outputs"


def save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=130)
    plt.close(fig)
    print(f"saved outputs/{name}")


def main(refresh: bool) -> None:
    OUT.mkdir(exist_ok=True)
    close = data.load_btc(refresh=refresh)["Close"]
    r = risk.log_returns(close)
    print(f"BTC data: {close.index[0].date()} to {close.index[-1].date()} ({len(close)} days)\n")

    # 1. Risk summary
    summ = risk.summary(close)
    summ.to_csv(OUT / "summary.csv", header=["value"])
    print("RISK SUMMARY")
    print(summ.round(4).to_string(), "\n")

    # 2. Halving cycles
    cs = cycles.cycle_stats(close)
    cs.to_csv(OUT / "cycle_stats.csv")
    print("HALVING CYCLES")
    print(cs.round(2).to_string(), "\n")
    pos = cycles.current_position(close)
    print("CURRENT CYCLE POSITION")
    print(pos, "\n")

    # 3. Today's regime and risk score
    reg = risk.regime(close, r).dropna()
    score = risk.risk_score(close, r)
    last = reg.iloc[-1]
    print("TODAY")
    print(f"  trend: {last['trend']} | vol regime: {last['vol']} | vol percentile: {last['vol_pct']:.0%}")
    print(f"  risk score: {score.iloc[-1]:.0f} / 100")
    print(f"  drawdown from ATH: {risk.drawdown(close).iloc[-1]:.1%}")
    print(f"  vol-target weight (40% target): {risk.vol_target_weight(r).iloc[-1]:.0%}\n")

    # Chart 1: price and drawdown
    fig, ax = plt.subplots(2, 1, figsize=(11, 7), sharex=True, height_ratios=[3, 1])
    ax[0].semilogy(close, lw=1)
    ax[0].plot(close.rolling(200).mean(), lw=1, label="200d MA")
    for h in data.HALVINGS:
        ax[0].axvline(h, color="gray", ls="--", lw=0.8)
    ax[0].set_title("BTC-USD (log scale), halvings dashed")
    ax[0].legend()
    ax[1].fill_between(close.index, risk.drawdown(close) * 100, 0, color="tab:red", alpha=0.5)
    ax[1].set_ylabel("Drawdown %")
    save(fig, "01_price_drawdown.png")

    # Chart 2: volatility
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(risk.realized_vol(r) * 100, lw=1, label="30d realized")
    ax.plot(risk.ewma_vol(r) * 100, lw=1, label="EWMA 0.94")
    ax.set_title("Annualized volatility (%)")
    ax.legend()
    save(fig, "02_volatility.png")

    # Chart 3: cycles
    paths = cycles.cycle_paths(close)
    fig, ax = plt.subplots(figsize=(11, 5))
    for col in paths.columns:
        ax.semilogy(paths[col].dropna(), label=f"{col} halving")
    ax.set_xlabel("Days since halving")
    ax.set_ylabel("Price / price at halving")
    ax.set_title("Halving cycles, rebased to 1.0")
    ax.legend()
    save(fig, "03_cycles.png")

    # Chart 4: correlation with macro (skipped if macro download fails)
    try:
        macro = data.load_macro(refresh=refresh)
        mret = macro.apply(lambda s: risk.log_returns(s.dropna()))
        fig, ax = plt.subplots(figsize=(11, 4))
        for name in ["NASDAQ", "GOLD"]:
            ax.plot(risk.rolling_corr(r, mret[name].dropna()), lw=1, label=f"BTC vs {name}")
        ax.axhline(0, color="gray", lw=0.8)
        ax.set_title("Rolling 90d correlation (daily returns)")
        ax.legend()
        save(fig, "04_macro_correlation.png")
    except Exception as exc:  # network or ticker issues should not kill the run
        print(f"macro chart skipped: {exc}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download price data")
    main(ap.parse_args().refresh)
