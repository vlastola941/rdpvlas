# Flat 1-2-3-4 walk-forward OOS report

Research only. No profitability or future performance is guaranteed. No result is approved for real-money deployment without separate fixed-configuration validation and explicit approval.

## Data and execution rules

- Fixed window: `2026-09-26 00:00:00+00:00` through `2026-12-25 00:00:00+00:00` (90 days); public BingX USDT-M data through ccxt; raw caches are outside the repository.
- The requested 16 contracts are included: BTC, ETH, SOL, XRP, BNB, DOGE, SUI, AVAX, LINK, ADA, NEAR, APT, ARB, OP, WIF and 1000PEPE. Current ticker volume is informational and is not an additional qualification filter.
- Raw 15m candles are filtered to closed bars. H1 and H4 are deterministic resamples of those closed 15m bars; they are not native exchange H1/H4 series.
- Maker fee is 2 bps for limit fills and Taker fee is 5 bps for market/gap entries and all exits. Slippage, spread, exchange lot/price steps and signed 8h funding are included.
- Funding cost for a LONG is `notional × fundingRate`; for a SHORT it is the negative of that value. Funding is accrued only at event timestamps inside the holding interval.
- Signals use closed bars and execute no earlier than the next bar. SL is evaluated before TP inside an OHLC bar. The first target closes 80%; the remaining 20% moves to breakeven.
- Walk-forward uses 3 outer folds. Parameters are selected only on the inner training window; outer-fold results are OOS.

## Flat 1-2-3-4 formalization

- Points 1–2: the trailing `flat_min_bars` closed candles must have two touches of each boundary and a high/low range no wider than `flat_range_atr_max` ATR. Candidate grids use 10, 12 or 15 bars and 2.5, 3.0 or 3.5 ATR.
- Point 3: a candle must exceed the prior resistance or support. A return close inside the original range is required on the breakout candle or within the next 1–3 bars; otherwise the setup expires.
- Entry: market at the next bar after the return close, or a limit order at the broken boundary. The stop is beyond the breakout-candle extreme plus 0.25 ATR.
- Point 4: the absolute target is the opposite flat boundary. Both signal-time and actual-fill checks require R:R >= 2.0; invalid or too-close targets are skipped.

## Universe

| Coin | BingX symbol | Quote volume M USDT | Note |
|---|---|---:|---|
| BTC | BTC/USDT:USDT | 1305.56 |  |
| ETH | ETH/USDT:USDT | 659.42 |  |
| SOL | SOL/USDT:USDT | 145.96 |  |
| XRP | XRP/USDT:USDT | 34.70 |  |
| BNB | BNB/USDT:USDT | 16.55 |  |
| DOGE | DOGE/USDT:USDT | 19.33 |  |
| SUI | SUI/USDT:USDT | 16.43 |  |
| AVAX | AVAX/USDT:USDT | 19.40 |  |
| LINK | LINK/USDT:USDT | 20.79 |  |
| ADA | ADA/USDT:USDT | 12.14 |  |
| NEAR | NEAR/USDT:USDT | 24.28 |  |
| APT | APT/USDT:USDT | 11.35 |  |
| ARB | ARB/USDT:USDT | 14.01 |  |
| OP | OP/USDT:USDT | 10.57 |  |
| WIF | WIF/USDT:USDT | 7.85 |  |
| PEPE | 1000PEPE/USDT:USDT | 33.24 | 1000PEPE contract mapping |

## Strict OOS qualification

Qualification requires at least 5 OOS round trips, positive net PnL in every one of the 3 outer folds, total PF > 1.2 and max drawdown <= 6%. Max DD is the maximum outer-fold mark-to-market drawdown.

Qualified combinations: **2**.

| Rank | Coin | TF | Variant | OOS round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Positive folds | Qualified |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | LINK | H4 | full_combined | 5 | 80.00 | 5.47 | 92.04 | 2.69 | 460.20 | 23.34 | 3.17 | 3/3 | YES |
| 2 | NEAR | H1 | full_combined | 10 | 50.00 | 1.72 | 34.99 | 2.57 | 349.93 | 65.53 | -5.98 | 3/3 | YES |

## Full ranking

