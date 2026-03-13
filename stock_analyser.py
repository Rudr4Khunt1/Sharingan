#!/usr/bin/env python3
"""
Stock Analyser — Hybrid analysis engine using yfinance + Groww API.

Data source strategy:
  - yfinance: Fundamentals (P/E, ROE, margins, FCF), historical data (>3mo), free screening
  - Groww API: Real-time quotes (bid/ask/depth), live OI, circuit limits, IV (when available)
  - TA-Lib: All technical indicators (works with data from either source)

Falls back gracefully if Groww API is not configured.

Usage:
    python stock_analyser.py ONGC                    # Single stock (assumes NSE)
    python stock_analyser.py ONGC.NS                 # Explicit NSE
    python stock_analyser.py RELIANCE TCS INFY       # Multiple stocks
    python stock_analyser.py ONGC --mode quick       # Quick mode (price + key indicators only)
    python stock_analyser.py ONGC --mode full        # Full analysis (default)
    python stock_analyser.py ONGC --mode scan        # Scan mode (signals only, for screening)
"""

import os
import sys
import json
import argparse
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf
import talib

# ─── Groww Integration ────────────────────────────────────────────────────────

TRADING_CLIENT = Path(__file__).parent / "trading_client.py"
PYTHON = Path.home() / "miniconda3" / "envs" / "pygeneral" / "bin" / "python"


def _groww_available() -> bool:
    """Check if Groww API credentials are configured."""
    env_path = Path.home() / ".claude" / "trading" / ".env"
    if env_path.exists():
        content = env_path.read_text()
        return "GROWW_API_KEY=" in content and "your_api_key_here" not in content
    return bool(os.environ.get("GROWW_API_KEY"))


