import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import cycles, risk  # noqa: E402


@pytest.fixture
def close():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2015-01-01", "2026-10-01", freq="D")
    r = rng.normal(0.0008, 0.035, len(idx))
    return pd.Series(1000 * np.exp(np.cumsum(r)), index=idx)


def test_drawdown_bounds(close):
    dd = risk.drawdown(close)
    assert (dd <= 0).all()
    assert risk.max_drawdown(close) == dd.min()


def test_cvar_at_least_var(close):
    r = risk.log_returns(close)
    assert risk.cvar_historical(r, 0.95) >= risk.var_historical(r, 0.95)
    assert risk.var_historical(r, 0.99) >= risk.var_historical(r, 0.95)


def test_ewma_vol_positive(close):
    r = risk.log_returns(close)
    assert (risk.ewma_vol(r).dropna() > 0).all()


def test_vol_target_weight_has_no_lookahead(close):
    r = risk.log_returns(close)
    base = risk.vol_target_weight(r)
    shocked = r.copy()
    shocked.iloc[-1] = 0.5  # huge move on the last day
    after = risk.vol_target_weight(shocked)
    assert base.iloc[-1] == pytest.approx(after.iloc[-1])


def test_regime_has_no_lookahead(close):
    r = risk.log_returns(close)
    full = risk.regime(close, r)
    cut = 3000
    part = risk.regime(close.iloc[:cut], r.iloc[: cut - 1])
    a = full["vol_pct"].iloc[500:cut - 1]
    b = part["vol_pct"].iloc[500:cut - 1]
    assert np.allclose(a.dropna(), b.dropna())


def test_risk_score_range(close):
    r = risk.log_returns(close)
    s = risk.risk_score(close, r)
    assert s.between(0, 100).all()


def test_cycle_paths_rebased(close):
    paths = cycles.cycle_paths(close)
    assert list(paths.columns) == ["2016", "2020", "2024"]
    for col in paths.columns:
        assert paths[col].dropna().iloc[0] == pytest.approx(1.0)


def test_cycle_stats_columns(close):
    cs = cycles.cycle_stats(close)
    assert len(cs) == 3
    assert (cs["peak_multiple"] >= 1).all()
    assert cs["complete"].tolist() == [True, True, False]


def test_current_position(close):
    pos = cycles.current_position(close)
    assert pos["halving"].year == 2024
    assert set(pos["prior_cycles_same_day"]) == {"2016", "2020"}
