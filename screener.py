#!/usr/bin/env python3
"""
Stock Screener — supports F&O (~205 stocks) and NSE 500 universe.
Bulk downloads OHLCV from yfinance, computes technicals via TA-Lib, and filters.

Usage:
    python screener.py --scan oversold_bounce
    python screener.py --universe nse500 --scan oversold_bounce --min-volume 100000
    python screener.py --scan custom --rsi-below 30 --adx-above 25 --above-200dma
    python screener.py --list-scans
"""

import argparse, json, sys, time, warnings
from datetime import datetime

import numpy as np
import pandas as pd
import talib
import yfinance as yf

warnings.filterwarnings("ignore")

# ── Get stock lists ───────────────────────────────────────────────────────

def get_fno_stocks():
    """Fetch F&O underlying list from Groww instruments."""
    try:
        sys.path.insert(0, "/Users/rudrakhunti/Desktop/Personal/Sharingan")
        from trading_client import get_client
        client = get_client()
        df = client.get_all_instruments()
        fno = df[df["segment"] == "FNO"]
        underlyings = sorted(fno["underlying_symbol"].dropna().unique())
        skip = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"}
        stocks = [s for s in underlyings if not s.endswith("NSETEST") and s not in skip]
        return stocks
    except Exception as e:
        print(f"Groww API failed ({e}), using fallback list", file=sys.stderr)
        return None


def get_nse500_stocks():
    """Get NSE 500 constituent list from local file."""
    try:
        sys.path.insert(0, "/Users/rudrakhunti/Desktop/Personal/Sharingan")
        from nse500_stocks import NSE500
        return NSE500
    except ImportError:
        print("nse500_stocks.py not found", file=sys.stderr)
        return None


# ── Bulk download + indicator calculation ──────────────────────────────────

