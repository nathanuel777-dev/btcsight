"""btc-risk-lab dashboard. Run from the repo root:

    streamlit run dashboard.py

Reads cached data (data/) and phase outputs (outputs/). The refresh button re-downloads
prices and on-chain data. Everything shown is a description of now plus ranges, not a forecast.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import altair as alt  # noqa: E402  (ships with streamlit)
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from btc import cycles, data, engine, onchain, risk  # noqa: E402
from btc import participants as pt  # noqa: E402

OUT = ROOT / "outputs"
st.set_page_config(page_title="BTC risk lab", layout="wide")


@st.cache_data(show_spinner="Building snapshot")
def load(refresh: bool, nonce: int):
    snap = engine.snapshot(refresh=refresh)
    close = data.load_btc()["Close"]
    try:
        desc = pt.descriptive(onchain.load_onchain())
    except Exception:
        desc = None
    return snap, close, desc


def csv(name: str) -> pd.DataFrame | None:
    p = OUT / name
    return pd.read_csv(p) if p.exists() else None


# --- sidebar ---
st.sidebar.title("BTC risk lab")
if "nonce" not in st.session_state:
    st.session_state.nonce = 0
refresh = st.sidebar.button("Refresh data (download)")
if refresh:
    st.session_state.nonce += 1
years = st.sidebar.slider("Chart history (years)", 1, 12, 4)
st.sidebar.caption("Descriptions and ranges, not forecasts. Every signal here was tested out of sample; "
                   "see the Evidence tab for what held up.")

snap, close, desc = load(refresh, st.session_state.nonce)
rk, cy = snap["risk"], snap["cycle"]
since = close.index[-1] - pd.DateOffset(years=years)

# --- header ---
st.title(f"BTC {snap['price']:,.0f}")
st.caption(f"Close of {snap['asof'].date()} (Yahoo BTC-USD). On-chain data: CoinMetrics community.")
c = st.columns(3) + st.columns(3)
c[0].metric("From all-time high", f"{snap['drawdown_from_ath']:.0%}", f"ATH {snap['ath']:,.0f}",
            delta_color="off", delta_arrow="off")
c[1].metric("30d return", f"{snap['returns'].get('30d', float('nan')):+.1%}")
c[2].metric("Risk score", f"{rk['risk_score']:.0f}/100", help="Heuristic. Phase 1 found no measurable information in it.")
c[3].metric("Trend", rk["trend"], f"200d MA {rk['ma200']:,.0f}", delta_color="off", delta_arrow="off")
c[4].metric("30d vol", f"{rk['vol_30d']:.0%}", f"{rk['vol_pct_2y']:.0%} pct of 2y", delta_color="off",
            delta_arrow="off")
c[5].metric("Cycle day", f"{cy['day_in_cycle']}", f"{cy['this_cycle_multiple']:.2f}x halving price",
            delta_color="off", delta_arrow="off")
for line in engine.headline(snap):
    st.markdown(f"- {line}")

tabs = st.tabs(["Risk", "Cycle", "Participants", "Scenarios", "Evidence"])

# --- Risk ---
with tabs[0]:
    r = risk.log_returns(close)
    df = pd.DataFrame({"price": close, "200d MA": close.rolling(200).mean()}).loc[since:]
    long = df.reset_index(names="date").melt("date", var_name="series", value_name="usd").dropna()
    st.altair_chart(alt.Chart(long).mark_line(strokeWidth=1.2).encode(
        x="date:T", y=alt.Y("usd:Q", scale=alt.Scale(type="log", nice=False), title="USD (log)"),
        color=alt.Color("series:N", scale=alt.Scale(domain=["price", "200d MA"], range=["#f7931a", "#9aa5b1"])),
        tooltip=["date:T", "series:N", alt.Tooltip("usd:Q", format=",.0f")]).properties(height=320),
        width="stretch")
    a, b = st.columns(2)
    dd = (risk.drawdown(close) * 100).loc[since:].rename("drawdown %").rename_axis("date").reset_index()
    a.altair_chart(alt.Chart(dd).mark_area(opacity=0.5, color="#c0392b").encode(
        x="date:T", y="drawdown %:Q").properties(height=220, title="Drawdown from high"), width="stretch")
    vol = pd.DataFrame({"30d realized": risk.realized_vol(r), "EWMA 0.94": risk.ewma_vol(r)}).loc[since:] * 100
    vl = vol.reset_index(names="date").melt("date", var_name="series", value_name="vol %").dropna()
    b.altair_chart(alt.Chart(vl).mark_line(strokeWidth=1).encode(
        x="date:T", y="vol %:Q", color="series:N").properties(height=220, title="Annualized volatility"),
        width="stretch")
    st.table(pd.DataFrame({
        "value": [f"{rk['var95_1d_hist_365']:.1%}", f"{rk['cvar95_1d_hist_365']:.1%}",
                  f"{rk['var99_1d_hist_365']:.1%}", f"{rk['var99_1d_cf_365']:.1%}",
                  f"{rk['vol_target_weight_40']:.0%}", rk["vol_regime"]],
    }, index=["1-day price fall, 1 in 20 (hist, 365d)", "Average fall on those days",
              "1-day price fall, 1 in 100 (hist, 365d)",
              f"Same, Cornish-Fisher ({rk['var99_breaches_365']} days worse)",
              "Vol-target weight at 40%", "Vol regime"]))
    st.caption("Phase 1: no VaR method was calibrated at both 95% and 99%. Treat VaR as a rough size.")

# --- Cycle ---
with tabs[1]:
    paths = cycles.cycle_paths(close)
    pl = paths.reset_index(names="day").melt("day", var_name="halving", value_name="multiple").dropna()
    rule = alt.Chart(pd.DataFrame({"day": [cy["day_in_cycle"]]})).mark_rule(strokeDash=[4, 4]).encode(x="day:Q")
    st.altair_chart((alt.Chart(pl).mark_line(strokeWidth=1.2).encode(
        x=alt.X("day:Q", title="Days since halving"),
        y=alt.Y("multiple:Q", scale=alt.Scale(type="log", nice=False), title="Price / price at halving"),
        color="halving:N", tooltip=["halving:N", "day:Q", alt.Tooltip("multiple:Q", format=".2f")]) + rule)
        .properties(height=380), width="stretch")
    st.dataframe(cycles.cycle_stats(close).round(2), width="stretch")
    st.caption("Three cycles is an anecdote, not a law.")

# --- Participants ---
with tabs[2]:
    p = snap["participants"]
    if "error" in p:
        st.error(f"On-chain data unavailable: {p['error']}")
    else:
        m, e, ho, nw, sp = p["miners"], p["exchanges"], p["holders"], p["network"], p["supply"]
        g = st.columns(4)
        g[0].metric("Holders: MVRV", f"{ho['mvrv']:.2f}", f"realized price {ho['realized_price']:,.0f}", delta_color="off")
        g[1].metric("Exchanges: BTC held", f"{e['exchange_supply_btc'] / 1e6:.2f}M",
                    f"{e['chg30_share_of_supply']:+.2%} of supply, 30d", delta_color="inverse")
        g[2].metric("Miners: Puell", f"{m['puell']:.2f}", m["hash_state"], delta_color="off")
        g[3].metric("Network: active addr", f"{nw['active_addr_growth']:+.1%}", "vs 365d avg")
        st.table(pd.DataFrame({
            "state": [ho["label"], e["label"], m["label"], nw["label"],
                      f"{sp['remaining_to_cap_btc']:,.0f} BTC left; inflation {sp['inflation_ann']:.2%}/yr"],
        }, index=["holders", "exchanges", "miners", "network", "supply"]))
        etf = snap["etf_flows"]
        st.caption("ETF buyers: " + ("no data. Add data/etf_flows.csv (date, net_flow_usd_m)." if etf is None else
                                     f"{etf['net_30d_usd_m']:+,.0f}m net over the last 30 rows.") +
                   " Leveraged traders: not covered. Exchange balances use retroactive labels.")
        if desc is not None:
            d = desc.loc[since:]
            pick = st.selectbox("Series", ["price vs realized price", "puell", "mvrv", "exchange_share",
                                           "exchange_supply_chg30", "hash_ribbon", "active_addr_growth",
                                           "funded_addr_growth90", "fee_share", "inflation_ann"])
            if pick == "price vs realized price":
                s = d[["price", "realized_price"]]
                yscale = alt.Scale(type="log", nice=False)
            else:
                s = d[[pick]]
                yscale = alt.Scale(zero=False)
            sl = s.reset_index(names="date").melt("date", var_name="series", value_name="value").dropna()
            st.altair_chart(alt.Chart(sl).mark_line(strokeWidth=1.1).encode(
                x="date:T", y=alt.Y("value:Q", scale=yscale), color="series:N").properties(height=320),
                width="stretch")

# --- Scenarios ---
with tabs[3]:
    sc = snap["scenarios"]
    st.markdown(f"**Ranges under stated assumptions, not a forecast.** Vol anchor {sc['vol_anchor']:.0%} "
                "(last 365 days). Assumptions: `OVERLAYS` in btc/scenarios.py.")
    name = st.radio("Scenario", list(sc["fans"]), horizontal=True, index=1)
    f = sc["fans"][name].copy()
    f["date"] = pd.date_range(snap["asof"], periods=len(f), freq="D")
    hist = close.loc[snap["asof"] - pd.Timedelta(days=365):].rename("price").rename_axis("date").reset_index()
    base = alt.Chart(f)
    y = alt.Scale(type="log", nice=False)
    chart = (alt.Chart(hist).mark_line(color="#9aa5b1", strokeWidth=1).encode(x="date:T", y=alt.Y("price:Q", scale=y))
             + base.mark_area(opacity=0.2).encode(x="date:T", y=alt.Y("p5:Q", scale=y, title="USD (log)"), y2="p95:Q")
             + base.mark_area(opacity=0.35).encode(x="date:T", y="p25:Q", y2="p75:Q")
             + base.mark_line().encode(x="date:T", y="p50:Q"))
    st.altair_chart(chart.properties(height=380), width="stretch")
    tbl = pd.DataFrame(sc["by_name"]).T
    show = pd.DataFrame({
        "5th pct": tbl["p5_price"].map("{:,.0f}".format), "median": tbl["p50_price"].map("{:,.0f}".format),
        "95th pct": tbl["p95_price"].map("{:,.0f}".format),
        "P(DD>=30%)": tbl["prob_dd_30"].map("{:.0%}".format), "P(DD>=50%)": tbl["prob_dd_50"].map("{:.0%}".format),
        "P(DD>=70%)": tbl["prob_dd_70"].map("{:.1%}".format), "P(below today)": tbl["prob_below_start"].map("{:.0%}".format),
    })
    st.table(show)

# --- Evidence ---
with tabs[4]:
    st.markdown("Pre-registered tests (docs/BACKTEST_SPEC.md). A strategy needed to beat a constant-exposure "
                "twin, survive a shift null, and cut drawdown by 30%.")
    tests = csv("tests.csv")
    if tests is not None:
        st.subheader("Backtest verdicts")
        st.dataframe(tests[["strategy", "verdict", "boot_excess_ann", "boot_excess_ci_lo", "boot_excess_ci_hi",
                            "shift_p_sharpe", "subperiod_wins"]].round(3), width="stretch", hide_index=True)
        img = OUT / "05_equity_drawdown.png"
        if img.exists():
            st.image(str(img), width="stretch")
    pq = csv("participant_tests.csv")
    if pq is not None:
        st.subheader("Participant signals: information tests")
        st.dataframe(pq[["signal", "participant", "horizon", "q5_minus_q1_ret", "ci_lo", "ci_hi",
                         "spearman", "p_bonf", "verdict"]].round(3), width="stretch", hide_index=True)
    var = csv("var_backtest.csv")
    if var is not None:
        st.subheader("VaR backtest")
        st.dataframe(var.round(3), width="stretch", hide_index=True)
    hold = csv("holdout.csv")
    if hold is not None:
        st.subheader("Holdout (run once, frozen)")
        st.dataframe(hold.set_index("series")[["CAGR", "Sharpe", "MaxDD", "TimeInMarket"]].round(3),
                     width="stretch")
    st.caption("Full reports: outputs/REPORT.md, validation_report.md, PARTICIPANTS.md, SCENARIOS.md, docs/WRITEUP.md.")
