#!/bin/bash
# Sharingan setup — run once on a new machine after cloning.
# Usage: bash setup.sh [/path/to/clone]  (defaults to script's own directory)

set -e

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRADING_DIR="$HOME/.claude/trading"
COMMANDS_DIR="$HOME/.claude/commands"

echo "Setting up Sharingan from: $REPO_DIR"

# 1. Create ~/.claude/trading and populate from templates
mkdir -p "$TRADING_DIR"
for template in "$REPO_DIR/trading/"*.template.json; do
  target="$TRADING_DIR/$(basename "${template/.template/}")"
  if [ ! -f "$target" ]; then
    cp "$template" "$target"
    echo "  Created $target"
  else
    echo "  Skipped $target (already exists)"
  fi
done

# risk_rules.json is not sensitive — always copy/update it
cp "$REPO_DIR/trading/risk_rules.json" "$TRADING_DIR/risk_rules.json"
echo "  Updated $TRADING_DIR/risk_rules.json"

# 2. Remind user to add credentials
if [ ! -f "$TRADING_DIR/.env" ]; then
  echo ""
  echo "  ACTION REQUIRED: Create $TRADING_DIR/.env with:"
  echo "    GROWW_API_KEY=your_key"
  echo "    GROWW_API_SECRET=your_secret"
  echo "    GROWW_TOTP_SECRET=your_totp_secret"
fi

# 3. Symlink skills into ~/.claude/commands/
mkdir -p "$COMMANDS_DIR"
for skill in "$REPO_DIR/skills/"*.md; do
  name="$(basename "$skill")"
  target="$COMMANDS_DIR/$name"
  if [ -L "$target" ]; then
    rm "$target"
  fi
  ln -s "$skill" "$target"
  echo "  Linked $target -> $skill"
done

# 4. Check Python env
PYTHON="$HOME/miniconda3/envs/pygeneral/bin/python"
if [ ! -f "$PYTHON" ]; then
  echo ""
  echo "  WARNING: $PYTHON not found."
  echo "  Install miniconda and create the pygeneral env:"
  echo "    conda create -n pygeneral python=3.11"
  echo "    conda activate pygeneral"
  echo "    pip install yfinance ta-lib pandas numpy growwapi pyotp"
fi

echo ""
echo "Done. Repo: $REPO_DIR"
echo "Edit scripts in $REPO_DIR — changes are live immediately."
echo "Trading state lives in $TRADING_DIR (not versioned)."
