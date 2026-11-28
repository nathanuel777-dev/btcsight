"""Phase 4: 12-month scenario ranges (bear, base, bull) from a regime-conditioned block bootstrap.

Run from the repo root:
    python scripts/phase4_scenarios.py
Writes outputs/SCENARIOS.md, outputs/scenarios.csv, outputs/06_scenario_fan.png.
The output is a range of outcomes under stated assumptions, not a forecast.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from btc import data, risk  # noqa: E402
from btc import scenarios as sc  # noqa: E402
from btc.report import md_table  # noqa: E402

OUT = ROOT / "outputs"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    close = data.load_btc()["Close"]
    out = sc.run_scenarios(close)
    asof, s0 = out["asof"], out["s0"]
    reg = risk.regime(close, risk.log_returns(close)).iloc[-1]

    alt = sc.run_scenarios(close, vol_anchor="full_history", include_historical=False)

    def summary_table(res_set: dict, anchor: str) -> pd.DataFrame:
        rows = []
        for name, res in res_set["results"].items():
            cfg = sc.OVERLAYS.get(name, {})
            rows.append({"scenario": name, "vol_anchor": anchor if name in sc.OVERLAYS else "raw",
                         "annual_log_drift": cfg.get("annual_log_drift", out["hist_ann_log_drift"]),
                         "target_vol": res["target_vol"], **res["summary"]})
        return pd.DataFrame(rows).set_index("scenario")

    table = summary_table(out, out["vol_anchor"])
    alt_table = summary_table(alt, "full_history")
    pd.concat([table, alt_table]).to_csv(OUT / "scenarios.csv")

    # Fan chart: one panel per scenario, shared log y-axis.
    names = list(out["results"])
    dates = pd.date_range(asof, periods=sc.HORIZON + 1, freq="D")
    hist = close.loc[asof - pd.Timedelta(days=365):]
    fig, axes = plt.subplots(1, len(names), figsize=(4 * len(names), 4.5), sharey=True)
    for ax, name in zip(axes, names):
        f = sc.fan(out["results"][name]["prices"])
        ax.semilogy(hist, color="black", lw=1)
        ax.fill_between(dates, f["p5"], f["p95"], alpha=0.2, color="tab:blue", label="5-95%")
        ax.fill_between(dates, f["p25"], f["p75"], alpha=0.35, color="tab:blue", label="25-75%")
        ax.plot(dates, f["p50"], color="tab:blue", lw=1.2, label="median")
        ax.set_title(name)
        ax.tick_params(axis="x", labelrotation=45)
    axes[0].set_ylabel("BTC-USD (log)")
    axes[0].legend(loc="upper left", fontsize=8)
    fig.suptitle(f"12-month scenario ranges from {asof.date()} (not a forecast)")
    fig.tight_layout()
    fig.savefig(OUT / "06_scenario_fan.png", dpi=130)
    plt.close(fig)

    def pretty(t: pd.DataFrame) -> pd.DataFrame:
        show = t.drop(columns=["vol_anchor"]).copy()
        for c in ["p5_price", "p50_price", "p95_price"]:
            show[c] = show[c].map(lambda v: f"{v:,.0f}")
        for c in [c for c in show.columns if c.startswith(("p5_r", "p50_r", "p95_r", "prob", "target"))]:
            show[c] = show[c].map(lambda v: f"{v:.1%}")
        return show

    show, alt_show = pretty(table), pretty(alt_table)
    assumptions = pd.DataFrame([
        {"scenario": n, "annual_log_drift": c["annual_log_drift"],
         "median_12m_move_implied": f"{np.exp(c['annual_log_drift']) - 1:+.0%}",
         "vol_mult": c["vol_mult"], "story": c["story"]}
        for n, c in sc.OVERLAYS.items()
    ]).set_index("scenario")

    lines = [
        "# Phase 4: 12-month scenario ranges",
        "",
        "**This is a range of outcomes under stated assumptions. It is not a forecast.** The "
        "drift in each overlay is chosen, not estimated. Change the assumptions and the numbers move "
        "one for one.",
        "",
        f"- As of: {asof.date()} close, BTC-USD {s0:,.0f}",
        f"- Current regime: trend {reg['trend']}, volatility {reg['vol']} "
        f"(30-day vol at the {reg['vol_pct']:.0%} percentile of the past two years)",
        f"- Paths: {sc.N_PATHS:,} per scenario, {sc.HORIZON} days, stationary block bootstrap, "
        f"mean block {sc.MEAN_BLOCK} days, seed 0",
        f"- Conditioning: the first block of each path starts on one of {out['pool_size']:,} past days "
        f"in the same '{out['regime']}' vol regime; later blocks come from all history "
        f"({close.index[0].date()} to {asof.date()}).",
        "- All overlays reuse the same bootstrap draws, so differences between them come only "
        "from the assumptions.",
        f"- Vol anchor: realized vol of the last {sc.ANCHOR_DAYS} days, {out['anchor_vol']:.0%} a year. "
        f"Full-history vol is {out['hist_vol']:.0%}, driven by 2017-2021; replaying it would inflate "
        "every range and drawdown probability. Both versions are shown below.",
        "",
        "## Results",
        "",
        "Drawdown probability: share of paths whose running drawdown from the 12-month high "
        "(starting at today's price) reaches the level at any point within 12 months.",
        "",
        md_table(show, ".2f"),
        "",
        "![scenario fan](06_scenario_fan.png)",
        "",
        "### Sensitivity: same overlays with full-history vol as the anchor",
        "",
        md_table(alt_show, ".2f"),
        "",
        "The gap between the two tables is the size of the vol assumption. Medians barely move, "
        "but for drawdown probabilities and tail prices the vol anchor matters more than the "
        "choice between base and bull.",
        "",
        "## Assumptions (config: OVERLAYS in btc/scenarios.py)",
        "",
        "Each overlay demeans the historical daily log returns, rescales them to target vol = "
        "vol_mult x anchor vol, and adds annual_log_drift / 365 per day.",
        "",
        md_table(assumptions, ".2f"),
        "",
        f"The 'historical (reference)' row keeps the raw historical drift ({out['hist_ann_log_drift']:.2f} "
        f"log per year, about {np.exp(out['hist_ann_log_drift']) - 1:+.0%}). It is shown to make one "
        "point: replaying BTC's past drift is itself a bullish assumption, because the early years "
        "of tiny market cap dominate that mean.",
        "",
        "## Limits",
        "",
        "- The vol anchor is the largest single assumption. Recent vol has been the lowest in BTC's "
        "history; if that regime ends, the full-history table is closer to the truth.",
        "- The regime filter is coarse. 'normal' covers about 80% of history, so conditioning on it "
        "changes little. A 30-day vol near the bottom of its 2-year range has historically tended "
        "to be followed by higher vol, and the bootstrap only partly captures that.",
        "- Block bootstrap keeps fat tails and volatility clustering inside a block, not across "
        "blocks. Regime shifts longer than about a month are under-represented.",
        "- Daily closes only. Intraday wicks would make drawdown probabilities higher.",
        "- Narratives (ETF flows, supply, macro liquidity) are labels on the drift numbers. They are "
        "not modelled from data.",
        "- Three halving cycles of history. Tail events larger than anything in 2014-2026 cannot "
        "appear in a bootstrap.",
    ]
    (OUT / "SCENARIOS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(table[["p5_price", "p50_price", "p95_price", "prob_dd_30", "prob_dd_50", "prob_dd_70"]]
          .round(3).to_string())
    print("wrote outputs/SCENARIOS.md")


if __name__ == "__main__":
    main()
