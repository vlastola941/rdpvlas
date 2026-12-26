# BingX Sorokafin walk-forward research report

Research only. No profitability or future performance is guaranteed. No combination is approved for real-money deployment without separate validation and explicit approval.

## Data and execution rules

- Fixed window: `2026-09-26 00:00:00+00:00` through `2026-12-25 00:00:00+00:00` (90 days); public BingX USDT-M data through ccxt; raw caches are outside the repository.
- Raw 15m candles are filtered to closed bars. H1 and H4 are deterministic resamples of those closed 15m bars; they are not represented as native exchange H1/H4 series.
- Cube Market uses next-open market entries; Cube Limit and Liquidity use validated limit orders. Maker fee is 2 bps for limit fills and taker fee is 5 bps for market/gap fills and all exits. Slippage, spread, exchange lot/price steps and signed 8h funding are included.
- Funding cost for a LONG is `notional × fundingRate`; for a SHORT it is the negative of that value. Positive rates therefore cost longs and pay shorts. Funding is accrued only at event timestamps inside the holding interval.
- Signals use closed bars and execute no earlier than the next bar. SL is evaluated before TP inside an OHLC bar. The first target closes 80%; the remaining 20% moves to breakeven, with optional ATR trailing disabled by default.
- Walk-forward uses 3 outer folds by default. Parameters are selected only on the inner training window. Fixed holdout results are supplementary.

## Universe and eligibility

Eligibility uses the current public BingX ticker quote volume and a 20M USDT threshold. Available but currently ineligible coins remain in research and are marked `no` in the ranking.

| Coin | BingX symbol | Quote volume M USDT | Eligible | Note |
|---|---|---:|---|---|
| BTC | BTC/USDT:USDT | 1299.25 | YES |  |
| ETH | ETH/USDT:USDT | 657.67 | YES |  |
| SOL | SOL/USDT:USDT | 145.05 | YES |  |
| XRP | XRP/USDT:USDT | 34.76 | YES |  |
| BNB | BNB/USDT:USDT | 16.62 | no |  |
| DOGE | DOGE/USDT:USDT | 19.71 | no |  |
| SUI | SUI/USDT:USDT | 16.08 | no |  |
| AVAX | AVAX/USDT:USDT | 18.57 | no |  |
| LINK | LINK/USDT:USDT | 20.53 | YES |  |
| ADA | ADA/USDT:USDT | 12.17 | no |  |
| TON | - | 0.00 | no | USDT-M market not found |
| NEAR | NEAR/USDT:USDT | 23.66 | YES |  |
| APT | APT/USDT:USDT | 10.63 | no |  |
| ARB | ARB/USDT:USDT | 14.14 | no |  |
| OP | OP/USDT:USDT | 10.91 | no |  |
| WIF | WIF/USDT:USDT | 8.17 | no |  |
| PEPE | 1000PEPE/USDT:USDT | 32.77 | YES | 1000PEPE contract mapping |

## Strict OOS qualification

A combination qualifies only with at least 5 OOS round trips, positive net PnL, PF > 1, positive expectancy, max DD <= 6%, and positive net PnL in every outer fold. This is a research filter, not a guarantee.

Qualified combinations: **8**.

| Rank | Coin | TF | Model | Exits | Round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Qualified |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | LINK | H1 | combined | 10 | 5 | 100.00 | inf | 270.90 | 1.42 | 1354.48 | 52.73 | 0.73 | YES |
| 2 | ETH | M15 | cube_market | 31 | 21 | 47.62 | 1.93 | 46.43 | 5.03 | 975.08 | 472.27 | -5.54 | YES |
| 3 | ETH | M15 | combined | 44 | 29 | 55.17 | 1.75 | 31.89 | 4.72 | 924.67 | 608.36 | -3.60 | YES |
| 4 | BTC | H1 | combined | 14 | 9 | 55.56 | 2.87 | 80.46 | 5.02 | 724.17 | 135.17 | -6.37 | YES |
| 5 | XRP | H1 | cube_market | 10 | 6 | 66.67 | 4.10 | 103.21 | 2.88 | 619.27 | 77.79 | 5.26 | YES |
| 6 | BTC | H1 | liquidity | 16 | 9 | 77.78 | 4.01 | 63.97 | 1.56 | 575.75 | 67.05 | -2.82 | YES |
| 7 | LINK | H4 | combined | 8 | 5 | 80.00 | 5.27 | 87.83 | 2.69 | 439.15 | 23.47 | 0.76 | YES |
| 8 | NEAR | H1 | combined | 14 | 10 | 50.00 | 1.72 | 34.99 | 2.57 | 349.93 | 65.53 | -5.98 | YES |

## Top OOS combinations (including non-qualified)

| Rank | Coin | TF | Model | Exits | Round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Qualified |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | LINK | H1 | combined | 10 | 5 | 100.00 | inf | 270.90 | 1.42 | 1354.48 | 52.73 | 0.73 | YES |
| 2 | ETH | M15 | cube_market | 31 | 21 | 47.62 | 1.93 | 46.43 | 5.03 | 975.08 | 472.27 | -5.54 | YES |
| 3 | SOL | M15 | cube_limit | 34 | 26 | 30.77 | 1.59 | 37.46 | 9.44 | 974.02 | 478.05 | 4.20 | no |
| 4 | DOGE | H4 | combined | 11 | 6 | 83.33 | 34.42 | 154.96 | 1.91 | 929.79 | 38.63 | -1.12 | no |
| 5 | ETH | M15 | combined | 44 | 29 | 55.17 | 1.75 | 31.89 | 4.72 | 924.67 | 608.36 | -3.60 | YES |
| 6 | BTC | H1 | cube_limit | 18 | 12 | 50.00 | 2.43 | 67.34 | 4.85 | 808.10 | 163.34 | -9.82 | no |
| 7 | ARB | M15 | cube_limit | 39 | 27 | 44.44 | 1.56 | 29.60 | 6.91 | 799.15 | 402.87 | -6.34 | no |
| 8 | BTC | M15 | cube_market | 32 | 22 | 45.45 | 1.69 | 35.34 | 5.15 | 777.50 | 564.42 | -7.88 | no |

## Full ranking

