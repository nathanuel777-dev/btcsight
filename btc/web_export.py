"""Turn the engine's state into one JSON document for the web dashboard (web/).

Only plain lists of numbers and ISO dates leave this module. NaN becomes null.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

from . import ai_analyst, bitview, cycles, data, engine, news, onchain, risk
from . import participants as pt
from . import scenarios as sc

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"
WEB = ROOT / "web"
CHART_Z_START = "2011-01-01"


def _num(x):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return x
    return None if math.isnan(f) or math.isinf(f) else round(f, 6)


def _series(s: pd.Series) -> list:
    return [_num(v) for v in s.to_numpy()]


def _dates(idx) -> list[str]:
    return [d.strftime("%Y-%m-%d") for d in idx]


def _csv(name: str) -> pd.DataFrame | None:
    p = OUTPUTS / name
    return pd.read_csv(p) if p.exists() else None


def failed_counts(path: Path = OUTPUTS / "criteria.csv") -> dict[str, int]:
    """How many of the five pre-registered pass criteria each strategy failed."""
    if not path.exists():
        return {}
    df = pd.read_csv(path).set_index("strategy")
    return {s: int((~row.astype(str).str.lower().eq("true")).sum()) for s, row in df.iterrows()}


def _signal_verdicts(name: str = "participant_tests.csv") -> dict:
    """Best verdict per signal across horizons (INFORMATIVE > WEAK > NONE)."""
    t = _csv(name)
    if t is None:
        return {}
    order = {"INFORMATIVE": 2, "WEAK": 1, "NONE": 0}
    out = {}
    for sid, g in t.groupby("signal"):
        best = g.loc[g["verdict"].map(order).idxmax()]
        out[sid] = {"verdict": best["verdict"], "horizon": int(best["horizon"]),
                    "q5_minus_q1": _num(best["q5_minus_q1_ret"]),
                    "ci": [_num(best["ci_lo"]), _num(best["ci_hi"])]}
    return out


def price_source() -> str:
    """Which loader in the fallback chain produced the cached daily closes."""
    path = data.DATA_DIR / "btc_source.txt"
    return path.read_text(encoding="utf-8").strip() if path.exists() else "n/a"


def conditions(snap: dict) -> str:
    """Plain description of today's conditions from our own numbers. Not a view, not advice."""
    rk = snap["risk"]
    side = "below" if snap["price"] < rk["ma200"] else "above"
    pct = ai_analyst._ordinal(round(rk["vol_pct_2y"] * 100))
    return (f"Price {side} its 200-day average; volatility at the {pct} percentile of two years; "
            f"{abs(snap['drawdown_from_ath']):.0%} below the highest close.")


def _price_check(close: pd.Series, vframe: pd.DataFrame | None) -> dict | None:
    """Bitview's on-chain estimated close on the newest day both series have, and its gap to ours."""
    if vframe is None:
        return None
    common = close.index.intersection(vframe["price"].dropna().index)
    if common.empty:
        return None
    d = common[-1]
    bv = float(vframe["price"].loc[d])
    return {"date": d.strftime("%Y-%m-%d"), "source": "Bitview on-chain estimated close",
            "price": _num(bv), "gap": _num(bv / float(close.loc[d]) - 1)}


