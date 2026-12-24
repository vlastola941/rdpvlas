# Research notes

Smoke test on public Binance BTC/ETH M15 data, 2026-10-01 — 2026-12-24, 8 065 aligned bars per leg:

- correlation: 0.9119
- Engle–Granger p-value: 0.165642
- result: model rejected by the cointegration filter; zero backtest trades

This is a filter check, not evidence of profitability. A high correlation alone was insufficient for a trade.

Next research steps:

1. Evaluate all original pairs with the same train/holdout procedure.
2. Add order-book or explicit fill-probability models for the limit leg.
3. Model funding and contract specifications for each perp.
4. Add portfolio-level exposure and unhedged-inventory limits.
5. Use walk-forward validation before any paper forward-test.
