"""Collect the last ~7 days of Indian tax / compliance headlines (free, no key)
from Google News RSS.  The AI then picks the trending topic from these and
verifies facts with web search."""
import urllib.parse

import feedparser
import requests

QUERIES = [
    "GST notification OR circular OR advisory",
    "GSTN portal new feature",
    "CBDT income tax notification",
    "Income-tax Act 2025",
    "ITR due date",
    "TDS TCS new rule",
    "MCA ROC filing due date",
    "GST Council meeting",
    "CBIC instruction",
]


def headlines(max_per_query=6):
    seen, items = set(), []
    for q in QUERIES:
        url = ("https://news.google.com/rss/search?q="
               + urllib.parse.quote(f"{q} when:7d") + "&hl=en-IN&gl=IN&ceid=IN:en")
        try:
            feed = feedparser.parse(requests.get(url, timeout=20).content)
        except Exception:
            continue
        for e in feed.entries[:max_per_query]:
            title = " ".join(e.get("title", "").split())[:200]
            if not title or title in seen:
                continue
            seen.add(title)
            items.append(f"- {title} ({e.get('published', '')[:16]})")
    return items
