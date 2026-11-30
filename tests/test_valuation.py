import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import bitview, data, valuation as val  # noqa: E402


def raw_frame(end=None, n=1500):
    """Synthetic frame with the Bitview columns. Tests only."""
    end = end or "2026-01-01"
    idx = pd.date_range(end=end, periods=n, freq="D", name="date")
    rng = np.random.default_rng(1)
    price = 500 * np.exp(np.cumsum(rng.normal(0.001, 0.03, n)))
    supply = 13e6 + np.arange(n) * 900.0
    cdd = rng.uniform(1e6, 2e7, n)
    mc = price * supply
    rc = mc / (1.5 + 0.5 * np.sin(np.arange(n) / 100))
    df = pd.DataFrame({"price_close": price, "market_cap": mc, "realized_cap": rc,
                       "realized_price": rc / supply, "mvrv": mc / rc,
                       "coindays_destroyed_cumulative": np.cumsum(cdd)}, index=idx)
    df["mvrv_z"] = val.mvrv_z(df["market_cap"], df["realized_cap"])
    df["cvdd"] = val.cvdd(pd.Series(cdd, index=idx), df["price_close"])
    return df


def test_mvrv_z_formula():
    idx = pd.date_range("2020-01-01", periods=3)
    z = val.mvrv_z(pd.Series([100.0, 200.0, 300.0], idx), pd.Series([50.0, 100.0, 150.0], idx))
    assert np.isnan(z.iloc[0])
    assert z.iloc[1] == pytest.approx(2.0)
    assert z.iloc[2] == pytest.approx(150 / np.std([100, 200, 300]))


def test_mvrv_z_ignores_unpriced_days():
    idx = pd.date_range("2010-08-14", periods=4)
    z = val.mvrv_z(pd.Series([0.0, 0.0, 100.0, 200.0], idx), pd.Series([0.0, 0.0, 50.0, 100.0], idx))
    assert z.iloc[3] == pytest.approx(2.0)


def test_cvdd_formula():
    idx = pd.date_range("2009-01-03", periods=2)
    out = val.cvdd(pd.Series([6e6, 6e6], idx), pd.Series([2.0, 4.0], idx))
    assert list(out) == pytest.approx([2.0, 3.0])


def test_valuation_has_no_lookahead():
    raw = raw_frame()
    base = val.readings(raw)
    shocked = raw.copy()
    k = 1000
    shocked.iloc[k:] *= 3.0
    pd.testing.assert_frame_equal(base.iloc[:k], val.readings(shocked).iloc[:k])
    for fn, a, b in ((val.mvrv_z, "market_cap", "realized_cap"), (val.cvdd, "market_cap", "price_close")):
        pd.testing.assert_series_equal(fn(raw[a], raw[b]).iloc[:k], fn(shocked[a], shocked[b]).iloc[:k])


def test_latest_has_three_cards():
    out = val.latest(val.readings(raw_frame()))
    assert set(out["cards"]) == {"mvrv", "mvrv_z", "price_cvdd"}
    assert all(0 <= c["pct"] <= 1 for c in out["cards"].values())


def test_parse_series_maps_positions_to_dates():
    s = bitview.parse_series({"index": "day1", "start": 0, "data": [None, 1.0, 2.0]})
    assert s.index[0] == pd.Timestamp("2009-01-01") and s.index[-1] == pd.Timestamp("2009-01-03")
    assert np.isnan(s.iloc[0]) and s.iloc[2] == 2.0
    with pytest.raises(ValueError, match="day1"):
        bitview.parse_series({"index": "week1", "start": 0, "data": []})


def fake_api(df):
    def get(url):
        name = url.split("/")[-2]
        pad = (df.index[0] - bitview.EPOCH).days
        return {"index": "day1", "start": pad, "data": df[name].where(df[name].notna(), None).tolist()}
    return get


def test_load_drops_current_day_and_caches(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    df = raw_frame(end=today, n=4200)
    out = bitview.load_bitview(refresh=True, get=fake_api(df))
    assert out.index[-1] == today - pd.Timedelta(days=1)
    assert (tmp_path / bitview.CACHE).exists()


def test_load_rejects_series_that_disagree(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    df = raw_frame(end=today, n=4200)
    df["cvdd"] *= 1.05
    with pytest.raises(RuntimeError, match="cvdd"):
        bitview.load_bitview(refresh=True, get=fake_api(df))
    assert not (tmp_path / bitview.CACHE).exists()


def _cache(tmp_path, monkeypatch, end):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    raw_frame(end=end, n=400).to_csv(tmp_path / bitview.CACHE)


def _offline(url):
    raise OSError("offline")


def test_fallback_uses_fresh_cache_without_network(tmp_path, monkeypatch):
    yesterday = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=1)
    _cache(tmp_path, monkeypatch, yesterday)
    df, stale = bitview.load_with_fallback(refresh=True, get=_offline)
    assert df.index[-1] == yesterday and stale is False


def test_fallback_returns_old_cache_as_stale(tmp_path, monkeypatch):
    old = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=5)
    _cache(tmp_path, monkeypatch, old)
    df, stale = bitview.load_with_fallback(refresh=False, get=_offline)
    assert df.index[-1] == old and stale is True


def test_fallback_raises_without_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    with pytest.raises(OSError):
        bitview.load_with_fallback(refresh=False, get=_offline)


def test_manifest_lists_source_versions_and_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    df = raw_frame(end=today, n=4200)
    api = fake_api(df)
    bitview.load_bitview(refresh=True, get=lambda url: {**api(url), "version": 7})
    out = tmp_path / "MANIFEST.md"
    bitview.write_manifest(out)
    text = out.read_text(encoding="utf-8")
    assert bitview.SOURCE in text and "SHA256" in text and "mvrv_z: 7" in text


def _phase7():
    import importlib.util
    path = Path(__file__).resolve().parents[1] / "scripts" / "phase7_valuation.py"
    spec = importlib.util.spec_from_file_location("phase7_valuation", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("ci_hi,rho,p,expected", [
    (-0.01, -0.3, 0.001, "INFORMATIVE"),   # 0.001 x 18 = 0.018 < 0.05
    (-0.01, -0.3, 0.004, "WEAK"),          # 0.004 x 18 = 0.072: Bonferroni fails, CI holds
    (0.02, -0.3, 0.001, "WEAK"),           # rank holds, CI fails
    (0.02, 0.3, 0.001, "NONE"),            # wrong sign
    (0.02, -0.1, 0.5, "NONE"),
])
def test_phase7_verdict_uses_bonferroni_18(ci_hi, rho, p, expected):
    assert _phase7().verdict(ci_hi, rho, p, n_tests=18) == expected