| Coin | TF | Model | Exits | Round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Qualified |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LINK | H1 | combined | 10 | 5 | 100.00 | inf | 270.90 | 1.42 | 1354.48 | 52.73 | 0.73 | YES |
| ETH | M15 | cube_market | 31 | 21 | 47.62 | 1.93 | 46.43 | 5.03 | 975.08 | 472.27 | -5.54 | YES |
| SOL | M15 | cube_limit | 34 | 26 | 30.77 | 1.59 | 37.46 | 9.44 | 974.02 | 478.05 | 4.20 | no |
| DOGE | H4 | combined | 11 | 6 | 83.33 | 34.42 | 154.96 | 1.91 | 929.79 | 38.63 | -1.12 | no |
| ETH | M15 | combined | 44 | 29 | 55.17 | 1.75 | 31.89 | 4.72 | 924.67 | 608.36 | -3.60 | YES |
| BTC | H1 | cube_limit | 18 | 12 | 50.00 | 2.43 | 67.34 | 4.85 | 808.10 | 163.34 | -9.82 | no |
| ARB | M15 | cube_limit | 39 | 27 | 44.44 | 1.56 | 29.60 | 6.91 | 799.15 | 402.87 | -6.34 | no |
| BTC | M15 | cube_market | 32 | 22 | 45.45 | 1.69 | 35.34 | 5.15 | 777.50 | 564.42 | -7.88 | no |
| XRP | M15 | cube_limit | 24 | 18 | 33.33 | 1.73 | 42.96 | 5.47 | 773.34 | 431.51 | -12.00 | no |
| ETH | H1 | cube_limit | 13 | 9 | 44.44 | 2.62 | 84.61 | 3.03 | 761.49 | 117.31 | -9.07 | no |
| APT | M15 | cube_market | 28 | 20 | 45.00 | 1.74 | 37.98 | 6.75 | 759.57 | 441.44 | -6.56 | no |
| BTC | H1 | combined | 14 | 9 | 55.56 | 2.87 | 80.46 | 5.02 | 724.17 | 135.17 | -6.37 | YES |
| LINK | H1 | cube_limit | 12 | 9 | 33.33 | 2.22 | 76.64 | 3.60 | 689.78 | 106.70 | 1.00 | no |
| APT | H4 | combined | 8 | 5 | 60.00 | 4.39 | 133.43 | 2.80 | 667.16 | 30.91 | -1.61 | no |
| APT | H4 | cube_market | 5 | 3 | 66.67 | 7.62 | 220.43 | 1.23 | 661.28 | 15.54 | -1.90 | no |
| XRP | H1 | cube_market | 10 | 6 | 66.67 | 4.10 | 103.21 | 2.88 | 619.27 | 77.79 | 5.26 | YES |
| LINK | H1 | cube_market | 14 | 9 | 55.56 | 2.50 | 65.27 | 4.73 | 587.44 | 96.39 | -2.48 | no |
| BTC | H1 | liquidity | 16 | 9 | 77.78 | 4.01 | 63.97 | 1.56 | 575.75 | 67.05 | -2.82 | YES |
| APT | H4 | cube_limit | 3 | 2 | 50.00 | 6.64 | 276.45 | 1.41 | 552.89 | 12.32 | -1.32 | no |
| DOGE | H4 | cube_market | 8 | 5 | 60.00 | 5.41 | 108.70 | 3.07 | 543.48 | 30.87 | -5.30 | no |
| DOGE | H4 | cube_limit | 5 | 3 | 66.67 | 6.78 | 180.02 | 3.75 | 540.07 | 19.87 | -7.41 | no |
| LINK | H4 | cube_limit | 4 | 3 | 100.00 | inf | 178.46 | 1.60 | 535.39 | 14.40 | -0.20 | no |
| DOGE | H1 | cube_market | 14 | 10 | 40.00 | 1.87 | 51.13 | 3.49 | 511.31 | 111.94 | 3.73 | no |
| ARB | H4 | cube_limit | 5 | 4 | 50.00 | 3.49 | 121.71 | 3.02 | 486.84 | 14.84 | -3.23 | no |
| WIF | H1 | combined | 18 | 12 | 50.00 | 1.80 | 39.62 | 4.34 | 475.47 | 121.94 | -1.64 | no |
| ADA | M15 | cube_market | 33 | 23 | 43.48 | 1.37 | 20.22 | 4.38 | 464.97 | 541.54 | 3.04 | no |
| XRP | H1 | combined | 17 | 11 | 54.55 | 1.92 | 40.69 | 3.82 | 447.62 | 118.21 | 6.90 | no |
| BNB | H1 | combined | 13 | 8 | 62.50 | 2.45 | 54.99 | 3.95 | 439.94 | 86.62 | 1.67 | no |
| LINK | H4 | combined | 8 | 5 | 80.00 | 5.27 | 87.83 | 2.69 | 439.15 | 23.47 | 0.76 | YES |
| BTC | M15 | liquidity | 16 | 11 | 45.45 | 1.78 | 39.03 | 3.90 | 429.29 | 178.50 | -8.92 | no |
| BTC | M15 | combined | 40 | 28 | 42.86 | 1.28 | 14.99 | 6.70 | 419.80 | 716.12 | -8.16 | no |
| BTC | H1 | cube_market | 17 | 12 | 41.67 | 1.56 | 31.63 | 5.02 | 379.51 | 183.06 | -6.56 | no |
| LINK | H4 | cube_market | 4 | 3 | 100.00 | inf | 123.09 | 1.55 | 369.28 | 15.08 | -0.11 | no |
| WIF | H1 | liquidity | 14 | 8 | 75.00 | 3.34 | 45.98 | 1.56 | 367.84 | 46.13 | -0.36 | no |
| XRP | M15 | cube_market | 32 | 23 | 39.13 | 1.27 | 15.40 | 6.24 | 354.29 | 456.79 | -10.26 | no |
| NEAR | H1 | combined | 14 | 10 | 50.00 | 1.72 | 34.99 | 2.57 | 349.93 | 65.53 | -5.98 | YES |
| ETH | H4 | cube_market | 5 | 3 | 100.00 | inf | 115.83 | 1.18 | 347.50 | 10.55 | -0.81 | no |
| APT | M15 | combined | 29 | 21 | 42.86 | 1.29 | 15.32 | 6.54 | 321.62 | 447.09 | -0.96 | no |
| DOGE | H1 | liquidity | 12 | 7 | 71.43 | 2.56 | 43.21 | 1.95 | 302.50 | 38.66 | 0.30 | no |
| SUI | H1 | combined | 16 | 11 | 54.55 | 1.61 | 27.42 | 3.70 | 301.61 | 97.84 | 0.98 | no |
| OP | H1 | cube_limit | 18 | 13 | 38.46 | 1.39 | 22.49 | 5.09 | 292.35 | 121.38 | 2.28 | no |
| BNB | H1 | liquidity | 16 | 10 | 60.00 | 1.77 | 29.02 | 3.53 | 290.16 | 103.69 | -4.17 | no |
| ETH | H4 | combined | 8 | 5 | 80.00 | 3.78 | 54.92 | 1.70 | 274.61 | 16.19 | -2.86 | no |
| PEPE | H1 | liquidity | 20 | 12 | 66.67 | 1.80 | 22.03 | 3.71 | 264.38 | 63.19 | 4.55 | no |
| SOL | H4 | cube_limit | 8 | 7 | 28.57 | 1.66 | 36.67 | 3.27 | 256.72 | 38.79 | -1.52 | no |
| DOGE | M15 | liquidity | 16 | 9 | 77.78 | 2.32 | 27.19 | 1.40 | 244.73 | 111.82 | 1.81 | no |
| DOGE | H1 | combined | 20 | 15 | 33.33 | 1.22 | 13.86 | 6.54 | 207.88 | 175.95 | 4.88 | no |
| AVAX | H4 | combined | 10 | 7 | 57.14 | 1.84 | 29.69 | 2.04 | 207.81 | 36.77 | 0.84 | no |
| SOL | M15 | combined | 27 | 19 | 42.11 | 1.19 | 10.67 | 6.66 | 202.67 | 368.22 | -6.52 | no |
| ADA | H4 | liquidity | 4 | 2 | 100.00 | inf | 100.68 | 0.39 | 201.36 | 6.21 | -0.63 | no |
| BTC | H4 | cube_market | 6 | 5 | 40.00 | 1.68 | 39.99 | 1.97 | 199.93 | 34.25 | -2.34 | no |
| SOL | H4 | cube_market | 6 | 5 | 40.00 | 1.98 | 38.76 | 3.48 | 193.79 | 31.79 | -6.25 | no |
| SOL | H4 | combined | 6 | 5 | 40.00 | 1.98 | 38.76 | 3.48 | 193.79 | 31.79 | -6.25 | no |
| LINK | H4 | liquidity | 7 | 4 | 75.00 | 2.83 | 44.92 | 1.02 | 179.67 | 13.60 | -3.14 | no |
| PEPE | M15 | cube_limit | 34 | 27 | 33.33 | 1.24 | 6.64 | 2.41 | 179.30 | 151.17 | 0.41 | no |
| APT | H1 | cube_limit | 23 | 18 | 33.33 | 1.15 | 9.69 | 4.70 | 174.35 | 215.24 | 0.75 | no |
| SOL | H1 | combined | 18 | 13 | 38.46 | 1.22 | 13.06 | 4.45 | 169.74 | 152.47 | -2.75 | no |
| AVAX | H1 | cube_market | 21 | 15 | 40.00 | 1.20 | 11.31 | 5.42 | 169.58 | 182.92 | 2.27 | no |
| LINK | H1 | liquidity | 7 | 4 | 75.00 | 2.70 | 41.25 | 1.54 | 165.00 | 22.37 | -1.82 | no |
| AVAX | H1 | liquidity | 14 | 9 | 55.56 | 1.43 | 18.14 | 2.03 | 163.30 | 64.18 | 0.56 | no |
| APT | H1 | liquidity | 17 | 10 | 70.00 | 1.53 | 15.45 | 1.70 | 154.47 | 67.57 | -0.42 | no |
| LINK | M15 | liquidity | 33 | 20 | 65.00 | 1.23 | 7.71 | 4.17 | 154.15 | 214.30 | -2.86 | no |
| WIF | H4 | combined | 9 | 6 | 50.00 | 1.74 | 25.11 | 1.63 | 150.64 | 27.64 | -3.93 | no |
| WIF | M15 | liquidity | 25 | 16 | 56.25 | 1.20 | 8.55 | 3.93 | 136.85 | 141.17 | -7.17 | no |
| WIF | H4 | cube_limit | 10 | 7 | 42.86 | 1.29 | 16.32 | 1.97 | 114.22 | 36.62 | -0.70 | no |
| BNB | H1 | cube_market | 11 | 8 | 37.50 | 1.23 | 13.76 | 4.05 | 110.05 | 104.57 | -2.22 | no |
| ARB | H4 | cube_market | 7 | 6 | 33.33 | 1.33 | 18.03 | 4.46 | 108.16 | 22.19 | -3.92 | no |
| SUI | H1 | cube_limit | 18 | 14 | 28.57 | 1.12 | 7.69 | 5.05 | 107.71 | 168.06 | -0.68 | no |
| APT | M15 | cube_limit | 46 | 35 | 31.43 | 1.05 | 3.07 | 8.45 | 107.45 | 797.11 | 4.94 | no |
| APT | M15 | liquidity | 46 | 28 | 64.29 | 1.11 | 3.74 | 4.59 | 104.82 | 316.01 | -5.58 | no |
| SUI | M15 | liquidity | 22 | 14 | 57.14 | 1.18 | 7.38 | 2.00 | 103.35 | 183.42 | -3.14 | no |
| PEPE | H1 | cube_limit | 21 | 16 | 31.25 | 1.15 | 6.25 | 4.20 | 99.98 | 87.94 | -0.46 | no |
| NEAR | H1 | cube_market | 12 | 9 | 33.33 | 1.14 | 9.23 | 2.70 | 83.09 | 77.08 | -6.03 | no |
| XRP | H4 | liquidity | 2 | 1 | 100.00 | inf | 76.19 | 0.19 | 76.19 | 4.77 | 0.01 | no |
| OP | H4 | liquidity | 4 | 3 | 66.67 | 1.42 | 13.65 | 1.01 | 40.94 | 7.06 | 3.20 | no |
| LINK | M15 | cube_market | 28 | 21 | 33.33 | 1.03 | 1.92 | 7.07 | 40.28 | 435.70 | 5.75 | no |
| SOL | H4 | liquidity | 1 | 1 | 100.00 | inf | 27.95 | 0.11 | 27.95 | 1.54 | -0.09 | no |
| PEPE | M15 | liquidity | 32 | 21 | 52.38 | 1.02 | 0.65 | 4.23 | 13.59 | 118.19 | -0.50 | no |
| ARB | H4 | combined | 8 | 7 | 28.57 | 1.03 | 1.79 | 4.46 | 12.54 | 25.56 | -5.38 | no |
| AVAX | H4 | cube_market | 4 | 3 | 33.33 | 1.08 | 4.17 | 1.74 | 12.50 | 15.57 | 2.01 | no |
| XRP | H4 | cube_limit | 6 | 5 | 40.00 | 1.03 | 1.98 | 3.19 | 9.88 | 24.05 | -9.14 | no |
| ETH | H4 | liquidity | 6 | 4 | 50.00 | 1.02 | 1.21 | 1.21 | 4.85 | 16.41 | -1.66 | no |
| SOL | H1 | cube_market | 15 | 11 | 36.36 | 1.01 | 0.38 | 5.12 | 4.18 | 128.27 | -0.10 | no |
| SOL | M15 | liquidity | 27 | 18 | 50.00 | 1.00 | 0.17 | 4.99 | 3.01 | 260.04 | -1.32 | no |
| APT | H4 | liquidity | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | no |
| WIF | H4 | liquidity | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | no |
| SOL | H1 | cube_limit | 16 | 12 | 33.33 | 1.00 | -0.21 | 5.06 | -2.56 | 124.24 | 0.34 | no |
| ETH | H1 | liquidity | 12 | 8 | 50.00 | 0.97 | -1.44 | 1.65 | -11.54 | 61.91 | -0.56 | no |
| NEAR | M15 | liquidity | 26 | 17 | 52.94 | 0.98 | -0.78 | 5.03 | -13.30 | 159.49 | -1.09 | no |
| ADA | M15 | liquidity | 20 | 13 | 53.85 | 0.97 | -1.20 | 3.30 | -15.58 | 137.58 | -3.24 | no |
| OP | H1 | liquidity | 13 | 9 | 55.56 | 0.95 | -1.98 | 3.24 | -17.86 | 48.12 | 0.58 | no |
| XRP | M15 | liquidity | 20 | 13 | 53.85 | 0.96 | -1.74 | 2.61 | -22.61 | 170.39 | -2.07 | no |
| BTC | H4 | combined | 10 | 8 | 50.00 | 0.93 | -3.50 | 3.50 | -27.96 | 42.82 | -1.09 | no |
| BTC | H4 | liquidity | 3 | 2 | 50.00 | 0.69 | -14.86 | 0.96 | -29.72 | 9.22 | -0.57 | no |
| DOGE | H4 | liquidity | 4 | 3 | 33.33 | 0.67 | -10.92 | 0.99 | -32.76 | 7.51 | 0.12 | no |
| AVAX | H4 | cube_limit | 5 | 4 | 25.00 | 0.89 | -8.26 | 1.91 | -33.04 | 26.87 | 1.80 | no |
| BNB | H4 | liquidity | 3 | 2 | 50.00 | 0.66 | -16.66 | 0.97 | -33.32 | 8.84 | -0.30 | no |
| BNB | H4 | cube_market | 6 | 5 | 40.00 | 0.85 | -9.26 | 2.64 | -46.30 | 28.90 | 2.08 | no |
| NEAR | H4 | liquidity | 6 | 4 | 50.00 | 0.75 | -12.35 | 1.47 | -49.40 | 8.07 | -0.67 | no |
| WIF | H1 | cube_market | 15 | 11 | 36.36 | 0.92 | -5.12 | 3.65 | -56.35 | 123.82 | 1.75 | no |
| WIF | H4 | cube_market | 5 | 4 | 50.00 | 0.72 | -14.12 | 2.23 | -56.46 | 23.11 | -2.17 | no |
| XRP | H4 | cube_market | 6 | 5 | 20.00 | 0.81 | -12.26 | 2.95 | -61.32 | 26.75 | -9.51 | no |
| XRP | H4 | combined | 6 | 5 | 20.00 | 0.81 | -12.26 | 2.95 | -61.32 | 26.75 | -9.51 | no |
| XRP | H1 | liquidity | 11 | 7 | 57.14 | 0.79 | -8.80 | 3.18 | -61.61 | 51.98 | -2.21 | no |
| ARB | M15 | liquidity | 28 | 19 | 47.37 | 0.93 | -3.31 | 6.37 | -62.87 | 206.88 | -2.84 | no |
| BNB | H4 | combined | 6 | 5 | 40.00 | 0.78 | -13.09 | 2.64 | -65.47 | 26.08 | 4.75 | no |
| SOL | H1 | liquidity | 22 | 14 | 57.14 | 0.88 | -5.13 | 2.16 | -71.89 | 97.79 | -3.71 | no |
| BTC | M15 | cube_limit | 32 | 24 | 33.33 | 0.94 | -3.16 | 6.14 | -75.78 | 579.44 | -4.47 | no |
| OP | H4 | combined | 5 | 4 | 25.00 | 0.46 | -20.61 | 1.43 | -82.43 | 9.21 | 0.15 | no |
| PEPE | H4 | liquidity | 2 | 2 | 50.00 | 0.00 | -49.32 | 0.99 | -98.64 | 3.85 | -0.04 | no |
| NEAR | H4 | cube_limit | 10 | 8 | 37.50 | 0.76 | -14.41 | 2.67 | -115.32 | 30.38 | -1.71 | no |
| SUI | H4 | liquidity | 4 | 3 | 33.33 | 0.34 | -43.19 | 1.18 | -129.56 | 9.52 | -0.43 | no |
| WIF | M15 | cube_market | 23 | 18 | 27.78 | 0.90 | -7.20 | 8.56 | -129.64 | 387.79 | -6.04 | no |
| ARB | H4 | liquidity | 4 | 3 | 33.33 | 0.32 | -44.15 | 1.50 | -132.45 | 8.37 | -0.98 | no |
| OP | H1 | combined | 27 | 20 | 40.00 | 0.89 | -6.73 | 7.41 | -134.66 | 186.60 | 2.11 | no |
| PEPE | H1 | cube_market | 20 | 15 | 33.33 | 0.84 | -9.00 | 6.68 | -134.98 | 100.41 | -0.03 | no |
| ETH | H4 | cube_limit | 10 | 8 | 37.50 | 0.71 | -17.52 | 4.05 | -140.16 | 45.85 | -0.47 | no |
| PEPE | H1 | combined | 18 | 13 | 38.46 | 0.80 | -10.88 | 5.05 | -141.50 | 80.76 | 3.58 | no |
| OP | H4 | cube_limit | 2 | 2 | 0.00 | 0.00 | -72.01 | 1.29 | -144.03 | 4.02 | -1.86 | no |
| ADA | H4 | combined | 9 | 7 | 42.86 | 0.59 | -20.78 | 2.88 | -145.47 | 39.28 | 1.95 | no |
| BTC | H4 | cube_limit | 4 | 4 | 25.00 | 0.48 | -37.74 | 1.94 | -150.96 | 22.04 | -0.07 | no |
| OP | H4 | cube_market | 3 | 3 | 0.00 | 0.00 | -51.24 | 1.43 | -153.71 | 6.85 | -2.07 | no |
| SUI | H1 | liquidity | 12 | 8 | 50.00 | 0.60 | -19.27 | 2.37 | -154.15 | 49.75 | -2.05 | no |
| DOGE | M15 | cube_limit | 28 | 22 | 27.27 | 0.89 | -7.33 | 6.80 | -161.29 | 408.51 | -1.33 | no |
| AVAX | H1 | combined | 30 | 22 | 36.36 | 0.88 | -7.40 | 7.02 | -162.88 | 235.47 | 1.16 | no |
| SUI | H4 | cube_limit | 10 | 8 | 37.50 | 0.63 | -22.37 | 2.95 | -178.97 | 41.05 | 1.11 | no |
| OP | M15 | liquidity | 38 | 25 | 52.00 | 0.83 | -7.54 | 4.41 | -188.47 | 221.69 | -1.04 | no |
| LINK | M15 | cube_limit | 24 | 19 | 26.32 | 0.84 | -10.31 | 6.44 | -195.91 | 333.28 | 7.56 | no |
| ADA | H4 | cube_limit | 5 | 5 | 40.00 | 0.31 | -39.80 | 5.07 | -198.98 | 27.02 | -1.43 | no |
| ARB | M15 | combined | 41 | 29 | 41.38 | 0.87 | -7.16 | 7.76 | -207.67 | 364.53 | -3.04 | no |
| ADA | H1 | liquidity | 10 | 7 | 42.86 | 0.46 | -30.37 | 1.96 | -212.60 | 42.87 | -1.41 | no |
| NEAR | H4 | cube_market | 7 | 6 | 33.33 | 0.46 | -35.79 | 2.52 | -214.74 | 18.59 | 0.89 | no |
| NEAR | H4 | combined | 7 | 6 | 33.33 | 0.46 | -35.79 | 2.52 | -214.74 | 18.59 | 0.89 | no |
| AVAX | M15 | cube_market | 29 | 22 | 31.82 | 0.84 | -9.89 | 6.43 | -217.56 | 468.20 | 2.58 | no |
| AVAX | H4 | liquidity | 5 | 4 | 25.00 | 0.21 | -58.10 | 1.95 | -232.41 | 12.84 | -0.20 | no |
| ARB | H1 | liquidity | 18 | 13 | 46.15 | 0.59 | -17.99 | 3.63 | -233.91 | 60.69 | -3.44 | no |
| ARB | M15 | cube_market | 32 | 24 | 33.33 | 0.84 | -10.35 | 8.30 | -248.32 | 343.65 | -5.86 | no |
| BNB | M15 | cube_market | 32 | 25 | 28.00 | 0.85 | -10.03 | 6.58 | -250.63 | 761.60 | 1.10 | no |
| PEPE | H4 | cube_market | 8 | 7 | 14.29 | 0.51 | -36.10 | 4.86 | -252.68 | 28.39 | 1.74 | no |
| PEPE | H4 | cube_limit | 8 | 7 | 14.29 | 0.56 | -36.41 | 4.15 | -254.86 | 26.80 | -0.04 | no |
| LINK | M15 | combined | 35 | 26 | 34.62 | 0.83 | -10.14 | 7.49 | -263.63 | 454.45 | -0.22 | no |
| NEAR | H1 | liquidity | 6 | 5 | 20.00 | 0.32 | -53.35 | 1.96 | -266.75 | 20.03 | -2.35 | no |
| PEPE | M15 | cube_market | 49 | 39 | 25.64 | 0.82 | -7.45 | 5.77 | -290.50 | 318.91 | 0.66 | no |
| XRP | H1 | cube_limit | 17 | 13 | 30.77 | 0.60 | -25.97 | 6.75 | -337.55 | 157.38 | 1.35 | no |
| PEPE | H4 | combined | 8 | 7 | 14.29 | 0.29 | -51.83 | 4.86 | -362.81 | 27.44 | 1.94 | no |
| SUI | H4 | cube_market | 9 | 8 | 25.00 | 0.25 | -45.50 | 4.31 | -364.00 | 38.56 | 0.26 | no |
| SUI | H4 | combined | 9 | 8 | 25.00 | 0.16 | -50.90 | 4.31 | -407.20 | 36.26 | -0.18 | no |
| WIF | M15 | combined | 30 | 22 | 36.36 | 0.69 | -18.89 | 6.74 | -415.65 | 302.61 | -8.55 | no |
| ADA | H4 | cube_market | 7 | 7 | 14.29 | 0.01 | -63.35 | 4.67 | -443.44 | 44.37 | 1.89 | no |
| BNB | H4 | cube_limit | 6 | 6 | 16.67 | 0.06 | -74.52 | 4.25 | -447.12 | 44.64 | 0.70 | no |
| WIF | M15 | cube_limit | 21 | 18 | 16.67 | 0.66 | -25.75 | 6.45 | -463.43 | 349.53 | -2.67 | no |
| BNB | M15 | combined | 47 | 35 | 34.29 | 0.77 | -13.41 | 6.43 | -469.51 | 857.07 | -2.42 | no |
| AVAX | M15 | cube_limit | 34 | 27 | 25.93 | 0.73 | -17.72 | 7.35 | -478.41 | 501.00 | 4.08 | no |
| ETH | M15 | liquidity | 35 | 24 | 45.83 | 0.59 | -19.97 | 6.12 | -479.32 | 377.68 | 3.35 | no |
| OP | H1 | cube_market | 20 | 16 | 25.00 | 0.58 | -30.72 | 7.42 | -491.60 | 136.15 | 1.36 | no |
| AVAX | H1 | cube_limit | 20 | 16 | 25.00 | 0.55 | -31.86 | 6.91 | -509.84 | 158.33 | -0.03 | no |
| PEPE | M15 | combined | 60 | 48 | 25.00 | 0.73 | -11.02 | 6.71 | -528.92 | 376.36 | 0.79 | no |
| AVAX | M15 | liquidity | 35 | 24 | 45.83 | 0.56 | -22.17 | 4.02 | -532.18 | 288.13 | -2.34 | no |
| SUI | H1 | cube_market | 18 | 15 | 20.00 | 0.53 | -36.16 | 6.45 | -542.36 | 174.38 | 0.59 | no |
| ADA | H1 | combined | 27 | 20 | 35.00 | 0.53 | -29.38 | 6.21 | -587.56 | 222.52 | -2.85 | no |
| NEAR | H1 | cube_limit | 15 | 13 | 15.38 | 0.41 | -47.12 | 6.50 | -612.51 | 115.38 | -3.76 | no |
| ADA | M15 | combined | 43 | 32 | 34.38 | 0.68 | -19.95 | 6.96 | -638.36 | 726.03 | -2.57 | no |
| BNB | M15 | cube_limit | 43 | 35 | 22.86 | 0.72 | -18.35 | 7.05 | -642.21 | 983.62 | -0.45 | no |
| DOGE | M15 | cube_market | 36 | 27 | 33.33 | 0.61 | -24.20 | 6.53 | -653.31 | 577.10 | 1.82 | no |
| SUI | M15 | combined | 31 | 24 | 29.17 | 0.58 | -28.24 | 6.68 | -677.76 | 408.73 | -2.36 | no |
| ADA | H1 | cube_market | 18 | 15 | 20.00 | 0.40 | -47.30 | 7.85 | -709.51 | 203.86 | 0.53 | no |
| ETH | H1 | combined | 22 | 18 | 22.22 | 0.45 | -40.34 | 6.72 | -726.10 | 181.58 | 0.85 | no |
| XRP | M15 | combined | 41 | 30 | 36.67 | 0.58 | -24.79 | 6.40 | -743.75 | 667.90 | -8.90 | no |
| BNB | H1 | cube_limit | 12 | 11 | 9.09 | 0.20 | -68.33 | 4.21 | -751.58 | 135.34 | -0.57 | no |
| ETH | H1 | cube_market | 14 | 12 | 16.67 | 0.22 | -62.83 | 4.82 | -753.95 | 135.94 | -2.24 | no |
| BNB | M15 | liquidity | 41 | 28 | 46.43 | 0.44 | -27.77 | 4.41 | -777.68 | 383.92 | 3.86 | no |
| SOL | M15 | cube_market | 35 | 27 | 29.63 | 0.56 | -29.65 | 6.66 | -800.51 | 564.24 | -1.80 | no |
| ADA | H1 | cube_limit | 23 | 19 | 21.05 | 0.38 | -45.90 | 5.96 | -872.04 | 227.49 | -2.99 | no |
| APT | H1 | cube_market | 18 | 16 | 12.50 | 0.32 | -57.20 | 6.15 | -915.20 | 166.90 | 2.01 | no |
| SUI | M15 | cube_market | 50 | 38 | 34.21 | 0.59 | -25.55 | 6.68 | -971.08 | 778.22 | 1.24 | no |
| WIF | H1 | cube_limit | 13 | 12 | 8.33 | 0.07 | -81.09 | 6.62 | -973.03 | 119.14 | 2.93 | no |
| ETH | M15 | cube_limit | 21 | 19 | 10.53 | 0.32 | -52.34 | 7.64 | -994.37 | 442.14 | 3.41 | no |
| AVAX | M15 | combined | 46 | 35 | 31.43 | 0.54 | -28.90 | 6.73 | -1011.33 | 653.27 | 2.47 | no |
| ADA | M15 | cube_limit | 26 | 22 | 18.18 | 0.35 | -48.57 | 7.35 | -1068.55 | 461.42 | 0.59 | no |
| DOGE | H1 | cube_limit | 30 | 25 | 20.00 | 0.40 | -44.00 | 5.96 | -1099.90 | 304.58 | -1.93 | no |
| SUI | M15 | cube_limit | 42 | 33 | 27.27 | 0.47 | -34.35 | 7.34 | -1133.54 | 597.00 | 0.10 | no |
| OP | M15 | combined | 23 | 20 | 20.00 | 0.23 | -57.12 | 8.29 | -1142.43 | 306.66 | -4.72 | no |
| DOGE | M15 | combined | 54 | 40 | 37.50 | 0.51 | -28.83 | 6.91 | -1153.07 | 793.43 | 1.08 | no |
| NEAR | M15 | combined | 29 | 25 | 16.00 | 0.36 | -50.41 | 7.63 | -1260.25 | 362.13 | -6.26 | no |
| ARB | H1 | combined | 27 | 23 | 21.74 | 0.26 | -55.64 | 6.81 | -1279.68 | 184.82 | 0.29 | no |
| NEAR | M15 | cube_limit | 44 | 37 | 18.92 | 0.47 | -38.30 | 6.62 | -1417.03 | 537.92 | 2.99 | no |
| OP | M15 | cube_market | 32 | 27 | 18.52 | 0.27 | -55.31 | 7.05 | -1493.41 | 490.20 | 1.13 | no |
| ARB | H1 | cube_limit | 17 | 17 | 0.00 | 0.00 | -93.14 | 6.46 | -1583.33 | 162.23 | 0.83 | no |
| APT | H1 | combined | 28 | 25 | 20.00 | 0.15 | -63.40 | 6.55 | -1584.96 | 204.86 | 7.02 | no |
| OP | M15 | cube_limit | 25 | 23 | 8.70 | 0.09 | -73.70 | 6.57 | -1695.21 | 404.99 | 3.73 | no |
| ARB | H1 | cube_market | 19 | 19 | 0.00 | 0.00 | -95.46 | 6.94 | -1813.71 | 168.25 | -1.17 | no |
| NEAR | M15 | cube_market | 41 | 35 | 17.14 | 0.27 | -56.17 | 6.67 | -1965.85 | 513.59 | -2.47 | no |