| Coin | TF | Variant | OOS round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Positive folds | Qualified |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LINK | H1 | full_combined | 11 | 63.64 | 3.24 | 79.89 | 3.32 | 878.77 | 137.04 | -5.84 | 2/3 | no |
| DOGE | H4 | full_combined | 7 | 71.43 | 7.34 | 118.16 | 3.41 | 827.11 | 46.21 | 3.51 | 2/3 | no |
| ADA | H1 | flat_1234 | 3 | 100.00 | inf | 270.00 | 2.12 | 810.00 | 64.36 | -0.27 | 2/3 | no |
| SOL | H1 | full_combined | 12 | 41.67 | 1.79 | 45.14 | 4.17 | 541.71 | 144.72 | -9.80 | 2/3 | no |
| LINK | H4 | flat_1234 | 2 | 100.00 | inf | 265.11 | 1.04 | 530.21 | 28.11 | -3.54 | 2/3 | no |
| LINK | H4 | full_combined | 5 | 80.00 | 5.47 | 92.04 | 2.69 | 460.20 | 23.34 | 3.17 | 3/3 | YES |
| XRP | H4 | full_combined | 4 | 50.00 | 3.34 | 111.32 | 2.92 | 445.28 | 34.36 | -12.31 | 2/3 | no |
| DOGE | H1 | full_combined | 18 | 38.89 | 1.41 | 23.88 | 6.54 | 429.82 | 230.47 | 3.72 | 2/3 | no |
| XRP | H1 | full_combined | 11 | 54.55 | 1.81 | 35.93 | 3.82 | 395.23 | 115.49 | 2.88 | 2/3 | no |
| NEAR | H1 | full_combined | 10 | 50.00 | 1.72 | 34.99 | 2.57 | 349.93 | 65.53 | -5.98 | 3/3 | YES |
| ADA | H1 | full_combined | 18 | 50.00 | 1.35 | 16.91 | 6.21 | 304.31 | 225.46 | -3.93 | 2/3 | no |
| BTC | H1 | full_combined | 14 | 42.86 | 1.39 | 21.09 | 5.02 | 295.20 | 232.33 | -8.60 | 2/3 | no |
| ARB | H4 | flat_1234 | 2 | 50.00 | 4.00 | 146.38 | 2.73 | 292.76 | 16.97 | 7.79 | 1/3 | no |
| XRP | H4 | flat_1234 | 2 | 50.00 | 4.01 | 144.57 | 1.54 | 289.14 | 22.71 | -2.93 | 1/3 | no |
| SUI | H1 | flat_1234 | 3 | 66.67 | 4.14 | 89.48 | 1.50 | 268.44 | 66.38 | 0.12 | 2/3 | no |
| ETH | H4 | full_combined | 10 | 50.00 | 1.43 | 21.00 | 3.94 | 210.01 | 64.74 | -3.64 | 2/3 | no |
| APT | H4 | full_combined | 8 | 37.50 | 1.37 | 22.37 | 3.50 | 178.94 | 66.96 | 1.11 | 1/3 | no |
| NEAR | H4 | full_combined | 5 | 60.00 | 1.77 | 30.68 | 2.44 | 153.39 | 12.61 | -2.42 | 2/3 | no |
| BTC | H1 | flat_1234 | 1 | 100.00 | inf | 135.08 | 0.41 | 135.08 | 35.15 | 0.00 | 1/3 | no |
| PEPE | H4 | flat_1234 | 1 | 100.00 | inf | 105.88 | 0.48 | 105.88 | 7.91 | -0.15 | 1/3 | no |
| BNB | H1 | full_combined | 17 | 41.18 | 1.08 | 4.82 | 6.04 | 81.91 | 239.80 | 3.20 | 1/3 | no |
| WIF | H4 | flat_1234 | 2 | 50.00 | 1.73 | 35.05 | 2.44 | 70.09 | 39.36 | -3.55 | 1/3 | no |
| ETH | H1 | full_combined | 18 | 33.33 | 1.05 | 3.20 | 6.72 | 57.54 | 186.50 | -1.74 | 1/3 | no |
| XRP | H1 | flat_1234 | 4 | 25.00 | 1.08 | 5.88 | 1.88 | 23.52 | 100.22 | 3.62 | 1/3 | no |
| AVAX | H4 | full_combined | 9 | 44.44 | 1.03 | 1.35 | 2.62 | 12.18 | 49.09 | 1.68 | 2/3 | no |
| SOL | H4 | flat_1234 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0/3 | no |
| BNB | H4 | flat_1234 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0/3 | no |
| DOGE | H4 | flat_1234 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0/3 | no |
| SUI | H4 | flat_1234 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0/3 | no |
| NEAR | H4 | flat_1234 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0/3 | no |
| BNB | H4 | full_combined | 6 | 50.00 | 1.00 | -0.09 | 2.64 | -0.52 | 29.61 | 4.07 | 1/3 | no |
| BTC | H4 | full_combined | 12 | 41.67 | 0.98 | -1.33 | 4.05 | -15.90 | 87.49 | -0.31 | 1/3 | no |
| SUI | H4 | full_combined | 7 | 42.86 | 0.91 | -4.39 | 4.31 | -30.72 | 33.12 | -1.47 | 1/3 | no |
| ETH | H1 | flat_1234 | 3 | 33.33 | 0.79 | -12.30 | 4.57 | -36.89 | 77.31 | -0.91 | 1/3 | no |
| WIF | H4 | full_combined | 8 | 37.50 | 0.87 | -6.58 | 4.04 | -52.66 | 39.41 | 1.18 | 1/3 | no |
| PEPE | H1 | flat_1234 | 8 | 25.00 | 0.67 | -7.00 | 0.94 | -55.99 | 45.50 | -1.05 | 1/3 | no |
| OP | H4 | flat_1234 | 1 | 0.00 | 0.00 | -95.13 | 2.98 | -95.13 | 8.45 | -0.91 | 0/3 | no |
| BTC | H4 | flat_1234 | 1 | 0.00 | 0.00 | -96.91 | 0.97 | -96.91 | 13.89 | 0.00 | 0/3 | no |
| AVAX | H4 | flat_1234 | 1 | 0.00 | 0.00 | -97.50 | 1.92 | -97.50 | 8.61 | 0.10 | 0/3 | no |
| ETH | H4 | flat_1234 | 1 | 0.00 | 0.00 | -97.55 | 1.13 | -97.55 | 10.89 | 0.26 | 0/3 | no |
| APT | H4 | flat_1234 | 1 | 0.00 | 0.00 | -97.84 | 1.26 | -97.84 | 10.68 | 0.11 | 0/3 | no |
| NEAR | H1 | flat_1234 | 5 | 20.00 | 0.74 | -19.64 | 5.96 | -98.18 | 75.52 | -0.92 | 1/3 | no |
| SOL | H4 | full_combined | 8 | 25.00 | 0.80 | -12.33 | 4.12 | -98.61 | 47.96 | -3.86 | 1/3 | no |
| ADA | H4 | flat_1234 | 1 | 0.00 | 0.00 | -98.61 | 1.44 | -98.61 | 15.48 | 0.61 | 0/3 | no |
| ADA | H4 | full_combined | 9 | 44.44 | 0.78 | -12.38 | 3.22 | -111.45 | 68.26 | 3.97 | 1/3 | no |
| BNB | H1 | flat_1234 | 2 | 0.00 | 0.00 | -91.70 | 1.83 | -183.40 | 67.42 | 0.00 | 0/3 | no |
| APT | H1 | flat_1234 | 6 | 16.67 | 0.54 | -34.54 | 5.84 | -207.24 | 120.73 | -0.02 | 1/3 | no |
| DOGE | H1 | flat_1234 | 7 | 14.29 | 0.60 | -31.84 | 4.00 | -222.87 | 136.03 | 0.94 | 1/3 | no |
| WIF | H1 | flat_1234 | 8 | 25.00 | 0.60 | -28.17 | 12.71 | -225.35 | 145.22 | 2.30 | 1/3 | no |
| OP | H1 | flat_1234 | 8 | 12.50 | 0.63 | -29.34 | 4.52 | -234.73 | 134.87 | -0.66 | 1/3 | no |
| LINK | H1 | flat_1234 | 3 | 0.00 | 0.00 | -87.77 | 3.92 | -263.30 | 68.03 | 1.43 | 0/3 | no |
| SOL | H1 | flat_1234 | 3 | 0.00 | 0.00 | -91.21 | 1.92 | -273.62 | 62.17 | -0.48 | 0/3 | no |
| ARB | H1 | flat_1234 | 7 | 14.29 | 0.49 | -39.56 | 3.67 | -276.95 | 113.19 | 0.84 | 1/3 | no |
| ARB | H1 | full_combined | 19 | 31.58 | 0.77 | -15.14 | 6.81 | -287.65 | 156.15 | -0.91 | 1/3 | no |
| SUI | H1 | full_combined | 21 | 33.33 | 0.77 | -14.94 | 5.68 | -313.72 | 204.48 | 2.85 | 1/3 | no |
| ARB | H4 | full_combined | 11 | 27.27 | 0.59 | -28.82 | 6.21 | -317.02 | 48.32 | 0.89 | 1/3 | no |
| PEPE | H1 | full_combined | 19 | 31.58 | 0.68 | -18.55 | 5.83 | -352.50 | 135.63 | 0.24 | 1/3 | no |
| PEPE | H4 | full_combined | 8 | 12.50 | 0.38 | -53.21 | 4.86 | -425.71 | 32.33 | 0.33 | 1/3 | no |
| AVAX | H1 | flat_1234 | 5 | 0.00 | 0.00 | -93.90 | 3.28 | -469.51 | 96.00 | -0.09 | 0/3 | no |
| OP | H4 | full_combined | 10 | 20.00 | 0.27 | -49.56 | 4.30 | -495.58 | 48.83 | -0.82 | 1/3 | no |
| WIF | H1 | full_combined | 22 | 36.36 | 0.60 | -24.82 | 6.61 | -546.11 | 221.19 | 3.82 | 1/3 | no |
| APT | H1 | full_combined | 23 | 30.43 | 0.53 | -29.80 | 6.55 | -685.46 | 236.35 | 4.39 | 1/3 | no |
| OP | H1 | full_combined | 24 | 20.83 | 0.54 | -34.09 | 8.27 | -818.06 | 249.42 | 0.96 | 1/3 | no |
| AVAX | H1 | full_combined | 23 | 26.09 | 0.42 | -41.40 | 7.02 | -952.12 | 239.82 | -2.86 | 1/3 | no |

