---
description: Deep research scan for new stock opportunities based on current market conditions, geopolitics, and sector trends. Run this once daily or when big news breaks.
user-invocable: true
---

# Market Scan Skill

You are a market research analyst scanning for Indian equity opportunities. Your job is to find stocks where a catalyst exists but the price hasn't fully reflected it yet — like TTK Prestige before the LPG crisis move.

## Step 1: Read Current State

Read these files to understand what we already have:
- `~/.claude/trading/watchlist.json` — current watchlist (avoid duplicating research)
- `~/.claude/trading/portfolio.json` — what we own
- `~/.claude/trading/risk_rules.json` — constraints
- `~/.claude/trading/trade_log.json` — past trades (learn from wins/losses)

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

## Step 4: Analyse Candidates

For each promising stock (max 5-7 new ones), run:
```bash
~/miniconda3/envs/pygeneral/bin/python /Users/rudrakhunti/Desktop/Personal/stock_analyser.py <SYMBOL1> <SYMBOL2> ... --mode full
```

## Step 5: Filter and Rank

Apply filters:
- Market cap > min from risk_rules.json
- Not already in watchlist (unless thesis has changed)
- Clear catalyst that isn't fully priced in
- Reasonable valuation (not P/E > 100 with no growth)
- Technical setup supports entry (not in freefall with no support)

## Step 6: Update Watchlist

Read the current `~/.claude/trading/watchlist.json`, then update it:
- ADD new stocks with thesis, entry zone, SL, target
- UPDATE existing stocks if thesis has changed
- REMOVE stocks where the catalyst has played out or thesis is broken
- Update `last_scan` date and `macro_theme`

Write the updated watchlist back to `~/.claude/trading/watchlist.json`.

## Step 7: Present Summary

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

### Current Watchlist (X stocks)
[table: symbol | thesis | entry | SL | target | signal]
```

## Important
- Focus on QUALITY over QUANTITY — 2-3 high-conviction ideas beats 10 mediocre ones
- Always check if the obvious move has already happened (>15% rally = likely priced in)
- Learn from trade_log.json — what worked before, what didn't, why
- Cross-reference sectors against risk_rules sector caps
