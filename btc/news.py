"""Bitcoin and macro headlines from public RSS feeds, tagged by topic.

Headlines are real items from the feeds below, never generated. Each item gets
topic tags from keyword rules and a one-line, topic-level note on why that kind
of news tends to matter for BTC. The notes are general context, not a claim
about what this particular story will do to the price.
"""
from __future__ import annotations

import email.utils
import hashlib
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from .data import DATA_DIR

FEEDS = {
    "CoinDesk": ("https://www.coindesk.com/arc/outboundfeeds/rss/", "crypto"),
    "Cointelegraph": ("https://cointelegraph.com/rss", "crypto"),
    "Decrypt": ("https://decrypt.co/feed", "crypto"),
    "Bitcoin Magazine": ("https://bitcoinmagazine.com/.rss/full/", "crypto"),
    "Yahoo Finance": ("https://feeds.finance.yahoo.com/rss/2.0/headline?s=BTC-USD&region=US&lang=en-US", "crypto"),
    "Federal Reserve": ("https://www.federalreserve.gov/feeds/press_all.xml", "macro"),
    "Google News": ("https://news.google.com/rss/search?q=(%22federal+reserve%22+OR+%22treasury+yields%22+OR+%22US+inflation%22+OR+%22dollar+index%22)+when:3d&hl=en-US&gl=US&ceid=US:en", "macro"),
}
# Public home page of each feed, shown as the source credit.
FEED_HOMES = {
    "CoinDesk": "https://www.coindesk.com", "Cointelegraph": "https://cointelegraph.com",
    "Decrypt": "https://decrypt.co", "Bitcoin Magazine": "https://bitcoinmagazine.com",
    "Yahoo Finance": "https://finance.yahoo.com", "Federal Reserve": "https://www.federalreserve.gov",
    "Google News": "https://news.google.com",
}
MAX_BYTES = 2_000_000


