import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import backtest as bt  # noqa: E402
from btc import stats  # noqa: E402


@pytest.fixture
def close():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2014-09-17", periods=2500, freq="D")
    r = rng.normal(0.0008, 0.035, len(idx))
    return pd.Series(1000 * np.exp(np.cumsum(r)), index=idx)


def test_weight_one_zero_cost_is_buy_and_hold(close):
    res = bt.run(pd.Series(1.0, index=close.index), close, cost_bps=0)
    eq = bt.equity(res["net"].iloc[2:])
    bh = close.iloc[2:] / close.iloc[1]
    assert np.allclose(eq.to_numpy(), bh.to_numpy())


def test_two_day_execution_lag(close):
    sig = pd.Series(0.0, index=close.index)
    sig.iloc[100] = 1.0
    res = bt.run(sig, close, cost_bps=10)
    assert res["held"].iloc[102] == 1.0
    assert res["held"].drop(res.index[102]).eq(0).all()
    # fill at the close of day 101 (buy), exit at the close of day 102 (sell)
    assert res["turnover"].iloc[101] == 1.0 and res["turnover"].iloc[102] == 1.0
    assert res["turnover"].sum() == 2.0
    one = bt.run(sig, close, cost_bps=10, lag=1)
    assert one["held"].iloc[101] == 1.0


@pytest.mark.parametrize("name", ["S1", "S2", "S3"])
def test_future_perturbation_leaves_past_positions_unchanged(close, name):
    fn = bt.SIGNALS[name]
    base = bt.run(fn(close), close)
    k = 1800
    shocked = close.copy()
    shocked.iloc[k:] *= np.linspace(0.3, 3.0, len(close) - k)
    after = bt.run(fn(shocked), shocked)
    # signal up to day k-1 is unchanged, so held weight up to day k+1 is unchanged
    pd.testing.assert_series_equal(base["held"].iloc[:k + 2], after["held"].iloc[:k + 2])
    pd.testing.assert_series_equal(base["turnover"].iloc[:k + 1], after["turnover"].iloc[:k + 1])


def test_higher_cost_lowers_return(close):
    sig = bt.signal_trend(close)
    cagr = [bt.metrics(bt.run(sig, close, c).iloc[400:])["CAGR"] for c in (0, 10, 30, 50)]
    assert cagr == sorted(cagr, reverse=True)
    assert cagr[0] > cagr[-1]


def test_signals_are_long_or_flat(close):
    for fn in bt.SIGNALS.values():
        s = fn(close)
        assert s.between(0, 1).all()
    assert set(bt.signal_trend(close).unique()) <= {0.0, 1.0}


def test_metrics_on_known_series():
    idx = pd.date_range("2020-01-01", periods=730, freq="D")
    net = pd.Series(0.001, index=idx)
    net.iloc[100:110] = -0.02
    df = pd.DataFrame({"net": net, "held": 1.0, "turnover": 0.0})
    m = bt.metrics(df)
    assert m["MaxDD"] == pytest.approx(0.98**10 - 1)
    assert m["LongestDD_days"] > 10
    assert m["TimeInMarket"] == 1.0 and m["Trades"] == 0
    eq_end = (1 + net).prod()
    assert m["CAGR"] == pytest.approx(eq_end ** 0.5 - 1)


def test_b1_matches_average_exposure(close):
    sig = bt.signal_vol_target(close)
    s, b1, w = bt.with_b1(sig, close, close.index[400], close.index[-1])
    assert b1["held"].iloc[2:].eq(w).all()
    assert w == pytest.approx(s["held"].mean())


def test_circular_shift_preserves_time_in_market_and_turnover(close):
    res = bt.run(bt.signal_trend(close), close).iloc[400:]
    h = res["held"].to_numpy()
    for off in (30, 500, 1234):
        hs = np.roll(h, off)
        assert (hs > 0).mean() == pytest.approx((h > 0).mean())
        circ = np.abs(np.roll(h, -1) - h).sum()
        assert np.abs(np.roll(hs, -1) - hs).sum() == pytest.approx(circ)
    out = stats.circular_shift_null(res["held"], res["ret"], 10, n_shifts=50)
    assert 0 <= out["p_sharpe"] <= 1


def test_shifted_net_zero_offset_matches_engine(close):
    res = bt.run(bt.signal_trend(close), close).iloc[400:]
    net0 = stats.shifted_net(res["held"].to_numpy(), res["ret"].to_numpy(), 10, 0)
    # identical except the circular wrap on the last day
    assert np.allclose(net0[:-1], res["net"].to_numpy()[:-1])


def test_stationary_bootstrap_indices():
    rng = np.random.default_rng(0)
    idx = stats.stationary_bootstrap_indices(1000, 30, 200, rng)
    assert idx.shape == (200, 1000)
    assert idx.min() >= 0 and idx.max() < 1000
    steps = (np.diff(idx, axis=1) == 1) | (np.diff(idx, axis=1) == -999)
    assert steps.mean() == pytest.approx(1 - 1 / 30, abs=0.01)


def test_bootstrap_ci_contains_point_and_detects_edge():
    rng = np.random.default_rng(5)
    idx = pd.date_range("2016-01-01", periods=2000, freq="D")
    b = pd.Series(rng.normal(0, 0.03, len(idx)), index=idx)
    s = b + 0.002
    out = stats.bootstrap_vs_benchmark(s, b, n_boot=300)
    assert out["excess_ci_lo"] <= out["excess_ann"] <= out["excess_ci_hi"]
    assert out["excess_ci_lo"] > 0
    same = stats.bootstrap_vs_benchmark(b, b, n_boot=100)
    assert same["excess_ann"] == 0 and same["sharpe_diff"] == 0


def test_deflated_sharpe_falls_with_more_trials():
    rng = np.random.default_rng(6)
    net = pd.Series(rng.normal(0.001, 0.02, 3000))
    trials = rng.normal(0.03, 0.01, 50)
    d1 = stats.deflated_sharpe(net, 1, trials)["dsr"]
    d10 = stats.deflated_sharpe(net, 10, trials)["dsr"]
    d100 = stats.deflated_sharpe(net, 100, trials)["dsr"]
    assert d1 > d10 > d100
    assert stats.bonferroni(0.01, 25) == pytest.approx(0.25)
    assert stats.bonferroni(0.2, 25) == 1.0
