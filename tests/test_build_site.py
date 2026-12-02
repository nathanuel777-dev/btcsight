import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from btc import ai_analyst, data  # noqa: E402

spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
build_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_site)


def frame(end: str, n: int = 50) -> pd.DataFrame:
    idx = pd.date_range(end=end, periods=n, freq="D")
    return pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 100.0, "Volume": 1.0}, index=idx)


def test_check_fresh_rejects_stale_and_empty():
    data.check_fresh(frame("2026-11-26"), today=pd.Timestamp("2026-11-28"))
    with pytest.raises(RuntimeError, match="days old"):
        data.check_fresh(frame("2026-11-20"), today=pd.Timestamp("2026-11-28"))
    with pytest.raises(RuntimeError, match="no rows"):
        data.check_fresh(frame("2026-11-26").iloc[:0])


def test_price_fallback_chain(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_DIR", tmp_path)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    fresh = frame(str((today - pd.Timedelta(days=1)).date()))

    def yahoo_down(start):
        raise ConnectionError("rate limited")

    monkeypatch.setattr(data, "_load_yahoo", yahoo_down)
    monkeypatch.setattr(data, "_load_coinmetrics", lambda start: fresh)
    monkeypatch.setattr(data, "_load_binance", lambda start: pytest.fail("should not reach Binance"))
    out = data.load_btc(refresh=True)
    assert len(out) == len(fresh)
    assert "CoinMetrics" in (tmp_path / "btc_source.txt").read_text()

    stale = frame(str((today - pd.Timedelta(days=10)).date()))
    monkeypatch.setattr(data, "_load_coinmetrics", lambda start: stale)
    monkeypatch.setattr(data, "_load_binance", lambda start: stale)
    with pytest.raises(RuntimeError, match="every price source failed"):
        data.load_btc(refresh=True)


def _payload(asof):
    return {"meta": {"asof": asof}}


def test_claude_result_reused_within_the_same_day(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_analyst, "DATA_DIR", tmp_path)
    calls = []

    def fake_claude(brief):
        calls.append(1)
        return {"stance": "Neutral", "headline": "h", "sections": [], "watch": [], "news_notes": [],
                "confidence": "low", "source": "claude", "model": "m", "note": ""}

    monkeypatch.setattr(ai_analyst, "ask_claude", fake_claude)
    monkeypatch.setattr(ai_analyst, "build_brief", lambda p, n: "brief")
    ai_analyst.analyze(_payload("2026-11-26"), {"fetched": "t1"}, refresh=True, reuse_same_day=True)
    ai_analyst.analyze(_payload("2026-11-26"), {"fetched": "t2"}, refresh=True, reuse_same_day=True)
    assert len(calls) == 1  # same daily close: no second paid call
    ai_analyst.analyze(_payload("2026-11-27"), {"fetched": "t3"}, refresh=True, reuse_same_day=True)
    assert len(calls) == 2  # new daily close: one new call
    ai_analyst.analyze(_payload("2026-11-27"), {"fetched": "t4"}, refresh=True)
    assert len(calls) == 3  # a manual update still asks again


def test_stamp_assets_adds_content_hashes(tmp_path, monkeypatch):
    for name in build_site.ASSETS:
        (tmp_path / name).write_text(f"/* {name} */")
    index = tmp_path / "index.html"
    index.write_text('<link href="styles.css"><script src="live.js"></script><script src="app.js"></script>'
                     '<script src="https://unpkg.com/x/app.js"></script>')
    monkeypatch.setattr(build_site, "WEB", tmp_path)
    build_site.stamp_assets(index)
    first = index.read_text()
    assert 'href="styles.css?v=' in first and 'src="live.js?v=' in first and 'src="app.js?v=' in first
    assert "https://unpkg.com/x/app.js" in first  # third-party URLs untouched
    (tmp_path / "app.js").write_text("/* changed */")
    build_site.stamp_assets(index)  # re-stamping replaces the old hash instead of stacking
    second = index.read_text()
    assert second.count("app.js?v=") == 1 and second != first


def test_public_build_has_no_fallback_reason(tmp_path, monkeypatch):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def fake_write_payload(**kwargs):
        doc = {"meta": {"asof": today, "generated": f"{today} 00:00 UTC"}, "now": {"price": 60000.0},
               "market": {"price": [1.0] * 4000}, "participants": {"groups": {}},
               "scenarios": {"fans": {"base": {}}}, "news": {"items": []},
               "analysis": {"source": "rules", "fallback_reason": "No Claude credentials found."}}
        (tmp_path / "data.json").write_text(json.dumps(doc), encoding="utf-8")

    monkeypatch.setattr(build_site, "WEB", tmp_path)
    monkeypatch.setattr(build_site, "OUTPUTS", tmp_path)
    monkeypatch.setattr(build_site.web_export, "write_payload", fake_write_payload)
    assert build_site.main(30) == 0
    d = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    assert d["analysis"]["source"] == "rules" and "fallback_reason" not in d["analysis"]


def test_share_image_is_1200_by_630(tmp_path):
    import matplotlib.image as mpimg
    d = {"meta": {"asof": "2026-11-29"}, "now": {"price": 59321.0, "drawdown": -0.52},
         "market": {"dates": [f"2026-{m:02d}-01" for m in range(1, 12)], "price": [90000.0 - 3000 * i for i in range(11)]},
         "evidence": {"strategies": [{"verdict": "FAIL"}] * 3}}
    out = tmp_path / "og.png"
    build_site.draw_og(d, out)
    assert mpimg.imread(out).shape[:2] == (630, 1200)


def test_share_image_text_never_invents_a_rule_count():
    d = {"meta": {"asof": "2026-11-29"}, "now": {"price": 59321.0, "drawdown": -0.52}}
    assert not any("rules" in line for line in build_site.og_lines(d))
    d["evidence"] = {"strategies": [{"verdict": "FAIL"}, {"verdict": "FAIL"}, {"verdict": "PASS"}]}
    assert "1 of 3 rules passed in testing" in build_site.og_lines(d)


def test_validate_blocks_broken_builds():
    now = datetime(2026, 11, 28, 3, tzinfo=timezone.utc)
    good = {"meta": {"asof": "2026-11-27"}, "now": {"price": 60000.0}, "market": {"price": [1.0] * 4000},
            "participants": {"groups": {}}, "scenarios": {"fans": {"base": {}}}, "analysis": {"source": "rules"}}
    assert build_site.validate(good, now) == []
    stale = json.loads(json.dumps(good)) | {"meta": {"asof": "2026-11-20"}}
    assert any("days old" in p for p in build_site.validate(stale, now))
    broken = json.loads(json.dumps(good)) | {"participants": {"error": "timeout"}, "now": {"price": None}}
    problems = build_site.validate(broken, now)
    assert any("on-chain" in p for p in problems) and any("price" in p for p in problems)


def test_valuation_error_never_blocks_a_build():
    now = datetime(2026, 11, 28, 3, tzinfo=timezone.utc)
    d = {"meta": {"asof": "2026-11-27"}, "now": {"price": 60000.0}, "market": {"price": [1.0] * 4000},
         "participants": {"groups": {}}, "scenarios": {"fans": {"base": {}}}, "analysis": {"source": "rules"},
         "valuation": {"error": "bitview down"}}
    assert build_site.validate(d, now) == []


@pytest.mark.parametrize("value,expected", [
    ("https://buttondown.com/api/emails/embed-subscribe/btcsight", "https://buttondown.com/api/emails/embed-subscribe/btcsight"),
    ("  https://buttondown.com/api/emails/embed-subscribe/btcsight \n", "https://buttondown.com/api/emails/embed-subscribe/btcsight"),
    ("", None),
    (None, None),
    ("http://buttondown.com/api/emails/embed-subscribe/x", None),       # not https
    ("https://evil.example/buttondown.com/x", None),                    # wrong host
    ('https://buttondown.com/x" onmouseover="alert(1)', None),          # breaks out of the attribute
])
def test_waitlist_url_only_accepts_buttondown_https(value, expected):
    assert build_site.waitlist_url(value) == expected


def test_landing_page_has_no_banned_words():
    import re
    banned = r"buy zone|sell zone|undervalued|overvalued|cheaper|richer|top signal|bottom signal|\bproves?\b|\bpredicts?\b|guarantee"
    for name in ("landing.html", "landing.js"):
        text = (build_site.WEB / name).read_text(encoding="utf-8")
        assert not re.search(banned, text, re.I), name
