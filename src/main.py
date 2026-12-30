"""
Global Finance, Tech & Crypto News + Sentiment Aggregator (Apify Actor).

Aggregates RSS/Atom feeds across Finance, Tech/AI, Crypto, Google News search
queries, and custom feeds with zero API keys, deduplication, and deterministic
financial/market sentiment scoring.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import email.utils
import html as html_lib
import json
import logging
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore

try:
    from apify import Actor
except ImportError:  # pragma: no cover
    Actor = None  # type: ignore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("global-news-sentiment")
HEADERS = {"User-Agent": "Mozilla/5.0 GlobalNewsSentimentMonitor/1.0"}

BUILTIN_FEEDS: dict[str, list[tuple[str, str]]] = {
    "finance": [
        ("CNBC Business", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
        ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
        ("Google News Business", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en"),
    ],
    "tech": [
        ("Hacker News", "https://hnrss.org/frontpage"),
        ("TechCrunch", "https://techcrunch.com/feed/"),
        ("The Verge", "https://www.theverge.com/rss/index.xml"),
    ],
    "crypto": [
        ("Cointelegraph", "https://cointelegraph.com/rss"),
        ("Decrypt", "https://decrypt.co/feed"),
    ],
}

BULLISH_WORDS = {
    "surge", "surges", "rally", "rallies", "jump", "jumps", "soar", "soars", "gain", "gains",
    "record", "high", "beat", "beats", "growth", "profit", "profits", "upgrade", "bullish",
    "breakout", "approval", "approved", "launch", "launches", "partnership", "funding",
    "raises", "raised", "boost", "boosts", "strong", "rebound", "boom", "expansion", "win", "wins",
}
BEARISH_WORDS = {
    "plunge", "plunges", "crash", "crashes", "drop", "drops", "fall", "falls", "slump", "sink",
    "loss", "losses", "miss", "misses", "downgrade", "bearish", "hack", "hacked", "exploit",
    "lawsuit", "sues", "sued", "ban", "banned", "warning", "warns", "layoff", "layoffs",
    "recession", "default", "bankruptcy", "collapse", "fraud", "fine", "fined", "probe", "crisis",
    "risk", "tumble", "selloff", "decline", "declines", "cut", "cuts", "fear",
}


async def fetch_xml(client: Any, url: str, timeout: float = 12.0) -> str:
    if client is not None:
        r = await client.get(url, timeout=timeout, headers=HEADERS, follow_redirects=True)
        r.raise_for_status()
        return r.text
    import urllib.request

    def _sync():
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="ignore")

    return await asyncio.to_thread(_sync)


def strip_html(text: str) -> str:
    clean = html_lib.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", clean).strip()


def parse_pub_date(raw: str) -> str:
    if not raw:
        return ""
    raw = raw.strip()
    try:
        parsed = email.utils.parsedate_to_datetime(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        pass
    m = re.match(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", raw)
    if m:
        return m.group(1) + "Z"
    return raw[:19]


def score_sentiment(text: str) -> tuple[str, float, list[str]]:
    tokens = re.findall(r"[a-z]+", text.lower())
    pos_hits = [w for w in tokens if w in BULLISH_WORDS]
    neg_hits = [w for w in tokens if w in BEARISH_WORDS]
    total = len(pos_hits) + len(neg_hits)
    if total == 0:
        return "neutral", 0.0, []
    raw_score = (len(pos_hits) - len(neg_hits)) / max(total, 2)
    score = round(max(-1.0, min(1.0, raw_score)), 2)
    label = "bullish" if score >= 0.25 else ("bearish" if score <= -0.25 else "neutral")
    signals = sorted(set(pos_hits + neg_hits))[:6]
    return label, score, signals


def parse_feed(xml_text: str, source_name: str, category: str, ts_utc: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text.strip())
    except Exception:
        return rows

    def child_text(elem: ET.Element, *names: str) -> str:
        for ch in elem:
            tag = ch.tag.split("}")[-1].lower()
            if tag in names:
                if tag == "link" and ch.attrib.get("href"):
                    return ch.attrib["href"]
                if ch.text:
                    return ch.text
        return ""

    entries = [el for el in root.iter() if el.tag.split("}")[-1].lower() in ("item", "entry")]
    for el in entries[:25]:
        title = strip_html(child_text(el, "title"))
        link = child_text(el, "link").strip()
        summary = strip_html(child_text(el, "description", "summary", "content"))[:280]
        pub = parse_pub_date(child_text(el, "pubdate", "published", "updated"))
        if not title or not link:
            continue
        sentiment, score, signals = score_sentiment(f"{title}. {summary}")
        rows.append({
            "category": category,
            "source": source_name,
            "title": title,
            "summary": summary,
            "sentiment": sentiment,
            "sentimentScore": score,
            "sentimentSignals": signals,
            "publishedAtUtc": pub,
            "url": link,
            "scrapedAtUtc": ts_utc,
        })
    return rows


async def run_scan(actor_input: dict[str, Any]) -> list[dict[str, Any]]:
    cats = [str(c).strip().lower() for c in (actor_input.get("categories") or ["finance", "tech", "crypto"])]
    g_queries = [str(q).strip() for q in (actor_input.get("googleNewsQueries") or []) if str(q).strip()]
    custom_feeds = [str(u).strip() for u in (actor_input.get("customFeeds") or []) if str(u).strip()]
    keywords = [str(k).strip().lower() for k in (actor_input.get("keywords") or []) if str(k).strip()]
    max_results = int(actor_input.get("maxResults", 40) or 40)
    ts_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    targets: list[tuple[str, str, str]] = []
    for c in cats:
        for src_name, url in BUILTIN_FEEDS.get(c, []):
            targets.append((src_name, c, url))
    for q in g_queries:
        enc = urllib.parse.quote(q)
        targets.append((f"Google News ({q})", "search", f"https://news.google.com/rss/search?q={enc}&hl=en-US&gl=US&ceid=US:en"))
    for u in custom_feeds:
        host = urllib.parse.urlparse(u).netloc or "Custom RSS"
        targets.append((host, "custom", u))

    client_ctx = httpx.AsyncClient(follow_redirects=True) if httpx is not None else None
    all_rows: list[dict[str, Any]] = []
    try:
        client = await client_ctx.__aenter__() if client_ctx is not None else None

        async def _load(src_name: str, cat: str, url: str):
            try:
                xml_txt = await fetch_xml(client, url)
                return parse_feed(xml_txt, src_name, cat, ts_utc)
            except Exception as e:
                logger.warning("Feed skipped (%s): %s", src_name, e)
                return []

        batches = await asyncio.gather(*[_load(s, c, u) for s, c, u in targets])
        for b in batches:
            all_rows.extend(b)
    finally:
        if client_ctx is not None:
            await client_ctx.__aexit__(None, None, None)

    seen_keys: set[str] = set()
    filtered: list[dict[str, Any]] = []
    for row in all_rows:
        norm_title = re.sub(r"\W+", "", row["title"].lower())[:60]
        if norm_title in seen_keys or row["url"] in seen_keys:
            continue
        seen_keys.add(norm_title)
        seen_keys.add(row["url"])
        if keywords:
            hay = f"{row['title']} {row['summary']} {row['source']} {row['category']}".lower()
            if not any(k in hay for k in keywords):
                continue
        filtered.append(row)

    filtered.sort(key=lambda x: x["publishedAtUtc"], reverse=True)
    return filtered[:max_results]


async def main() -> None:
    if Actor is not None:
        async with Actor:
            actor_input = await Actor.get_input() or {}
            rows = await run_scan(actor_input)
            if rows:
                await Actor.push_data(rows)
            Actor.log.info(f"Aggregated & sentiment-scored {len(rows)} news items.")
    else:
        rows = await run_scan({"maxResults": 15})
        print(json.dumps(rows[:4], indent=2))
        print(f"Total news items aggregated: {len(rows)}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