def download_and_analyse(symbols, period="6mo", min_volume=0):
    """Bulk download OHLCV and compute technicals for all symbols."""
    BATCH_SIZE = 50
    tickers = [f"{s}.NS" for s in symbols]
    t0 = time.time()

    if len(tickers) <= BATCH_SIZE:
        data = yf.download(tickers, period=period, group_by="ticker", threads=True, progress=False)
    else:
        # Batch download to avoid yfinance rate limits
        frames = {}
        for i in range(0, len(tickers), BATCH_SIZE):
            batch = tickers[i:i + BATCH_SIZE]
            print(f"  Downloading batch {i // BATCH_SIZE + 1}/{(len(tickers) - 1) // BATCH_SIZE + 1} ({len(batch)} stocks)...", file=sys.stderr)
            batch_data = yf.download(batch, period=period, group_by="ticker", threads=True, progress=False)
            if len(batch) == 1:
                frames[batch[0]] = batch_data
            else:
                for t in batch:
                    try:
                        frames[t] = batch_data[t]
                    except (KeyError, TypeError):
                        pass
            time.sleep(1)  # small pause between batches
        data = frames  # dict of ticker → df

    dl_time = time.time() - t0
    print(f"Downloaded {len(tickers)} stocks in {dl_time:.1f}s", file=sys.stderr)

    results = []
    t0 = time.time()
    for sym, ticker in zip(symbols, tickers):
        try:
            if isinstance(data, dict):
                df = data[ticker]
            elif len(tickers) == 1:
                df = data
            else:
                df = data[ticker]

            df = df.dropna(subset=["Close"])
            if len(df) < 50:
                continue

            close = df["Close"].values.astype(float)
            high = df["High"].values.astype(float)
            low = df["Low"].values.astype(float)
            volume = df["Volume"].values.astype(float)

            price = close[-1]
            prev_close = close[-2] if len(close) > 1 else price
            change_pct = ((price - prev_close) / prev_close) * 100

            # Moving averages
            sma_10 = talib.SMA(close, 10)[-1]
            sma_20 = talib.SMA(close, 20)[-1]
            sma_50 = talib.SMA(close, 50)[-1]
            ema_20 = talib.EMA(close, 20)[-1]
            sma_200 = talib.SMA(close, 200)[-1] if len(close) >= 200 else np.nan

            # RSI
            rsi = talib.RSI(close, 14)[-1]

            # MACD
            macd, signal, hist = talib.MACD(close)
            macd_val, signal_val, hist_val = macd[-1], signal[-1], hist[-1]
            hist_prev = hist[-2] if len(hist) > 1 else 0
            macd_cross = "BULLISH" if hist_val > 0 and hist_prev <= 0 else \
                         "BEARISH" if hist_val < 0 and hist_prev >= 0 else "NONE"

            # ADX
            adx = talib.ADX(high, low, close, 14)[-1]
            plus_di = talib.PLUS_DI(high, low, close, 14)[-1]
            minus_di = talib.MINUS_DI(high, low, close, 14)[-1]
            adx_dir = "BULLISH" if plus_di > minus_di else "BEARISH"

            # Stochastic
            slowk, slowd = talib.STOCH(high, low, close)
            stoch_k, stoch_d = slowk[-1], slowd[-1]

            # Bollinger Bands
            upper, middle, lower = talib.BBANDS(close, 20)
            bb_upper, bb_lower = upper[-1], lower[-1]
            bb_pos = (price - bb_lower) / (bb_upper - bb_lower) if bb_upper != bb_lower else 0.5

            # Volume
            avg_vol_20 = np.mean(volume[-20:])
            if min_volume > 0 and avg_vol_20 < min_volume:
                continue  # skip illiquid stocks
            vol_ratio = volume[-1] / avg_vol_20 if avg_vol_20 > 0 else 1
            avg_vol_5 = np.mean(volume[-5:])
            vol_trend = avg_vol_5 / avg_vol_20 if avg_vol_20 > 0 else 1

            # ATR
            atr = talib.ATR(high, low, close, 14)[-1]
            atr_pct = (atr / price) * 100

            # Performance
            perf_5d = ((price - close[-6]) / close[-6]) * 100 if len(close) > 5 else 0
            perf_20d = ((price - close[-21]) / close[-21]) * 100 if len(close) > 20 else 0

            # Candlestick patterns (last candle)
            o = df["Open"].values.astype(float)
            patterns = {}
            for name, func in [
                ("HAMMER", talib.CDLHAMMER),
                ("ENGULFING", talib.CDLENGULFING),
                ("MORNINGSTAR", talib.CDLMORNINGSTAR),
                ("EVENINGSTAR", talib.CDLEVENINGSTAR),
                ("DOJI", talib.CDLDOJI),
                ("DRAGONFLYDOJI", talib.CDLDRAGONFLYDOJI),
            ]:
                val = func(o, high, low, close)
                if val[-1] != 0:
                    patterns[name] = "BULLISH" if val[-1] > 0 else "BEARISH"

            # Distance from 52-week high/low
            high_52w = np.max(high[-252:]) if len(high) >= 252 else np.max(high)
            low_52w = np.min(low[-252:]) if len(low) >= 252 else np.min(low)
            dist_from_high = ((price - high_52w) / high_52w) * 100
            dist_from_low = ((price - low_52w) / low_52w) * 100

            results.append({
                "symbol": sym,
                "price": round(price, 2),
                "change_pct": round(change_pct, 2),
                "rsi": round(rsi, 1),
                "macd_hist": round(hist_val, 2),
                "macd_cross": macd_cross,
                "adx": round(adx, 1),
                "adx_dir": adx_dir,
                "plus_di": round(plus_di, 1),
                "minus_di": round(minus_di, 1),
                "stoch_k": round(stoch_k, 1),
                "stoch_d": round(stoch_d, 1),
                "bb_pos": round(bb_pos, 2),
                "vol_ratio": round(vol_ratio, 2),
                "vol_trend": round(vol_trend, 2),
                "atr_pct": round(atr_pct, 2),
                "sma_10": round(sma_10, 2),
                "sma_20": round(sma_20, 2),
                "sma_50": round(sma_50, 2),
                "sma_200": round(sma_200, 2) if not np.isnan(sma_200) else None,
                "above_200dma": price > sma_200 if not np.isnan(sma_200) else None,
                "above_50dma": price > sma_50,
                "perf_5d": round(perf_5d, 2),
                "perf_20d": round(perf_20d, 2),
                "dist_from_52w_high": round(dist_from_high, 2),
                "dist_from_52w_low": round(dist_from_low, 2),
                "patterns": patterns,
            })
        except Exception:
            continue

    calc_time = time.time() - t0
    print(f"Calculated indicators for {len(results)} stocks in {calc_time:.1f}s", file=sys.stderr)
    return results


