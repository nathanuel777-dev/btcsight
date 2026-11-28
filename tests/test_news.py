import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btc import news  # noqa: E402

RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>t</title>
<item><title>Bitcoin ETF outflows hit &amp; record</title><link>https://a.example/1</link>
  <pubDate>Mon, 24 Nov 2026 22:46:00 GMT</pubDate></item>
<item><title><![CDATA[<b>Fed</b> signals rate cut in December]]></title><link>https://a.example/2</link>
  <pubDate>Mon, 24 Nov 2026 20:00:00 +0000</pubDate></item>
<item><title>No date here</title><link>https://a.example/3</link></item>
<item><title>Old bitcoin story</title><link>https://a.example/4</link>
  <pubDate>Mon, 03 Nov 2026 20:00:00 GMT</pubDate></item>
</channel></rss>"""

NOW = datetime(2026, 11, 25, 6, 0, tzinfo=timezone.utc)


def test_parse_feed_cleans_and_skips_bad_items():
    items = news.parse_feed(RSS, "Test", "crypto")
    assert [i["title"] for i in items] == ["Bitcoin ETF outflows hit & record", "Fed signals rate cut in December",
                                           "Old bitcoin story"]
    assert items[0]["published"] == "2026-11-24T22:46:00Z"


def test_source_credit_uses_original_outlet():
    rss = b"""<rss version="2.0"><channel>
<item><title>Treasury yields climb after Fed minutes - WSJ</title><link>https://news.google.com/rss/articles/x</link>
  <pubDate>Mon, 24 Nov 2026 22:46:00 GMT</pubDate><source url="https://www.wsj.com">WSJ</source></item>
<item><title>Bitcoin slips</title><link>https://www.coindesk.com/markets/2026/11/24/a</link>
  <pubDate>Mon, 24 Nov 2026 21:00:00 GMT</pubDate></item></channel></rss>"""
    g = news.parse_feed(rss, "Google News", "macro")
    assert g[0]["source"] == "WSJ" and g[0]["site"] == "wsj.com" and g[0]["feed"] == "Google News"
    assert g[0]["title"] == "Treasury yields climb after Fed minutes"  # outlet suffix removed
    c = news.parse_feed(rss, "CoinDesk", "crypto")
    assert c[1]["source"] == "CoinDesk" and c[1]["site"] == "coindesk.com"
    feeds = news.feed_list({"CoinDesk": "ok (25)"})
    assert {f["name"] for f in feeds} == set(news.FEEDS)
    assert next(f for f in feeds if f["name"] == "CoinDesk")["status"] == "ok (25)"
    assert next(f for f in feeds if f["name"] == "Decrypt")["status"] == "not fetched"


def test_tags_and_why():
    t = news.tag({"title": "Bitcoin ETF outflows hit record", "link": "x", "kind": "crypto"})
    assert t["topics"][0] == "ETF flows" and t["why"]
    t = news.tag({"title": "Ethereum treasury firm sells ETH", "link": "y", "kind": "crypto"})
    assert "Dollar and yields" not in t["topics"]
    t = news.tag({"title": "CleanSpark sells more bitcoin than it mines", "link": "z", "kind": "crypto"})
    assert "Mining" in t["topics"]


def test_collect_filters_age_relevance_and_duplicates():
    raw = news.parse_feed(RSS, "Test", "crypto") + [
        {"title": "Bitcoin ETF outflows hit record again today", "link": "https://b.example/1", "source": "Other",
         "feed": "Other", "kind": "crypto", "published": "2026-11-24T23:00:00Z"},
        {"title": "Australian dollar rises after inflation surprise", "link": "https://c.example", "source": "FX",
         "feed": "Google News", "kind": "macro", "published": "2026-11-24T23:00:00Z"},
        {"title": "US inflation data due as Fed weighs December move", "link": "https://d.example", "source": "Reuters",
         "feed": "Google News", "kind": "macro", "published": "2026-11-24T21:00:00Z"},
    ]
    out = news.collect(raw, now=NOW)
    titles = [i["title"] for i in out]
    assert "Old bitcoin story" not in titles  # older than a week
    assert "Australian dollar rises after inflation surprise" not in titles  # non-US FX story
    assert "US inflation data due as Fed weighs December move" in titles
    assert sum(t.startswith("Bitcoin ETF outflows hit") for t in titles) == 1  # near-duplicate collapsed
    stamps = [i["published"] for i in out]
    assert stamps == sorted(stamps, reverse=True)


def test_load_news_keeps_cache_when_every_feed_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(news, "DATA_DIR", tmp_path)
    (tmp_path / "news.json").write_text('{"fetched": "2026-11-20T00:00:00Z", "status": {}, "items": [{"id": "a"}]}')
    monkeypatch.setattr(news, "fetch_all", lambda: ([], {"CoinDesk": "failed: URLError"}))
    doc = news.load_news(refresh=True)
    assert doc["items"] == [{"id": "a"}] and doc["status"]["CoinDesk"].startswith("failed")
