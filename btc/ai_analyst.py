"""A written read of the dashboard: by Claude when available, by fixed rules otherwise.

Claude gets the same numbers and headlines shown on the page and returns structured JSON.
It runs only when the `anthropic` package is installed and credentials resolve
(ANTHROPIC_API_KEY, or an `ant auth login` profile). Every call costs money, so the
result is cached in data/ai_analysis.json and only redone on "Update data".

Without Claude, `rule_based` writes the same sections from the numbers alone and says so.
Neither version is investment advice, and the page labels which one you are reading.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone

from .data import DATA_DIR
from .news import TOPICS

TOPIC_WHY = {k: v[1] for k, v in TOPICS.items()}

MODEL = "claude-opus-5-5"
CACHE = "ai_analysis.json"
NOTE = ("A reading of the numbers and headlines on this page, not investment advice. "
        "The project's own tests found no reliable timing signal in these indicators.")

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["stance", "headline", "sections", "watch", "news_notes", "confidence"],
    "properties": {
        "stance": {"type": "string", "enum": ["Cautious", "Neutral", "Constructive"]},
        "headline": {"type": "string"},
        "sections": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False, "required": ["title", "body"],
                "properties": {"title": {"type": "string", "enum": ["Market", "Fundamentals", "News and macro", "Risks"]},
                               "body": {"type": "string"}},
            },
        },
        "watch": {"type": "array", "items": {"type": "string"}},
        "news_notes": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False, "required": ["id", "effect", "note"],
                "properties": {"id": {"type": "string"},
                               "effect": {"type": "string", "enum": ["supportive", "negative", "neutral"]},
                               "note": {"type": "string"}},
            },
        },
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    },
}

SYSTEM = """You are a careful Bitcoin market analyst writing the commentary panel of a research dashboard.
You receive the dashboard's own numbers and a list of recent headlines (title, source, time, id).

Write for an informed individual investor. Plain English, short sentences, specific numbers from the brief.
Sections: Market (price, trend, volatility, drawdown), Fundamentals (holders, exchange balances, miners,
network, supply, and the fundamentals Monte Carlo case), News and macro (what the headlines say about rates,
inflation, the dollar, ETF flows, regulation and how that links to BTC), Risks (the main ways this goes wrong,
using the scenario drawdown probabilities). Each section 2 to 4 sentences.

Rules:
- Use only facts in the brief. You only have headlines, not articles: do not invent details beyond the title.
- The project's backtests found no reliable timing edge in trend, risk score or on-chain signals. Do not
  present any indicator as predictive. Frame scenario ranges as ranges, not forecasts.
- stance is your overall read of conditions (Cautious, Neutral, Constructive), not a trade instruction.
- watch: 3 to 5 concrete things that would change the read, each one sentence with a level or event.
- news_notes: for the 6 to 10 most relevant headlines, give the id, whether it is supportive, negative or
  neutral for BTC, and a one-sentence note on why.
