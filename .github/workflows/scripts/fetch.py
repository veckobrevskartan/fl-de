import json
import re
import time
import feedparser
import requests
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

HEADERS = {"User-Agent": "OSINTFeed/1.0"}

SOURCES = [
    ("ISW",              "UKRAINA",      "high", "https://www.understandingwar.org/rss.xml"),
    ("Kyiv Independent", "UKRAINA",      "high", "https://kyivindependent.com/feed/"),
    ("RFE/RL",           "UKRAINA",      "med",  "https://www.rferl.org/api/zpioevpumz"),
    ("Times of Israel",  "MELLANÖSTERN", "med",  "https://www.timesofisrael.com/feed/"),
    ("Middle East Eye",  "MELLANÖSTERN", "med",  "https://www.middleeasteye.net/rss"),
    ("Al-Monitor",       "MELLANÖSTERN", "med",  "https://www.al-monitor.com/rss"),
    ("SVT Utrikes",      "NORDEN",       "low",  "https://www.svt.se/nyheter/utrikes/rss.xml"),
    ("MSB",              "NORDEN",       "med",  "https://www.msb.se/sv/aktuellt/nyheter/rss/"),
    ("Forsvarsmakten",   "NORDEN",       "high", "https://www.forsvarsmakten.se/sv/aktuellt/nyheter/rss/"),
    ("Taiwan News",      "KINA/TAIWAN",  "med",  "https://www.taiwannews.com.tw/rss"),
    ("Bellingcat",       "HYBRID",       "high", "https://www.bellingcat.com/feed/"),
    ("ACLED",            "HYBRID",       "med",  "https://acleddata.com/feed/"),
    ("Defense One",      "HYBRID",       "med",  "https://www.defenseone.com/rss/all/"),
    ("Reuters",          "GENERAL",      "low",  "https://feeds.reuters.com/reuters/worldNews"),
    ("BBC World",        "GENERAL",      "low",  "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("DW World",         "GENERAL",      "low",  "https://rss.dw.com/xml/rss-en-world"),
    ("Guardian",         "GENERAL",      "low",  "https://www.theguardian.com/world/rss"),
]

POLYMARKET_SLUGS = [
    "will-the-us-and-iran-enter-into-a-direct-military-conflict-in-2025",
    "will-russia-and-ukraine-reach-a-ceasefire-agreement-in-2025",
    "will-china-invade-taiwan-in-2025",
    "will-nato-invoke-article-5-in-2025",
    "will-there-be-a-nuclear-attack-in-2025",
    "will-iran-close-the-strait-of-hormuz-in-2025",
    "will-there-be-a-coup-in-russia-in-2025",
]


def time_ago(dt):
    if not dt:
        return ""
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    diff = int((now - dt).total_seconds())
    if diff < 60:    return f"{diff}s sedan"
    if diff < 3600:  return f"{diff // 60}min sedan"
    if diff < 86400: return f"{diff // 3600}h sedan"
    return f"{diff // 86400}d sedan"


def fetch_rss():
    items = []
    statuses = []
    for name, category, severity, url in SOURCES:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            r.raise_for_status()
            feed = feedparser.parse(r.content)
            count = 0
            for entry in feed.entries[:8]:
                pub = None
                for attr in ("published_parsed", "updated_parsed"):
                    val = getattr(entry, attr, None)
                    if val:
                        pub = datetime(*val[:6], tzinfo=timezone.utc)
                        break
                desc = re.sub(r"<[^>]+>", "", getattr(entry, "summary", "") or "")[:250].strip()
                items.append({
                    "title":    (entry.get("title") or "")[:120],
                    "body":     desc,
                    "source":   name,
                    "category": category,
                    "severity": severity,
                    "url":      entry.get("link", ""),
                    "pubDate":  pub.isoformat() if pub else None,
                    "age":      time_ago(pub),
                })
                count += 1
            statuses.append({"name": name, "status": "ok", "count": count})
            print(f"  OK  {name}: {count}")
        except Exception as e:
            statuses.append({"name": name, "status": "fail", "error": str(e)[:80]})
            print(f"  FEL {name}: {e}")

    items.sort(key=lambda x: x["pubDate"] or "", reverse=True)
    ok   = sum(1 for s in statuses if s["status"] == "ok")
    fail = len(statuses) - ok
    return {
        "updated": datetime.now(timezone.utc).isoformat(),
        "stats": {"ok": ok, "fail": fail, "sources": statuses},
        "items": items[:200],
    }


def fetch_polymarket():
    markets = []
    for slug in POLYMARKET_SLUGS:
        try:
            r = requests.get(
                f"https://gamma-api.polymarket.com/markets?slug={slug}",
                headers=HEADERS, timeout=10)
            r.raise_for_status()
            data = r.json()
            if not data:
                raise ValueError("tom respons")
            m = data[0]
            prob = 0
            try:
                prob = round(float(json.loads(m.get("outcomePrices", "[0]"))[0]) * 100)
            except Exception:
                pass
            vol = m.get("volume") or 0
            markets.append({
                "question": m.get("question", slug),
                "prob":     prob,
                "volume":   f"${vol/1000:.0f}K" if vol > 1000 else f"${int(vol)}",
                "url":      f"https://polymarket.com/event/{m.get('slug', slug)}",
                "trend":    "flat",
                "trendPct": 0,
            })
            print(f"  OK  Polymarket {prob}%: {m.get('question','')[:50]}")
            time.sleep(0.3)
        except Exception as e:
            print(f"  FEL Polymarket {slug}: {e}")
    return {
        "updated": datetime.now(timezone.utc).isoformat(),
        "markets": markets,
    }


def main():
    print(f"=== fetch.py {datetime.now(timezone.utc).isoformat()} ===")
    print("\n[1/2] RSS...")
    rss = fetch_rss()
    (DATA_DIR / "news.json").write_text(
        json.dumps(rss, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  -> {len(rss['items'])} poster sparade")
    print("\n[2/2] Polymarket...")
    pm = fetch_polymarket()
    (DATA_DIR / "polymarket.json").write_text(
        json.dumps(pm, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  -> {len(pm['markets'])} marknader sparade")
    print("\nKlar.")


main()
