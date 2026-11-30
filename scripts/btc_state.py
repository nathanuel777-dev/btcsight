"""Print and save the full current BTC state: risk, regime, cycle, participants, scenarios, evidence.

Run from the repo root:
    python scripts/btc_state.py            # cached data
    python scripts/btc_state.py --refresh  # re-download prices and on-chain data first
Writes outputs/STATE.md. This is a description of now plus ranges, not a forecast.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from btc import engine  # noqa: E402
from btc.report import md_table  # noqa: E402

OUT = ROOT / "outputs"


def main(refresh: bool) -> None:
    OUT.mkdir(exist_ok=True)
    s = engine.snapshot(refresh=refresh)
    rk = s["risk"]
    risk_tbl = pd.DataFrame([
        ("Risk score (0-100)", f"{rk['risk_score']:.0f}"),
        ("Trend vs 200d MA", f"{rk['trend']} (MA {rk['ma200']:,.0f})"),
        ("30d realized vol", f"{rk['vol_30d']:.0%}"),
        ("EWMA vol", f"{rk['vol_ewma']:.0%}"),
        ("Vol percentile, 2y", f"{rk['vol_pct_2y']:.0%}"),
        ("1-day VaR 95%, last 365d (price fall)", f"{rk['var95_1d_hist_365']:.1%}"),
        ("1-day CVaR 95%, last 365d (price fall)", f"{rk['cvar95_1d_hist_365']:.1%}"),
        ("1-day VaR 99%, last 365d (price fall)", f"{rk['var99_1d_hist_365']:.1%}"),
        ("1-day Cornish-Fisher VaR 99%, last 365d (price fall)",
         f"{rk['var99_1d_cf_365']:.1%} ({rk['var99_breaches_365']} days worse)"),
        ("Vol-target weight at 40%", f"{rk['vol_target_weight_40']:.0%}"),
    ], columns=["measure", "value"]).set_index("measure")
    ret_tbl = pd.DataFrame({"return": {k: f"{v:+.1%}" for k, v in s["returns"].items()}}).T

    lines = ["# BTC state", "", *[f"- {x}" for x in engine.headline(s)], "",
             "## Price and risk", "", md_table(ret_tbl), "", md_table(risk_tbl), "",
             "VaR caveat: Phase 1 found no VaR method calibrated at both 95% and 99%. Treat these as "
             "rough sizes, not guarantees.", ""]

    p = s["participants"]
    lines += ["## Participants", ""]
    if "error" in p:
        lines += [f"On-chain data unavailable: {p['error']}", ""]
    else:
        for g in ["miners", "exchanges", "holders", "network", "supply"]:
            vals = ", ".join(f"{k} {v:,.4g}" if isinstance(v, float) else f"{k} {v}" for k, v in p[g].items())
            lines.append(f"- **{g}**: {vals}")
        lines += ["", f"- Composite P0: {p['composite_P0']:.2f}. Phase 6 found it carries no information at the "
                      "pre-registered bar.", ""]
    lines += ["- ETF buyers: " + ("no data (add data/etf_flows.csv)" if s["etf_flows"] is None else
                                  f"{s['etf_flows']}"),
              "- Leveraged traders: not covered (exchange APIs unreachable).", ""]

    sc = s["scenarios"]
    sc_tbl = pd.DataFrame(sc["by_name"]).T[["p5_price", "p50_price", "p95_price", "prob_dd_30",
                                             "prob_dd_50", "prob_dd_70"]]
    lines += ["## 12-month scenario ranges (not a forecast)", "",
              f"Vol anchor {sc['vol_anchor']:.0%}. Assumptions in btc/scenarios.py and outputs/SCENARIOS.md.", "",
              md_table(sc_tbl, ".2f"), ""]

    ev = s["evidence"]
    lines += ["## What the tests say", "",
              f"- Strategies: {ev.get('strategies', 'not run')}",
              f"- Calibrated VaR methods: {ev.get('var_calibrated', 'not run') or 'none'}",
              f"- Risk score informative: {ev.get('risk_score_informative', 'not run')}",
              f"- Participant signals: {ev.get('participants', 'not run')}", ""]
    (OUT / "STATE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(engine.headline(s)))
    print("wrote outputs/STATE.md")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download data first")
    main(ap.parse_args().refresh)
