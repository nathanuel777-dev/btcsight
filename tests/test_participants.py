import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import onchain, participants as pt  # noqa: E402


@pytest.fixture
def oc():
    """Synthetic on-chain frame with the CoinMetrics columns. Tests only."""
    rng = np.random.default_rng(0)
    idx = pd.date_range("2014-01-01", periods=2200, freq="D")
    n = len(idx)
    price = 500 * np.exp(np.cumsum(rng.normal(0.001, 0.03, n)))
    supply = 13e6 + np.arange(n) * 900.0
    mvrv = 1.5 + 0.8 * np.sin(np.arange(n) / 200)
    ex = 2.5e6 + np.cumsum(rng.normal(0, 2000, n))
    return pd.DataFrame({
        "PriceUSD": price, "CapMrktCurUSD": price * supply, "CapMVRVCur": mvrv, "SplyCur": supply,
        "IssTotNtv": np.full(n, 900.0), "FeeTotNtv": rng.uniform(5, 50, n),
        "HashRate": 1e6 * np.exp(np.arange(n) / 800 + rng.normal(0, 0.05, n)),
        "BlkCnt": np.full(n, 144.0),
        "AdrActCnt": 6e5 * (1 + 0.2 * np.sin(np.arange(n) / 150)) + rng.normal(0, 1e4, n),
        "AdrBalCnt": 2e7 + np.arange(n) * 1e4, "TxCnt": rng.uniform(2e5, 4e5, n),
        "SplyExNtv": ex, "FlowInExNtv": rng.uniform(1e4, 3e4, n), "FlowOutExNtv": rng.uniform(1e4, 3e4, n),
    }, index=idx)


def test_signals_have_no_lookahead(oc):
    base = pt.signals(oc)
    shocked = oc.copy()
    k = 1500
    shocked.iloc[k:] *= 3.0
    after = pt.signals(shocked)
    # a value dated k is known from k+1, so every signal up to day k is unchanged
    pd.testing.assert_frame_equal(base.iloc[:k + 1], after.iloc[:k + 1])
    assert not base.iloc[k + 2:].equals(after.iloc[k + 2:])


def test_one_day_publication_lag(oc):
    d = pt.descriptive(oc)
    assert d["mvrv"].iloc[100] == oc["CapMVRVCur"].iloc[99]
    assert np.isnan(d["mvrv"].iloc[0])


def test_percentile_ranks_are_past_only_and_bounded(oc):
    sig = pt.signals(oc)
    ranks = pt.percentile_ranks(sig.drop(columns="P0"))
    vals = ranks.stack().dropna()
    assert len(vals) > 0
    assert vals.between(0, 1).all()
    s = sig["H1"].dropna()
    i = 800
    expected = (s.iloc[: i + 1] <= s.iloc[i]).mean()
    got = ranks["H1"].loc[s.index[i]]
    # pandas average rank on ties; continuous data has none
    assert got == pytest.approx(expected)
    assert sig["P0"].dropna().between(0, 1).all()


def test_known_formulas(oc):
    d = pt.descriptive(oc)
    k = oc.shift(1)
    t = d.index[900]
    rev = ((k["IssTotNtv"] + k["FeeTotNtv"]) * k["PriceUSD"])
    assert d.loc[t, "puell"] == pytest.approx(rev.loc[t] / rev.rolling(365).mean().loc[t])
    assert d.loc[t, "realized_price"] == pytest.approx(k.loc[t, "PriceUSD"] / k.loc[t, "CapMVRVCur"])
    assert d.loc[t, "exchange_supply_chg30"] == pytest.approx(
        (k["SplyExNtv"].loc[t] - k["SplyExNtv"].shift(30).loc[t]) / k.loc[t, "SplyCur"])


def test_signal_signs_follow_spec(oc):
    d, s = pt.descriptive(oc), pt.signals(oc)
    pd.testing.assert_series_equal(s["M2"], -d["hash_ribbon"], check_names=False)
    pd.testing.assert_series_equal(s["N1"], -d["active_addr_growth"], check_names=False)
    pd.testing.assert_series_equal(s["H1"], d["mvrv"], check_names=False)
    assert list(s.columns) == ["M1", "M2", "E1", "H1", "N1", "N2", "P0"]
    assert set(pt.SIGNALS) == set(s.columns)


def test_state_has_every_group(oc):
    st = pt.state(oc)
    for g in ["miners", "exchanges", "holders", "network", "supply"]:
        assert g in st
    assert st["holders"]["realized_price"] > 0
    assert 0 <= st["composite_P0"] <= 1
    assert st["supply"]["remaining_to_cap_btc"] == pytest.approx(21e6 - st["supply"]["supply_btc"])


def test_align_limits_forward_fill():
    idx = pd.date_range("2020-01-01", periods=10, freq="D")
    s = pd.DataFrame({"x": [1.0, 2.0] + [np.nan] * 8}, index=idx).dropna()
    out = pt.align(s, idx)
    assert out["x"].iloc[4] == 2.0 and np.isnan(out["x"].iloc[5])


def test_etf_flows_absent_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(onchain, "DATA_DIR", tmp_path)
    assert onchain.load_etf_flows() is None
    (tmp_path / "etf_flows.csv").write_text("date,net_flow_usd_m\n2024-01-11,655.3\n2024-01-12,203.1\n")
    df = onchain.load_etf_flows()
    assert df["net_flow_usd_m"].sum() == pytest.approx(858.4)
