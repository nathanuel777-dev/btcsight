import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import data, validation  # noqa: E402


@pytest.fixture
def r():
    rng = np.random.default_rng(1)
    idx = pd.date_range("2015-01-01", periods=2500, freq="D")
    return pd.Series(rng.standard_t(4, len(idx)) * 0.02, index=idx)


@pytest.fixture
def close(r):
    return 1000 * np.exp(r.cumsum())


@pytest.mark.parametrize("method", validation.VAR_METHODS)
def test_rolling_var_has_no_lookahead(r, method):
    base = validation.rolling_var(r, 0.99, method)
    shocked = r.copy()
    shocked.iloc[1500:] *= 10  # change the future only
    after = validation.rolling_var(shocked, 0.99, method)
    # forecast for day 1500 uses data up to day 1499, so it must not move
    assert np.allclose(base.iloc[:1501].dropna(), after.iloc[:1501].dropna())
    assert not np.allclose(base.iloc[1502:].dropna(), after.iloc[1502:].dropna())


def test_vol_forecasts_have_no_lookahead(r):
    base = validation.vol_forecasts(r)
    shocked = r.copy()
    shocked.iloc[1500:] *= 10
    after = validation.vol_forecasts(shocked)
    pd.testing.assert_frame_equal(base.iloc[:1500], after.iloc[:1500])


def test_forward_targets_only_use_the_window(r, close):
    fwd = validation.forward_outcomes(close, 30)
    shocked = close.copy()
    shocked.iloc[1500:] *= 2
    after = validation.forward_outcomes(shocked, 30)
    # windows that end before day 1500 are unchanged
    pd.testing.assert_frame_equal(fwd.iloc[:1469], after.iloc[:1469])
    assert fwd["fwd_dd"].dropna().le(0).all()


def test_var_coverage_near_nominal_on_normal_data():
    rng = np.random.default_rng(2)
    idx = pd.date_range("2010-01-01", periods=6000, freq="D")
    r = pd.Series(rng.normal(0, 0.02, len(idx)), index=idx)
    bt = validation.var_backtest(r, "2011-06-01", methods=("historical",))
    for _, row in bt.iterrows():
        assert row["rate"] == pytest.approx(1 - row["level"], abs=0.006)


def test_kupiec_values():
    hits = pd.Series([1] * 5 + [0] * 95)
    lr, p = validation.kupiec_pof(hits, 0.05)
    assert lr == pytest.approx(0.0, abs=1e-9)
    assert p == pytest.approx(1.0)
    lr, p = validation.kupiec_pof(pd.Series([1] * 20 + [0] * 80), 0.05)
    assert p < 0.001


def test_christoffersen_detects_clustering():
    clustered = pd.Series(([1] * 5 + [0] * 95) * 10)
    _, p = validation.christoffersen_ind(clustered)
    assert p < 0.001
    rng = np.random.default_rng(3)
    iid = pd.Series((rng.random(5000) < 0.05).astype(int))
    _, p = validation.christoffersen_ind(iid)
    assert p > 0.01


def test_qlike_zero_for_perfect_forecast():
    s = pd.Series([0.5, 0.6, 0.7])
    assert validation.qlike(s, s) == pytest.approx(0.0)
    assert validation.qlike(s, s * 0.5) > validation.qlike(s, s * 1.5) > 0


def test_score_information_shapes(r, close):
    score = pd.Series(np.random.default_rng(4).uniform(0, 100, len(close)), index=close.index)
    table, diffs = validation.score_information(score, close, "2015-06-01", n_boot=200)
    assert list(table.index) == [1, 2, 3, 4, 5]
    assert table["windows"].sum() > 70
    row = diffs.loc["Q5 minus Q1: fwd_ret"]
    assert row["ci_lo"] <= row["estimate"] <= row["ci_hi"]


def test_drop_incomplete_day():
    idx = pd.date_range("2026-10-20", "2026-10-25", freq="D")
    df = pd.DataFrame({"Close": range(len(idx))}, index=idx)
    out = data.drop_incomplete_day(df, now=pd.Timestamp("2026-10-25 03:00", tz="UTC"))
    assert out.index[-1] == pd.Timestamp("2026-10-24")


def test_holdout_split():
    idx = pd.date_range("2015-01-01", periods=1000, freq="D")
    assert data.holdout_start(idx) == idx[-365]
    assert data.eval_end(idx) == idx[-366]


def test_holdout_is_pinned_after_lock():
    for end in ["2026-10-24", "2027-03-01"]:
        idx = pd.date_range("2014-09-17", end, freq="D")
        assert data.holdout_start(idx) == pd.Timestamp("2025-10-25")
        assert data.eval_end(idx) == pd.Timestamp("2025-10-24")
