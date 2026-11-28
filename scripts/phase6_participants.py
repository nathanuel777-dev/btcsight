"""Phase 6: participant engine (miners, exchanges, holders, network) per spec section 10.

Run from the repo root:
    python scripts/phase6_participants.py            # uses cached on-chain data
    python scripts/phase6_participants.py --refresh  # re-download CoinMetrics data
Writes outputs/PARTICIPANTS.md, CSVs, a chart, and outputs/DATA_MANIFEST_ONCHAIN.md.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from btc import data, onchain, validation  # noqa: E402
from btc import participants as pt  # noqa: E402
from btc.report import md_table  # noqa: E402

OUT = ROOT / "outputs"
HORIZONS = (30, 90)
N_TESTS = 14  # 7 signals x 2 horizons, fixed in spec section 10


def verdict(ci_hi: float, rho: float, p: float) -> str:
    ci_ok = ci_hi < 0
    rank_ok = rho < 0 and min(1.0, p * N_TESTS) < 0.05
    if ci_ok and rank_ok:
        return "INFORMATIVE"
    if ci_ok or rank_ok:
        return "WEAK"
    return "NONE"


def write_manifest(oc: pd.DataFrame) -> None:
    path = data.DATA_DIR / "coinmetrics_btc.csv"
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    gaps = oc.index.to_series().diff().dt.days.max()
    lines = [
        "# On-chain data manifest",
        "",
        f"- Source: {onchain.SOURCE}",
        "- File: data/coinmetrics_btc.csv",
        f"- Metrics: {', '.join(oc.columns)}",
        f"- First date: {oc.index[0].date()}, last date: {oc.index[-1].date()}, rows: {len(oc)}",
        f"- Max gap between rows: {int(gaps)} day(s)",
        f"- SHA256: `{sha}`",
        f"- Generated: {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC",
        "- Caveat: exchange metrics use address labels applied retroactively and can be revised "
        "(flash status). They are not point-in-time.",
    ]
    (OUT / "DATA_MANIFEST_ONCHAIN.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(refresh: bool) -> None:
    OUT.mkdir(exist_ok=True)
    oc = onchain.load_onchain(refresh=refresh)
    write_manifest(oc)
    close = data.load_btc()["Close"]
    start, end = data.EVAL_START, data.eval_end(close.index)
    h_start = data.holdout_start(close.index)
    ins = close.loc[:end]

    sig = pt.signals(oc)
    sig_px = pt.align(sig, close.index)

    # Information tests (in-sample only).
    test_rows, quint_rows = [], []
    for sid in pt.SIGNALS:
        for h in HORIZONS:
            q, diffs = validation.score_information(sig_px[sid].loc[:end], ins, start, end, horizon=h)
            d_ret = diffs.loc["Q5 minus Q1: fwd_ret"]
            d_dd = diffs.loc["Q5 minus Q1: fwd_dd"]
            sp = diffs.loc["Spearman score vs fwd_ret"]
            test_rows.append({
                "signal": sid, "participant": pt.SIGNALS[sid][0], "horizon": h,
                "windows": int(q["windows"].sum()),
                "q1_fwd_ret": q.loc[1, "mean_fwd_ret"], "q5_fwd_ret": q.loc[5, "mean_fwd_ret"],
                "q5_minus_q1_ret": d_ret["estimate"], "ci_lo": d_ret["ci_lo"], "ci_hi": d_ret["ci_hi"],
                "q5_minus_q1_dd": d_dd["estimate"], "dd_ci_lo": d_dd["ci_lo"], "dd_ci_hi": d_dd["ci_hi"],
                "spearman": sp["estimate"], "p": sp["p_value"],
                "p_bonf": min(1.0, sp["p_value"] * N_TESTS),
                "verdict": verdict(d_ret["ci_hi"], sp["estimate"], sp["p_value"]),
            })
            qq = q.reset_index()
            qq.insert(0, "horizon", h)
            qq.insert(0, "signal", sid)
            quint_rows.append(qq)
    tests = pd.DataFrame(test_rows)
    tests.to_csv(OUT / "participant_tests.csv", index=False)
    pd.concat(quint_rows).to_csv(OUT / "participant_quintiles.csv", index=False)

    corr = sig_px.loc[start:end].corr(method="spearman")

    # Holdout, descriptive only.
    ranks = pt.percentile_ranks(sig.drop(columns="P0"))
    ranks["P0"] = sig["P0"]
    at_h = pt.align(ranks, close.index).loc[h_start]
    hold_ret = close.iloc[-1] / close.loc[h_start] - 1
    hold_dd = (close.loc[h_start:] / close.loc[h_start:].cummax() - 1).min()

    st = pt.state(oc)

    # Chart.
    d = pt.descriptive(oc).loc["2014-09-17":]
    fig, ax = plt.subplots(5, 1, figsize=(11, 13), sharex=True)
    ax[0].semilogy(d["price"], lw=1, label="price")
    ax[0].semilogy(d["realized_price"], lw=1, label="realized price (avg cost basis)")
    ax[0].legend()
    ax[0].set_title("Holders: price vs realized price")
    ax[1].plot(d["puell"], lw=0.8)
    ax[1].axhline(1, color="gray", lw=0.6)
    ax[1].set_title("Miners: Puell multiple (revenue / 365d mean)")
    ax[2].plot(d["exchange_share"] * 100, lw=0.8)
    ax[2].set_title("Exchanges: share of supply held on exchanges, % (labels applied retroactively)")
    ax[3].plot(d["mvrv"], lw=0.8)
    ax[3].axhline(1, color="gray", lw=0.6)
    ax[3].set_title("Holders: MVRV")
    ax[4].plot(d["active_addr_growth"] * 100, lw=0.8)
    ax[4].axhline(0, color="gray", lw=0.6)
    ax[4].set_title("Network: active addresses, 30d vs 365d average, %")
    for a in ax:
        a.axvspan(h_start, d.index[-1], color="orange", alpha=0.08)
    fig.tight_layout()
    fig.savefig(OUT / "07_participants.png", dpi=120)
    plt.close(fig)

    # Report.
    names = pt.summary_names()
    show = tests[["signal", "participant", "horizon", "windows", "q1_fwd_ret", "q5_fwd_ret",
                  "q5_minus_q1_ret", "ci_lo", "ci_hi", "spearman", "p_bonf", "verdict"]]
    informative = tests[tests.verdict == "INFORMATIVE"]
    weak = tests[tests.verdict == "WEAK"]
    if len(informative):
        headline = ("INFORMATIVE at the pre-registered bar: " +
                    ", ".join(f"{r.signal} ({r.horizon}d)" for r in informative.itertuples()) + ".")
    else:
        headline = "No signal clears the pre-registered bar (CI below zero and Bonferroni-adjusted Spearman p < 0.05)."
    if len(weak):
        headline += " WEAK: " + ", ".join(f"{r.signal} ({r.horizon}d)" for r in weak.itertuples()) + "."

    m, e, ho, nw, sp = st["miners"], st["exchanges"], st["holders"], st["network"], st["supply"]
    state_tbl = pd.DataFrame([
        {"group": "miners", "reading": f"Puell {m['puell']:.2f} ({m['puell_pct']:.0%} pct); hash {m['hash_state']}; "
                                       f"fees {m['fee_share']:.1%} of revenue", "label": m["label"]},
        {"group": "exchanges", "reading": f"{e['exchange_supply_btc']:,.0f} BTC on exchanges ({e['exchange_share']:.1%} of supply); "
                                          f"30d change {e['chg30_share_of_supply']:+.2%} of supply ({e['pct']:.0%} pct)",
         "label": e["label"]},
        {"group": "holders", "reading": f"MVRV {ho['mvrv']:.2f} ({ho['mvrv_pct']:.0%} pct); realized price "
                                        f"{ho['realized_price']:,.0f}; price {ho['price_vs_realized']:+.0%} vs realized",
         "label": ho["label"]},
        {"group": "network", "reading": f"active addresses {nw['active_addr_growth']:+.1%} vs 365d avg; funded addresses "
                                        f"{nw['funded_addr_growth90']:+.2%} over 90d", "label": nw["label"]},
        {"group": "supply", "reading": f"{sp['supply_btc']:,.0f} BTC mined; inflation {sp['inflation_ann']:.2%}/yr; "
                                       f"{sp['remaining_to_cap_btc']:,.0f} BTC left to issue", "label": "fixed schedule"},
        {"group": "composite P0", "reading": f"{st['composite_P0']:.2f} (0 = lowest risk in history, 1 = highest)",
         "label": "descriptive; see verdicts before using"},
    ]).set_index("group")

    hold_tbl = pd.DataFrame({"percentile_at_holdout_start": at_h}).T
    lines = [
        "# Phase 6: participant engine",
        "",
        f"On-chain data through {st['data_through'].date()} (CoinMetrics community). Tests use "
        f"{start.date()} to {end.date()}; the holdout ({h_start.date()} on) is descriptive only. "
        "Pre-registered design: docs/BACKTEST_SPEC.md section 10.",
        "",
        "## Verdict",
        "",
        headline,
        "",
        "## Current state by participant group",
        "",
        f"As of {st['asof'].date()} (a one-day publication lag is applied).",
        "",
        md_table(state_tbl),
        "",
        "![participants](07_participants.png)",
        "",
        "## Signals",
        "",
        md_table(names),
        "",
        "## Information tests (non-overlapping windows, 90% bootstrap CIs, Bonferroni x14)",
        "",
        "Q5 is the highest (riskiest by hypothesis) quintile. An informative signal has Q5 minus Q1 "
        "forward return below zero with a CI that excludes zero.",
        "",
        md_table(show.set_index("signal"), ".3f"),
        "",
        "Forward max drawdown, Q5 minus Q1 (negative means deeper drawdowns after high readings):",
        "",
        md_table(tests[["signal", "horizon", "q5_minus_q1_dd", "dd_ci_lo", "dd_ci_hi"]].set_index("signal"), ".3f"),
        "",
        "## Redundancy (Spearman correlation between signals, in sample)",
        "",
        md_table(corr, ".2f"),
        "",
        "## Holdout (descriptive)",
        "",
        f"BTC from {h_start.date()} to {close.index[-1].date()}: return {hold_ret:+.1%}, max drawdown {hold_dd:.1%}. "
        "Signal percentiles on the first holdout day:",
        "",
        md_table(hold_tbl, ".2f"),
        "",
        "## Known gaps (not modelled, no guessing)",
        "",
        "- Spot ETF buyers: no free API; Farside blocks automated requests. Drop a CSV at "
        "data/etf_flows.csv (columns date, net_flow_usd_m) and the engine will include it.",
        "- Leveraged traders (funding rates, open interest, basis): exchange APIs are unreachable from "
        "this machine. Not included.",
        "- Holder age cohorts (long-term vs short-term holders, coin days destroyed, whale cohorts): "
        "paid data only on CoinMetrics and Glassnode.",
        "- Exchange balances depend on address labelling. Coverage changes create jumps, and labels "
        "are applied to history, so E1 has hidden lookahead.",
        "",
        "## Limits",
        "",
        "- About 120 non-overlapping 30-day windows and 40 90-day windows in sample. Power is low; "
        "NONE means no evidence, not evidence of no effect.",
        "- N1 and N2 (network growth) carry a secular confound: address growth and BTC returns have "
        "both declined over the years as the asset matured. A WEAK result there may be the time trend, "
        "not information about the next 30 to 90 days.",
        "- MVRV and Puell are highest near cycle tops, of which the sample has two or three.",
        "- Quintile breakpoints use the whole sample (descriptive, not a trading rule).",
    ]
    (OUT / "PARTICIPANTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(show.to_string(index=False))
    print(headline)
    print("wrote outputs/PARTICIPANTS.md")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download on-chain data")
    main(ap.parse_args().refresh)
