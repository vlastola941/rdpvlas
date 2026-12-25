# Sorokafin Models MT5 research report

Research only. No profitability or future performance is guaranteed. Public proxy data are not a substitute for certified MT5 tick data.

## Data and formal rules

- Download period: `60d`; walk-forward folds: 3; raw caches: `/tmp/sorokafin_data` (outside the repository).
- XAUUSD research uses GC=F COMEX gold futures as a proxy, not spot XAUUSD. USTEC research uses NQ=F CME Nasdaq-100 futures as a proxy, not the MT5 USTEC CFD. EURUSD and GBPUSD use Yahoo FX spot series.
- Cross: three consecutive non-doji candles of one color; the fourth opposite candle's body covers their combined body range, opens beyond the third close and closes beyond the first open. Trade continues in the fourth candle's direction. Entry is the third close by default; SL is beyond the fourth extreme and TP is 4R. Optional reversal is one opposite 1R trade after SL.
- Cube: bearish engulfing arms a LONG reverse-breakout setup; bullish engulfing arms a SHORT setup. Confirmation requires a closed breakout beyond the engulfing extreme. Cube 1 is the confirmation close minus the lowest low (LONG) or highest high minus confirmation close (SHORT). Cube 2 is entry plus/minus Cube 1 × reward multiple. 80% exits at Cube 2; the remaining 20% moves to breakeven and trails by ATR.
- Signals use closed bars only. Market entries fill at the next open. Limit entries are valid only when placed on the correct side of the signal close. If SL and TP are both touched in one OHLC bar, SL is assumed first. Entry-bar exits use the full bar range conservatively.
- Walk-forward selection uses an inner 70/30 split of each outer training window. Outer validation never selects parameters. Fixed holdout rows are supplementary, not a substitute for walk-forward results.

## Results

Metrics are net of spread, commission and slippage. `Trades` counts lots; `Round trips` groups partial exits by position. Max DD for walk-forward is the maximum fold DD.

## Walk-forward OOS ranking

Ranked by net PnL only; this is not evidence of a robust edge, especially with few trades or proxy data.

| Rank | Instrument | TF | Variant | Trades | PF | Max DD % | Net PnL USDT |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | XAUUSD | M15 | cube_market | 69 | 1.28 | 3.21 | 353.13 |
| 2 | GBPUSD | H1 | cube_limit | 12 | 1.02 | 1.43 | 6.54 |
| 3 | XAUUSD | M15 | combined | 70 | 0.98 | 5.30 | -31.90 |
| 4 | GBPUSD | M15 | cube_limit | 46 | 0.97 | 5.45 | -40.60 |
| 5 | XAUUSD | M15 | cube_limit | 54 | 0.97 | 4.46 | -48.53 |
| 6 | GBPUSD | M15 | cross | 1 | 0.00 | 0.53 | -53.16 |
| 7 | GBPUSD | H1 | cross | 1 | 0.00 | 0.58 | -57.96 |
| 8 | USTEC | H1 | cross | 2 | 0.00 | 0.75 | -75.47 |
| 9 | USTEC | H1 | combined | 2 | 0.00 | 0.75 | -75.47 |
| 10 | USTEC | M15 | cross | 2 | 0.00 | 0.43 | -85.27 |

## Detailed results

### XAUUSD

Data: Yahoo Finance GC=F (COMEX gold futures; not spot XAUUSD).

#### H1

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 3 | 3 | 0.00 | 0.00 | 1.70 | -156.40 | 67.39 | -52.13 |
| cross walk-forward OOS | 5 | 5 | 0.00 | 0.00 | 0.97 | -247.09 | 183.02 | -49.42 |
| cube_market fixed holdout | 15 | 12 | 40.00 | 0.45 | 3.04 | -268.32 | 22.81 | -17.89 |
| cube_market walk-forward OOS | 9 | 8 | 22.22 | 0.26 | 1.16 | -254.48 | 13.67 | -28.28 |
| cube_limit fixed holdout | 16 | 12 | 50.00 | 0.72 | 4.17 | -121.79 | 17.29 | -7.61 |
| cube_limit walk-forward OOS | 8 | 7 | 25.00 | 0.31 | 2.45 | -202.73 | 8.64 | -25.34 |
| combined fixed holdout | 17 | 14 | 35.29 | 0.34 | 4.27 | -391.62 | 63.45 | -23.04 |
| combined walk-forward OOS | 11 | 10 | 18.18 | 0.17 | 1.84 | -357.99 | 52.11 | -32.54 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-65.75 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=True; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-96.78 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=True; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-84.56 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=5, net PnL=-67.40 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=2, net PnL=-84.26 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=2, net PnL=-102.82 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=4, net PnL=-36.43 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=2, net PnL=-76.34 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=2, net PnL=-89.95 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=6, net PnL=-149.43 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=2, net PnL=-76.34 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=3, net PnL=-132.22 USDT