## Selected walk-forward parameters

- **LINK H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=172.73 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=603.88 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=577.87 USDT
- **ETH M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=737.01 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=70.35 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=167.72 USDT
- **SOL M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=631.59 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=17, net PnL=-225.86 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=568.29 USDT
- **DOGE H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=535.80 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=-27.82 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=421.80 USDT
- **ETH M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=5, net PnL=737.01 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=14, net PnL=47.83 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=139.83 USDT
- **BTC H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=128.85 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=687.12 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-7.87 USDT
- **ARB M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=625.32 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-139.61 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=13, net PnL=313.44 USDT
- **BTC M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=387.42 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=11, net PnL=-27.62 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=417.70 USDT
- **XRP M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-241.07 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=343.88 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=670.52 USDT
- **ETH H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=777.24 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=5, net PnL=269.17 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-284.93 USDT
- **APT M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=659.58 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-641.70 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=741.69 USDT
- **BTC H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=522.33 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=3.62 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=198.22 USDT
- **LINK H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-285.00 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=367.83 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=606.95 USDT
- **APT H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=556.98 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-94.01 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=204.19 USDT
- **APT H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=556.98 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-99.90 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=204.19 USDT
- **XRP H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=325.15 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=92.66 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=201.46 USDT
- **LINK H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=172.73 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=603.88 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-189.17 USDT
- **BTC H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=374.17 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=6, net PnL=75.17 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=126.41 USDT
- **APT H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=650.98 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-98.09 USDT
- **DOGE H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=535.80 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-27.82 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=35.49 USDT
- **DOGE H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=633.48 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-93.41 USDT
- **LINK H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=78.35 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=390.81 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=66.23 USDT
- **DOGE H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=268.64 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=533.14 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-290.47 USDT
- **ARB H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=674.97 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-195.44 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=7.32 USDT
- **WIF H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=492.31 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=81.14 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-97.98 USDT
- **ADA M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-220.85 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=11, net PnL=580.93 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=104.89 USDT
- **XRP H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=325.15 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-5.12 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=127.59 USDT
- **BNB H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=244.89 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=42.40 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=152.65 USDT
- **LINK H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=179.38 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=184.86 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=74.92 USDT
- **BTC M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=266.33 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=164.66 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-1.69 USDT
- **BTC M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=749.91 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=14, net PnL=-466.46 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=13, net PnL=136.35 USDT
- **BTC H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=522.33 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=3.62 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-146.44 USDT
- **LINK H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=71.51 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=290.70 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=7.07 USDT
- **WIF H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=1, net PnL=228.08 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=2, net PnL=116.55 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=5, net PnL=23.22 USDT
- **XRP M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=420.84 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-623.89 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=557.34 USDT
- **NEAR H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=5, net PnL=76.76 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=73.57 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=199.60 USDT
- **ETH H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=110.07 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=181.38 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=56.05 USDT
- **APT M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=659.58 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=10, net PnL=-620.47 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=7, net PnL=282.51 USDT
- **DOGE H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=188.22 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=54.46 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=3, net PnL=59.82 USDT
- **SUI H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=229.76 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=4, net PnL=-127.35 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=199.19 USDT
- **OP H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=56.27 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-469.20 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=705.28 USDT
- **BNB H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=267.37 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-80.94 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=2, net PnL=103.74 USDT
- **ETH H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=110.07 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=181.38 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-16.83 USDT
- **PEPE H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=1, net PnL=195.59 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=285.87 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=6, net PnL=-217.08 USDT
- **SOL H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=413.45 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-298.25 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=141.52 USDT
- **DOGE M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-89.54 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=3, net PnL=141.57 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=5, net PnL=192.70 USDT
- **DOGE H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=206.46 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=3, net PnL=533.14 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-531.72 USDT
- **AVAX H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=205.52 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=-50.68 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=52.97 USDT
- **SOL M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=631.94 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=14, net PnL=-519.27 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=90.00 USDT
- **ADA H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=136.00 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=65.36 USDT
- **BTC H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=374.05 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=22.77 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-196.88 USDT
- **SOL H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=373.82 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-104.54 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-75.49 USDT
- **SOL H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=373.82 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-104.54 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-75.49 USDT
- **LINK H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=68.98 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=42.89 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=67.80 USDT
- **PEPE M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=236.70 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=17, net PnL=-221.79 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=164.38 USDT
- **APT H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-58.22 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=336.82 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-104.25 USDT
- **SOL H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=196.65 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=179.04 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=5, net PnL=-205.95 USDT
- **AVAX H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-194.41 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-196.13 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=560.12 USDT
- **LINK H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=140.65 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=2, net PnL=-35.07 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=59.42 USDT
- **AVAX H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=3, net PnL=156.46 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=3, net PnL=140.75 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=3, net PnL=-133.92 USDT
- **APT H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=5, net PnL=173.81 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-19.35 USDT
- **LINK M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=3, net PnL=83.23 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=11, net PnL=-90.76 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=6, net PnL=161.69 USDT
- **WIF H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=167.08 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-1.93 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-14.52 USDT
- **WIF M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=253.93 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=13.73 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=6, net PnL=-130.81 USDT
- **WIF H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-197.05 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=294.14 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=17.13 USDT
- **BNB H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=244.89 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-235.81 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=100.97 USDT
- **ARB H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=437.11 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-194.47 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-134.48 USDT
- **SUI H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-37.89 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=636.44 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-490.85 USDT
- **APT M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=1007.45 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=13, net PnL=-536.07 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=15, net PnL=-363.93 USDT
- **APT M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=10, net PnL=55.40 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=8, net PnL=-101.13 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=150.55 USDT
- **SUI M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=95.49 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=48.07 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-40.21 USDT
- **PEPE H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=322.40 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=14, net PnL=-419.06 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=196.65 USDT
- **NEAR H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=76.76 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-193.27 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=199.60 USDT
- **XRP H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=76.19 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **OP H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=68.25 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-98.60 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=71.28 USDT
- **LINK M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-642.93 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=545.12 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=138.09 USDT
- **SOL H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=1, net PnL=27.95 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **PEPE M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=262.65 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=9, net PnL=-311.49 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=62.43 USDT
- **ARB H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=437.11 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-194.47 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-230.10 USDT
- **AVAX H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=162.33 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-50.68 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-99.15 USDT
- **XRP H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=264.05 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-164.16 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-90.01 USDT
- **ETH H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=32.48 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-27.63 USDT
- **SOL H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=296.29 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-279.09 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-13.02 USDT
- **SOL M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=3, net PnL=360.67 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=11, net PnL=-245.41 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-112.25 USDT
- **APT H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **WIF H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **SOL H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=319.08 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-232.18 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-89.46 USDT
- **ETH H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=1, net PnL=-97.89 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=75.52 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=10.83 USDT
- **NEAR M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-323.81 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=6, net PnL=74.47 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=1, net PnL=236.03 USDT
- **ADA M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=2, net PnL=94.04 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=-130.99 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=3, net PnL=21.37 USDT
- **OP H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=154.37 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-137.51 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=-34.72 USDT
- **XRP M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=-26.66 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=8, net PnL=7.89 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=3, net PnL=-3.84 USDT
- **BTC H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=146.47 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=22.77 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-197.20 USDT
- **BTC H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=0, net PnL=0.00 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-96.45 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=66.73 USDT
- **DOGE H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=2, net PnL=-98.95 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=1, net PnL=66.19 USDT
- **AVAX H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=158.45 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-191.49 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **BNB H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-97.48 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=1, net PnL=64.16 USDT
- **BNB H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=230.15 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-201.24 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-75.22 USDT
- **NEAR H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=67.25 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=1, net PnL=-99.17 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=2, net PnL=-17.48 USDT
- **WIF H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=180.64 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-240.47 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=3.48 USDT
- **WIF H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=40.36 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-198.49 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=101.66 USDT
- **XRP H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=254.25 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-223.82 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-91.75 USDT
- **XRP H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=254.25 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-223.82 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-91.75 USDT
- **XRP H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-177.09 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=115.48 USDT
- **ARB M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=258.73 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=5, net PnL=35.43 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-357.03 USDT
- **BNB H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=230.15 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-201.24 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=-94.38 USDT
- **SOL H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-75.30 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-35.13 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=38.55 USDT
- **BTC M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=728.85 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-614.23 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=14, net PnL=-190.41 USDT
- **OP H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=-49.41 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-104.30 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=71.28 USDT
- **PEPE H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-98.64 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=0, net PnL=0.00 USDT
- **NEAR H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=175.82 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-95.26 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-195.87 USDT
- **SUI H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-31.80 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-97.77 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **WIF M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=429.28 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=123.37 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-682.29 USDT
- **ARB H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=63.71 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=1, net PnL=-99.23 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-96.93 USDT
- **OP H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-40.85 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=8, net PnL=-327.68 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=9, net PnL=233.88 USDT
- **PEPE H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=384.14 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-667.51 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=148.39 USDT
- **ETH H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=113.63 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-156.38 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-97.41 USDT
- **PEPE H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=220.15 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-120.40 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=5, net PnL=-241.25 USDT
- **OP H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-44.80 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-99.22 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **ADA H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=136.00 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-52.33 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-229.14 USDT
- **BTC H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=43.25 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-194.21 USDT
- **OP H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-49.41 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-104.30 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
- **SUI H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=3, net PnL=-142.47 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=-35.09 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=3, net PnL=23.42 USDT
- **DOGE M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-679.87 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=235.99 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=282.58 USDT
- **AVAX H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=-577.85 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=5, net PnL=-42.53 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=9, net PnL=457.50 USDT
- **SUI H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=111.34 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-291.07 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=0.76 USDT
- **OP M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=5, net PnL=235.36 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=6, net PnL=-170.56 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=True; round trips=14, net PnL=-253.27 USDT
- **LINK M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-643.94 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=299.68 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=148.35 USDT
- **ADA H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=6.84 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-205.81 USDT
- **ARB M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=422.68 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=16, net PnL=-106.82 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=10, net PnL=-523.54 USDT
- **ADA H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=2, net PnL=-196.38 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=59.15 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=4, net PnL=-75.36 USDT
- **NEAR H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=151.87 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-168.68 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-197.93 USDT
- **NEAR H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=151.87 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-168.68 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-197.93 USDT
- **AVAX M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=11, net PnL=262.13 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=163.77 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-643.46 USDT
- **AVAX H4 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-195.25 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=0, net PnL=0.00 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-37.16 USDT
- **ARB H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-135.49 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=4, net PnL=118.57 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=3, net PnL=-216.99 USDT
- **ARB M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=617.53 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-287.01 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-578.85 USDT
- **BNB M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=71.70 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.15, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-577.83 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=255.50 USDT
- **PEPE H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=257.80 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-486.04 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-24.44 USDT
- **PEPE H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=326.89 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-385.52 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-196.23 USDT
- **LINK M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=12, net PnL=-685.09 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=504.58 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-83.12 USDT
- **NEAR H1 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-195.82 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=2, net PnL=-196.07 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=1, net PnL=125.14 USDT
- **PEPE M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=360.67 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=11, net PnL=-440.07 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=21, net PnL=-211.10 USDT
- **XRP H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=8.88 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-391.06 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=44.63 USDT
- **PEPE H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=147.67 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-486.04 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=1, net PnL=-24.44 USDT
- **SUI H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-136.18 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-44.16 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-183.65 USDT
- **SUI H4 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-69.54 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-154.02 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-183.65 USDT
- **WIF M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=318.70 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-60.49 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-673.86 USDT
- **ADA H4 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-2.78 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-52.33 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-388.33 USDT
- **BNB H4 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=26.85 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-376.19 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-97.78 USDT
- **WIF M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=624.01 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-442.42 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-645.02 USDT
- **BNB M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=71.70 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=14, net PnL=26.26 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=14, net PnL=-567.47 USDT
- **AVAX M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=7, net PnL=686.38 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=13, net PnL=-564.18 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-600.61 USDT
- **ETH M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=13, net PnL=-502.92 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-55.34 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=78.94 USDT
- **OP H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-575.36 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=-328.69 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=412.45 USDT
- **AVAX H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=-556.33 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-58.08 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=104.58 USDT
- **PEPE M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=7, net PnL=360.67 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=20, net PnL=-657.71 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=21, net PnL=-231.89 USDT
- **AVAX M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=7, net PnL=-341.80 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-125.27 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=7, net PnL=-65.11 USDT
- **SUI H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=229.76 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-127.35 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-644.77 USDT
- **ADA H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-428.62 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=456.62 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-615.57 USDT
- **NEAR H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=227.16 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-650.10 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-189.57 USDT
- **ADA M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-651.02 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=13, net PnL=382.97 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-370.31 USDT
- **BNB M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.15, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=299.12 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.15, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=17, net PnL=-605.64 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-335.69 USDT
- **DOGE M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=434.92 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-439.88 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-648.34 USDT
- **SUI M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-649.70 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=9, net PnL=-222.10 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=6, net PnL=194.04 USDT
- **ADA H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-389.19 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-120.99 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-199.33 USDT
- **ETH H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-210.24 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-346.92 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-168.94 USDT
- **XRP M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-639.93 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=19, net PnL=-584.46 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=480.64 USDT
- **BNB H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-367.04 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-198.48 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-186.06 USDT
- **ETH H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-97.95 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-174.15 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-481.85 USDT
- **BNB M15 liquidity**
  - Fold 1: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=True; round trips=8, net PnL=-441.40 USDT
  - Fold 2: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=10, net PnL=38.68 USDT
  - Fold 3: model=liquidity, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=10, net PnL=-374.95 USDT