def build_payload(refresh: bool = False, n_paths: int = 5000) -> dict:
    snap = engine.snapshot(refresh=refresh, n_paths=n_paths)
    close = data.load_btc()["Close"]
    r = risk.log_returns(close)

    market = pd.DataFrame({
        "price": close,
        "ma200": close.rolling(200).mean(),
        "drawdown": risk.drawdown(close),
        "vol30": risk.realized_vol(r).reindex(close.index),
    })
    try:
        oc = onchain.load_onchain()
        desc = pt.descriptive(oc)
        market["realized"] = desc["realized_price"].reindex(close.index)
        part_series = desc.loc[close.index[-1] - pd.DateOffset(years=4):,
                               ["puell", "exchange_share", "mvrv", "active_addr_growth",
                                "exchange_supply_chg30", "funded_addr_growth90"]]
    except Exception:
        market["realized"] = float("nan")
        part_series = None

    vframe = snap.pop("valuation_frame", None)
    market["cvdd"] = float("nan") if vframe is None else vframe["cvdd"].reindex(close.index)

    payload = {
        "meta": {
            "asof": snap["asof"].strftime("%Y-%m-%d"),
            "generated": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC"),
            "price_source": price_source(),
            "sources": [f"{price_source()} daily close", onchain.SOURCE],
        },
        "now": {
            "price": _num(snap["price"]), "ath": _num(snap["ath"]),
            "drawdown": _num(snap["drawdown_from_ath"]),
            "returns": {k: _num(v) for k, v in snap["returns"].items()},
            "conditions": conditions(snap),
            "price_check": _price_check(close, vframe),
            "risk": {k: v if isinstance(v, str) else {kk: _num(vv) for kk, vv in v.items()} if isinstance(v, dict) else _num(v)
                     for k, v in snap["risk"].items()},
            "cycle": {
                "halving": str(snap["cycle"]["halving"]), "day": int(snap["cycle"]["day_in_cycle"]),
                "multiple": _num(snap["cycle"]["this_cycle_multiple"]),
                "prior": {k: _num(v) for k, v in snap["cycle"]["prior_cycles_same_day"].items()},
            },
        },
        "market": {"dates": _dates(market.index), **{c: _series(market[c]) for c in market.columns}},
        "halvings": [d.strftime("%Y-%m-%d") for d in data.HALVINGS if d >= close.index[0]],
    }

    p = snap.get("participants", {})
    if p and "error" not in p:
        payload["participants"] = {
            "asof": p["asof"].strftime("%Y-%m-%d"),
            "groups": {g: {k: (_num(v) if not isinstance(v, str) else v) for k, v in p[g].items()}
                       for g in ["miners", "exchanges", "holders", "network", "supply"]},
            "composite": _num(p["composite_P0"]),
            "verdicts": _signal_verdicts(),
            "series": None if part_series is None else
            {"dates": _dates(part_series.index), **{c: _series(part_series[c]) for c in part_series.columns}},
        }
    else:
        payload["participants"] = {"error": p.get("error", "no on-chain data")}
    v = snap.get("valuation", {})
    if vframe is not None and "error" not in v:
        # chart from 2011: in 2010 the spread rests on a few months of prices and Z reaches 1,000+
        z = vframe["mvrv_z"].loc[CHART_Z_START:].dropna()
        payload["valuation"] = {
            "asof": v["asof"].strftime("%Y-%m-%d"), "stale": bool(v["stale"]),
            "price": _num(v["price"]), "cvdd": _num(v["cvdd"]), "realized_price": _num(v["realized_price"]),
            "cards": {k: {kk: _num(vv) for kk, vv in c.items()} for k, c in v["cards"].items()},
            "series": {"dates": _dates(z.index), "mvrv_z": _series(z)},
        }
        best = {**_signal_verdicts(), **_signal_verdicts("valuation_tests.csv")}
        tested = {"mvrv": "H1", "mvrv_z": "V1", "price_cvdd": "V2"}
        if all(s in best for s in tested.values()):
            payload["valuation"]["verdicts"] = {k: best[s]["verdict"] for k, s in tested.items()}
        payload["meta"]["sources"].append(bitview.SOURCE)
    else:
        payload["valuation"] = {"error": v.get("error", "no valuation data")}
    payload["etf"] = None if snap["etf_flows"] is None else {
        k: (v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else _num(v)) for k, v in snap["etf_flows"].items()}

    s = snap["scenarios"]
    fan_dates = _dates(pd.date_range(snap["asof"], periods=sc.HORIZON + 1, freq="D"))
    payload["scenarios"] = {
        "vol_anchor": _num(s["vol_anchor"]),
        "dates": fan_dates,
        "fans": {k: {c: _series(f[c]) for c in f.columns} for k, f in s["fans"].items()},
        "summary": {k: {kk: _num(vv) for kk, vv in v.items()} for k, v in s["by_name"].items()},
        "assumptions": {k: {"drift": v["annual_log_drift"], "vol_mult": v["vol_mult"], "story": v["story"],
                            **({"components": v["components"], "tilt": v["tilt"], "base_drift": v["base_drift"]}
                               if "components" in v else {})}
                        for k, v in s.get("overlays", sc.OVERLAYS).items()},
    }

    paths = cycles.cycle_paths(close)
    payload["cycles"] = {
        "days": [int(d) for d in paths.index[::2]],
        "paths": {c: _series(paths[c].iloc[::2]) for c in paths.columns},
        "stats": [{"halving": str(i), **{k: _num(v) for k, v in row.items()}}
                  for i, row in cycles.cycle_stats(close).iterrows()],
    }

    ev = {}
    t = _csv("tests.csv")
    h = _csv("headline_metrics.csv")
    if t is not None:
        ev["strategies"] = [{
            "id": row["strategy"], "verdict": row["verdict"],
            "failed": failed_counts(OUTPUTS / "criteria.csv").get(row["strategy"]),
            "excess": _num(row["boot_excess_ann"]),
            "excess_ci": [_num(row["boot_excess_ci_lo"]), _num(row["boot_excess_ci_hi"])],
            "shift_p": _num(row["shift_p_sharpe"]), "wins": int(row["subperiod_wins"]),
            "maxdd": None if h is None else _num(h.set_index("series").loc[row["strategy"], "MaxDD"]),
        } for _, row in t.iterrows()]
        if h is not None:
            ev["b0_maxdd"] = _num(h.set_index("series").loc["B0 buy and hold", "MaxDD"])
    v = _csv("var_backtest.csv")
    if v is not None:
        ev["var"] = [{k: _num(x) if not isinstance(x, str) else x for k, x in row.items()}
                     for row in v.to_dict("records")]
    q = _csv("participant_tests.csv")
    if q is not None:
        ev["signals"] = [{"id": r.signal, "participant": r.participant, "horizon": int(r.horizon),
                          "diff": _num(r.q5_minus_q1_ret), "ci": [_num(r.ci_lo), _num(r.ci_hi)],
                          "p_bonf": _num(r.p_bonf), "verdict": r.verdict} for r in q.itertuples()]
    vt = _csv("valuation_tests.csv")
    if vt is not None:
        ev.setdefault("signals", []).extend(
            {"id": r.signal, "participant": "valuation", "horizon": int(r.horizon),
             "diff": _num(r.q5_minus_q1_ret), "ci": [_num(r.ci_lo), _num(r.ci_hi)],
             "p_bonf": _num(r.p_bonf), "verdict": r.verdict} for r in vt.itertuples())
    si = _csv("score_information.csv")
    if si is not None:
        row = si.set_index("metric").loc["Q5 minus Q1: fwd_ret"]
        ev["risk_score"] = {"diff": _num(row["estimate"]), "ci": [_num(row["ci_lo"]), _num(row["ci_hi"])]}
    ho = _csv("holdout.csv")
    if ho is not None:
        ho = ho.set_index("series")
        ev["holdout"] = [{"series": i, "cagr": _num(r["CAGR"]), "maxdd": _num(r["MaxDD"]),
                          "exposure": _num(r["AvgExposure"] if "AvgExposure" in r else r["TimeInMarket"])}
                         for i, r in ho.iterrows()]
    payload["evidence"] = ev
    return payload


def _write_json(path: Path, obj) -> None:
    """Write to a temp file, then swap it in, so the page never reads a half-written file."""
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def write_news(path: Path = WEB / "news.json") -> dict:
    """Fetch fresh headlines only and write web/news.json. Light: no price, on-chain or Claude calls."""
    nw = news.load_news(refresh=True)
    _write_json(path, nw)
    return nw


def write_payload(path: Path = WEB / "data.json", refresh: bool = False, reuse_ai_same_day: bool = False) -> Path:
    payload = build_payload(refresh=refresh)
    try:
        nw = news.load_news(refresh=refresh)
    except Exception as exc:  # no cache and every feed down: show the gap, keep the rest of the page
        nw = {"fetched": None, "status": {"all": f"failed: {exc}"}, "items": []}
    payload["news"] = nw
    payload["analysis"] = ai_analyst.analyze(payload, nw, refresh=refresh, reuse_same_day=reuse_ai_same_day)
    _write_json(path.parent / "news.json", nw)
    path.parent.mkdir(exist_ok=True)
    _write_json(path, payload)
    return path
