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


@pytest.mark.parametrize("title,topic", [
    ("Law prohibits public funds from buying", "ETF flows"),
    ("Urban mobility firm raises cash", "Regulation"),
    ("A new strategy for retirement savers", "Corporate treasuries"),
    ("Tech stock futures slide before the open", "Leverage and liquidations"),
])
def test_news_tags_skip_lookalikes(title, topic):
    assert topic not in news.tag({"title": title, "link": "x"})["topics"]


@pytest.mark.parametrize("title,topic", [
    ("IBIT sees record inflows", "ETF flows"),
    ("China bans bitcoin mining again", "Regulation"),
    ("New bill targets stablecoins", "Regulation"),
    ("Strategy buys 1,000 more bitcoin", "Corporate treasuries"),
    ("Michael Saylor hints at another purchase", "Corporate treasuries"),
    ("Bitcoin futures open interest jumps", "Leverage and liquidations"),
    ("Over $500M liquidated as bitcoin slides", "Leverage and liquidations"),
])
def test_news_tags_keep_real_matches(title, topic):
    assert topic in news.tag({"title": title, "link": "x"})["topics"]


@pytest.mark.parametrize("title,ok", [("Bitcoin falls ادامه", False), ("Société Générale buys bitcoin", True)])
def test_clean_titles(title, ok):
    assert news.is_clean_title(title) is ok


@pytest.mark.parametrize("title,ok", [("XRP price jumps", False), ("Bitcoin and XRP slide", True),
                                      ("XRP ETF sees record inflows", False),
                                      ("Credit card rewards now pay in crypto", False)])
def test_off_topic_coins_dropped(title, ok):
    assert news.relevant(news.tag({"title": title, "link": "x", "kind": "crypto", "source": "CoinDesk"})) is ok


@pytest.mark.parametrize("title", ["Fed decision sends ripple through bond markets",
                                   "US credit card debt hits record as Fed weighs cuts"])
def test_macro_headlines_with_common_words_kept(title):
    item = news.tag({"title": title, "link": "x", "kind": "macro", "source": "Reuters"})
    assert news.relevant(item) is True


def test_failed_counts_from_published_criteria():
    from btc import web_export
    path = Path(__file__).resolve().parents[1] / "outputs" / "criteria.csv"
    assert web_export.failed_counts(path) == {"S1": 3, "S2": 4, "S3": 4}


def test_simple_loss_and_exceedances():
    assert risk.to_simple_loss(0.095704) == pytest.approx(0.091267, abs=1e-6)
    r = pd.Series([-0.2, -0.05, 0.01, np.nan])
    assert risk.exceedances(r, 0.1) == 1


def test_risk_parts_average_to_the_score():
    idx = pd.date_range("2018-01-01", periods=1200, freq="D")
    rng = np.random.default_rng(3)
    close = pd.Series(5000 * np.exp(np.cumsum(rng.normal(0, 0.03, len(idx)))), index=idx)
    r = risk.log_returns(close)
    parts = risk.risk_parts(close, r)
    assert list(parts.columns) == ["vol_pct", "dd", "trend"]
    pd.testing.assert_series_equal((parts.mean(axis=1) * 100).rename("risk_score"), risk.risk_score(close, r))
    assert parts.min().min() >= 0 and parts.max().max() <= 1