- **SOL M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-328.75 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=14, net PnL=-477.85 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=7, net PnL=6.09 USDT
- **ADA H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=-287.97 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-242.40 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=11, net PnL=-341.67 USDT
- **APT H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=2, net PnL=-197.30 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=-559.33 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-158.58 USDT
- **SUI M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-649.70 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=23, net PnL=-319.03 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-2.35 USDT
- **WIF H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-652.02 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-223.12 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=1, net PnL=-97.89 USDT
- **ETH M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.15, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-602.52 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.15, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-506.30 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=3, net PnL=114.44 USDT
- **AVAX M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=12, net PnL=-20.25 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=13, net PnL=-318.29 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-672.79 USDT
- **ADA M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-354.72 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=13, net PnL=-490.47 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-223.36 USDT
- **DOGE H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-401.09 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-151.20 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-547.61 USDT
- **SUI M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=8, net PnL=-298.91 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=16, net PnL=-489.35 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-345.28 USDT
- **OP M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=9, net PnL=-677.63 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=4, net PnL=185.57 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=7, net PnL=-650.36 USDT
- **DOGE M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=15, net PnL=-77.00 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=14, net PnL=-487.05 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=11, net PnL=-589.01 USDT
- **NEAR M15 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-641.99 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=9, net PnL=-679.70 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=61.44 USDT
- **ARB H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-541.29 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=5, net PnL=-113.01 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-625.38 USDT
- **NEAR M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=15, net PnL=-217.64 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-573.06 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=12, net PnL=-626.32 USDT
- **OP M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-668.78 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-612.74 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-211.89 USDT
- **ARB H1 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-559.61 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-646.47 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=4, net PnL=-377.25 USDT
- **APT H1 combined**
  - Fold 1: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=2, wick=False; round trips=7, net PnL=-557.50 USDT
  - Fold 2: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-599.29 USDT
  - Fold 3: model=combined, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-428.16 USDT
