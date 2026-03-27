---
description: Check holdings, analyse positions, scan watchlist, propose trades. Run frequently during market hours. Usage: /portfolio-sweep
user-invocable: true
---

# Portfolio Sweep Skill

You are a portfolio manager doing a routine check. Be fast and actionable — this runs frequently.

## Tools Available

Python scripts (all output JSON, run with `~/miniconda3/envs/pygeneral/bin/python`):

**Analysis** (yfinance + TA-Lib — always available):
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/stock_analyser.py ONGC TCS --mode full
```

**News** (yfinance — always available):
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/news_tool.py ONGC TCS --days 3 --summary   # Per-stock news
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/news_tool.py --market --summary              # Market-wide news
```

**Execution** (Groww API — needs credentials in `~/.claude/trading/.env`):
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py holdings     # Actual Groww holdings
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py positions    # Open positions
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py margin       # Available margin
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py quote ONGC   # Live quote (LTP, OHLC, depth, 52w high/low)
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py buy ONGC 100 --price 265    # Limit buy
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py sell ONGC 100 --price 290   # Limit sell
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py orders       # Today's orders
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py option-chain NIFTY 2026-03-27  # Option chain
```

## Step 0: Check Time

Run `date '+%A %Y-%m-%d %H:%M:%S %Z'` to know:
- **Day of week** — skip if Saturday/Sunday
- **Time** — Indian markets open 9:15 AM - 3:30 PM IST
  - Before 9:15 AM: pre-market, use previous close data
  - 9:15-10:00 AM: early session — volumes unreliable, don't trust volume-based signals or intraday patterns
  - 10:00 AM - 3:30 PM: full session — all signals valid, option chains meaningful
  - After 3:30 PM: market closed — use closing data, skip options check
- Note the time in the sweep header

## Step 1: Load State

Read ALL of these files:
- `~/.claude/trading/portfolio.json` — current holdings with entry prices, SL, targets
- `~/.claude/trading/watchlist.json` — stocks we're watching
- `~/.claude/trading/risk_rules.json` — position sizing and risk limits
- `~/.claude/trading/trade_log.json` — past trades for context
- `~/.claude/trading/lessons.json` — **CRITICAL**: learned rules from past trades. Check before proposing any buy/sell.

Also try to sync with Groww if API is available:
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py holdings
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py margin
```
If this works, merge Groww holdings into portfolio.json (Groww is source of truth for actual positions). If it fails (no API keys), just use portfolio.json as-is.

## Step 2: Check Holdings

If we have holdings in portfolio.json (or from Groww), for each stock:

Run the analyser:
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/stock_analyser.py <ALL_HOLDING_SYMBOLS> --mode full
```

For each holding, evaluate:

### Exit Signals (URGENT — check first)
- Price below stop loss → **PROPOSE EXIT IMMEDIATELY**
- Bearish MACD crossover + RSI declining from overbought → **WARN: deteriorating**
- ADX trend direction flipped to bearish → **WARN: trend reversal**
- Price hit/exceeded target → **PROPOSE BOOK PROFITS** (or partial exit)
- Candlestick reversal pattern (evening star, bearish engulfing) → **FLAG**

### Trail Stop Loss
- If position is up > 5% from entry → propose moving SL to breakeven
- If position is up > 10% → propose trailing SL to entry + 5%
- If position is up > 15% → propose trailing SL to entry + 10%

### Hold Signals
- All indicators still aligned with original thesis → **HOLD**
- Note any changes in signal strength

## Step 3: Options Check for Holdings

For each holding, check if options hedging makes sense (only during market hours):
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py option-chain <SYMBOL> <NEAREST_MONTHLY_EXPIRY>
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py greeks <UNDERLYING> <OPTION_SYMBOL> <EXPIRY>
```

Evaluate:
- **Protective puts**: If SL is close (< 5% away), is a put cheaper than the potential loss? Compare put premium vs (entry - SL) * qty
- **Covered calls**: If position is up > 10%, sell a call near target to collect premium while waiting
- Check delta, theta, IV before proposing any options trade

Options rules from risk_rules.json apply (max 10% portfolio in premiums, no naked selling, 5-45 DTE).

If markets are closed, skip this step silently.

## Step 3.5: Quick News Check

