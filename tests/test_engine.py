import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import engine  # noqa: E402

from test_participants import oc as _oc  # noqa: E402,F401  (fixture reuse)


def _offline_bitview(refresh=False):
    raise RuntimeError("offline test")


def test_snapshot_on_synthetic_data(monkeypatch, tmp_path, _oc):
    idx = pd.date_range("2014-09-17", periods=len(_oc), freq="D")
    rng = np.random.default_rng(3)
    close = 400 * np.exp(np.cumsum(rng.normal(0.001, 0.035, len(idx))))
    px = pd.DataFrame({"Close": close}, index=idx)
    oc = _oc.set_axis(idx)
    monkeypatch.setattr(engine.data, "load_btc", lambda refresh=False: px)
    monkeypatch.setattr(engine.onchain, "load_onchain", lambda refresh=False: oc)
    monkeypatch.setattr(engine.onchain, "load_etf_flows", lambda: None)
    monkeypatch.setattr(engine, "OUTPUTS", tmp_path)
    monkeypatch.setattr(engine.bitview, "load_with_fallback", _offline_bitview)
    pd.DataFrame({"strategy": ["S1"], "verdict": ["FAIL"]}).to_csv(tmp_path / "tests.csv", index=False)

    s = engine.snapshot(n_paths=200)
    assert s["price"] == close[-1]
    assert 0 <= s["risk"]["risk_score"] <= 100
    from btc import risk
    r = risk.log_returns(px["Close"])
    cf_log = risk.var_cornish_fisher(r.iloc[-365:], 0.99)
    assert s["risk"]["var99_1d_cf_365"] == pytest.approx(risk.to_simple_loss(cf_log))
    assert s["risk"]["var99_breaches_365"] == risk.exceedances(r.iloc[-365:], cf_log)
    assert s["risk"]["var99_1d_hist_365"] == pytest.approx(risk.to_simple_loss(risk.var_historical(r.iloc[-365:], 0.99)))
    assert set(s["scenarios"]["by_name"]) == {"bear", "base", "bull", "fundamentals"}
    assert s["scenarios"]["by_name"]["bear"]["target_vol"] == pytest.approx(1.25 * s["scenarios"]["vol_anchor"])
    f = s["scenarios"]["overlays"]["fundamentals"]
    assert abs(f["tilt"]) <= 0.25 and len(f["components"]) == 4
    assert s["evidence"] == {"strategies": {"S1": "FAIL"}}
    assert "holders" in s["participants"]
    lines = engine.headline(s)
    assert any("No strategy passed" in x for x in lines)


def test_snapshot_reports_onchain_failure(monkeypatch, tmp_path):
    idx = pd.date_range("2014-09-17", periods=1500, freq="D")
    px = pd.DataFrame({"Close": np.linspace(400, 900, len(idx))}, index=idx)
    monkeypatch.setattr(engine.data, "load_btc", lambda refresh=False: px)

    def boom(refresh=False):
        raise RuntimeError("api down")

    monkeypatch.setattr(engine.onchain, "load_onchain", boom)
    monkeypatch.setattr(engine.onchain, "load_etf_flows", lambda: None)
    monkeypatch.setattr(engine, "OUTPUTS", tmp_path)
    monkeypatch.setattr(engine.bitview, "load_with_fallback", _offline_bitview)
    s = engine.snapshot(with_scenarios=False)
    assert s["participants"] == {"error": "api down"}
    assert s["evidence"] == {}


def test_snapshot_has_risk_parts(monkeypatch, tmp_path):
    idx = pd.date_range("2016-01-01", periods=1500, freq="D")
    rng = np.random.default_rng(4)
    px = pd.DataFrame({"Close": 400 * np.exp(np.cumsum(rng.normal(0.001, 0.03, len(idx))))}, index=idx)
    monkeypatch.setattr(engine.data, "load_btc", lambda refresh=False: px)

    def boom(refresh=False):
        raise RuntimeError("offline")
    monkeypatch.setattr(engine.onchain, "load_onchain", boom)
    monkeypatch.setattr(engine.onchain, "load_etf_flows", lambda: None)
    monkeypatch.setattr(engine.bitview, "load_with_fallback", _offline_bitview)
    monkeypatch.setattr(engine, "OUTPUTS", tmp_path)
    s = engine.snapshot(with_scenarios=False)
    parts = s["risk"]["parts"]
    assert set(parts) == {"vol_pct", "dd", "trend"}
    assert sum(parts.values()) / 3 * 100 == pytest.approx(s["risk"]["risk_score"])