#### M15

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 6 | 6 | 0.00 | 0.00 | 2.90 | -289.74 | 160.25 | -48.29 |
| cross walk-forward OOS | 6 | 6 | 0.00 | 0.00 | 1.02 | -286.56 | 189.12 | -47.76 |
| cube_market fixed holdout | 69 | 46 | 63.77 | 1.17 | 3.37 | 230.76 | 169.27 | 3.34 |
| cube_market walk-forward OOS | 69 | 46 | 66.67 | 1.28 | 3.21 | 353.13 | 163.20 | 5.12 |
| cube_limit fixed holdout | 71 | 48 | 63.38 | 1.38 | 5.17 | 575.84 | 137.02 | 8.11 |
| cube_limit walk-forward OOS | 54 | 39 | 53.70 | 0.97 | 4.46 | -48.53 | 109.72 | -0.90 |
| combined fixed holdout | 71 | 49 | 60.56 | 1.01 | 4.75 | 14.82 | 268.61 | 0.21 |
| combined walk-forward OOS | 70 | 50 | 55.71 | 0.98 | 5.30 | -31.90 | 228.82 | -0.46 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-89.09 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-95.72 USDT
  - Fold 3: cross ATR=1, boundary=close, reversal=True; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-101.75 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=28, net PnL=344.78 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=20, net PnL=-33.57 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=21, net PnL=41.92 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=23, net PnL=-43.11 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=7, net PnL=-193.20 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=24, net PnL=187.78 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=25, net PnL=-131.02 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=21, net PnL=-88.66 USDT
  - Fold 3: cross ATR=1, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=24, net PnL=187.78 USDT

### EURUSD

Data: Yahoo Finance EURUSD=X.

#### H1

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cross walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market fixed holdout | 14 | 12 | 28.57 | 0.17 | 5.67 | -566.77 | 104.02 | -40.48 |
| cube_market walk-forward OOS | 16 | 12 | 50.00 | 0.69 | 3.36 | -142.42 | 84.10 | -8.90 |
| cube_limit fixed holdout | 14 | 12 | 21.43 | 0.20 | 5.48 | -547.93 | 90.06 | -39.14 |
| cube_limit walk-forward OOS | 8 | 6 | 37.50 | 0.52 | 1.97 | -137.83 | 36.84 | -17.23 |
| combined fixed holdout | 14 | 12 | 28.57 | 0.17 | 5.67 | -566.77 | 104.02 | -40.48 |
| combined walk-forward OOS | 11 | 9 | 36.36 | 0.34 | 3.36 | -298.78 | 65.36 | -27.16 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=7, net PnL=-243.12 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=7, net PnL=9.38 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=2, net PnL=91.32 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=4, net PnL=-82.17 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=4, net PnL=-55.66 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=7, net PnL=-243.12 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=4, net PnL=-55.66 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT

#### M15

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 2 | 2 | 0.00 | 0.00 | 1.21 | -121.01 | 58.24 | -60.51 |
| cross walk-forward OOS | 3 | 3 | 33.33 | 0.18 | 0.65 | -99.39 | 89.25 | -33.13 |
| cube_market fixed holdout | 23 | 18 | 43.48 | 0.35 | 5.64 | -563.54 | 276.11 | -24.50 |
| cube_market walk-forward OOS | 37 | 28 | 48.65 | 0.60 | 4.02 | -478.34 | 391.05 | -12.93 |
| cube_limit fixed holdout | 31 | 24 | 45.16 | 0.52 | 5.46 | -534.19 | 345.13 | -17.23 |
| cube_limit walk-forward OOS | 41 | 30 | 53.66 | 0.87 | 4.40 | -157.50 | 370.15 | -3.84 |
| combined fixed holdout | 38 | 28 | 52.63 | 0.53 | 5.55 | -554.48 | 460.10 | -14.59 |
| combined walk-forward OOS | 43 | 32 | 51.16 | 0.79 | 4.40 | -283.56 | 426.56 | -6.59 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-57.03 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=True; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-42.36 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=10, net PnL=-291.18 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=21, net PnL=-51.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=6, net PnL=-136.16 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=8, net PnL=-306.91 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=20, net PnL=288.22 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=13, net PnL=-138.81 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=9, net PnL=-362.19 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=21, net PnL=217.44 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=13, net PnL=-138.81 USDT

### GBPUSD

Data: Yahoo Finance GBPUSD=X.