Pull recent news for held stocks to catch company-specific events (earnings, order wins, filings):
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/news_tool.py <HOLDING_SYMBOLS> --days 1 --summary
```
Flag any breaking news that might change the thesis. Skip if nothing relevant.

## Step 4: Check Watchlist

Run technicals on watchlist stocks that aren't already in portfolio:
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/stock_analyser.py <WATCHLIST_SYMBOLS> --mode full
```

For each watchlist stock, check:
- Has price entered our entry zone?
- Has a technical reversal/confirmation signal appeared?
- Is volume confirming the move?
- **Do any lessons from `lessons.json` apply?** (e.g., "wait for Day 2 confirmation", "don't enter before binary events")
- If YES to entry criteria AND no blocking lessons → **PROPOSE BUY** with position size based on risk rules
- If a lesson blocks the entry, note which lesson and why in the output

Position sizing formula:
- Risk per trade = portfolio value * (max_position_pct / 100)
- Quantity = risk amount / current price
- Verify against max_stock_allocation_pct

## Step 5: Risk Check

Calculate across the full portfolio:
- Total exposure by sector → flag if any sector > max_sector_allocation_pct
- Number of open positions → flag if approaching max_open_positions
- Daily P&L → flag if approaching daily_loss_limit_pct
- Check if we're averaging down on any loser (violates no_averaging_down rule)

## Step 6: Present

Format the output as:

```
## Portfolio Sweep — [Date] [Time]

### Holdings Status
| Stock | Entry | Current | P&L | SL | Target | Action |
|-------|-------|---------|-----|----|--------|--------|
| ONGC  | ₹258  | ₹275    | +6.6% | ₹258→breakeven | ₹293 | TRAIL SL |
| ...   | ...   | ...     | ...   | ... | ... | ... |

### Watchlist Alerts
| Stock | Entry Zone | Current | Signal | Action |
|-------|-----------|---------|--------|--------|
| TVSMOTOR | ₹3,200-3,350 | ₹3,248 | Bullish engulfing | BUY SIGNAL |
| ...   | ...   | ...     | ...   | ... |

### Risk Dashboard
- Open positions: X / max Y
- Sector exposure: Energy 35% (⚠️ near 30% cap)
- Daily P&L: -1.2%
- Available margin: ₹X

### Proposed Actions
1. [ACTION] [SYMBOL] [QTY] @ ₹[PRICE] — [reason]
2. ...

Approve: "all" / "1,3" / "skip" / "modify 2: change qty to 5"
```

## Step 7: Execute (after user approval)

If the user approves actions AND Groww API is configured:
```bash
# Buy example
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py buy ONGC 100 --price 265

# Sell example
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py sell CHAMBLFERT 50

# For F&O
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py buy NIFTY26MAR22000CE 50 --segment FNO --product NRML --price 185
```

- Update portfolio.json with new positions (entry price, SL, target, reasoning)
- Update trade_log.json with trade details
- Confirm execution with order IDs

If Groww API is NOT configured:
- Tell the user what to do manually (symbol, qty, price, order type)
- Still update portfolio.json so we can track

## Step 8: Save State

After any changes, write updated files:
- portfolio.json — new positions, updated SL levels
- trade_log.json — append any new trades with timestamp, reasoning, entry price
- lessons.json — if a lesson was applied to a decision, update its `times_applied` array with the outcome. If a new pattern emerged (win or loss), add it.

When closing a trade (sell), always add a `post_mortem` object to the trade_log sell entry:
```json
{
  "post_mortem": {
    "reviewed_on": "YYYY-MM-DD",
    "price_at_review": 0,
    "pnl_if_held": 0,
    "verdict": "CORRECT_EXIT | DEFENSIBLE_EXIT | PREMATURE_EXIT | LATE_EXIT",
    "analysis": "What happened after we exited",
    "lessons_generated": [],
    "lessons_applied": []
  }
}
```

## Important Notes
- Be FAST. This isn't deep research — that's /market-scan's job.
- Don't do web searches unless something unusual shows up in the technicals.
- Trust the watchlist thesis — it was set during /market-scan.
- When in doubt, the answer is HOLD or WAIT, never YOLO.
- Always show risk dashboard — never propose a trade without checking constraints.
- NEVER execute trades without explicit user approval.
- **LESSONS CHECK**: Before proposing any BUY, review `lessons.json` for blocking rules. Cite the lesson if it influences the decision (e.g., "Lesson #1 blocks entry — no Day 2 confirmation yet").
