#!/usr/bin/env python3
"""
News aggregator for Indian stocks — uses yfinance .news attribute.

Usage:
    python news_tool.py ONGC TCS SBIN              # News for specific stocks
    python news_tool.py ONGC --days 7               # Filter by age
    python news_tool.py --market                     # General market news
    python news_tool.py ONGC TCS --market --summary  # Compact output
"""

import argparse, json, sys
from datetime import datetime, timezone, timedelta

import yfinance as yf


def fetch_news(symbol, max_age_days=3):
    """Fetch news for a single symbol via yfinance."""
    ticker = yf.Ticker(f"{symbol}.NS")
    try:
        raw = ticker.news
    except Exception:
        return []

    if not raw:
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    headlines = []

    for item in raw:
        content = item.get("content", item) if isinstance(item, dict) else item
        title = content.get("title", "")
        publisher = content.get("provider", {})
        if isinstance(publisher, dict):
            publisher = publisher.get("displayName", "Unknown")
        pub_date = content.get("pubDate", "") or content.get("providerPublishTime", "")

        # Parse publish time
        pub_dt = None
        if isinstance(pub_date, (int, float)):
            pub_dt = datetime.fromtimestamp(pub_date, tz=timezone.utc)
        elif isinstance(pub_date, str) and pub_date:
            try:
                pub_dt = datetime.fromisoformat(pub_date.replace("Z", "+00:00"))
            except ValueError:
                pass

        if pub_dt and pub_dt < cutoff:
            continue

        age_hours = None
        if pub_dt:
            age_hours = round((datetime.now(timezone.utc) - pub_dt).total_seconds() / 3600, 1)

        link = content.get("canonicalUrl", {})
        if isinstance(link, dict):
            link = link.get("url", "")
        elif not isinstance(link, str):
            link = content.get("link", "")

        headlines.append({
            "title": title,
            "publisher": publisher,
            "published": pub_dt.strftime("%Y-%m-%d %H:%M") if pub_dt else "Unknown",
            "age_hours": age_hours,
            "link": link,
        })

    headlines.sort(key=lambda h: h.get("age_hours") or 9999)
    return headlines


def fetch_market_news(max_age_days=3):
    """Fetch general Indian market news via Nifty 50 and Sensex tickers."""
    all_news = []
    seen_titles = set()
    for index in ["^NSEI", "^BSESN"]:
        ticker = yf.Ticker(index)
        try:
            raw = ticker.news or []
        except Exception:
            continue
        cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        for item in raw:
            content = item.get("content", item) if isinstance(item, dict) else item
            title = content.get("title", "")
            if title in seen_titles:
                continue
            seen_titles.add(title)

            publisher = content.get("provider", {})
            if isinstance(publisher, dict):
                publisher = publisher.get("displayName", "Unknown")
            pub_date = content.get("pubDate", "") or content.get("providerPublishTime", "")

            pub_dt = None
            if isinstance(pub_date, (int, float)):
                pub_dt = datetime.fromtimestamp(pub_date, tz=timezone.utc)
            elif isinstance(pub_date, str) and pub_date:
                try:
                    pub_dt = datetime.fromisoformat(pub_date.replace("Z", "+00:00"))
                except ValueError:
                    pass

            if pub_dt and pub_dt < cutoff:
                continue

            age_hours = None
            if pub_dt:
                age_hours = round((datetime.now(timezone.utc) - pub_dt).total_seconds() / 3600, 1)

            link = content.get("canonicalUrl", {})
            if isinstance(link, dict):
                link = link.get("url", "")
            elif not isinstance(link, str):
                link = content.get("link", "")

            all_news.append({
                "title": title,
                "publisher": publisher,
                "published": pub_dt.strftime("%Y-%m-%d %H:%M") if pub_dt else "Unknown",
                "age_hours": age_hours,
                "link": link,
            })

    all_news.sort(key=lambda h: h.get("age_hours") or 9999)
    return all_news


def main():
    parser = argparse.ArgumentParser(description="Stock News Aggregator")
    parser.add_argument("symbols", nargs="*", help="Stock symbols (e.g., ONGC TCS)")
    parser.add_argument("--days", type=int, default=3, help="Max age in days (default: 3)")
    parser.add_argument("--market", action="store_true", help="Include general market news")
    parser.add_argument("--summary", action="store_true", help="Compact one-line-per-headline output")
    args = parser.parse_args()

    if not args.symbols and not args.market:
        args.market = True

    output = {
        "timestamp": datetime.now().isoformat(),
        "max_age_days": args.days,
        "symbols_queried": args.symbols,
        "results": {},
    }

    # Per-symbol news
    seen_titles = set()
    for sym in args.symbols:
        headlines = fetch_news(sym, max_age_days=args.days)
        # Dedup across symbols
        unique = []
        for h in headlines:
            if h["title"] not in seen_titles:
                seen_titles.add(h["title"])
                unique.append(h)
        output["results"][sym] = {
            "news_count": len(unique),
            "headlines": unique,
        }

    # Market news
    if args.market:
        market_news = fetch_market_news(max_age_days=args.days)
        unique_market = [h for h in market_news if h["title"] not in seen_titles]
        output["market_news"] = unique_market

    # Output
    if args.summary:
        for sym, data in output["results"].items():
            if data["headlines"]:
                print(f"\n=== {sym} ({data['news_count']} headlines) ===")
                for h in data["headlines"]:
                    age = f"{h['age_hours']}h ago" if h["age_hours"] else ""
                    print(f"  [{age:>8s}] {h['title']}  ({h['publisher']})")
        if output.get("market_news"):
            print(f"\n=== MARKET ({len(output['market_news'])} headlines) ===")
            for h in output["market_news"]:
                age = f"{h['age_hours']}h ago" if h["age_hours"] else ""
                print(f"  [{age:>8s}] {h['title']}  ({h['publisher']})")
    else:
        print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
