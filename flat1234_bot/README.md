# BingX Flat 1-2-3-4 research bot

This standalone package formalizes and tests the Flat 1-2-3-4 mean-reversion model on BingX USDT-M perpetual futures. It evaluates `flat_1234` and `full_combined` (Flat + Cube + Liquidity) on H1 and H4. The Cross model is not included.

## Research

```bash
python -m pip install -r flat1234_bot/requirements.txt -r flat1234_bot/requirements-dev.txt
python -m flat1234_bot.study run \
  --cache-dir /tmp/bingx_sorokafin_data \
  --output docs/FLAT_1234_REPORT.md \
  --folds 3
pytest flat1234_bot/tests
```

The downloader uses public ccxt endpoints only. The fixed research window is 2026-09-26 through 2026-12-25 UTC (90 days). The requested 16 contracts are BTC, ETH, SOL, XRP, BNB, DOGE, SUI, AVAX, LINK, ADA, NEAR, APT, ARB, OP, WIF and 1000PEPE. Raw 15m candles and funding history are cached outside the repository. H1/H4 bars are closed-bar resamples of the 15m series.

## Flat formalization

- Points 1–2 use only prior closed bars. The trailing range must have at least two touches of each boundary and a width no greater than the configured ATR multiple. The candidate grid covers 10/12/15 bars and 2.5/3.0/3.5 ATR.
- Point 3 requires a breakout beyond the prior boundary and a return close inside the original range on the breakout candle or within 1–3 bars. Otherwise the setup expires.
- Market entries execute no earlier than the next bar. Limit entries use the broken boundary. The stop is beyond the breakout-candle extreme plus 0.25 ATR.
- The absolute target is the opposite boundary. Signal-time and actual-fill checks both require R:R >= 2.0. The first target closes 80%; the remaining 20% moves to breakeven.
- `full_combined` additionally evaluates the existing Cube and Liquidity detectors without changing their signal semantics.

Execution assumptions are 2 bps Maker fees for limit fills, 5 bps Taker fees for market/gap entries and exits, slippage, spread, exchange contract/lot/price steps and signed 8h funding. SL is evaluated before TP inside a bar. Walk-forward parameter selection uses only inner training windows; outer folds are OOS.

## Qualification and live safety

`docs/FLAT_1234_REPORT.md` contains the full ranking and winner table. Qualification requires at least five OOS round trips, positive net PnL in every one of three outer folds, PF > 1.2 and max DD <= 6%. These are research filters, not guarantees.

`live.py` intentionally keeps `DEFAULT_PORTFOLIO = []`; this task does not automatically deploy report winners. A separate fixed-configuration holdout on unseen data and explicit approval are required before live use. The inherited guards remain sandbox-by-default, explicit `ALLOW_LIVE_TRADING=True` for real USDT, credentials from `~/.env`, atomic SL/TP support checks, hedge-mode handling, risk locks, JSON state, CSV logs and emergency flattening.

No real orders were placed during research or testing. No strategy profitability is guaranteed; demo and out-of-sample validation plus explicit approval are required before real-money use.
