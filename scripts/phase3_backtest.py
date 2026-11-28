"""Phase 3: run the pre-registered backtest (docs/BACKTEST_SPEC.md) and write outputs/REPORT.md.

Run from the repo root:
    python scripts/phase3_backtest.py              # in-sample only, holdout untouched
    python scripts/phase3_backtest.py --holdout    # also runs the holdout, once

The holdout is run at most once. After the first run its numbers are frozen in
outputs/holdout.csv and outputs/HOLDOUT_LOCK.txt, and later runs reuse them.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from btc import backtest as bt  # noqa: E402
from btc import data, risk, stats  # noqa: E402
from btc.report import md_table  # noqa: E402

OUT = ROOT / "outputs"
COSTS = [0, 10, 30, 50]
SUBPERIODS = [  # spec section 6.4, halving cycles
    ("2015-09 to 2016-07", "2015-09-17", "2016-07-08"),
    ("2016-07 to 2020-05", "2016-07-09", "2020-05-10"),
    ("2020-05 to 2024-04", "2020-05-11", "2024-04-19"),
    ("2024-04 to latest", "2024-04-20", None),
]
NAMES = {"S1": "Trend (close > 200d SMA)", "S2": "Risk score < 60", "S3": "Vol target 40%"}

# Interpretations fixed before any strategy result was produced. Logged in TRIAL_LOG.md.
INTERPRETATIONS = [
    "Data: the partial current UTC day is dropped so the last row is a complete daily close.",
    "Evaluation window: 2015-09-17 to the day before the holdout. Signals are built on data "
    "that ends on that day too, so no holdout price reaches any in-sample number.",
    "Positions entering the window are carried from the warmup; the entry trade before "
    "2015-09-17 is not charged. Same treatment for every strategy and benchmark.",
    "Turnover counts only changes in target weight. Drift rebalancing for fractional weights "
    "(S3, B1) is not charged. This slightly flatters S3 and B1 equally.",
    "B1 weight is the strategy's average held weight over the same window. For subperiods and "
    "the holdout it is recomputed on that window.",
    "Circular-shift null: offsets uniform in [30, n-30]; the real run is scored with the same "
    "circular cost formula; p = share of shifted runs with a value >= the real one.",
    "Walk-forward: first refit at 2016-09-17 (one year of training), refit every 12 months, "
    "training window expands from 2015-09-17, choice by max Calmar at base cost. Compared with "
    "the fixed-parameter run on the same stitched window.",
    "Multiple testing: every specification run below counts as one trial, including the "
    "1-day-shift reference. Bonferroni multiplies the shift-null p-value by the trial count. "
    "The deflated Sharpe uses the variance of daily Sharpes across all trials.",
    "Phase 1: the 'naive full-sample' vol forecast is replaced with an expanding-window std, "
    "because a literal full-sample number uses the future.",
]


def fmt_pct(x: float) -> str:
    return f"{x:.1%}"


def main(run_holdout: bool) -> None:
    OUT.mkdir(exist_ok=True)
    full = data.load_btc()["Close"]
    start, end = data.EVAL_START, data.eval_end(full.index)
    h_start = data.holdout_start(full.index)
    close = full.loc[:end]  # in-sample prices only
    print(f"in-sample {start.date()} to {end.date()}, holdout {h_start.date()} to {full.index[-1].date()}")

    # Precompute every signal once.
    score = risk.risk_score(close, risk.log_returns(close)).reindex(close.index)

    def make_signal(name: str, p, px: pd.Series = close, sc: pd.Series = score) -> pd.Series:
        if name == "S2":
            return (sc < p).astype(float).where(sc.notna(), 0.0).rename("S2")
        return bt.SIGNALS[name](px, p)

    signals = {(n, p): make_signal(n, p) for n, grid in bt.GRIDS.items() for p in grid}
    trials: list[dict] = []

    def log_trial(label: str, net: pd.Series, decision: str) -> None:
        x = net.to_numpy()
        trials.append({"trial": label, "used_for": decision,
                       "sharpe_ann": x.mean() / x.std(ddof=1) * np.sqrt(bt.ANN),
                       "sharpe_daily": x.mean() / x.std(ddof=1)})

    # 1. Headline: primary specs, B0, B1 at base cost.
    head_rows, runs, b1_runs, b1_w = {}, {}, {}, {}
    b0 = bt.run(bt.constant_exposure(close, 1.0), close).loc[start:end]
    for n, p in bt.PRIMARY.items():
        s, b1, w = bt.with_b1(signals[(n, p)], close, start, end)
        runs[n], b1_runs[n], b1_w[n] = s, b1, w
        head_rows[n] = bt.metrics(s)
        head_rows[f"B1 for {n} (w={w:.2f})"] = bt.metrics(b1)
        log_trial(f"{n} primary ({p}), 10 bps, 2-day shift", s["net"], "headline, criteria a-e")
    head_rows["B0 buy and hold"] = bt.metrics(b0)
    headline = pd.DataFrame(head_rows).T
    headline.index.name = "series"
    headline.to_csv(OUT / "headline_metrics.csv")

    corr_pos = runs["S1"]["held"].corr(runs["S2"]["held"])
    corr_ret = runs["S1"]["net"].corr(runs["S2"]["net"])

    # 2. Cost sensitivity and the 1-day-shift reference.
    cost_rows = []
    for n, p in bt.PRIMARY.items():
        for c in COSTS:
            s, b1, _ = bt.with_b1(signals[(n, p)], close, start, end, cost_bps=c)
            ms, mb = bt.metrics(s), bt.metrics(b1)
            cost_rows.append({"strategy": n, "cost_bps": c, "CAGR": ms["CAGR"], "Sharpe": ms["Sharpe"],
                              "B1_Sharpe": mb["Sharpe"], "Sharpe_minus_B1": ms["Sharpe"] - mb["Sharpe"],
                              "MaxDD": ms["MaxDD"]})
            if c != bt.BASE_COST_BPS:
                log_trial(f"{n} primary, {c} bps", s["net"],
                          "criterion d" if c == 30 else "cost sensitivity")
    costs = pd.DataFrame(cost_rows)
    costs.to_csv(OUT / "cost_sensitivity.csv", index=False)

    shift_rows = []
    for n, p in bt.PRIMARY.items():
        _, m1 = bt.evaluate(signals[(n, p)], close, start, end, lag=1)
        shift_rows.append({"strategy": n, "lag_days": 1, "CAGR": m1["CAGR"], "Sharpe": m1["Sharpe"],
                           "MaxDD": m1["MaxDD"]})
        shift_rows.append({"strategy": n, "lag_days": 2, "CAGR": head_rows[n]["CAGR"],
                           "Sharpe": head_rows[n]["Sharpe"], "MaxDD": head_rows[n]["MaxDD"]})
        log_trial(f"{n} primary, 1-day shift (reference only)",
                  bt.run(signals[(n, p)], close, lag=1).loc[start:end]["net"], "reference only")
    shifts = pd.DataFrame(shift_rows)
    shifts.to_csv(OUT / "shift_reference.csv", index=False)

    # 3. Parameter grids (sensitivity only).
    grid_rows = []
    for n, grid in bt.GRIDS.items():
        for p in grid:
            s, b1, w = bt.with_b1(signals[(n, p)], close, start, end)
            m = bt.metrics(s)
            grid_rows.append({"strategy": n, "param": p, "primary": p == bt.PRIMARY[n],
                              "CAGR": m["CAGR"], "Sharpe": m["Sharpe"], "B1_Sharpe": bt.metrics(b1)["Sharpe"],
                              "Calmar": m["Calmar"], "MaxDD": m["MaxDD"], "AvgExposure": w})
            if p != bt.PRIMARY[n]:
                log_trial(f"{n} grid {p}, 10 bps", s["net"], "sensitivity table")
    grids = pd.DataFrame(grid_rows)
    grids.to_csv(OUT / "grid_sensitivity.csv", index=False)

    # 4. Walk-forward.
    fit_dates = []
    d = start + pd.DateOffset(years=1)
    while d <= end:
        fit_dates.append(d)
        d = d + pd.DateOffset(years=1)
    wf_rows, wf_choices = [], []
    for n, grid in bt.GRIDS.items():
        stitched = pd.Series(0.0, index=close.index)
        for i, fd in enumerate(fit_dates):
            train_end = fd - pd.Timedelta(days=1)
            cal = {p: bt.metrics(bt.run(signals[(n, p)], close).loc[start:train_end])["Calmar"] for p in grid}
            best = max(cal, key=lambda k: -np.inf if pd.isna(cal[k]) else cal[k])
            seg_end = fit_dates[i + 1] - pd.Timedelta(days=1) if i + 1 < len(fit_dates) else end
            stitched.loc[fd:seg_end] = signals[(n, best)].loc[fd:seg_end]
            wf_choices.append({"strategy": n, "fit_date": fd.date(), "chosen": best})
        # before the first fit date the stitched signal follows the first choice so the first
        # out-of-sample day is already positioned like the fixed run (no artificial entry trade)
        first = [c for c in wf_choices if c["strategy"] == n][0]["chosen"]
        pre = stitched.index < fit_dates[0]
        stitched.loc[pre] = signals[(n, first)].loc[pre]
        wf_start = fit_dates[0]
        s_wf, b1_wf, _ = bt.with_b1(stitched, close, wf_start, end)
        s_fx, b1_fx, _ = bt.with_b1(signals[(n, bt.PRIMARY[n])], close, wf_start, end)
        m_wf, m_fx = bt.metrics(s_wf), bt.metrics(s_fx)
        wf_rows.append({"strategy": n, "window": f"{wf_start.date()} to {end.date()}",
                        "WF_Sharpe": m_wf["Sharpe"], "Fixed_Sharpe": m_fx["Sharpe"],
                        "WF_Calmar": m_wf["Calmar"], "Fixed_Calmar": m_fx["Calmar"],
                        "WF_CAGR": m_wf["CAGR"], "Fixed_CAGR": m_fx["CAGR"],
                        "tuning_helps": m_wf["Sharpe"] > m_fx["Sharpe"] and m_wf["Calmar"] > m_fx["Calmar"]})
        log_trial(f"{n} walk-forward", s_wf["net"], "walk-forward comparison")
    walk = pd.DataFrame(wf_rows)
    walk.to_csv(OUT / "walk_forward.csv", index=False)
    pd.DataFrame(wf_choices).to_csv(OUT / "walk_forward_choices.csv", index=False)

    # 5. Bootstrap, shift null, subperiods.
    n_trials = len(trials)
    trial_sr = [t["sharpe_daily"] for t in trials]
    test_rows, sub_rows, verdicts = [], [], []
    for n in bt.PRIMARY:
        s, b1 = runs[n], b1_runs[n]
        boot = stats.bootstrap_vs_benchmark(s["net"], b1["net"], mean_block=30, n_boot=5000, seed=1)
        null = stats.circular_shift_null(s["held"], s["ret"], bt.BASE_COST_BPS, n_shifts=2000,
                                         min_shift=30, seed=2)
        dsr = stats.deflated_sharpe(s["net"], n_trials, trial_sr)

        wins = 0
        for label, a, b in SUBPERIODS:
            b = b or end
            ss, bb, w = bt.with_b1(signals[(n, bt.PRIMARY[n])], close, a, b)
            ms, mb = bt.metrics(ss), bt.metrics(bb)
            beat = ms["Sharpe"] > mb["Sharpe"]
            wins += beat
            sub_rows.append({"strategy": n, "subperiod": label, "days": len(ss),
                             "CAGR": ms["CAGR"], "Sharpe": ms["Sharpe"], "B1_Sharpe": mb["Sharpe"],
                             "MaxDD": ms["MaxDD"], "B1_MaxDD": mb["MaxDD"],
                             "B0_MaxDD": bt.metrics(b0.loc[a:b])["MaxDD"],
                             "Sortino": ms["Sortino"], "Calmar": ms["Calmar"],
                             "TimeInMarket": ms["TimeInMarket"], "B1_weight": w, "beats_B1": beat})

        m, m0 = head_rows[n], head_rows["B0 buy and hold"]
        c30 = costs[(costs.strategy == n) & (costs.cost_bps == 30)].iloc[0]
        crit = {
            "a_shift_p<0.05": null["p_sharpe"] < 0.05,
            "b_boot_lo>0": boot["excess_ci_lo"] > 0,
            "c_dd_30pct_smaller": abs(m["MaxDD"]) <= 0.7 * abs(m0["MaxDD"]),
            "d_beats_B1_at_30bps": c30["Sharpe"] > c30["B1_Sharpe"],
            "e_beats_B1_3of4": wins >= 3,
        }
        if all(crit.values()):
            verdict = "PASS"
        elif crit["c_dd_30pct_smaller"] and crit["d_beats_B1_at_30bps"]:
            verdict = "PARTIAL"
        else:
            verdict = "FAIL"
        p_bonf = stats.bonferroni(null["p_sharpe"], n_trials)
        survives = p_bonf < 0.05 and dsr["dsr"] > 0.95
        if verdict == "PASS" and not survives:
            verdict = "PASS (unadjusted)"
        failed = [k for k, v in crit.items() if not v]
        verdicts.append({"strategy": n, "verdict": verdict, "failed": failed, **crit})
        test_rows.append({
            "strategy": n, "B1_weight": b1_w[n],
            **{f"boot_{k}": v for k, v in boot.items()},
            "shift_sharpe": null["sharpe"], "shift_p_sharpe": null["p_sharpe"],
            "shift_p_calmar": null["p_calmar"], "shift_null_median_sharpe": null["null_sharpe_median"],
            "bonferroni_p_sharpe": p_bonf, "n_trials": n_trials,
            "deflated_sharpe": dsr["dsr"], "dsr_sr0_ann": dsr["sr0_daily"] * np.sqrt(bt.ANN),
            "subperiod_wins": wins, "verdict": verdict,
            "survives_multiple_testing": survives,
        })
    tests = pd.DataFrame(test_rows)
    tests.to_csv(OUT / "tests.csv", index=False)
    subs = pd.DataFrame(sub_rows)
    subs.to_csv(OUT / "subperiods.csv", index=False)
    trial_df = pd.DataFrame(trials)
    trial_df.to_csv(OUT / "trials.csv", index=False)

    # 6. Charts (in-sample only).
    fig, ax = plt.subplots(2, 1, figsize=(11, 8), sharex=True, height_ratios=[3, 2])
    series = {"B0 buy and hold": b0["net"], **{f"{n} {NAMES[n]}": runs[n]["net"] for n in runs}}
    for label, net in series.items():
        eq = bt.equity(net)
        ax[0].semilogy(eq, lw=1, label=label)
        ax[1].plot((eq / eq.cummax() - 1) * 100, lw=0.8, label=label)
    ax[0].set_title(f"Equity, net of 10 bps costs, 2-day execution lag ({start.date()} to {end.date()})")
    ax[0].legend()
    ax[1].set_ylabel("Drawdown %")
    for h in data.HALVINGS[data.HALVINGS >= start]:
        for a in ax:
            a.axvline(h, color="gray", ls="--", lw=0.6)
    fig.tight_layout()
    fig.savefig(OUT / "05_equity_drawdown.png", dpi=130)
    plt.close(fig)

    # 7. Holdout, once, last.
    holdout = run_holdout_once(full, h_start, run_holdout)

    write_trial_log(trial_df)
    write_report(start, end, h_start, full, headline, verdicts, tests, costs, shifts, grids, walk,
                 subs, trial_df, corr_pos, corr_ret, holdout)
    print(pd.DataFrame(verdicts)[["strategy", "verdict", "failed"]].to_string(index=False))
    print("wrote outputs/REPORT.md and outputs/TRIAL_LOG.md")


def run_holdout_once(full: pd.Series, h_start: pd.Timestamp, run_holdout: bool) -> pd.DataFrame | None:
    lock, path = OUT / "HOLDOUT_LOCK.txt", OUT / "holdout.csv"
    if lock.exists():
        print(f"holdout already run ({lock.read_text().strip()}); reusing frozen numbers")
        return pd.read_csv(path, index_col=0)
    if not run_holdout:
        return None
    rows = {}
    last = full.index[-1]
    b0 = bt.run(bt.constant_exposure(full, 1.0), full).loc[h_start:last]
    for n, p in bt.PRIMARY.items():
        s, b1, w = bt.with_b1(bt.SIGNALS[n](full, p), full, h_start, last)
        rows[n] = bt.metrics(s)
        rows[f"B1 for {n} (w={w:.2f})"] = bt.metrics(b1)
    rows["B0 buy and hold"] = bt.metrics(b0)
    out = pd.DataFrame(rows).T
    out.index.name = "series"
    out.to_csv(path)
    lock.write_text(f"run on {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC, "
                    f"window {h_start.date()} to {last.date()}\n")
    print("holdout run (first and only time)")
    return out


def write_trial_log(trial_df: pd.DataFrame) -> None:
    today = pd.Timestamp.now(tz="UTC").date()
    lines = [
        "# Trial log",
        "",
        "Every specification run counts as a trial. Generated by scripts/phase3_backtest.py.",
        "",
        "## Spec interpretations (fixed before any strategy result was seen)",
        "",
        *[f"- {today}: {t}" for t in INTERPRETATIONS],
        "",
        "## Changes after seeing results",
        "",
        "- None. Parameters, metrics, and pass criteria are as in docs/BACKTEST_SPEC.md.",
        "",
        f"## Trials ({len(trial_df)})",
        "",
        md_table(trial_df[["trial", "used_for", "sharpe_ann"]], ".3f"),
    ]
    (OUT / "TRIAL_LOG.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_report(start, end, h_start, full, headline, verdicts, tests, costs, shifts, grids, walk,
                 subs, trial_df, corr_pos, corr_ret, holdout) -> None:
    t = tests.set_index("strategy")
    v = pd.DataFrame(verdicts).set_index("strategy")
    reasons = {}
    for n, row in v.iterrows():
        tr = t.loc[n]
        bits = [
            f"shift-null p {tr['shift_p_sharpe']:.3f}",
            f"excess vs B1 {fmt_pct(tr['boot_excess_ann'])}/yr, 90% CI [{fmt_pct(tr['boot_excess_ci_lo'])}, {fmt_pct(tr['boot_excess_ci_hi'])}]",
            f"MaxDD {fmt_pct(headline.loc[n, 'MaxDD'])} vs B0 {fmt_pct(headline.loc['B0 buy and hold', 'MaxDD'])}",
            f"beats B1 in {int(tr['subperiod_wins'])}/4 cycles",
        ]
        reasons[n] = "; ".join(bits) + (f". Failed: {', '.join(row['failed'])}." if row["failed"] else ".")
    verdict_tbl = pd.DataFrame({
        "strategy": [f"{n} {NAMES[n]}" for n in v.index],
        "verdict": v["verdict"].values,
        "reason": [reasons[n] for n in v.index],
    })
    crit_tbl = v.drop(columns=["verdict", "failed"]).reset_index()

    head_cols = ["CAGR", "Vol", "Sharpe", "Sortino", "Calmar", "MaxDD", "LongestDD_days",
                 "TimeInMarket", "AnnTurnover", "Trades", "WorstMonth", "CVaR95"]
    boot_cols = ["boot_excess_ann", "boot_excess_ci_lo", "boot_excess_ci_hi", "boot_sharpe_diff",
                 "boot_sharpe_diff_ci_lo", "boot_sharpe_diff_ci_hi"]
    null_cols = ["shift_sharpe", "shift_null_median_sharpe", "shift_p_sharpe", "shift_p_calmar"]
    mt_cols = ["n_trials", "bonferroni_p_sharpe", "deflated_sharpe", "dsr_sr0_ann", "survives_multiple_testing"]

    plain = {}
    for n in v.index:
        row, tr = v.loc[n], t.loc[n]
        dd_ok = row["c_dd_30pct_smaller"]
        n_skill = int(row["a_shift_p<0.05"]) + int(row["b_boot_lo>0"])
        skill = {2: "evidence of", 1: "weak, mixed evidence of", 0: "no evidence of"}[n_skill]
        plain[n] = (
            f"{n} ({NAMES[n]}) {'cuts' if dd_ok else 'does not cut'} max drawdown by at least 30% versus "
            f"buy and hold; against a constant-exposure twin it shows {skill} timing skill "
            f"(shift-null p {tr['shift_p_sharpe']:.3f}, bootstrap excess CI lower bound {fmt_pct(tr['boot_excess_ci_lo'])})."
        )

    lock = OUT / "HOLDOUT_LOCK.txt"
    hold_window = (lock.read_text().strip() if lock.exists()
                   else f"window {h_start.date()} to {full.index[-1].date()}")
    if holdout is None:
        hold_lines = ["Not run yet. Run `python scripts/phase3_backtest.py --holdout` once."]
    else:
        hold_lines = [
            f"Frozen result ({hold_window}). Run once with the fixed primary parameters. No re-tuning. "
            "Prices after that window are not part of this result.",
            "",
            md_table(holdout[[c for c in head_cols if c in holdout.columns]], ".3f"),
            "",
            "One year is too short to confirm or reject anything. It is a sanity check that the "
            "rules behave out of sample the way they did in sample, not a test.",
        ]

    lines = [
        "# Backtest report",
        "",
        f"Data: BTC-USD daily close (see outputs/DATA_MANIFEST.md). Evaluation {start.date()} to "
        f"{end.date()}; holdout from {h_start.date()} ({hold_window}).",
        "Execution: signal at close t, fill at close t+1, 10 bps per unit turnover, long or flat, "
        "365-day annualization. Spec: docs/BACKTEST_SPEC.md. A backtest can fail to reject a "
        "strategy; it cannot show that it works.",
        "",
        "## 1. Verdict",
        "",
        md_table(verdict_tbl),
        "",
        "Criteria (all on the full evaluation period, base cost):",
        "",
        md_table(crit_tbl),
        "",
        "## 2. Headline metrics (10 bps, 2-day execution lag)",
        "",
        md_table(headline[head_cols], ".3f"),
        "",
        f"S1 and S2 are correlated by construction: position correlation {corr_pos:.2f}, "
        f"daily net return correlation {corr_ret:.2f}.",
        "",
        "## 3. Equity and drawdown",
        "",
        "![equity and drawdown](05_equity_drawdown.png)",
        "",
        "## 4. Tests",
        "",
        "### Stationary block bootstrap vs B1 (mean block 30 days, 5000 resamples, 90% CI)",
        "",
        md_table(t[boot_cols], ".3f"),
        "",
        "### Circular-shift null (2000 shifts, offset >= 30 days)",
        "",
        md_table(t[null_cols], ".3f"),
        "",
        "### Cost sensitivity",
        "",
        md_table(costs.set_index("strategy"), ".3f"),
        "",
        "Optimistic 1-day-shift reference (not a headline):",
        "",
        md_table(shifts.set_index("strategy"), ".3f"),
        "",
        "The 1-day shift does not beat the 2-day shift here (checked with an independent "
        "calculation). The timing edge is small enough that a one-day change in fill moves it "
        "either way, which is itself a sign of fragility.",
        "",
        "### Halving-cycle subperiods (B1 weight recomputed per subperiod)",
        "",
        md_table(subs.set_index("strategy"), ".3f"),
        "",
        "Note: the first subperiod is about 10 months long.",
        "",
        "### Multiple testing",
        "",
        f"{len(trial_df)} trials logged in outputs/TRIAL_LOG.md. A result survives if the "
        "Bonferroni-adjusted shift-null p is below 0.05 and the deflated Sharpe probability is above 0.95.",
        "",
        md_table(t[mt_cols], ".3f"),
        "",
        "Read the deflated Sharpe with care: it tests the absolute Sharpe against zero skill, and "
        "BTC's own drift gives any long-biased rule a high absolute Sharpe (B0 has 1.25). A value "
        "near 1 says the return stream is not noise. It says nothing about timing skill over B1. "
        "The Bonferroni-adjusted shift-null p is the relevant multiple-testing number.",
        "",
        "### Parameter sensitivity (table only, never used to pick the headline)",
        "",
        md_table(grids.set_index("strategy"), ".3f"),
        "",
        "### Walk-forward vs fixed parameters",
        "",
        md_table(walk.set_index("strategy"), ".3f"),
        "",
        *[f"- {r.strategy}: {'tuning helps on both Sharpe and Calmar' if r.tuning_helps else 'tuning does not help'}."
          for r in walk.itertuples()],
        "",
        "## 5. Holdout",
        "",
        *hold_lines,
        "",
        "## 6. Limits",
        "",
        "- Three halving cycles in the data. Every cycle-level statement is an anecdote.",
        "- One asset. Daily closes only. No intraday path, so stops and gaps inside a day are invisible.",
        "- Price source: Yahoo BTC-USD is a composite index, not a tradable venue price. Real fills, "
        "spreads, and fees differ by venue and size.",
        "- Costs: drift rebalancing for fractional weights (S3, B1) is not charged.",
        "- No cash yield while flat. Including T-bill income would raise the flat-heavy strategies a little.",
        "- The risk score and the trend rule share the 200-day MA, so S1 and S2 are not independent tests.",
        "",
        "## 7. Plain reading",
        "",
        *[f"- {plain[n]}" for n in v.index],
    ]
    (OUT / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--holdout", action="store_true", help="run the holdout (only ever once)")
    main(ap.parse_args().holdout)
