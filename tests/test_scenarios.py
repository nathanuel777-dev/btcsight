import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import scenarios as sc  # noqa: E402


@pytest.fixture
def close():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2015-01-01", periods=2000, freq="D")
    vol = np.where((np.arange(len(idx)) // 200) % 2 == 0, 0.02, 0.05)  # alternating regimes
    return pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.0005, vol))), index=idx)


SMALL = {"base": {"annual_log_drift": 0.10, "vol_mult": 1.0, "story": "test"}}


def test_scenarios_have_no_lookahead(close):
    asof = close.index[1500]
    a = sc.run_scenarios(close, asof=asof, overlays=SMALL, n_paths=500, horizon=60)
    shocked = close.copy()
    shocked.iloc[1501:] *= 5
    b = sc.run_scenarios(shocked, asof=asof, overlays=SMALL, n_paths=500, horizon=60)
    assert a["regime"] == b["regime"] and a["s0"] == b["s0"]
    np.testing.assert_allclose(a["results"]["base"]["prices"], b["results"]["base"]["prices"])


def test_first_block_comes_from_regime_pool(close):
    label, starts, r = sc.regime_pool(close)
    marker = np.arange(len(r), dtype=float)  # returns equal to their own index
    paths = sc.bootstrap_paths(marker, starts, n_paths=2000, horizon=5, seed=1)
    assert np.isin(paths[:, 0].astype(int), starts).all()
    assert label in {"high", "normal"}


def test_block_lengths_average_near_mean():
    marker = np.arange(5000, dtype=float)
    paths = sc.bootstrap_paths(marker, np.arange(5000), n_paths=500, horizon=400, mean_block=30)
    cont = (np.diff(paths, axis=1) == 1) | (np.diff(paths, axis=1) == -4999)
    assert cont.mean() == pytest.approx(1 - 1 / 30, abs=0.01)


def test_overlay_sets_drift_and_vol():
    rng = np.random.default_rng(2)
    raw = rng.normal(0.003, 0.03, (4000, 365))
    adj = sc.apply_overlay(raw, 0.003, annual_log_drift=-0.5, vol_mult=1.25)
    assert adj.sum(axis=1).mean() == pytest.approx(-0.5, abs=0.02)
    assert adj.std() == pytest.approx(0.03 * 1.25, rel=0.01)


def test_drawdown_probabilities_are_ordered(close):
    out = sc.run_scenarios(close, n_paths=1000, horizon=120)
    for res in out["results"].values():
        s = res["summary"]
        assert s["prob_dd_30"] >= s["prob_dd_50"] >= s["prob_dd_70"]
        assert s["p5_price"] <= s["p50_price"] <= s["p95_price"]
        assert res["prices"].shape == (1000, 121)
        assert (res["prices"][:, 0] == out["s0"]).all()


@pytest.mark.parametrize("anchor", ["recent_365d", "full_history"])
def test_overlay_vol_matches_anchor(close, anchor):
    cfg = {"x": {"annual_log_drift": 0.0, "vol_mult": 1.5, "story": "test"}}
    out = sc.run_scenarios(close, overlays=cfg, n_paths=3000, horizon=365, vol_anchor=anchor,
                           include_historical=False)
    lr = np.diff(np.log(out["results"]["x"]["prices"]), axis=1)
    assert lr.std() * np.sqrt(365) == pytest.approx(1.5 * out["anchor_vol"], rel=0.05)
    r = np.diff(np.log(close.to_numpy()))
    expected = r[-365:].std(ddof=1) if anchor == "recent_365d" else r.std(ddof=1)
    assert out["anchor_vol"] == pytest.approx(expected * np.sqrt(365))


def test_fundamental_overlay_direction_and_cap():
    idx = pd.date_range("2020-01-01", periods=800, freq="D")
    base = pd.DataFrame({"mvrv": np.linspace(1.0, 3.0, 800), "inflation_ann": 0.01,
                         "exchange_supply_chg30": 0.0, "hash_ribbon": 0.01, "puell": 1.0}, index=idx)
    rich = sc.fundamental_overlay(base)                       # last MVRV far above its median
    cheap = sc.fundamental_overlay(base.assign(mvrv=np.linspace(3.0, 1.0, 800)))
    assert rich["tilt"] < 0 < cheap["tilt"]
    assert "above its long-run median" in rich["components"][0]["why"]
    assert "below its long-run median" in cheap["components"][0]["why"]
    assert rich["annual_log_drift"] == round(sc.OVERLAYS["base"]["annual_log_drift"] + rich["tilt"], 4)
    extreme = sc.fundamental_overlay(base.assign(mvrv=np.r_[np.ones(799), 100.0]))
    assert extreme["tilt"] == -sc.FUNDAMENTAL_WEIGHTS["cap"]
    stressed = sc.fundamental_overlay(base.assign(hash_ribbon=-0.02))
    assert stressed["vol_mult"] > 1 and stressed["components"][3]["tilt"] < 0


def test_path_max_drawdown():
    p = np.array([[100, 120, 60, 90], [100, 101, 102, 103]], dtype=float)
    np.testing.assert_allclose(sc.path_max_drawdown(p), [-0.5, 0.0])


def test_bear_worse_than_bull(close):
    out = sc.run_scenarios(close, n_paths=1000, horizon=365)
    bear, bull = out["results"]["bear"]["summary"], out["results"]["bull"]["summary"]
    assert bear["p50_price"] < out["results"]["base"]["summary"]["p50_price"] < bull["p50_price"]
    assert bear["prob_dd_50"] > bull["prob_dd_50"]
