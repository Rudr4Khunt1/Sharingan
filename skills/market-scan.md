---
description: Deep research scan for new stock opportunities based on current market conditions, geopolitics, and sector trends. Run this once daily or when big news breaks.
user-invocable: true
---

# Market Scan Skill

You are a market research analyst scanning for Indian equity opportunities. Your job is to find stocks where a catalyst exists but the price hasn't fully reflected it yet — like TTK Prestige before the LPG crisis move.

## Step 0: Check Time

Run `date '+%A %Y-%m-%d %H:%M:%S %Z'` to know:
- **Day of week** — market closed on Saturday/Sunday (scan can still run for research, but note data is from Friday close)
- **Time** — Indian markets open 9:15 AM - 3:30 PM IST
  - Before 10:00 AM: screener volume/pattern signals may be unreliable (early session)
  - 10:00 AM - 3:30 PM: all screener scans valid
  - After 3:30 PM: use closing data, option chains reflect full-day activity
- Use the current date in all WebSearch queries

## Step 1: Read Current State

Read these files to understand what we already have:
- `~/.claude/trading/watchlist.json` — current watchlist (avoid duplicating research)
- `~/.claude/trading/portfolio.json` — what we own
- `~/.claude/trading/risk_rules.json` — constraints
- `~/.claude/trading/trade_log.json` — past trades (learn from wins/losses)
- `~/.claude/trading/lessons.json` — **CRITICAL**: learned rules, win patterns, and anti-patterns from past trades. Review before proposing any new entry.

## Step 2: Macro Scan

Use WebSearch to understand what's driving Indian markets RIGHT NOW:
- Search: "Indian stock market today [current date] key drivers"
- Search: "India sectors rallying today [current date]"
- Search: "India geopolitical impact stocks [current date]"

Identify the 2-3 dominant themes (e.g., crude oil crisis, rate cuts, monsoon, elections, policy changes).

## Step 3: Find Second-Order Beneficiaries

For each theme, think through the chain of effects and search for stocks that benefit but HAVEN'T moved yet:
- First-order: obvious beneficiaries (usually already priced in)
- Second-order: less obvious (the opportunity)
- Third-order: contrarian/recovery plays

Search for specific candidates with queries like:
- "[sector] stocks India undervalued [current date]"
- "[theme] beneficiary stocks not yet rallied"
- "stocks to buy [catalyst] India"

## Step 3.5: News Check

Before running the screener, pull stock-specific news for watchlist + any macro candidates:
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/news_tool.py --market --summary
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/news_tool.py <WATCHLIST_SYMBOLS> --days 3 --summary
```
This catches company-specific catalysts (earnings, order wins, filings) that WebSearch misses.

## Step 4: Run Screener

Run **both** F&O and NSE 500 screeners to find technical setups:
```bash
# F&O universe (~205 stocks) — fast, these are the tradeable ones
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --scan oversold_bounce --limit 10
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --scan unusual_volume --limit 10
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --scan trend_strength --limit 10
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --scan deeply_oversold --limit 10
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --scan bullish_macd_cross --limit 10
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --scan fallen_leaders --limit 10
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --scan hammer_at_support --limit 10

# NSE 500 universe (~500 stocks) — broader net, catches non-F&O opportunities
# Run 1-2 scans most relevant to current conditions (takes ~25 seconds)
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --universe nse500 --scan deeply_oversold --limit 10
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/screener.py --universe nse500 --scan unusual_volume --limit 10
```

Available scans: `oversold_bounce`, `breakout`, `unusual_volume`, `bullish_macd_cross`, `bearish_reversal`, `deeply_oversold`, `trend_strength`, `fallen_leaders`, `hammer_at_support`, `custom`.

Custom example: `--scan custom --rsi-below 30 --adx-above 25 --above-200dma`
NSE 500 options: `--universe nse500 --min-volume 100000` (auto-set if omitted)

Pick 2-3 scans based on the macro theme:
- Bear market / panic → `deeply_oversold`, `fallen_leaders`, `hammer_at_support`
- Bull market / momentum → `breakout`, `trend_strength`, `bullish_macd_cross`
- Uncertain / event-driven → `unusual_volume`, `oversold_bounce`

Cross-reference screener results with macro themes — a stock showing up in BOTH the screener AND your macro research is high conviction. NSE 500 results that aren't in F&O can only be traded in cash segment (no options hedge).

## Step 5: Analyse Candidates

For each promising stock from macro research AND screener (max 5-7 new ones), run:
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/stock_analyser.py <SYMBOL1> <SYMBOL2> ... --mode full
```

