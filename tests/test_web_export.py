import json
import sys
from pathlib import Path

import numpy as np
import pytest
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import web_export  # noqa: E402

from test_participants import oc as _oc  # noqa: E402,F401  (fixture reuse)


def _offline_bitview(refresh=False):
    raise RuntimeError("offline test")


def test_payload_is_strict_json(monkeypatch, tmp_path, _oc):
    idx = pd.date_range("2014-09-17", periods=len(_oc), freq="D")
    rng = np.random.default_rng(5)
    close = 400 * np.exp(np.cumsum(rng.normal(0.001, 0.035, len(idx))))
    px = pd.DataFrame({"Close": close}, index=idx)
    oc = _oc.set_axis(idx)
    for mod in (web_export.engine.data, web_export.data):
        monkeypatch.setattr(mod, "load_btc", lambda refresh=False: px)
    for mod in (web_export.engine.onchain, web_export.onchain):
        monkeypatch.setattr(mod, "load_onchain", lambda refresh=False: oc)
        monkeypatch.setattr(mod, "load_etf_flows", lambda: None)
    monkeypatch.setattr(web_export.engine.bitview, "load_with_fallback", _offline_bitview)
    monkeypatch.setattr(web_export.engine, "OUTPUTS", tmp_path)
    monkeypatch.setattr(web_export, "OUTPUTS", tmp_path)
    # keep the real news and analysis caches untouched, and make no network or Claude calls
    monkeypatch.setattr(web_export.news, "DATA_DIR", tmp_path)
    monkeypatch.setattr(web_export.news, "fetch_all", lambda: ([], {"CoinDesk": "failed: offline"}))
    monkeypatch.setattr(web_export.ai_analyst, "DATA_DIR", tmp_path)

    def no_claude(brief):
        raise RuntimeError("offline test")

    monkeypatch.setattr(web_export.ai_analyst, "ask_claude", no_claude)

    out = tmp_path / "data.json"
    monkeypatch.setattr(web_export, "build_payload",
                        lambda refresh=False, _f=web_export.build_payload: _f(refresh, n_paths=200))
    web_export.write_payload(out)
    d = json.loads(out.read_text(encoding="utf-8"))  # allow_nan=False in the writer: NaN would have raised
    assert (tmp_path / "news.json").exists()

    n = len(idx)
    assert d["meta"]["asof"] == idx[-1].strftime("%Y-%m-%d")
    assert all(len(d["market"][k]) == n for k in ["dates", "price", "ma200", "drawdown", "vol30", "realized"])
    assert d["market"]["ma200"][0] is None and d["market"]["price"][-1] == round(close[-1], 6)
    assert set(d["scenarios"]["fans"]) == {"bear", "base", "bull", "fundamentals"}
    assert len(d["scenarios"]["dates"]) == len(d["scenarios"]["fans"]["base"]["p50"])
    assert set(d["participants"]["groups"]) == {"miners", "exchanges", "holders", "network", "supply"}
    assert d["evidence"] == {}  # no phase outputs in the temp folder
    assert d["etf"] is None


def _patch_all(monkeypatch, tmp_path, _oc, valuation_loader):
    idx = pd.date_range("2014-09-17", periods=len(_oc), freq="D")
    rng = np.random.default_rng(5)
    px = pd.DataFrame({"Close": 400 * np.exp(np.cumsum(rng.normal(0.001, 0.035, len(idx))))}, index=idx)
    oc = _oc.set_axis(idx)
    for mod in (web_export.engine.data, web_export.data):
        monkeypatch.setattr(mod, "load_btc", lambda refresh=False: px)
    for mod in (web_export.engine.onchain, web_export.onchain):
        monkeypatch.setattr(mod, "load_onchain", lambda refresh=False: oc)
        monkeypatch.setattr(mod, "load_etf_flows", lambda: None)
    monkeypatch.setattr(web_export.engine.bitview, "load_with_fallback", valuation_loader(idx))
    monkeypatch.setattr(web_export.engine, "OUTPUTS", tmp_path)
    monkeypatch.setattr(web_export, "OUTPUTS", tmp_path)
    return idx