def _call_groww(command: list) -> Optional[dict]:
    """Call trading_client.py and return parsed JSON, or None on failure."""
    if not _groww_available() or not TRADING_CLIENT.exists():
        return None
    try:
        result = subprocess.run(
            [str(PYTHON), str(TRADING_CLIENT)] + command,
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return json.loads(result.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        pass
    return None


def fetch_groww_live(symbol: str) -> Optional[dict]:
    """Fetch real-time data from Groww (bid/ask, depth, OI, circuit limits)."""
    clean = symbol.replace(".NS", "").replace(".BO", "")
    data = _call_groww(["quote", clean])
    if data and "error" not in data:
        return data
    return None


# ─── Symbol Helpers ───────────────────────────────────────────────────────────

def normalise_symbol(symbol: str) -> str:
    """Ensure symbol has .NS suffix for NSE (default for Indian stocks)."""
    symbol = symbol.upper().strip()
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return symbol
    return f"{symbol}.NS"


def clean_symbol(symbol: str) -> str:
    """Display-friendly symbol without exchange suffix."""
    return symbol.replace(".NS", "").replace(".BO", "")


# ─── Data Fetching ────────────────────────────────────────────────────────────

def fetch_stock_data(symbol: str, period: str = "1y") -> Optional[pd.DataFrame]:
    """Fetch OHLCV data via yfinance."""
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, auto_adjust=True)
        if df.empty:
            return None
        # Standardise column names to lowercase
        df.columns = [c.lower() for c in df.columns]
        return df
    except Exception as e:
        print(json.dumps({"error": f"Failed to fetch data for {symbol}: {e}"}))
        return None


def fetch_fundamentals(symbol: str) -> dict:
    """Fetch fundamental data via yfinance."""
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info or {}

        fundamentals = {
            "market_cap": info.get("marketCap"),
            "market_cap_formatted": _format_crores(info.get("marketCap")),
            "pe_ratio": _safe_round(info.get("trailingPE")),
            "forward_pe": _safe_round(info.get("forwardPE")),
            "pb_ratio": _safe_round(info.get("priceToBook")),
            "dividend_yield_pct": _safe_round(info.get("dividendYield", 0) * 100 if info.get("dividendYield") else None),
            "eps": _safe_round(info.get("trailingEps")),
            "roe_pct": _safe_round(info.get("returnOnEquity", 0) * 100 if info.get("returnOnEquity") else None),
            "debt_to_equity": _safe_round(info.get("debtToEquity")),
            "current_ratio": _safe_round(info.get("currentRatio")),
            "revenue": info.get("totalRevenue"),
            "revenue_formatted": _format_crores(info.get("totalRevenue")),
            "revenue_growth_pct": _safe_round(info.get("revenueGrowth", 0) * 100 if info.get("revenueGrowth") else None),
            "profit_margin_pct": _safe_round(info.get("profitMargins", 0) * 100 if info.get("profitMargins") else None),
            "operating_margin_pct": _safe_round(info.get("operatingMargins", 0) * 100 if info.get("operatingMargins") else None),
            "free_cash_flow": info.get("freeCashflow"),
            "free_cash_flow_formatted": _format_crores(info.get("freeCashflow")),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "52w_high": _safe_round(info.get("fiftyTwoWeekHigh")),
            "52w_low": _safe_round(info.get("fiftyTwoWeekLow")),
            "50d_avg": _safe_round(info.get("fiftyDayAverage")),
            "200d_avg": _safe_round(info.get("twoHundredDayAverage")),
            "avg_volume": info.get("averageVolume"),
            "beta": _safe_round(info.get("beta")),
            "short_name": info.get("shortName"),
        }
        return {k: v for k, v in fundamentals.items() if v is not None}
    except Exception as e:
        return {"error": str(e)}


# ─── Technical Analysis ───────────────────────────────────────────────────────

def calculate_technicals(df: pd.DataFrame) -> dict:
    """Run all technical indicators on OHLCV DataFrame."""
    close = df["close"].values.astype(float)
    high = df["high"].values.astype(float)
    low = df["low"].values.astype(float)
    volume = df["volume"].values.astype(float)
    n = len(close)

    result = {}

    # ── Price summary ──
    current = close[-1]
    prev_close = close[-2] if n > 1 else current
    change = current - prev_close
    change_pct = (change / prev_close) * 100 if prev_close else 0

    result["price"] = {
        "current": round(current, 2),
        "previous_close": round(prev_close, 2),
        "change": round(change, 2),
        "change_pct": round(change_pct, 2),
        "day_high": round(high[-1], 2),
        "day_low": round(low[-1], 2),
        "volume": int(volume[-1]),
    }

    # ── Moving Averages ──
    ma_periods = [10, 20, 50, 100, 200]
    mas = {}
    bullish_count = 0
    for p in ma_periods:
        if n >= p:
            sma_val = float(talib.SMA(close, timeperiod=p)[-1])
            ema_val = float(talib.EMA(close, timeperiod=p)[-1])
            signal = "BULLISH" if current > sma_val else "BEARISH"
            if signal == "BULLISH":
                bullish_count += 1
            mas[f"MA{p}"] = {
                "sma": round(sma_val, 2),
                "ema": round(ema_val, 2),
                "signal": signal,
            }
    mas["overall_signal"] = "BULLISH" if bullish_count > len(mas) // 2 else "BEARISH"
    result["moving_averages"] = mas

    # ── RSI ──
    if n >= 15:
        rsi = talib.RSI(close, timeperiod=14)
        rsi_val = float(rsi[-1])
        if rsi_val > 70:
            rsi_signal = "OVERBOUGHT"
        elif rsi_val < 30:
            rsi_signal = "OVERSOLD"
        else:
            rsi_signal = "NEUTRAL"

        # Divergence check
        divergence = "NONE"
        if n >= 20:
            price_trend = "UP" if close[-1] > close[-5] else "DOWN"
            rsi_trend = "UP" if rsi[-1] > rsi[-5] else "DOWN"
            if price_trend == "DOWN" and rsi_trend == "UP":
                divergence = "BULLISH_DIVERGENCE"
            elif price_trend == "UP" and rsi_trend == "DOWN":
                divergence = "BEARISH_DIVERGENCE"

        result["rsi"] = {
            "value": round(rsi_val, 2),
            "signal": rsi_signal,
            "divergence": divergence,
        }

    # ── MACD ──
    if n >= 35:
        macd_line, signal_line, histogram = talib.MACD(close, fastperiod=12, slowperiod=26, signalperiod=9)
        macd_curr = float(macd_line[-1])
        sig_curr = float(signal_line[-1])
        hist_curr = float(histogram[-1])
        macd_prev = float(macd_line[-2])
        sig_prev = float(signal_line[-2])

        if macd_curr > sig_curr and macd_prev <= sig_prev:
            crossover = "BULLISH_CROSSOVER"
        elif macd_curr < sig_curr and macd_prev >= sig_prev:
            crossover = "BEARISH_CROSSOVER"
        else:
            crossover = "NONE"

        result["macd"] = {
            "macd_line": round(macd_curr, 4),
            "signal_line": round(sig_curr, 4),
            "histogram": round(hist_curr, 4),
            "crossover": crossover,
            "momentum": "BULLISH" if hist_curr > 0 else "BEARISH",
            "histogram_trend": "INCREASING" if hist_curr > float(histogram[-2]) else "DECREASING",
        }

    # ── Bollinger Bands ──
    if n >= 20:
        upper, middle, lower = talib.BBANDS(close, timeperiod=20, nbdevup=2, nbdevdn=2)
        u, m, l_ = float(upper[-1]), float(middle[-1]), float(lower[-1])
        band_width = ((u - l_) / m) * 100
        prev_width = ((float(upper[-2]) - float(lower[-2])) / float(middle[-2])) * 100

        if current > u:
            bb_signal = "OVERBOUGHT"
        elif current < l_:
            bb_signal = "OVERSOLD"
        elif current > m:
            bb_signal = "BULLISH"
        else:
            bb_signal = "BEARISH"

        result["bollinger_bands"] = {
            "upper": round(u, 2),
            "middle": round(m, 2),
            "lower": round(l_, 2),
            "width_pct": round(band_width, 2),
            "signal": bb_signal,
            "squeeze": "CONTRACTING" if band_width < prev_width else "EXPANDING",
        }

    # ── ADX ──
    if n >= 28:
        adx = float(talib.ADX(high, low, close, timeperiod=14)[-1])
        plus_di = float(talib.PLUS_DI(high, low, close, timeperiod=14)[-1])
        minus_di = float(talib.MINUS_DI(high, low, close, timeperiod=14)[-1])

        if adx > 50:
            strength = "VERY_STRONG"
        elif adx > 25:
            strength = "STRONG"
        elif adx > 20:
            strength = "MODERATE"
        else:
            strength = "WEAK"

        result["adx"] = {
            "value": round(adx, 2),
            "plus_di": round(plus_di, 2),
            "minus_di": round(minus_di, 2),
            "trend_strength": strength,
            "trend_direction": "BULLISH" if plus_di > minus_di else "BEARISH",
        }

    # ── Stochastic ──
    if n >= 17:
        slowk, slowd = talib.STOCH(high, low, close, fastk_period=14, slowk_period=3, slowd_period=3)
        k_val, d_val = float(slowk[-1]), float(slowd[-1])

        if k_val > 80:
            stoch_signal = "OVERBOUGHT"
        elif k_val < 20:
            stoch_signal = "OVERSOLD"
        else:
            stoch_signal = "NEUTRAL"

        # Crossover
        k_prev, d_prev = float(slowk[-2]), float(slowd[-2])
        if k_val > d_val and k_prev <= d_prev:
            stoch_cross = "BULLISH_CROSSOVER"
        elif k_val < d_val and k_prev >= d_prev:
            stoch_cross = "BEARISH_CROSSOVER"
        else:
            stoch_cross = "NONE"

        result["stochastic"] = {
            "k": round(k_val, 2),
            "d": round(d_val, 2),
            "signal": stoch_signal,
            "crossover": stoch_cross,
        }

    # ── Williams %R ──
    if n >= 14:
        willr = float(talib.WILLR(high, low, close, timeperiod=14)[-1])
        if willr > -20:
            wr_signal = "OVERBOUGHT"
        elif willr < -80:
            wr_signal = "OVERSOLD"
        else:
            wr_signal = "NEUTRAL"
        result["williams_r"] = {"value": round(willr, 2), "signal": wr_signal}

    # ── ATR & Volatility ──
    if n >= 30:
        atr = float(talib.ATR(high, low, close, timeperiod=14)[-1])
        atr_pct = (atr / current) * 100
        returns = pd.Series(close).pct_change().dropna()
        daily_vol = returns.std()
        annual_vol = daily_vol * np.sqrt(252) * 100
        recent_vol = returns.tail(10).std() * np.sqrt(252) * 100

        if annual_vol > 50:
            risk = "VERY_HIGH"
        elif annual_vol > 30:
            risk = "HIGH"
        elif annual_vol > 20:
            risk = "MODERATE"
        else:
            risk = "LOW"

        result["volatility"] = {
            "atr": round(atr, 2),
            "atr_pct": round(atr_pct, 2),
            "annual_volatility_pct": round(annual_vol, 2),
            "recent_10d_volatility_pct": round(recent_vol, 2),
            "vol_trend": "INCREASING" if recent_vol > annual_vol else "DECREASING",
            "risk_level": risk,
        }

    # ── Support & Resistance ──
    if n >= 30:
        result["support_resistance"] = _find_support_resistance(df)

    # ── Fibonacci Levels ──
    if n >= 20:
        result["fibonacci"] = _calculate_fibonacci(df)

    # ── Candlestick Patterns (last 5 candles) ──
    if n >= 10:
        result["candlestick_patterns"] = _detect_patterns(df)

    # ── Volume Analysis ──
    if n >= 20:
        avg_vol_20 = float(np.mean(volume[-20:]))
        vol_ratio = volume[-1] / avg_vol_20 if avg_vol_20 > 0 else 1
        result["volume_analysis"] = {
            "current_volume": int(volume[-1]),
            "avg_20d_volume": int(avg_vol_20),
            "volume_ratio": round(vol_ratio, 2),
            "signal": "HIGH_VOLUME" if vol_ratio > 1.5 else "LOW_VOLUME" if vol_ratio < 0.5 else "NORMAL",
        }

    # ── Overall Signal Summary ──
    result["signal_summary"] = _summarise_signals(result)

    return result


# ─── Support & Resistance ─────────────────────────────────────────────────────

def _find_support_resistance(df: pd.DataFrame) -> dict:
    highs = df["high"].values.astype(float)
    lows = df["low"].values.astype(float)
    current = float(df["close"].values[-1])
    window = 5

    resistance_levels = []
    support_levels = []

    for i in range(window, len(df) - window):
        if highs[i] == max(highs[i - window : i + window + 1]):
            resistance_levels.append(float(highs[i]))
        if lows[i] == min(lows[i - window : i + window + 1]):
            support_levels.append(float(lows[i]))

    def group_levels(levels, tolerance=0.015):
        grouped = []
        for level in sorted(levels):
            merged = False
            for g in grouped:
                if abs(level - g["level"]) / g["level"] < tolerance:
                    g["touches"] += 1
                    g["level"] = (g["level"] * (g["touches"] - 1) + level) / g["touches"]
                    merged = True
                    break
            if not merged:
                grouped.append({"level": round(level, 2), "touches": 1})
        return grouped

    res_grouped = sorted(
        [r for r in group_levels(resistance_levels) if r["touches"] >= 2 and r["level"] > current],
        key=lambda x: x["level"],
    )[:3]

    sup_grouped = sorted(
        [s for s in group_levels(support_levels) if s["touches"] >= 2 and s["level"] < current],
        key=lambda x: x["level"],
        reverse=True,
    )[:3]

    return {
        "resistance": [{"price": r["level"], "touches": r["touches"], "distance_pct": round(((r["level"] - current) / current) * 100, 2)} for r in res_grouped],
        "support": [{"price": s["level"], "touches": s["touches"], "distance_pct": round(((current - s["level"]) / current) * 100, 2)} for s in sup_grouped],
    }


# ─── Fibonacci ────────────────────────────────────────────────────────────────

def _calculate_fibonacci(df: pd.DataFrame) -> dict:
    recent = df.tail(60)
    swing_high = float(recent["high"].max())
    swing_low = float(recent["low"].min())
    current = float(df["close"].values[-1])

    diff = swing_high - swing_low
    if current > (swing_high + swing_low) / 2:
        direction = "UP"
    else:
        direction = "DOWN"

    fib_ratios = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
    levels = {}
    for r in fib_ratios:
        if direction == "UP":
            price = swing_high - diff * r
        else:
            price = swing_low + diff * r
        levels[f"{r*100:.1f}%"] = round(price, 2)

    return {
        "direction": direction,
        "swing_high": round(swing_high, 2),
        "swing_low": round(swing_low, 2),
        "levels": levels,
    }


# ─── Candlestick Patterns ────────────────────────────────────────────────────

def _detect_patterns(df: pd.DataFrame) -> list:
    o = df["open"].values.astype(float)
    h = df["high"].values.astype(float)
    l_ = df["low"].values.astype(float)
    c = df["close"].values.astype(float)

    pattern_funcs = {
        "DOJI": talib.CDLDOJI,
        "HAMMER": talib.CDLHAMMER,
        "HANGING_MAN": talib.CDLHANGINGMAN,
        "SHOOTING_STAR": talib.CDLSHOOTINGSTAR,
        "ENGULFING": talib.CDLENGULFING,
        "HARAMI": talib.CDLHARAMI,
        "MORNING_STAR": talib.CDLMORNINGSTAR,
        "EVENING_STAR": talib.CDLEVENINGSTAR,
        "THREE_WHITE_SOLDIERS": talib.CDL3WHITESOLDIERS,
        "THREE_BLACK_CROWS": talib.CDL3BLACKCROWS,
        "PIERCING": talib.CDLPIERCING,
        "DARK_CLOUD": talib.CDLDARKCLOUDCOVER,
    }

    found = []
    for name, func in pattern_funcs.items():
        result = func(o, h, l_, c)
        # Check last 5 candles
        for i in range(-5, 0):
            val = int(result[i])
            if val != 0:
                sentiment = "BULLISH" if val > 0 else "BEARISH"
                found.append({
                    "pattern": name,
                    "candles_ago": abs(i),
                    "sentiment": sentiment,
                    "strength": abs(val),
                })
    return found


# ─── Signal Summary ──────────────────────────────────────────────────────────

def _summarise_signals(result: dict) -> dict:
    """Count bullish vs bearish signals across all indicators."""
    bullish = 0
    bearish = 0
    neutral = 0
    signals = []

    # MA
    ma = result.get("moving_averages", {})
    if ma.get("overall_signal") == "BULLISH":
        bullish += 1
        signals.append("MAs: BULLISH")
    elif ma.get("overall_signal") == "BEARISH":
        bearish += 1
        signals.append("MAs: BEARISH")

    # RSI
    rsi = result.get("rsi", {})
    if rsi.get("signal") == "OVERSOLD":
        bullish += 1
        signals.append("RSI: OVERSOLD (bullish)")
    elif rsi.get("signal") == "OVERBOUGHT":
        bearish += 1
        signals.append("RSI: OVERBOUGHT (bearish)")
    else:
        neutral += 1

    if rsi.get("divergence") == "BULLISH_DIVERGENCE":
        bullish += 1
        signals.append("RSI: BULLISH DIVERGENCE")
    elif rsi.get("divergence") == "BEARISH_DIVERGENCE":
        bearish += 1
        signals.append("RSI: BEARISH DIVERGENCE")

    # MACD
    macd = result.get("macd", {})
    if macd.get("crossover") == "BULLISH_CROSSOVER":
        bullish += 2
        signals.append("MACD: BULLISH CROSSOVER")
    elif macd.get("crossover") == "BEARISH_CROSSOVER":
        bearish += 2
        signals.append("MACD: BEARISH CROSSOVER")
    if macd.get("momentum") == "BULLISH":
        bullish += 1
    elif macd.get("momentum") == "BEARISH":
        bearish += 1

    # Bollinger
    bb = result.get("bollinger_bands", {})
    if bb.get("signal") == "OVERSOLD":
        bullish += 1
        signals.append("BB: OVERSOLD (bullish)")
    elif bb.get("signal") == "OVERBOUGHT":
        bearish += 1
        signals.append("BB: OVERBOUGHT (bearish)")

    # ADX
    adx = result.get("adx", {})
    if adx.get("trend_strength") in ("STRONG", "VERY_STRONG"):
        if adx.get("trend_direction") == "BULLISH":
            bullish += 1
            signals.append(f"ADX: STRONG BULLISH TREND ({adx.get('value')})")
        else:
            bearish += 1
            signals.append(f"ADX: STRONG BEARISH TREND ({adx.get('value')})")

    # Stochastic
    stoch = result.get("stochastic", {})
    if stoch.get("signal") == "OVERSOLD":
        bullish += 1
        signals.append("Stoch: OVERSOLD (bullish)")
    elif stoch.get("signal") == "OVERBOUGHT":
        bearish += 1
        signals.append("Stoch: OVERBOUGHT (bearish)")

    # Candlestick patterns
    for p in result.get("candlestick_patterns", []):
        if p["sentiment"] == "BULLISH":
            bullish += 1
            signals.append(f"Pattern: {p['pattern']} (bullish)")
        else:
            bearish += 1
            signals.append(f"Pattern: {p['pattern']} (bearish)")

    # Volume
    vol = result.get("volume_analysis", {})
    if vol.get("signal") == "HIGH_VOLUME":
        signals.append("Volume: ABOVE AVERAGE (confirms move)")

    total = bullish + bearish + neutral
    if total == 0:
        verdict = "INSUFFICIENT_DATA"
    elif bullish > bearish * 1.5:
        verdict = "BULLISH"
    elif bearish > bullish * 1.5:
        verdict = "BEARISH"
    else:
        verdict = "MIXED"

    return {
        "verdict": verdict,
        "bullish_signals": bullish,
        "bearish_signals": bearish,
        "neutral_signals": neutral,
        "key_signals": signals,
    }


# ─── Performance Metrics ─────────────────────────────────────────────────────

def calculate_performance(df: pd.DataFrame) -> dict:
    """Calculate return metrics over various periods."""
    close = df["close"]
    current = float(close.iloc[-1])
    perf = {}

    periods = {"1d": 1, "5d": 5, "1m": 21, "3m": 63, "6m": 126, "1y": 252}
    for label, days in periods.items():
        if len(close) > days:
            past = float(close.iloc[-days - 1])
            ret = ((current - past) / past) * 100
            perf[label] = round(ret, 2)

    return perf


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _safe_round(val, decimals=2):
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    try:
        return round(float(val), decimals)
    except (TypeError, ValueError):
        return None


def _format_crores(val):
    if val is None:
        return None
    try:
        crores = val / 1e7
        if crores >= 100:
            return f"{crores:,.0f} Cr"
        return f"{crores:,.2f} Cr"
    except (TypeError, ValueError):
        return None


# ─── Main ─────────────────────────────────────────────────────────────────────

def analyse_stock(symbol: str, mode: str = "full") -> dict:
    """Run complete analysis on a single stock.

    Data source strategy:
      - Historical OHLCV (technicals): yfinance — free, full history, no rate limits
      - Fundamentals (P/E, ROE, etc.): yfinance — Groww has zero fundamental data
      - Real-time quote (bid/ask/depth/OI/circuit): Groww API — if available
      - Technical indicators: TA-Lib on yfinance data
    """
    ns_symbol = normalise_symbol(symbol)
    display = clean_symbol(ns_symbol)

    output: dict = {
        "symbol": display,
        "exchange_symbol": ns_symbol,
        "analysis_time": datetime.now().isoformat(),
        "mode": mode,
        "data_sources": ["yfinance"],
    }

    # ── Historical data from yfinance (always — better for technicals) ──
    df = fetch_stock_data(ns_symbol, period="1y")
    if df is None or df.empty:
        output["error"] = f"No data found for {ns_symbol}. Verify the symbol is correct."
        return output

    # ── Technicals from TA-Lib on yfinance data ──
    technicals = calculate_technicals(df)
    output["technicals"] = technicals

    # ── Performance ──
    output["performance"] = calculate_performance(df)

    # ── Fundamentals from yfinance (Groww has none) ──
    if mode in ("full", "scan"):
        output["fundamentals"] = fetch_fundamentals(ns_symbol)

    # ── Real-time enrichment from Groww (if available) ──
    # Groww adds: bid/ask spread, market depth, OI, circuit limits, live IV
    # These are things yfinance simply cannot provide
    groww_data = fetch_groww_live(ns_symbol)
    if groww_data:
        output["data_sources"].append("groww_live")
        live = {}

        # Bid/Ask spread — critical for entry/exit timing
        if groww_data.get("bid") and groww_data.get("ask"):
            spread = float(groww_data["ask"]) - float(groww_data["bid"])
            spread_pct = (spread / float(groww_data["ltp"])) * 100 if groww_data.get("ltp") else 0
            live["bid"] = groww_data["bid"]
            live["ask"] = groww_data["ask"]
            live["spread"] = round(spread, 2)
            live["spread_pct"] = round(spread_pct, 3)
            live["spread_signal"] = "TIGHT" if spread_pct < 0.1 else "WIDE" if spread_pct > 0.5 else "NORMAL"

        # Market depth — see buying/selling pressure
        if groww_data.get("depth"):
            live["depth"] = groww_data["depth"]

        # Circuit limits — know bounds
        if groww_data.get("upper_circuit") and groww_data.get("lower_circuit"):
            live["upper_circuit"] = groww_data["upper_circuit"]
            live["lower_circuit"] = groww_data["lower_circuit"]
            ltp = float(groww_data.get("ltp") or 0)
            if ltp:
                live["headroom_to_upper_pct"] = round(((float(groww_data["upper_circuit"]) - ltp) / ltp) * 100, 2)
                live["headroom_to_lower_pct"] = round(((ltp - float(groww_data["lower_circuit"])) / ltp) * 100, 2)

        # Open Interest — institutional activity gauge
        if groww_data.get("open_interest"):
            live["open_interest"] = groww_data["open_interest"]
            live["oi_change"] = groww_data.get("oi_change")
            live["oi_change_pct"] = groww_data.get("oi_change_pct")

        # Implied Volatility — from Groww, no need to calculate
        if groww_data.get("implied_volatility"):
            live["implied_volatility"] = groww_data["implied_volatility"]

        output["groww_live"] = live

    return output


def main():
    parser = argparse.ArgumentParser(description="Stock Analyser for Indian Markets")
    parser.add_argument("symbols", nargs="*", help="Stock symbols (e.g., ONGC RELIANCE TCS)")
    parser.add_argument("--mode", choices=["quick", "full", "scan"], default="full")
    args = parser.parse_args()

    if not args.symbols:
        parser.print_help()
        sys.exit(1)

    results = []
    for sym in args.symbols:
        result = analyse_stock(sym, mode=args.mode)
        results.append(result)

    if len(results) == 1:
        print(json.dumps(results[0], indent=2, default=str))
    else:
        print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    main()
