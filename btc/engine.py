"""One call that assembles the whole picture: price, risk, regime, cycle, participants,
scenario ranges, and what the tests say each piece is worth.

Everything here describes the present and a range of outcomes. Nothing here is a forecast.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import bitview, cycles, data, onchain, risk, valuation
from . import participants as pt
from . import scenarios as sc

OUTPUTS = Path(__file__).resolve().parents[1] / "outputs"


def _read_csv(name: str) -> pd.DataFrame | None:
    path = OUTPUTS / name
    return pd.read_csv(path) if path.exists() else None


def evidence() -> dict:
    """What the pre-registered tests concluded, read from the phase outputs (None if not run yet)."""
    out = {}
    bt = _read_csv("tests.csv")
    if bt is not None:
        out["strategies"] = dict(zip(bt["strategy"], bt["verdict"]))
    var = _read_csv("var_backtest.csv")
    if var is not None:
        out["var_calibrated"] = sorted(var.groupby("method")["adequate"].all().loc[lambda s: s].index)
    pq = _read_csv("participant_tests.csv")
    if pq is not None:
        out["participants"] = {f"{r.signal} {r.horizon}d": r.verdict for r in pq.itertuples()}
    si = _read_csv("score_information.csv")
    if si is not None:
        row = si.set_index("metric").loc["Q5 minus Q1: fwd_ret"]
        out["risk_score_informative"] = bool(row["ci_hi"] < 0)
    return out


def snapshot(refresh: bool = False, n_paths: int = 5000, with_scenarios: bool = True) -> dict:
    """Full current state. Uses cached data unless refresh=True."""
    px = data.load_btc(refresh=refresh)
    close = px["Close"]
    r = risk.log_returns(close)
    reg = risk.regime(close, r).iloc[-1]
    score = risk.risk_score(close, r)
    dd = risk.drawdown(close)

    snap = {
        "asof": close.index[-1],
        "price": float(close.iloc[-1]),
        "ath": float(close.max()),
        "drawdown_from_ath": float(dd.iloc[-1]),
        "returns": {k: float(close.iloc[-1] / close.iloc[-1 - d] - 1)
                    for k, d in {"7d": 7, "30d": 30, "90d": 90, "365d": 365}.items() if len(close) > d},
        "risk": {
            "risk_score": float(score.iloc[-1]),
            "parts": {k: float(v) for k, v in risk.risk_parts(close, r).iloc[-1].items()},
            "vol_30d": float(risk.realized_vol(r).iloc[-1]),
            "vol_ewma": float(risk.ewma_vol(r).iloc[-1]),
            "vol_pct_2y": float(reg["vol_pct"]),
            "trend": reg["trend"], "vol_regime": reg["vol"],
            "ma200": float(reg["ma"]),
            # losses are price falls (simple returns); breaches are counted in log space first
            "var95_1d_hist_365": risk.to_simple_loss(risk.var_historical(r.iloc[-365:], 0.95)),
            "cvar95_1d_hist_365": risk.to_simple_loss(risk.cvar_historical(r.iloc[-365:], 0.95)),
            "var99_1d_hist_365": risk.to_simple_loss(risk.var_historical(r.iloc[-365:], 0.99)),
            "var99_1d_cf_365": risk.to_simple_loss(risk.var_cornish_fisher(r.iloc[-365:], 0.99)),
            "var99_breaches_365": risk.exceedances(r.iloc[-365:], risk.var_cornish_fisher(r.iloc[-365:], 0.99)),
            "vol_target_weight_40": float(risk.vol_target_weight(r).iloc[-1]),
        },
        "cycle": cycles.current_position(close),
    }
    overlays = dict(sc.OVERLAYS)
    try:
        oc = onchain.load_onchain(refresh=refresh)
        snap["participants"] = pt.state(oc)
        overlays["fundamentals"] = sc.fundamental_overlay(pt.descriptive(oc))
    except Exception as exc:  # network or API change: report the gap instead of guessing
        snap["participants"] = {"error": str(exc)}
    try:
        vraw, stale = bitview.load_with_fallback(refresh=refresh)
        vframe = valuation.readings(vraw)
        snap["valuation"] = {**valuation.latest(vframe), "stale": stale}
        snap["valuation_frame"] = vframe
    except Exception as exc:  # Bitview down or changed shape: the rest of the page still builds
        snap["valuation"] = {"error": str(exc)}
    etf = onchain.load_etf_flows()
    snap["etf_flows"] = None if etf is None else {
        "last_date": etf.index[-1], "net_5d_usd_m": float(etf["net_flow_usd_m"].iloc[-5:].sum()),
        "net_30d_usd_m": float(etf["net_flow_usd_m"].iloc[-30:].sum()),
        "cumulative_usd_m": float(etf["net_flow_usd_m"].sum()),
    }
    if with_scenarios:
        res = sc.run_scenarios(close, overlays=overlays, n_paths=n_paths, include_historical=False)
        snap["scenarios"] = {
            "overlays": overlays,
            "vol_anchor": res["anchor_vol"],
            "by_name": {k: {**v["summary"], "target_vol": v["target_vol"]} for k, v in res["results"].items()},
            "fans": {k: sc.fan(v["prices"]) for k, v in res["results"].items()},
        }
    snap["evidence"] = evidence()
    return snap


def headline(snap: dict) -> list[str]:
    """Plain-language lines for the top of a report or dashboard."""
    rk, cy = snap["risk"], snap["cycle"]
    lines = [
        f"BTC {snap['price']:,.0f} on {snap['asof'].date()}, {snap['drawdown_from_ath']:.0%} from the high of {snap['ath']:,.0f}.",
        f"Trend {rk['trend']} (200d MA {rk['ma200']:,.0f}); 30d vol {rk['vol_30d']:.0%}, at the "
        f"{rk['vol_pct_2y']:.0%} percentile of 2 years; risk score {rk['risk_score']:.0f}/100.",
        f"Day {cy['day_in_cycle']} after the {cy['halving']} halving; price is {cy['this_cycle_multiple']:.2f}x "
        "the halving price. Prior cycles at the same day: " +
        ", ".join(f"{k} {v:.2f}x" for k, v in cy["prior_cycles_same_day"].items()) + ".",
    ]
    p = snap.get("participants", {})
    if "error" not in p and p:
        lines.append(f"Holders: {p['holders']['label']} (MVRV {p['holders']['mvrv']:.2f}, realized price "
                     f"{p['holders']['realized_price']:,.0f}). Exchanges: {p['exchanges']['label']}. "
                     f"Miners: {p['miners']['label']}. Network: {p['network']['label']}.")
    ev = snap.get("evidence", {})
    if ev.get("strategies"):
        passed = [k for k, v in ev["strategies"].items() if v.startswith("PASS")]
        lines.append("Backtest verdicts: " + ", ".join(f"{k} {v}" for k, v in ev["strategies"].items()) +
                     (". No strategy passed the pre-registered bar." if not passed else "."))
    if ev.get("participants"):
        inf = [k for k, v in ev["participants"].items() if v == "INFORMATIVE"]
        lines.append("Participant signals informative at the pre-registered bar: " +
                     (", ".join(inf) if inf else "none") + ".")
    return lines