def _domain(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def feed_list(status: dict | None = None) -> list[dict]:
    """Every feed with its site, type and last fetch status, for the source credits on the page."""
    status = status or {}
    return [{"name": n, "kind": k, "url": FEED_HOMES.get(n, u), "site": _domain(FEED_HOMES.get(n, u)),
             "status": status.get(n, "not fetched")} for n, (u, k) in FEEDS.items()]
MAX_AGE_DAYS = 7

# topic -> (keyword pattern, why this kind of news tends to matter for BTC)
TOPICS = {
    "ETF flows": (r"\betfs?\b|blackrock|\bibit\b|fidelity|grayscale|spot fund|\binflows?\b|\boutflows?\b",
                  "ETF flows are the largest visible source of new spot demand since 2024."),
    "Fed and rates": (r"\bfed\b|federal reserve|fomc|rate cut|rate hike|interest rate|powell|monetary policy",
                      "Rate expectations move global liquidity, which BTC has tended to follow."),
    "Inflation": (r"\binflation\b|\bcpi\b|\bpce\b|consumer prices",
                  "Hotter inflation usually means tighter policy for longer."),
    "Dollar and yields": (r"\bus dollar\b|dollar index|\bdxy\b|treasury yields?|treasuries|bond yields?|\byields?\b|greenback",
                          "A stronger dollar and higher real yields have been headwinds for BTC."),
    "Jobs and growth": (r"jobs report|payrolls|unemployment|\bgdp\b|recession",
                        "Growth data shifts rate expectations and risk appetite."),
    "Regulation": (r"\bsec\b|\bregulat|lawsuit|congress|senate|\bbill\b|stablecoin law|\bcftc\b|\bban(s|ned|ning)?\b",
                   "Rules change who can buy, hold, or list BTC."),
    "Corporate treasuries": (r"\bmicrostrategy\b|\bsaylor\b|\bmstr\b|\bstrategy(['’]s)? (buys?|bought|purchase|adds?|bitcoin|btc|stock|shares)|treasury compan|corporate (bitcoin|treasur)|bitcoin.{0,30}balance sheet",
                             "Companies buying with borrowed or raised money add demand and leverage."),
    "Mining": (r"\bmin(er|ers|ing|es)\b|hash ?rate|difficulty|halving",
               "Miners are steady sellers; their stress or comfort changes supply pressure."),
    "Leverage and liquidations": (r"liquidat|\bleverag|open interest|funding rate|(bitcoin|btc|crypto) (futures|options)|options expir",
                                  "Crowded leverage turns small moves into fast ones."),
    "Security and hacks": (r"hack|exploit|stolen|breach|scam",
                           "Large thefts can force selling and dent confidence."),
    "Institutions and banks": (r"\bbank\b|jpmorgan|goldman|morgan stanley|custody|institutional",
                               "Bank access widens the pool of buyers who can hold BTC."),
}
# Macro items must be about the US economy or markets that BTC trades against.
MACRO_FILTER = (r"\bfed\b|federal reserve|fomc|powell|\bus (inflation|economy|jobs|gdp|cpi|pce|dollar)\b|"
                r"\bpce\b|\bcpi\b|payrolls|treasury yields?|treasuries|dollar index|\bdxy\b|wall street|"
                r"\bus (stocks|rates|yields)\b|interest rates?|rate (cut|hike)s?|bitcoin|crypto")
MACRO_EXCLUDE = (r"australian|aussie|ringgit|rupee|\byen\b|\beuro\b|loonie|kiwi|\brba\b|\becb\b|\bboj\b|"
                 r"\brand\b|\bpound\b|sterling|new zealand|\bpeso\b|\byuan\b|\bwon\b|african markets")
BTC_FILTER = r"bitcoin|\bbtc\b|crypto|etf|stablecoin|miner|blockchain"
MAX_PER_SOURCE = 4


def _text(el, tag: str) -> str:
    node = el.find(tag)
    return (node.text or "").strip() if node is not None and node.text else ""


def _clean(s: str) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return re.sub(r"\s+", " ", s).strip()


def parse_feed(raw: bytes, source: str, kind: str) -> list[dict]:
    """Parse an RSS 2.0 document into items. Unknown or broken items are skipped."""
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        title = _clean(_text(it, "title"))
        link = _text(it, "link")
        pub = _text(it, "pubDate")
        if not title or not link or not pub:
            continue
        try:
            when = email.utils.parsedate_to_datetime(pub)
        except (TypeError, ValueError):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        src, site_url = source, FEED_HOMES.get(source, link)
        s_el = it.find("source")
        if s_el is not None and s_el.text:  # aggregators name the original outlet here
            src = s_el.text.strip()
            site_url = s_el.get("url") or site_url
            title = re.sub(r"\s+-\s+" + re.escape(src) + r"$", "", title)
        out.append({"title": title, "link": link, "source": src, "feed": source, "kind": kind,
                    "site": _domain(site_url), "site_url": site_url,
                    "published": when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return out


def tag(item: dict) -> dict:
    text = item["title"].lower()
    topics = [t for t, (pat, _) in TOPICS.items() if re.search(pat, text)]
    item = dict(item)
    item["topics"] = topics
    item["why"] = TOPICS[topics[0]][1] if topics else ""
    item["id"] = hashlib.sha1(item["link"].encode()).hexdigest()[:10]
    return item


OFF_TOPIC = r"\bxrp\b|\bripple (labs|['’]s)\b|\bsolana\b|\bethereum\b|credit card"
NAMES_BTC = r"bitcoin|\bbtc\b"


def is_clean_title(title: str) -> bool:
    """False when a title carries letters outside Latin scripts (feeds sometimes append junk text)."""
    return not any(c.isalpha() and ord(c) >= 0x250 for c in title)


def relevant(item: dict) -> bool:
    text = item["title"].lower()
    if not is_clean_title(item["title"]):
        return False
    # other-coin filter applies to crypto feeds only; "credit card" and "ripple" are ordinary words in macro news
    if item["kind"] != "macro" and re.search(OFF_TOPIC, text) and not re.search(NAMES_BTC, text):
        return False
    if item["kind"] == "macro":
        if not item["source"].isascii():  # Google News mirrors in other scripts repeat wire stories
            return False
        return bool(re.search(MACRO_FILTER, text)) and not re.search(MACRO_EXCLUDE, text)
    btc_topics = [t for t in item.get("topics", []) if t != "Security and hacks"]
    return bool(re.search(BTC_FILTER, text)) or bool(btc_topics)


def _norm(title: str) -> str:
    """Key for duplicate detection: the first five words, so reworded wire copies collapse."""
    words = re.sub(r"[^a-z0-9 ]", "", title.lower()).split()
    return " ".join(words[:5])


def collect(raw_items: list[dict], now: datetime | None = None, limit: int = 60) -> list[dict]:
    """Tag, filter, de-duplicate, keep the last week, newest first."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    seen, out, per_source = set(), [], {}
    for it in sorted(raw_items, key=lambda x: x["published"], reverse=True):
        if per_source.get(it["source"], 0) >= MAX_PER_SOURCE and it["kind"] == "macro":
            continue
        when = datetime.strptime(it["published"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if when < cutoff or when > now + timedelta(hours=1):
            continue
        key = _norm(it["title"])
        if key in seen:
            continue
        t = tag(it)
        if not relevant(t):
            continue
        seen.add(key)
        per_source[it["source"]] = per_source.get(it["source"], 0) + 1
        out.append(t)
    return out[:limit]


def fetch_all(timeout: int = 20) -> tuple[list[dict], dict]:
    """Download every feed. Returns (items, status per feed). One broken feed does not stop the rest."""
    items, status = [], {}
    for name, (url, kind) in FEEDS.items():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 btc-risk-lab"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("feed larger than 2 MB")
            got = parse_feed(raw, name, kind)
            items += got
            status[name] = f"ok ({len(got)})"
        except Exception as exc:
            status[name] = f"failed: {type(exc).__name__}"
    return items, status


def load_news(refresh: bool = False) -> dict:
    """Cached news. Returns {"fetched", "status", "items"}; an empty item list if nothing is cached yet."""
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / "news.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    raw, status = fetch_all()
    if not raw and path.exists():  # every feed failed: keep the last good copy
        cached = json.loads(path.read_text(encoding="utf-8"))
        cached["status"] = status
        return cached
    doc = {"fetched": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "status": status, "feeds": feed_list(status), "items": collect(raw)}
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return doc
