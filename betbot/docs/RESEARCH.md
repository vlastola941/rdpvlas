# Research and validation notes

## Scope

This module is a corrected research scanner/backtester, not a production betting service. It intentionally excludes the unverified MelBet fuzzy matching/scraping path and the previously unused lambda/exp model outputs.

## Probability model

A usable edge requires probabilities estimated from data that were not used to fit the model. Market no-vig probabilities are a baseline, not ground truth. If a statistical model is added, its predicted probabilities must be calibrated on a validation set and blended explicitly; unused model outputs should be removed rather than presented as edge.

## Push, DNB, spreads, and totals

For decimal odds `O`:

- Simple bet: `EV = p_win * O - 1`, with `p_loss = 1 - p_win`.
- Push market: `EV = p_win * (O - 1) - p_loss`, with `p_win + p_loss + p_push = 1`.
- DNB home: `EV = p_home * (O - 1) - p_away`; a draw pushes.
- Totals: estimate over/under/push jointly. Do not normalize only the two decisive outcomes and then add push again.
- For an integer total or spread, an explicit push probability is required. The scanner does not invent one from a hardcoded scoring average.

The test suite covers these formulas and settlement examples.

## CLV

Use the last quote at or before a fixed cutoff such as `commence_time - 10 minutes`. Exclude post-start quotes from the main CLV metric.

- Raw CLV: `signal_odd / closing_odd - 1`.
- Fair/no-vig CLV: `signal_odd * closing_fair_probability - 1`.

CLV is a diagnostic, not proof of future profitability. Track raw and fair CLV separately and record whether each bet was actually accepted.

## Backtesting and risk

Use train/validation/untouched-test splits by time, parameter sensitivity analysis, reliability diagrams for probability calibration, and bootstrap confidence intervals by match. Include fees, slippage, limits, and rejected bets in execution research. A short winning streak is not evidence of edge.

Until calibration and out-of-sample results are available, use paper mode, small or no stakes, daily caps, drawdown stops, and limits on correlated exposure. Do not use parlays. Real-money deployment requires separate explicit approval.

## Data and compliance

Do not scrape or bypass bookmaker terms of service. Use official feeds/APIs where available. Keep API keys in environment variables or a secret manager, rotate any previously exposed keys, and never commit credentials.
