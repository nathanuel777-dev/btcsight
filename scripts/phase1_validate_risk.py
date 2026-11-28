"""Phase 1: validate the risk module out of sample (docs/BACKTEST_SPEC.md section 8).

Run from the repo root:
    python scripts/phase1_validate_risk.py
Evaluation runs 2015-09-17 to the day before the holdout. The holdout is not touched.
Writes outputs/validation_report.md and CSVs.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from btc import data, risk, validation  # noqa: E402
from btc.report import md_table  # noqa: E402

OUT = ROOT / "outputs"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    close = data.load_btc()["Close"]
    start, end = data.EVAL_START, data.eval_end(close.index)
    ins = close.loc[:end]  # holdout removed before any computation
    r = risk.log_returns(ins)

    var_bt = validation.var_backtest(r, start, end)
    vol = validation.vol_forecast_eval(r, start, end)
    score = risk.risk_score(ins, r)
    quint, diffs = validation.score_information(score, ins, start, end)

    var_bt.to_csv(OUT / "var_backtest.csv", index=False)
    vol.to_csv(OUT / "vol_forecast.csv", index=False)
    quint.to_csv(OUT / "score_quintiles.csv")
    diffs.to_csv(OUT / "score_information.csv")

    # Verdicts
    var_lines = []
    for m in validation.VAR_METHODS:
        sub = var_bt[var_bt["method"] == m]
        ok = sub["adequate"].all()
        parts = ", ".join(
            f"{lvl:.0%}: {int(e)} hits vs {x:.0f} expected" for lvl, e, x in
            zip(sub["level"], sub["exceedances"], sub["expected"]))
        fails = [f"{lvl:.0%} {test}" for lvl, pu, pi in
                 zip(sub["level"], sub["kupiec_p"], sub["christoffersen_p"])
                 for test, pv in (("coverage (Kupiec)", pu), ("independence (Christoffersen)", pi))
                 if pv <= 0.05]
        why = f" Fails: {', '.join(fails)}." if fails else ""
        var_lines.append(f"- **{m}**: {'calibrated' if ok else 'not calibrated'}. {parts}.{why}")
    calibrated = [m for m in validation.VAR_METHODS
                  if var_bt[var_bt["method"] == m]["adequate"].all()]

    best_q = vol.loc[vol["qlike"].idxmin(), "forecast"]
    d_ret = diffs.loc["Q5 minus Q1: fwd_ret"]
    d_dd = diffs.loc["Q5 minus Q1: fwd_dd"]
    d_20 = diffs.loc["Q5 minus Q1: dd20"]
    worse_dd = d_dd["ci_hi"] < 0
    worse_ret = d_ret["ci_hi"] < 0
    worse_20 = d_20["ci_lo"] > 0
    if worse_dd or worse_ret or worse_20:
        score_verdict = ("Some information: the top quintile precedes worse outcomes on at least one "
                         "measure with a 90% CI that excludes zero.")
    else:
        score_verdict = ("No evidence of information: no Q5 minus Q1 difference has a 90% CI that "
                         "excludes zero in the direction of higher score, worse outcome.")

    lines = [
        "# Phase 1: risk module validation",
        "",
        f"Sample: {start.date()} to {end.date()} (holdout from {data.holdout_start(close.index).date()} excluded).",
        "Every forecast uses data up to the prior close only.",
        "",
        "## Verdict",
        "",
        f"- Calibrated VaR methods (Kupiec and Christoffersen p > 0.05 at 95% and 99%): "
        f"{', '.join(calibrated) if calibrated else 'none'}.",
        f"- Best volatility forecast by QLIKE: {best_q}.",
        f"- Risk score: {score_verdict}",
        "",
        "## 1. VaR backtest (next-day log return)",
        "",
        *var_lines,
        "",
        md_table(var_bt),
        "",
        "## 2. Volatility forecast vs realized vol over the next 30 days",
        "",
        "Lower QLIKE is better. naive_expanding is the std of all returns seen so far "
        "(a literal full-sample forecast would use the future, so it is replaced with the expanding version).",
        "",
        md_table(vol),
        "",
        f"Best correlation with realized vol: {vol.loc[vol['corr'].idxmax(), 'forecast']}. "
        "If QLIKE and correlation disagree, the low-QLIKE forecast is winning on level (it rarely "
        "under-forecasts, which QLIKE punishes), not on tracking changes in vol.",
        "",
        "## 3. Risk score information (non-overlapping 30-day windows)",
        "",
        "Quintile 5 is the highest (riskiest) score. CIs are 90% iid bootstrap over non-overlapping "
        "windows (5000 resamples). Quintile breakpoints use the whole sample, so this is descriptive.",
        "",
        md_table(quint),
        "",
        md_table(diffs),
        "",
        "Reading the table: if higher scores precede worse outcomes, Q5 minus Q1 fwd_ret and fwd_dd "
        "are negative and dd20 is positive, with CIs that exclude zero.",
        "",
        "## Limits",
        "",
        f"- About {int(quint['windows'].sum())} non-overlapping windows. Wide CIs are expected.",
        "- The score's trend and drawdown parts are slow, so neighboring windows are still correlated. "
        "The iid bootstrap on non-overlapping windows may understate uncertainty.",
        "- One asset, daily data, three halving cycles.",
    ]
    (OUT / "validation_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines[:12]))
    print("wrote outputs/validation_report.md")


if __name__ == "__main__":
    main()
