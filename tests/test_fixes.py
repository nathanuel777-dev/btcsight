import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import cycles, news, risk  # noqa: E402


def test_max_drawdown_counts_falls_before_the_cycle_peak():
    idx = pd.date_range("2020-05-11", periods=6)
    close = pd.Series([100.0, 200.0, 50.0, 120.0, 400.0, 380.0], index=idx)
    assert cycles.cycle_stats(close).iloc[0]["max_drawdown"] == pytest.approx(-0.75)


def test_simple_loss_and_exceedances():
    assert risk.to_simple_loss(0.095704) == pytest.approx(0.091267, abs=1e-6)
    r = pd.Series([-0.2, -0.05, 0.01, np.nan])
    assert risk.exceedances(r, 0.1) == 1