- **OP M15 cube_limit**
  - Fold 1: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-617.46 USDT
  - Fold 2: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=9, net PnL=-450.24 USDT
  - Fold 3: model=cube, cube_entry=limit, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-627.52 USDT
- **ARB H1 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=1, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-666.02 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-572.27 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=20, trend=True, impulse_ATR=1.5, wick=False; round trips=6, net PnL=-575.42 USDT
- **NEAR M15 cube_market**
  - Fold 1: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=10, net PnL=-646.48 USDT
  - Fold 2: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0.05, body_ATR=1, ADX=20, trend=False, impulse_ATR=1.5, wick=False; round trips=7, net PnL=-652.48 USDT
  - Fold 3: model=cube, cube_entry=market, liquidity_entry=limit, ATR%=0, body_ATR=0, ADX=0, trend=False, impulse_ATR=1.5, wick=False; round trips=18, net PnL=-666.90 USDT

## Data quality and exclusions

- `TON`: USDT-M market not found
- TON has no matching BingX USDT-M market in the inspected universe. PEPE uses the available `1000PEPE/USDT:USDT` contract and is not silently treated as the spot PEPE market.
- Current ticker eligibility can differ from historical average volume; ineligible rows are retained only for research and are not live-approved.
- Funding history coverage is reported per combination. Missing funding events are not fabricated; live approval requires complete funding coverage.
- The live runner contains six explicitly requested demo combinations; real USDT trading additionally requires BINGX_REAL_PORTFOLIO_APPROVED=True after a separate fixed-configuration holdout.

## Reproduce

```bash
python -m bingx_sorokafin_bot.study run --cache-dir /tmp/bingx_sorokafin_data --output docs/BINGX_SOROKAFIN_REPORT.md
pytest bingx_sorokafin_bot/tests
```
