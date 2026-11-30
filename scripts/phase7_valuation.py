"""Phase 7: information test of the valuation readings, per docs/BACKTEST_SPEC.md section 11.

Run once from the repo root:
    python scripts/phase7_valuation.py
Writes outputs/valuation_tests.csv, outputs/valuation_subperiods.csv and outputs/VALUATION.md.
Refuses to run again once outputs/valuation_tests.csv exists: section 11 allows one run.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from btc import bitview, data, onchain, validation, valuation  # noqa: E402
from btc import participants as pt  # noqa: E402
from btc.report import md_table  # noqa: E402

OUT = ROOT / "outputs"
HORIZONS = (30, 90)
N_TESTS = 18  # 14 section-10 tests plus 4 here, fixed in spec section 11
SIGNALS = {"V1": ("mvrv_z", "MVRV Z-score"), "V2": ("price_cvdd", "price / CVDD")}
CVDD_CHOSEN = pd.Timestamp("2019-04-09")
SAMPLE_END = pd.Timestamp("2025-10-24")


def verdict(ci_hi: float, rho: float, p: float, n_tests: int = N_TESTS) -> str:
    """Section 10 rules: CI of Q5 minus Q1 below zero, and negative Spearman with Bonferroni p < 0.05."""
    ci_ok = ci_hi < 0
    rank_ok = rho < 0 and min(1.0, p * n_tests) < 0.05
    if ci_ok and rank_ok:
        return "INFORMATIVE"
    if ci_ok or rank_ok:
        return "WEAK"
    return "NONE"


def _row(sid: str, h: int, q: pd.DataFrame, diffs: pd.DataFrame, period: str) -> dict:
    d_ret, d_dd = diffs.loc["Q5 minus Q1: fwd_ret"], diffs.loc["Q5 minus Q1: fwd_dd"]
    sp = diffs.loc["Spearman score vs fwd_ret"]
    return {
        "signal": sid, "metric": SIGNALS[sid][1], "horizon": h, "period": period,
        "windows": int(q["windows"].sum()),
        "q1_fwd_ret": q.loc[1, "mean_fwd_ret"], "q5_fwd_ret": q.loc[5, "mean_fwd_ret"],
        "q5_minus_q1_ret": d_ret["estimate"], "ci_lo": d_ret["ci_lo"], "ci_hi": d_ret["ci_hi"],
        "q5_minus_q1_dd": d_dd["estimate"], "dd_ci_lo": d_dd["ci_lo"], "dd_ci_hi": d_dd["ci_hi"],
        "spearman": sp["estimate"], "p": sp["p_value"], "p_bonf": min(1.0, sp["p_value"] * N_TESTS),
    }


def main() -> int:
    if (OUT / "valuation_tests.csv").exists():
        print("outputs/valuation_tests.csv exists: section 11 allows one run. Not rerunning.")
        return 1
    raw = bitview.load_bitview()
    sig = pt.known(valuation.readings(raw)[[c for c, _ in SIGNALS.values()]])
    sig.columns = list(SIGNALS)
    close = data.load_btc()["Close"]
    start, end = data.EVAL_START, data.eval_end(close.index)
    if end != SAMPLE_END:
        raise RuntimeError(f"evaluation end {end.date()} differs from the registered {SAMPLE_END.date()}")
    sig_px = pt.align(sig, close.index)
    ins = close.loc[:end]

    rows, sub_rows = [], []
    for sid in SIGNALS:
        for h in HORIZONS:
            q, diffs = validation.score_information(sig_px[sid].loc[:end], ins, start, end, horizon=h)
            r = _row(sid, h, q, diffs, f"{start.date()} to {end.date()}")
            r["verdict"] = verdict(r["ci_hi"], r["spearman"], r["p"])
            rows.append(r)
            # descriptive split at the date the CVDD constant was chosen; no verdicts
            for a, b, label in ((start, CVDD_CHOSEN - pd.Timedelta(days=1), "before 2019-04-09"),
                                (CVDD_CHOSEN, end, "from 2019-04-09")):
                q2, d2 = validation.score_information(sig_px[sid].loc[:b], close.loc[:b], a, b, horizon=h)
                sub_rows.append(_row(sid, h, q2, d2, label))
    tests = pd.DataFrame(rows)
    subs = pd.DataFrame(sub_rows)

    h1 = pt.align(pt.signals(onchain.load_onchain())[["H1"]], close.index)
    corr = pd.concat([sig_px, h1], axis=1).loc[start:end].corr(method="spearman")

    inf = tests[tests.verdict == "INFORMATIVE"]
    weak = tests[tests.verdict == "WEAK"]
    headline = ("INFORMATIVE at the pre-registered bar: " + ", ".join(f"{r.signal} ({r.horizon}d)" for r in inf.itertuples()) + "."
                if len(inf) else
                "Neither reading clears the pre-registered bar (CI below zero and Bonferroni-adjusted Spearman p < 0.05).")
    if len(weak):
        headline += " WEAK: " + ", ".join(f"{r.signal} ({r.horizon}d)" for r in weak.itertuples()) + "."

    cols = ["signal", "metric", "horizon", "windows", "q1_fwd_ret", "q5_fwd_ret", "q5_minus_q1_ret",
            "ci_lo", "ci_hi", "spearman", "p_bonf"]
    lines = [
        "# Phase 7: valuation readings",
        "",
        f"Bitview data through {raw.index[-1].date()}. Tests use {start.date()} to {end.date()}, run once on "
        f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%d}. Pre-registered design: docs/BACKTEST_SPEC.md section 11 "
        "(committed before this run). The score is the raw reading, known one day after its date.",
        "",
        "## Verdict",
        "",
        headline,
        "",
        "A test that fails means no evidence of a link to forward returns at this bar, not proof that none exists.",
        "",
        "## Information tests (non-overlapping windows, 90% bootstrap CIs, Bonferroni x18)",
        "",
        "Q5 is the highest quintile (riskiest by hypothesis). An informative reading has Q5 minus Q1 forward "
        "return below zero with a CI that excludes zero.",
        "",
        md_table(tests[cols + ["verdict"]].set_index("signal"), ".3f"),
        "",
        "Forward max drawdown, Q5 minus Q1 (negative means deeper drawdowns after high readings):",
        "",
        md_table(tests[["signal", "horizon", "q5_minus_q1_dd", "dd_ci_lo", "dd_ci_hi"]].set_index("signal"), ".3f"),
        "",
        "## Rank correlation with H1 (MVRV, section 10), 2015-09-17 to 2025-10-24",
        "",
        md_table(corr, ".3f"),
        "",
        "## Before and after 2019-04-09 (descriptive, no verdicts)",
        "",
        "The CVDD constant was chosen on 2019-04-09 with the earlier history visible.",
        "",
        md_table(subs[["signal", "horizon", "period", "windows", "q5_minus_q1_ret", "ci_lo", "ci_hi",
                       "spearman", "p"]].set_index("signal"), ".3f"),
        "",
        "## Limits",
        "",
        "- The holdout was already used once, so it is not part of this test.",
        "- Bitview series are not point-in-time and methods can change.",
        "- Horizons of one year or more are not tested (about ten non-overlapping windows).",
        "- The three readings move together; MVRV itself failed in section 10 (H1).",
        "- No trading rule is built from V1 or V2.",
    ]
    # write only after everything is computed, so a crash leaves no partial run behind the lock
    subs.to_csv(OUT / "valuation_subperiods.csv", index=False)
    (OUT / "VALUATION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    tests.to_csv(OUT / "valuation_tests.csv", index=False)
    print(headline)
    print(tests[cols + ["verdict"]].round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
