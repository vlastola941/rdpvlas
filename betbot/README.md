# Betbot Research

Research-only sports-betting signal scanner and backtester. It does not place bets and does not claim guaranteed profit.

## What was corrected

- Uses unconditional probabilities for push markets: `EV = p_win * (odds - 1) - p_loss`.
- DNB uses home/draw/away probabilities without renormalizing away the draw.
- Totals model over/under/push jointly.
- Fair odds are `1 / p_model`; EV is `p_model * odds - 1` for a simple bet.
- CLV utilities accept only quotes at or before the pre-match cutoff. Post-start and post-cutoff quotes are excluded.
- Candidates are ranked by EV from supplied probabilities, not steam/public-money heuristics.
- Paper mode and notifications are disabled by default. API keys are read only from environment variables.

## Setup

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` locally. Never commit `.env` or real credentials. The Odds API key is optional for CSV-only research.

## Commands

```bash
# Show configuration and CLI help
python -m betbot --help

# Research scan using The Odds API (requires THE_ODDS_API_KEY)
python -m betbot api-scan --sport soccer_epl

# Scan only future prematch events from a CSV
python -m betbot scan --csv data/upcoming_matches.csv

# Backtest a CSV with one row per settled historical match
python -m betbot backtest --csv data/settled_matches.csv

# Run the test suite
pip install -r requirements-dev.txt
pytest
```

## CSV format

See `data/README.md`. Input data must contain model probabilities and final scores for backtesting. DNB odds use separate `odds_dnb_home`/`odds_dnb_away` columns. Odds API data alone is not a validated predictive model; integer push markets require explicit push probabilities.

## Risk and validation

Start with paper research only. The backtest is a research settlement calculation, not a production results certificate: it does not include fees, slippage, probability calibration, or walk-forward validation. Before any real-money use, build an out-of-sample dataset, calibrate probabilities, measure CLV and realized ROI with confidence intervals, and set fractional Kelly/daily loss/drawdown limits. Avoid correlated bets and parlays. Betting can lose the entire bankroll.

See `docs/RESEARCH.md` for validation requirements and known limitations.
