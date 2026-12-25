# BingX Sorokafin research and guarded live bot

This package is a standalone research implementation for BingX USDT-M perpetual futures. It excludes the unprofitable Cross model and evaluates Cube Market, Cube Limit, Liquidity and Combined configurations on M15, H1 and H4.

## Research

```bash
python -m pip install -r bingx_sorokafin_bot/requirements.txt -r bingx_sorokafin_bot/requirements-dev.txt
python -m bingx_sorokafin_bot.study run \
  --cache-dir /tmp/bingx_sorokafin_data \
  --output docs/BINGX_SOROKAFIN_REPORT.md \
  --folds 3
pytest bingx_sorokafin_bot/tests
```

The downloader uses only public ccxt endpoints. The fixed research window is 2026-09-26 through 2026-12-25 UTC (90 days). Raw 15m candles and funding history are cached outside the repository. H1/H4 bars are closed-bar resamples of the 15m series. The report records current ticker eligibility, missing markets, funding coverage and all OOS metrics.

Execution assumptions are explicit: 2 bps Maker fee for limit fills, 5 bps Taker fee for market/gap entries and exits, slippage, spread, exchange contract/lot/price steps and signed 8h funding. Signals use closed bars and execute no earlier than the next bar. SL is evaluated before TP inside a bar. The first target closes 80%; the remaining 20% moves to breakeven, with optional ATR trailing disabled by default.

## Live safety

`live.py` starts with `DEFAULT_PORTFOLIO = []`. A non-empty portfolio is allowed only when every entry has explicit OOS approval, at least five round trips, positive net PnL/expectancy, PF > 1, max DD <= 6%, and positive results in every outer fold. Fold-specific walk-forward winners are not automatically deployed: a single fixed configuration must also pass a separate holdout on unseen data. An empty or corrupted-state portfolio blocks entries.

- `USE_SANDBOX=True` is the default. Real USDT trading requires both `USE_SANDBOX=False` and explicit `ALLOW_LIVE_TRADING=True`.
- API keys and optional Telegram settings are read from `~/.env`; `.env` is never stored in the repository.
- Entries require ccxt BingX atomic `create_order_with_take_profit_and_stop_loss`; unsupported exchanges fail closed.
- One-Way/Hedge mode is detected, with `HEDGE_MODE` available as an explicit override.
- Risk controls include 0.75–1.0% stop-based risk, at most three positions, 2.5% daily loss and 6% total drawdown locks; weaker live limits are rejected. Resting orders expire after 180 minutes by default.
- Position/pending state is stored atomically in JSON outside the repository; trades are logged to CSV outside the repository.
- Partial close and breakeven management are programmatic. Exchange-specific protection behavior must be verified in demo before any real deployment.

No real orders were placed during research or testing. No strategy profitability is guaranteed; demo and out-of-sample validation plus explicit approval are required before real-money use.
