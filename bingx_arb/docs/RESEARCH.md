# Research notes

## Pair selection

See [PAIR_SELECTION_REPORT.md](PAIR_SELECTION_REPORT.md) for the 60-day BingX M15 screen and continuous walk-forward results. The screen uses only training-window liquidity and cointegration data. Holdout models are refit at fold boundaries using prior bars only; open baskets carry across folds, and entries/exits use next-open prices with fees, slippage and signed historical funding.

No evaluated pair had a positive holdout result after costs. `DEFAULT_PORTFOLIO` is therefore empty. AVAX_LINK and DOGE_PEPE were explicitly evaluated and rejected by the unchanged cointegration filter.

## Original filter smoke test

Smoke test on public Binance BTC/ETH M15 data, 2026-10-01 — 2026-12-24, 8 065 aligned bars per leg:

- correlation: 0.9119
- Engle–Granger p-value: 0.165642
- result: model rejected by the cointegration filter; zero backtest trades

This is a filter check, not evidence of profitability. A high correlation alone was insufficient for a trade.

## Remaining research

1. Add order-book or explicit fill-probability models for the limit leg.
2. Model contract multipliers, liquidation and borrow costs for each perp.
3. Add portfolio-level exposure and unhedged-inventory limits to research backtests.
4. Forward-test only after a new out-of-sample report identifies positive pairs.