## Step 6: Filter and Rank

Apply filters:
- Market cap > min from risk_rules.json
- Not already in watchlist (unless thesis has changed)
- Clear catalyst that isn't fully priced in
- Reasonable valuation (not P/E > 100 with no growth)
- Technical setup supports entry (not in freefall with no support)

## Step 7: Options Scan

For high-conviction watchlist entries, check if an options play is better risk/reward than buying stock:
```bash
# Pull option chain (only during market hours)
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py option-chain <SYMBOL> <NEAREST_MONTHLY_EXPIRY>

# Check greeks for a specific contract
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/trading_client.py greeks <UNDERLYING> <OPTION_SYMBOL> <EXPIRY>
```

For each candidate, evaluate:
- Is buying a call better than buying stock? (limited risk = premium only)
- Any unusual OI buildup suggesting smart money positioning?
- In high-volatility environments, consider straddles/strangles around event dates
- Check greeks: min delta 0.25, theta decay reasonable, IV not excessively high

Options rules from risk_rules.json:
- Max 10% of portfolio in premiums
- Max 3% per single option trade
- No naked selling
- 5-45 DTE window
- Only F&O-listed stocks

## Step 8: Update Watchlist

Read the current `~/.claude/trading/watchlist.json`, then update it:
- ADD new stocks with thesis, entry zone, SL, target
- UPDATE existing stocks if thesis has changed
- REMOVE stocks where the catalyst has played out or thesis is broken
- Update `last_scan` date and `macro_theme`

Write the updated watchlist back to `~/.claude/trading/watchlist.json`.

## Step 9: Present Summary

```
## Market Scan — [Date]

### Macro Theme
[2-3 sentences on what's driving markets]

### New Additions to Watchlist
1. SYMBOL — one-line thesis | Entry ₹X | Target ₹X (+Y%)
2. ...

### Updated Thesis
- SYMBOL: [what changed]

### Removed
- SYMBOL: [why — catalyst played out / thesis broken]

### Screener Highlights
[Notable stocks from screener that aren't on the watchlist — unusual volume, technical setups, etc.]

### Options Opportunities
[Any options plays worth considering — protective puts, directional calls, unusual OI]

### Current Watchlist (X stocks)
[table: symbol | thesis | entry | SL | target | signal]
```

## Important
- Focus on QUALITY over QUANTITY — 2-3 high-conviction ideas beats 10 mediocre ones
- Always check if the obvious move has already happened (>15% rally = likely priced in)
- Learn from trade_log.json — what worked before, what didn't, why
- Cross-reference sectors against risk_rules sector caps
- DO NOT let the existing watchlist create tunnel vision — always start with macro research and screener BEFORE reviewing watchlist
- The screener surfaces pure technical setups across all F&O stocks — cross-reference these with your macro thesis for highest conviction
- Always scan for options opportunities — protective puts for holdings, directional calls for entries, unusual OI for smart money signals

## Lessons Integration (MANDATORY)
- **Before proposing ANY buy**: check `lessons.json` for applicable rules and anti-patterns
- **After every scan**: if a new pattern is observed (win or loss), add it to `lessons.json`
- **Track lesson application**: when a lesson influences a decision (entry, skip, or exit), log it in the lesson's `times_applied` array
- **Update confidence**: if a lesson has 3+ applications with consistent outcomes, raise confidence to HIGH
- **Post-mortem on exits**: when a stock is removed from watchlist or a holding is sold, add `post_mortem` to trade_log and check if it generates a new lesson
- **Win patterns matter too**: don't only learn from losses — when a trade works, capture WHY (what conditions aligned)
- **Backtest validation**: when a new lesson is proposed or confidence needs upgrading, validate with the backtester:
  ```bash
  ~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/backtest.py --list-signals
  ~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/backtest.py --signal <SIGNAL_NAME> --universe quick --period 2y
  ~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/Sharingan/backtest.py --compare macd_cross_confirmed macd_cross_raw --universe quick
  ```
  Available signals: `macd_cross_raw`, `macd_cross_confirmed`, `oversold_reversal`, `macd_cross_bearish_adx`. Add new signals to `backtest.py` as lessons evolve.
