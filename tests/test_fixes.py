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