def test_payload_carries_valuation(monkeypatch, tmp_path, _oc):
    from test_valuation import raw_frame
    idx = _patch_all(monkeypatch, tmp_path, _oc,
                     lambda idx: lambda refresh=False: (raw_frame(end=idx[-1], n=len(idx)), False))
    d = json.loads(json.dumps(web_export.build_payload(n_paths=200), allow_nan=False))
    assert set(d["valuation"]["cards"]) == {"mvrv", "mvrv_z", "price_cvdd"}
    assert d["valuation"]["stale"] is False
    assert len(d["market"]["cvdd"]) == len(idx)
    assert len(d["valuation"]["series"]["dates"]) == len(d["valuation"]["series"]["mvrv_z"])
    assert any("Bitview" in s for s in d["meta"]["sources"])


def test_payload_survives_valuation_failure(monkeypatch, tmp_path, _oc):
    def boom(refresh=False):
        raise RuntimeError("bitview down")
    _patch_all(monkeypatch, tmp_path, _oc, lambda idx: boom)
    d = web_export.build_payload(n_paths=200)
    assert "bitview down" in d["valuation"]["error"]
    assert d["now"]["price"] > 0
    assert all(v is None for v in d["market"]["cvdd"])
    assert not any("Bitview" in s for s in d["meta"]["sources"])


def test_valuation_verdicts_reach_cards_and_evidence(monkeypatch, tmp_path, _oc):
    from test_valuation import raw_frame
    _patch_all(monkeypatch, tmp_path, _oc,
               lambda idx: lambda refresh=False: (raw_frame(end=idx[-1], n=len(idx)), False))
    cols = "signal,participant,horizon,q5_minus_q1_ret,ci_lo,ci_hi,p_bonf,verdict\n"
    (tmp_path / "participant_tests.csv").write_text(
        cols + "H1,holders,30,0.01,-0.1,0.1,1.0,NONE\nH1,holders,90,0.02,-0.2,0.2,1.0,NONE\n", encoding="utf-8")
    (tmp_path / "valuation_tests.csv").write_text(
        "signal,metric,horizon,q5_minus_q1_ret,ci_lo,ci_hi,p_bonf,verdict\n"
        "V1,MVRV Z-score,30,0.05,-0.06,0.17,1.0,NONE\nV1,MVRV Z-score,90,0.25,-0.3,0.8,1.0,WEAK\n"
        "V2,price / CVDD,30,0.01,-0.1,0.13,1.0,NONE\nV2,price / CVDD,90,-0.12,-0.5,0.3,1.0,NONE\n", encoding="utf-8")
    d = web_export.build_payload(n_paths=200)
    assert d["valuation"]["verdicts"] == {"mvrv": "NONE", "mvrv_z": "WEAK", "price_cvdd": "NONE"}
    ids = [s["id"] for s in d["evidence"]["signals"]]
    assert ids.count("V1") == 2 and ids.count("V2") == 2


def test_payload_names_price_source_and_cross_checks_bitview(monkeypatch, tmp_path, _oc):
    from test_valuation import raw_frame
    idx = _patch_all(monkeypatch, tmp_path, _oc,
                     lambda idx: lambda refresh=False: (raw_frame(end=idx[-1], n=len(idx)), False))
    monkeypatch.setattr(web_export.data, "DATA_DIR", tmp_path)
    (tmp_path / "btc_source.txt").write_text("Yahoo Finance (yfinance, BTC-USD)")
    d = web_export.build_payload(n_paths=200)
    assert d["meta"]["price_source"] == "Yahoo Finance (yfinance, BTC-USD)"
    assert d["meta"]["sources"][0].startswith("Yahoo Finance (yfinance, BTC-USD)")
    pc = d["now"]["price_check"]
    assert pc["date"] == idx[-1].strftime("%Y-%m-%d") and pc["price"] > 0
    assert pc["gap"] == pytest.approx(pc["price"] / d["now"]["price"] - 1, abs=1e-5)
    c = d["now"]["conditions"]
    assert "200-day average" in c and "percentile" in c and "highest close" in c


def test_price_check_absent_without_bitview(monkeypatch, tmp_path, _oc):
    def boom(refresh=False):
        raise RuntimeError("down")
    _patch_all(monkeypatch, tmp_path, _oc, lambda idx: boom)
    monkeypatch.setattr(web_export.data, "DATA_DIR", tmp_path)
    d = web_export.build_payload(n_paths=200)
    assert d["now"]["price_check"] is None and d["meta"]["price_source"] == "n/a"
