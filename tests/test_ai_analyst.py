import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import ai_analyst  # noqa: E402


def payload(trend="down", score=87.0):
    return {
        "meta": {"asof": "2026-11-23"},
        "now": {"price": 61211.0, "ath": 124753.0, "drawdown": -0.51,
                "returns": {"7d": -0.056, "30d": -0.242, "90d": -0.221, "365d": -0.295},
                "risk": {"trend": trend, "ma200": 72232.0, "vol_30d": 0.47, "vol_pct_2y": 0.77, "risk_score": score,
                         "var95_1d_hist_365": 0.036, "var99_1d_hist_365": 0.057, "var99_1d_cf_365": 0.091,
                         "var99_breaches_365": 1},
                "cycle": {"day": 947, "multiple": 0.94, "prior": {"2016": 5.6, "2020": 1.9}}},
        "participants": {"groups": {
            "holders": {"mvrv": 1.15, "realized_price": 53152.0, "price_vs_realized": 0.15},
            "exchanges": {"exchange_supply_btc": 2.71e6, "exchange_share": 0.135, "chg30_share_of_supply": 0.0011},
            "miners": {"puell": 0.95, "hash_state": "expanding", "fee_share": 0.01},
            "network": {"active_addr_growth": 0.029, "funded_addr_growth90": 0.005},
            "supply": {"inflation_ann": 0.0081}}},
        "scenarios": {"summary": {"base": {"p5_price": 32000.0, "p50_price": 70000.0, "p95_price": 160000.0,
                                           "prob_dd_30": 0.68, "prob_dd_50": 0.18, "prob_below_start": 0.38}},
                      "assumptions": {"base": {"drift": 0.15},
                                      "fundamentals": {"drift": 0.23, "tilt": 0.08, "components": [
                                          {"name": "Valuation", "tilt": 0.118, "why": "below its long-run median"}]}}},
        "evidence": {"strategies": [{"id": "S1", "verdict": "FAIL"}]},
    }


NEWS = {"fetched": "2026-11-25T06:00:00Z", "items": [
    {"id": "abc", "title": "Fed signals December hike", "source": "Reuters", "published": "2026-11-25T05:00:00Z",
     "topics": ["Fed and rates"], "why": "Rate expectations move liquidity."}]}


def test_rule_based_matches_schema_shape_and_labels_itself():
    out = ai_analyst.rule_based(payload(), NEWS)
    assert set(ai_analyst.SCHEMA["required"]) <= set(out)
    assert out["source"] == "rules" and out["stance"] == "Cautious" and out["confidence"] == "low"
    assert [s["title"] for s in out["sections"]] == ["Market", "Fundamentals", "News and macro", "Risks"]
    assert "does not read the articles" in out["note"]
    assert ai_analyst.rule_based(payload("up", 30.0), {"items": []})["stance"] == "Constructive"


def _exchange_watch(p):
    return [w for w in ai_analyst.rule_based(p, NEWS)["watch"] if "exchange balances" in w]


def test_watch_rising_exchange_balances():
    assert _exchange_watch(payload()) == [
        "Whether exchange balances keep rising (selling pressure) or turn down (accumulation)."]


def test_watch_falling_exchange_balances():
    p = payload()
    p["participants"]["groups"]["exchanges"]["chg30_share_of_supply"] = -0.002
    assert _exchange_watch(p) == [
        "Whether exchange balances keep falling (accumulation) or turn up (selling pressure)."]


def test_watch_without_onchain_has_no_exchange_sentence():
    p = payload()
    del p["participants"]
    assert _exchange_watch(p) == []


def test_risk_sentence_gives_both_tail_numbers():
    risks = next(s["body"] for s in ai_analyst.rule_based(payload(), NEWS)["sections"] if s["title"] == "Risks")
    assert "5.7%" in risks and "9.1%" in risks and "1 day" in risks


def test_brief_contains_numbers_and_headline_ids():
    brief = ai_analyst.build_brief(payload(), NEWS)
    assert "61211" in brief and "MVRV 1.15" in brief and "[abc]" in brief and "Valuation +0.118" in brief


def test_analyze_falls_back_and_caches(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_analyst, "DATA_DIR", tmp_path)

    def no_claude(brief):
        raise ModuleNotFoundError("No module named 'anthropic'")

    monkeypatch.setattr(ai_analyst, "ask_claude", no_claude)
    out = ai_analyst.analyze(payload(), NEWS, refresh=True)
    assert out["source"] == "rules" and "not installed" in out["fallback_reason"]
    cached = json.loads((tmp_path / "ai_analysis.json").read_text())
    assert cached["key"] == "2026-11-23|2026-11-25T06:00:00Z"
    # a cached Claude result is kept until the next refresh
    monkeypatch.setattr(ai_analyst, "ask_claude", lambda b: {"stance": "Neutral", "headline": "h", "sections": [],
                                                             "watch": [], "news_notes": [], "confidence": "medium",
                                                             "source": "claude", "model": "m", "note": ""})
    ai_analyst.analyze(payload(), NEWS, refresh=True)
    assert ai_analyst.analyze(payload(), {"fetched": "later", "items": []})["source"] == "claude"


VAL = {"asof": "2026-11-29", "stale": False, "price": 59191.0, "cvdd": 48957.0, "realized_price": 52969.0,
       "cards": {"mvrv": {"value": 1.117, "chg7d": -0.03, "pct": 0.167},
                 "mvrv_z": {"value": 0.201, "chg7d": -0.05, "pct": 0.175},
                 "price_cvdd": {"value": 1.209, "chg7d": -0.04, "pct": 0.017}}}


def test_valuation_sentence_says_untested():
    p = payload() | {"valuation": VAL}
    fund = next(s["body"] for s in ai_analyst.rule_based(p, NEWS)["sections"] if s["title"] == "Fundamentals")
    assert "MVRV Z-score 0.20" in fund and "18th percentile" in fund and "untested" in fund
    brief = ai_analyst.build_brief(p, NEWS)
    assert "MVRV Z-score 0.20" in brief and "CVDD 48957" in brief and "untested" in brief


def test_no_valuation_sentence_when_missing():
    p = payload() | {"valuation": {"error": "down"}}
    fund = next(s["body"] for s in ai_analyst.rule_based(p, NEWS)["sections"] if s["title"] == "Fundamentals")
    assert "CVDD" not in fund and "CVDD" not in ai_analyst.build_brief(p, NEWS)


def test_valuation_sentence_reports_test_result():
    p = payload() | {"valuation": VAL | {"verdicts": {"mvrv": "NONE", "mvrv_z": "NONE", "price_cvdd": "NONE"}}}
    s = ai_analyst.valuation_sentence(p["valuation"])
    assert "untested" not in s and "no link" in s