#### H1

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 1 | 1 | 0.00 | 0.00 | 0.58 | -57.96 | 34.56 | -57.96 |
| cross walk-forward OOS | 1 | 1 | 0.00 | 0.00 | 0.58 | -57.96 | 34.56 | -57.96 |
| cube_market fixed holdout | 21 | 14 | 61.90 | 1.18 | 2.56 | 82.71 | 122.92 | 3.94 |
| cube_market walk-forward OOS | 19 | 14 | 57.89 | 0.79 | 2.55 | -107.69 | 117.36 | -5.67 |
| cube_limit fixed holdout | 22 | 15 | 63.64 | 1.05 | 2.30 | 24.49 | 128.04 | 1.11 |
| cube_limit walk-forward OOS | 12 | 8 | 58.33 | 1.02 | 1.43 | 6.54 | 61.32 | 0.54 |
| combined fixed holdout | 21 | 14 | 61.90 | 1.23 | 2.42 | 97.45 | 151.31 | 4.64 |
| combined walk-forward OOS | 19 | 14 | 57.89 | 0.81 | 2.42 | -94.83 | 145.08 | -4.99 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-57.96 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=6, net PnL=-107.38 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=9, net PnL=227.78 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=4, net PnL=-228.08 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=1, net PnL=-69.20 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=9, net PnL=218.24 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=2, net PnL=-142.50 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=6, net PnL=-107.38 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=9, net PnL=227.78 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=4, net PnL=-215.23 USDT

#### M15

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 1 | 1 | 0.00 | 0.00 | 0.53 | -53.16 | 44.80 | -53.16 |
| cross walk-forward OOS | 1 | 1 | 0.00 | 0.00 | 0.53 | -53.16 | 44.80 | -53.16 |
| cube_market fixed holdout | 14 | 12 | 28.57 | 0.22 | 5.21 | -515.01 | 203.22 | -36.79 |
| cube_market walk-forward OOS | 57 | 39 | 63.16 | 0.92 | 6.09 | -112.60 | 623.44 | -1.98 |
| cube_limit fixed holdout | 58 | 41 | 53.45 | 0.68 | 5.64 | -512.56 | 582.87 | -8.84 |
| cube_limit walk-forward OOS | 46 | 32 | 56.52 | 0.97 | 5.45 | -40.60 | 447.53 | -0.88 |
| combined fixed holdout | 14 | 12 | 28.57 | 0.22 | 5.21 | -515.01 | 203.22 | -36.79 |
| combined walk-forward OOS | 50 | 35 | 60.00 | 0.92 | 6.09 | -105.01 | 547.41 | -2.10 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=True; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-53.16 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=True; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; OOS trades=15, net PnL=-188.92 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=20, net PnL=335.73 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=22, net PnL=-259.40 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=16, net PnL=271.83 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=13, net PnL=25.92 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=17, net PnL=-338.34 USDT

- **combined**
  - Fold 1: cross ATR=1, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=16, net PnL=271.83 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; OOS trades=12, net PnL=-117.44 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=22, net PnL=-259.40 USDT

### USTEC

Data: Yahoo Finance NQ=F (CME Nasdaq-100 futures; not MT5 USTEC CFD).

#### H1

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 2 | 2 | 0.00 | 0.00 | 0.75 | -75.47 | 32.97 | -37.74 |
| cross walk-forward OOS | 2 | 2 | 0.00 | 0.00 | 0.75 | -75.47 | 32.97 | -37.74 |
| cube_market fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| combined fixed holdout | 2 | 2 | 0.00 | 0.00 | 0.75 | -75.47 | 32.97 | -37.74 |
| combined walk-forward OOS | 2 | 2 | 0.00 | 0.00 | 0.75 | -75.47 | 32.97 | -37.74 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-75.47 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=2, net PnL=-75.47 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

#### M15

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 3 | 3 | 0.00 | 0.00 | 1.13 | -113.01 | 81.51 | -37.67 |
| cross walk-forward OOS | 2 | 2 | 0.00 | 0.00 | 0.43 | -85.27 | 65.27 | -42.63 |
| cube_market fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| combined fixed holdout | 3 | 3 | 0.00 | 0.00 | 1.13 | -113.01 | 81.51 | -37.67 |
| combined walk-forward OOS | 3 | 3 | 0.00 | 0.00 | 0.43 | -113.01 | 81.51 | -37.67 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-43.44 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-41.82 USDT
  - Fold 3: cross ATR=1, boundary=close, reversal=True; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; OOS trades=0, net PnL=0.00 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-43.44 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-41.82 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; OOS trades=1, net PnL=-27.74 USDT

## Data quality and limitations

- All instrument/timeframe downloads requested in this run completed; proxy limitations above still apply.
- Yahoo OHLC bars are normalized to M15/H1 and the current incomplete bar is removed. No tick-level path, queue, slippage distribution, swap or rollover is available.
- Instrument tick values and spreads are explicit research assumptions in `data.py`; recalibrate them to the exact MT5 broker specification before using the EA.
- The MQL5 source is supplied for MetaEditor review. A MetaEditor compiler is not available in this sandbox, so local compilation is required; no 0-error/0-warning claim is made here.

## Reproduce

```bash
python -m sorokafin.cli run --data-dir /tmp/sorokafin_data --output docs/SOROKAFIN_MT5_REPORT.md
pytest sorokafin/tests
```
