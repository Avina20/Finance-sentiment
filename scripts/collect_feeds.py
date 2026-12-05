"""Pull the configured RSS feeds and merge new headlines into data/collected/headlines.jsonl.

The feeds only hold a few days each, so run this daily to build up the multi-month spread
the eval set needs. Safe to re-run: items are keyed by market + normalised title, and a story
seen again under another Yahoo ticker just gains that ticker in `feed_tickers`.

Usage: python scripts/collect_feeds.py
"""
import hashlib
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

from common import HEADLINES, read_jsonl, write_jsonl
from feeds import BS_FEEDS, BS_URL, US_UNIVERSE, YAHOO_URL

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/129.0 Safari/537.36")
DELAY_S = 1.0


def norm_title(s):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower()).split())


def item_id(market, title):
    return hashlib.sha1(f"{market}|{norm_title(title)}".encode("utf-8")).hexdigest()[:16]


def fetch_items(url):
    resp = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    for it in root.iter("item"):
        title = " ".join((it.findtext("title") or "").split())
        pub = it.findtext("pubDate")
        if not title or not pub:
            continue
        yield {
            "title": title,
            "link": (it.findtext("link") or "").strip(),
            "published_utc": parsedate_to_datetime(pub).astimezone(timezone.utc).isoformat(),
        }


def main():
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    store = {r["id"]: r for r in read_jsonl(HEADLINES)}
    before = len(store)
    jobs = [("US", "yahoo", t, YAHOO_URL.format(ticker=t))
            for tickers in US_UNIVERSE.values() for t in tickers]
    jobs += [("IN", "business_standard", f, BS_URL.format(feed=f)) for f in BS_FEEDS]

    failures = []
    for market, source, feed, url in jobs:
        try:
            items = list(fetch_items(url))
        except (requests.RequestException, ET.ParseError) as e:
            failures.append(f"{source}:{feed}: {e}")
            continue
        for it in items:
            key = item_id(market, it["title"])
            rec = store.get(key)
            if rec is None:
                rec = store[key] = {
                    "id": key, "market": market, "source": source, "title": it["title"],
                    "link": it["link"], "published_utc": it["published_utc"],
                    "first_seen_utc": now, "feeds": [], "feed_tickers": [],
                }
            field, value = ("feed_tickers", feed) if source == "yahoo" else ("feeds", feed)
            if value not in rec[field]:
                rec[field] = sorted(rec[field] + [value])
        time.sleep(DELAY_S)

    rows = sorted(store.values(), key=lambda r: (r["published_utc"], r["id"]))
    write_jsonl(rows, HEADLINES)
    by_market = {m: sum(r["market"] == m for r in rows) for m in ("US", "IN")}
    print(f"{len(rows) - before} new, {len(rows)} total {by_market}; {len(jobs)} feeds, "
          f"{len(failures)} failed")
    for f in failures:
        print("  FAILED", f)
    if len(failures) > len(jobs) // 2:
        sys.exit("More than half the feeds failed; check connectivity or feed URLs.")


if __name__ == "__main__":
    main()