# ── Scan Presets ───────────────────────────────────────────────────────────

SCANS = {
    "oversold_bounce": {
        "description": "RSI < 35 + ADX bullish + above 50/200 DMA — oversold in an uptrend",
        "filter": lambda r: (
            r["rsi"] < 35
            and r["adx"] > 20
            and r["adx_dir"] == "BULLISH"
            and r["above_50dma"]
        ),
        "sort": "rsi",
        "ascending": True,
    },
    "breakout": {
        "description": "Price above upper BB + volume > 1.5x avg + ADX > 25 — breakout with conviction",
        "filter": lambda r: (
            r["bb_pos"] > 0.95
            and r["vol_ratio"] > 1.5
            and r["adx"] > 25
        ),
        "sort": "vol_ratio",
        "ascending": False,
    },
    "unusual_volume": {
        "description": "Volume > 2.5x 20-day avg — something is happening",
        "filter": lambda r: r["vol_ratio"] > 2.5,
        "sort": "vol_ratio",
        "ascending": False,
    },
    "bullish_macd_cross": {
        "description": "Fresh bullish MACD crossover + ADX > 20 — momentum turning up",
        "filter": lambda r: (
            r["macd_cross"] == "BULLISH"
            and r["adx"] > 20
        ),
        "sort": "adx",
        "ascending": False,
    },
    "bearish_reversal": {
        "description": "RSI > 70 + bearish MACD cross or Stoch > 80 declining — overbought turning down",
        "filter": lambda r: (
            r["rsi"] > 70
            and (r["macd_cross"] == "BEARISH" or (r["stoch_k"] > 80 and r["stoch_k"] < r["stoch_d"]))
        ),
        "sort": "rsi",
        "ascending": False,
    },
    "deeply_oversold": {
        "description": "RSI < 30 + Stoch < 20 — deeply oversold, bounce candidate",
        "filter": lambda r: (
            r["rsi"] < 30
            and r["stoch_k"] < 20
        ),
        "sort": "rsi",
        "ascending": True,
    },
    "trend_strength": {
        "description": "ADX > 30 + bullish DI + above all MAs — strong trending stocks",
        "filter": lambda r: (
            r["adx"] > 30
            and r["adx_dir"] == "BULLISH"
            and r["above_50dma"]
            and (r["above_200dma"] is True)
        ),
        "sort": "adx",
        "ascending": False,
    },
    "fallen_leaders": {
        "description": "Down > 20% from 52w high + above 200 DMA + RSI < 40 — quality stocks oversold",
        "filter": lambda r: (
            r["dist_from_52w_high"] < -20
            and (r["above_200dma"] is True)
            and r["rsi"] < 40
        ),
        "sort": "dist_from_52w_high",
        "ascending": True,
    },
    "hammer_at_support": {
        "description": "Hammer/dragonfly doji pattern + RSI < 40 — reversal signal at lows",
        "filter": lambda r: (
            ("HAMMER" in r["patterns"] or "DRAGONFLYDOJI" in r["patterns"])
            and r["rsi"] < 40
        ),
        "sort": "rsi",
        "ascending": True,
    },
}


