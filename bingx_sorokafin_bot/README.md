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

`live.py` contains six explicitly requested demo combinations (LINK H1/H4, ETH M15, BTC H1, XRP H1 and NEAR H1). `DEFAULT_PORTFOLIO` remains exactly these six approved combinations. With `BINGX_ENABLE_DERIBIT_HYBRID=True` in sandbox/demo mode, `portfolio_for_settings` adds two separate research-only BTC H1 and ETH H1 Deribit hybrid combinations; they are not represented as OOS-approved and are rejected in real mode. Every original entry still requires explicit OOS approval, at least five round trips, positive net PnL/expectancy, PF > 1, max DD <= 6%, and positive results in every outer fold. These research results are not a guarantee of future performance.

Real USDT trading requires `USE_SANDBOX=False`, `ALLOW_LIVE_TRADING=True` and `BINGX_REAL_PORTFOLIO_APPROVED=True` after a separate fixed-configuration holdout on unseen data. The approval flag is intentionally not set by the research workflow. An empty or corrupted-state portfolio blocks entries.

- `USE_SANDBOX=True` is the default. Real USDT trading requires `USE_SANDBOX=False`, explicit `ALLOW_LIVE_TRADING=True` and the separate `BINGX_REAL_PORTFOLIO_APPROVED=True` holdout approval.
- API keys and optional Telegram settings are read from `~/.env`; `.env` is never stored in the repository.
- Entries use ccxt BingX atomic `create_order_with_take_profit_and_stop_loss` when available. If it is unavailable, the fallback entry carries BingX raw `STOP_MARKET` and `TAKE_PROFIT_MARKET` parameters; other atomic errors fail closed to avoid duplicate entries. Hedge Mode sends `positionSide=LONG/SHORT` and never sends `reduceOnly`; one-way reduction keeps `reduceOnly`. Fallback SL/TP behavior must be verified in demo before real deployment.
- One-Way/Hedge mode is detected, with `HEDGE_MODE` available as an explicit override.
- Risk controls include 0.75–1.0% stop-based risk, at most three positions, 2.5% daily loss and 6% total drawdown locks; weaker live limits are rejected. Resting orders expire after 180 minutes by default.
- Position/pending state is stored atomically in JSON outside the repository; trades are logged to `Desktop/bingx_sorokafin_trades.csv` outside the repository using 14 semicolon-separated columns. Legacy CSV files are preserved with a `.legacy` suffix during schema migration.
- Closed positions are reconciled from matched `fetch_my_trades` or `fetch_closed_orders` executions, including actual fees where supplied. Missing or ambiguous history fails closed instead of estimating PnL from the current ticker; reconciliation is idempotent across restarts.
- Hedge mode configures leverage separately for LONG and SHORT. One-Way mode uses `BOTH`.
- After the 80% TP1 partial close, the residual 20% moves to breakeven and can use closed-bar ATR trailing (`BINGX_TRAIL_ATR_MULT=1.0`, activation `BINGX_TRAIL_ACTIVATION_ATR=1.5`) without moving the stop through the entry price.

## Deribit option levels

`deribit_options.py` uses the public, keyless Deribit REST endpoint `get_book_summary_by_currency` with `currency=BTC|ETH&kind=option`. It selects the nearest active expiration, aggregates call/put open interest by strike, and calculates `call_wall`, `put_wall`, `max_pain`, and `oi_bias`. Results are cached for 900 seconds by default (`BINGX_DERIBIT_CACHE_SECONDS`). Deribit reports option open interest with an approximately eight-hour delay, so this REST module is not a real-time OI feed.

`BINGX_USE_DERIBIT_FILTER=True` enables the BTC/ETH wall filter: LONG is blocked when `CALL WALL - price < 0.5 ATR`, and SHORT is blocked when `price - PUT WALL < 0.5 ATR` (`BINGX_DERIBIT_WALL_ATR` changes the threshold). Missing, stale, malformed, or failed Deribit data withholds levels and blocks dependent BTC/ETH entries; other combinations continue their normal cycle. Hybrid entries additionally require a Liquidity Sweep or Cube Break at the relevant wall and at least `BINGX_DERIBIT_MIN_REWARD_R=1.5R` to MAX PAIN. Hybrid combinations are demo/VST research only.

No real orders were placed during research or testing. No strategy profitability is guaranteed; demo and out-of-sample validation plus explicit approval are required before real-money use. Exchange-specific SL/TP behavior after programmatic trailing and the Deribit fallback must be verified in demo before any real deployment.