- confidence reflects how clear the picture is, and is rarely high.
- Never give personal financial advice or tell the reader to buy or sell.
- Never judge bitcoin's price as too low or too high, and never present any reading as a zone or a signal
  to enter or exit. Describe valuation readings by their percentile against their own history only."""


def _cache_path():
    return DATA_DIR / CACHE


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def valuation_sentence(v: dict | None) -> str | None:
    """One neutral sentence on the cycle valuation readings, or None when they are missing."""
    if not v or "cards" not in v:
        return None
    c = v["cards"]
    pc = lambda k: "n/a" if c[k]["pct"] is None else _ordinal(round(c[k]["pct"] * 100)) + " percentile"
    ver = v.get("verdicts") or {}
    if not ver:
        result = "are untested here as a guide to future returns"
    elif all(x == "NONE" for x in ver.values()):
        result = ("showed no link to the next 30 or 90 days of returns in pre-registered tests on 2015 to 2025 data")
    else:
        result = "showed at most a weak link to the next 30 or 90 days of returns in pre-registered tests"
    return (f"Cycle valuation (Bitview data, {v['asof']}): MVRV Z-score {c['mvrv_z']['value']:.2f} "
            f"({pc('mvrv_z')} of its history), price {c['price_cvdd']['value']:.2f}x CVDD {v['cvdd']:.0f} "
            f"({pc('price_cvdd')}). These readings move together and {result}.")


def build_brief(payload: dict, news: dict, max_items: int = 40) -> str:
    """Compact text of the dashboard state plus headlines, for Claude."""
    n, P, S = payload["now"], payload.get("participants", {}), payload["scenarios"]
    lines = [f"As of {payload['meta']['asof']} (daily close, Yahoo BTC-USD).",
             f"Price {n['price']:.0f} USD; {n['drawdown']:.1%} from the all-time high {n['ath']:.0f}.",
             "Returns: " + ", ".join(f"{k} {v:+.1%}" for k, v in n["returns"].items() if v is not None) + ".",
             f"Trend {n['risk']['trend']} vs 200-day average {n['risk']['ma200']:.0f}. 30-day vol {n['risk']['vol_30d']:.0%} "
             f"({n['risk']['vol_pct_2y']:.0%} percentile of two years). Risk score {n['risk']['risk_score']:.0f}/100.",
             f"Halving cycle day {n['cycle']['day']}, price {n['cycle']['multiple']:.2f}x the halving-day price; "
             + ", ".join(f"{k} cycle was {v:.2f}x on the same day" for k, v in n["cycle"]["prior"].items()) + "."]
    if P and "groups" in P:
        g = P["groups"]
        lines += [
            f"Holders: MVRV {g['holders']['mvrv']:.2f}, realized price {g['holders']['realized_price']:.0f}, "
            f"price {g['holders']['price_vs_realized']:+.0%} vs realized.",
            f"Exchanges: {g['exchanges']['exchange_supply_btc']:.0f} BTC held ({g['exchanges']['exchange_share']:.1%} of supply); "
            f"30-day change {g['exchanges']['chg30_share_of_supply']:+.2%} of supply.",
            f"Miners: Puell {g['miners']['puell']:.2f}; hash rate {g['miners']['hash_state']}; fees {g['miners']['fee_share']:.1%} of revenue.",
            f"Network: active addresses {g['network']['active_addr_growth']:+.1%} vs yearly average; "
            f"funded addresses {g['network']['funded_addr_growth90']:+.2%} over 90 days.",
            f"Supply: inflation {g['supply']['inflation_ann']:.2%} a year.",
        ]
    vs = valuation_sentence(payload.get("valuation"))
    if vs:
        lines.append(vs)
    lines.append("Monte Carlo 12-month cases (resampled history, assumed drift; ranges, not forecasts):")
    for k, s in S["summary"].items():
        a = S["assumptions"].get(k, {})
        lines.append(f"- {k}: assumed log drift {a.get('drift', 0):+.2f}; median {s['p50_price']:.0f}, 5-95% "
                     f"{s['p5_price']:.0f} to {s['p95_price']:.0f}; P(30% fall) {s['prob_dd_30']:.0%}, "
                     f"P(50% fall) {s['prob_dd_50']:.0%}; P(ends lower) {s['prob_below_start']:.0%}.")
    f = S["assumptions"].get("fundamentals")
    if f and f.get("components"):
        lines.append("Fundamentals case tilts: " + "; ".join(f"{c['name']} {c['tilt']:+.3f} ({c['why']})" for c in f["components"]))
    ev = payload.get("evidence", {})
    if ev.get("strategies"):
        lines.append("Backtests 2015-2025: " + ", ".join(f"{s['id']} {s['verdict']}" for s in ev["strategies"])
                     + ". No on-chain signal passed the pre-registered information test.")
    lines.append(f"Headlines (newest first, fetched {news.get('fetched', 'n/a')}):")
    for it in news.get("items", [])[:max_items]:
        tags = ", ".join(it.get("topics", [])) or "untagged"
        lines.append(f"[{it['id']}] {it['published'][:16]}Z | {it['source']} | {tags} | {it['title']}")
    return "\n".join(lines)


def rule_based(payload: dict, news: dict) -> dict:
    """Same shape as the Claude output, written from fixed rules. Does not read the articles."""
    n, rk, S = payload["now"], payload["now"]["risk"], payload["scenarios"]
    P = payload.get("participants", {})
    down = rk["trend"] == "down"
    if down and rk["risk_score"] >= 60:
        stance = "Cautious"
    elif not down and rk["risk_score"] < 40:
        stance = "Constructive"
    else:
        stance = "Neutral"
    dd = -n["drawdown"]
    headline = (f"BTC is {dd:.0%} below its high and {'below' if down else 'above'} its 200-day average; "
                f"volatility sits at the {rk['vol_pct_2y']:.0%} percentile of the past two years.")
    market = (f"Price is {n['price']:,.0f} USD, {n['returns'].get('30d', 0):+.1%} over 30 days and "
              f"{n['returns'].get('365d', 0):+.1%} over a year. The 200-day average is {rk['ma200']:,.0f}. "
              f"The risk score is {rk['risk_score']:.0f} of 100, which reflects volatility, drawdown and trend "
              "rather than a forecast.")
    fund = "On-chain data is unavailable."
    if P and "groups" in P:
        g = P["groups"]
        f = S["assumptions"].get("fundamentals", {})
        fund = (f"The average coin cost {g['holders']['realized_price']:,.0f} USD, so holders are "
                f"{g['holders']['price_vs_realized']:+.0%} on average (MVRV {g['holders']['mvrv']:.2f}). "
                f"Exchange balances moved {g['exchanges']['chg30_share_of_supply']:+.2%} of supply in 30 days. "
                f"Miner revenue is {g['miners']['puell']:.2f}x its yearly norm. "
                + (f"Together these tilt the fundamentals case by {f.get('tilt', 0):+.2f} log points a year versus base."
                   if f else ""))
    vs = valuation_sentence(payload.get("valuation"))
    if vs:
        fund = (fund + " " + vs) if fund != "On-chain data is unavailable." else vs
    items = news.get("items", [])
    top = Counter(t for it in items[:40] for t in it.get("topics", [])).most_common(3)
    if not items:
        news_body = "No headlines were loaded."
    else:
        news_body = f"{len(items)} relevant headlines in the past week."
        if top:
            news_body += (" Most common themes: " + ", ".join(f"{t} ({c})" for t, c in top) + ". "
                          + TOPIC_WHY.get(top[0][0], ""))
    base = S["summary"].get("base", {})
    risks = (f"In the base case, the simulated chance of a 30% fall from a 12-month high is {base.get('prob_dd_30', 0):.0%} "
             f"and of a 50% fall {base.get('prob_dd_50', 0):.0%}. Over the past year, a bad day (1 in 20) was a "
             f"{rk['var95_1d_hist_365']:.1%} price fall and a 1-in-100 day a {rk['var99_1d_hist_365']:.1%} fall; "
             f"a fat-tail formula puts the 1-in-100 day at {rk['var99_1d_cf_365']:.1%}, and "
             f"{rk['var99_breaches_365']} day{'' if rk['var99_breaches_365'] == 1 else 's'} in the past year fell further than that.")
    watch = [f"A close back above the 200-day average ({rk['ma200']:,.0f})." if down
             else f"A close below the 200-day average ({rk['ma200']:,.0f}).",
             "Whether US inflation and rate expectations firm or ease in the next data releases."]
    if P and "groups" in P:
        rp = P["groups"]["holders"]["realized_price"]
        watch.insert(1, f"Price versus the average cost of all coins ({rp:,.0f}); below it, most holders are at a loss.")
        if P["groups"]["exchanges"]["chg30_share_of_supply"] < 0:
            watch.append("Whether exchange balances keep falling (accumulation) or turn up (selling pressure).")
        else:
            watch.append("Whether exchange balances keep rising (selling pressure) or turn down (accumulation).")
    notes = [{"id": it["id"], "effect": "neutral", "note": it["why"]} for it in items[:8] if it.get("why")]
    return {"source": "rules", "model": None, "stance": stance, "headline": headline,
            "sections": [{"title": "Market", "body": market}, {"title": "Fundamentals", "body": fund},
                         {"title": "News and macro", "body": news_body}, {"title": "Risks", "body": risks}],
            "watch": watch, "news_notes": notes, "confidence": "low",
            "note": "Written by fixed rules from the numbers on this page; it does not read the articles. " + NOTE}


def ask_claude(brief: str) -> dict:
    """One structured-output call. Raises on any failure so the caller can fall back."""
    import anthropic

    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": brief}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("Claude's answer was cut off")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    out = json.loads(text)
    out.update({"source": "claude", "model": resp.model, "note": NOTE})
    return out


def analyze(payload: dict, news: dict, refresh: bool = False, reuse_same_day: bool = False) -> dict:
    """Cached analysis. On refresh, try Claude, then fall back to rules with the reason recorded.

    reuse_same_day: keep a Claude result written for the same daily close instead of paying for a
    new call. Used by the scheduled cloud build, which runs every 30 minutes for the news.
    """
    path = _cache_path()
    asof = payload["meta"]["asof"]
    key = f"{asof}|{news.get('fetched', '')}"
    if path.exists():
        cached = json.loads(path.read_text(encoding="utf-8"))
        same_day_claude = cached.get("source") == "claude" and str(cached.get("key", "")).startswith(asof + "|")
        if not refresh and (cached.get("source") == "claude" or cached.get("key") == key):
            return cached
        if refresh and reuse_same_day and same_day_claude:
            return cached
    try:
        out = ask_claude(build_brief(payload, news))
    except Exception as exc:  # missing package, no credentials, network, refusal: use the rules
        out = rule_based(payload, news)
        out["fallback_reason"] = _reason(exc)
    out["generated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out["key"] = key
    DATA_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def _reason(exc: Exception) -> str:
    if isinstance(exc, ModuleNotFoundError):
        return "The anthropic package is not installed."
    name = type(exc).__name__
    if name in ("AuthenticationError", "PermissionDeniedError") or "api_key" in str(exc).lower() \
            or "credentials" in str(exc).lower():
        return "No Claude credentials found. Set ANTHROPIC_API_KEY or run `ant auth login`."
    if name in ("APIConnectionError", "APITimeoutError"):
        return "Could not reach the Claude API."
    return f"Claude call failed: {name}: {str(exc)[:160]}"