## Selected walk-forward parameters for qualified combinations

- **LINK H4 full_combined**
  - Fold 1: model=full_combined, flat_entry=market, range_ATR=2.5, flat_bars=10, wait=1, RR=2, cube_entry=market, liquidity_entry=limit; round trips=1, net PnL=179.38 USDT
  - Fold 2: model=full_combined, flat_entry=market, range_ATR=2.5, flat_bars=10, wait=1, RR=2, cube_entry=market, liquidity_entry=limit; round trips=2, net PnL=184.86 USDT
  - Fold 3: model=full_combined, flat_entry=market, range_ATR=2.5, flat_bars=10, wait=1, RR=2, cube_entry=market, liquidity_entry=limit; round trips=2, net PnL=95.97 USDT
- **NEAR H1 full_combined**
  - Fold 1: model=full_combined, flat_entry=market, range_ATR=2.5, flat_bars=10, wait=1, RR=2, cube_entry=market, liquidity_entry=limit; round trips=5, net PnL=76.76 USDT
  - Fold 2: model=full_combined, flat_entry=limit, range_ATR=3.5, flat_bars=15, wait=1, RR=2, cube_entry=market, liquidity_entry=limit; round trips=3, net PnL=73.57 USDT
  - Fold 3: model=full_combined, flat_entry=market, range_ATR=3.5, flat_bars=15, wait=1, RR=2, cube_entry=market, liquidity_entry=limit; round trips=2, net PnL=199.60 USDT

## Data quality and exclusions

- No study or data errors were recorded in this run.
- PEPE uses the available `1000PEPE/USDT:USDT` contract and is not silently treated as spot PEPE.
- Funding history coverage is reported per combination. Missing funding events are not fabricated.
- `DEFAULT_PORTFOLIO` in `live.py` is intentionally not populated from this report. A separate fixed-configuration holdout and explicit approval are required before any live use.

## Reproduce

```bash
python -m flat1234_bot.study run --cache-dir /tmp/bingx_sorokafin_data --output docs/FLAT_1234_REPORT.md --folds 3
pytest flat1234_bot/tests
```