def apply_custom_filters(results, args):
    """Apply custom CLI filters."""
    filtered = results
    if args.rsi_below:
        filtered = [r for r in filtered if r["rsi"] < args.rsi_below]
    if args.rsi_above:
        filtered = [r for r in filtered if r["rsi"] > args.rsi_above]
    if args.adx_above:
        filtered = [r for r in filtered if r["adx"] > args.adx_above]
    if args.above_200dma:
        filtered = [r for r in filtered if r["above_200dma"] is True]
    if args.below_200dma:
        filtered = [r for r in filtered if r["above_200dma"] is False]
    if args.vol_above:
        filtered = [r for r in filtered if r["vol_ratio"] > args.vol_above]
    if args.bullish_only:
        filtered = [r for r in filtered if r["adx_dir"] == "BULLISH"]
    if args.bearish_only:
        filtered = [r for r in filtered if r["adx_dir"] == "BEARISH"]
    return sorted(filtered, key=lambda r: r["rsi"])


# ── Main ───────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Stock Screener (F&O / NSE 500)")
    parser.add_argument("--scan", default="oversold_bounce", help="Scan preset name or 'custom'")
    parser.add_argument("--list-scans", action="store_true", help="List available scans")
    parser.add_argument("--limit", type=int, default=20, help="Max results")
    parser.add_argument("--period", default="6mo", help="Data period (default: 6mo)")
    parser.add_argument("--universe", default="fno", choices=["fno", "nse500"], help="Stock universe (default: fno)")
    parser.add_argument("--min-volume", type=int, default=0, dest="min_volume", help="Min 20d avg volume filter (useful for nse500)")
    # Custom filters
    parser.add_argument("--rsi-below", type=float, dest="rsi_below")
    parser.add_argument("--rsi-above", type=float, dest="rsi_above")
    parser.add_argument("--adx-above", type=float, dest="adx_above")
    parser.add_argument("--above-200dma", action="store_true", dest="above_200dma")
    parser.add_argument("--below-200dma", action="store_true", dest="below_200dma")
    parser.add_argument("--vol-above", type=float, dest="vol_above")
    parser.add_argument("--bullish-only", action="store_true", dest="bullish_only")
    parser.add_argument("--bearish-only", action="store_true", dest="bearish_only")
    args = parser.parse_args()

    if args.list_scans:
        for name, scan in SCANS.items():
            print(f"  {name:25s} {scan['description']}")
        return

    # Step 1: Get stock list based on universe
    if args.universe == "nse500":
        print("Loading NSE 500 stock list...", file=sys.stderr)
        symbols = get_nse500_stocks()
        if not symbols:
            print("ERROR: Could not load NSE 500 list", file=sys.stderr)
            sys.exit(1)
        if args.min_volume == 0:
            args.min_volume = 100000  # default min volume for nse500
            print(f"Auto-set --min-volume to {args.min_volume} for NSE 500", file=sys.stderr)
    else:
        print("Fetching F&O stock list from Groww...", file=sys.stderr)
        symbols = get_fno_stocks()
        if not symbols:
            print("ERROR: Could not fetch F&O stock list", file=sys.stderr)
            sys.exit(1)
    print(f"Found {len(symbols)} stocks in {args.universe} universe", file=sys.stderr)

    # Step 2: Download and analyse
    results = download_and_analyse(symbols, period=args.period, min_volume=args.min_volume)

    # Step 3: Apply scan
    if args.scan == "custom":
        filtered = apply_custom_filters(results, args)
    elif args.scan in SCANS:
        scan = SCANS[args.scan]
        filtered = [r for r in results if scan["filter"](r)]
        filtered.sort(key=lambda r: r[scan["sort"]], reverse=not scan["ascending"])
    else:
        print(f"Unknown scan: {args.scan}. Use --list-scans.", file=sys.stderr)
        sys.exit(1)

    # Step 4: Output
    output = {
        "scan": args.scan,
        "universe": args.universe,
        "scan_description": SCANS.get(args.scan, {}).get("description", "Custom filter"),
        "scan_time": datetime.now().isoformat(),
        "total_screened": len(results),
        "matches": len(filtered),
        "results": filtered[:args.limit],
    }
    print(json.dumps(output, indent=2, default=lambda x: bool(x) if isinstance(x, np.bool_) else x))


if __name__ == "__main__":
    main()
