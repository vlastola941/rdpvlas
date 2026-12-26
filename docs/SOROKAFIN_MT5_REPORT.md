# Sorokafin Models MT5 research report

Research only. No profitability or future performance is guaranteed. Public proxy data are not a substitute for certified MT5 tick data. No model is approved for live deployment; positive OOS rows can be small-sample or proxy artifacts.

## Data and formal rules

- Download period: `60d`; walk-forward folds: 3; raw caches: `/tmp/sorokafin_data` (outside the repository).
- XAUUSD research uses GC=F COMEX gold futures as a proxy, not spot XAUUSD. USTEC research uses NQ=F CME Nasdaq-100 futures as a proxy, not the MT5 USTEC CFD. EURUSD and GBPUSD use Yahoo FX spot series.
- H1 uses Yahoo hourly bars. H4 is transparently derived by resampling closed H1 bars into UTC-aligned four-hour bars when native H4 data is unavailable; it is not represented as direct exchange H4 data.
- Cross: three consecutive non-doji candles of one color; the fourth opposite candle's body covers their combined body range. Entry is the third body boundary (third close by default); SL is beyond the fourth extreme. The initial target is 3.75R: 80% exits there and the remaining 20% moves to breakeven. Optional reversal places one opposite limit order at the fourth-candle breakout level after the initial SL, with a 2.5R target and 1R stop; an invalid limit is not converted to a market order.
- Cube: bearish engulfing arms a LONG reverse-breakout setup; bullish engulfing arms a SHORT setup. Confirmation requires a closed breakout beyond the engulfing extreme. Cube 1 is the confirmation close minus the lowest low (LONG) or highest high minus confirmation close (SHORT). The stop is behind the breakout candle extreme. Cube 2 is entry plus/minus Cube 1 × reward multiple (1.75 by default). 80% exits at Cube 2 and the remaining 20% moves to breakeven; ATR trailing is optional and off by default.
- Liquidity: an impulse candle must have range greater than 1.5 ATR and update the prior N-bar fractal. A reverse close beyond the impulse extreme confirms the setup. The limit order uses the impulse body by default (wick optional), SL is beyond the impulse extreme, and TP equals the full impulse-wave height. 80% exits at TP and the remaining 20% moves to breakeven.
- Signals use closed bars only. Market entries fill at the next open. Limit entries are valid only when placed on the correct side of the signal close. Existing positions are managed starting on the bar after entry; if SL and TP are both touched in one OHLC bar, SL is assumed first.
- Walk-forward selection uses an inner 70/30 split of each outer training window. Outer validation never selects parameters. Fixed holdout rows are supplementary, not a substitute for walk-forward results.

## MT5 EA v2.30 overrides

The Python research rules above retain their original 80/20 exits and full-wave Liquidity target for comparability with the published studies. The MT5 EA v2.30 retains the v2.20 risk, logging and persistence controls and adds `InpPartialBeBufferATR=0.25` for the Liquidity remainder after TP1. The buffered stop is not moved to breakeven until `TrailOne` observes a further 0.5 ATR favorable move from the TP1 execution price. The EA also exposes `InpLiquidityMinRR=1.25`, uses body entry by default, and narrows the pending-order session to 08:00–19:00 server time. The supplied fresh tester report motivates these changes but is not a backtest of this v2.30 source; a new MT5 tick test is required.

## Results

Metrics are net of spread, commission and slippage. `Trades` counts lot exits; `Round trips` groups partial exits by position. Max DD for walk-forward is the maximum fold DD. Expectancy is shown in USDT per lot exit and as a percentage of entry value.

## Walk-forward OOS ranking

Ranked by net PnL only; this is not evidence of a robust edge, especially with few trades or proxy data.

| Rank | Instrument | TF | Variant | Trades | PF | Max DD % | Net PnL USDT |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | GBPUSD | H4 | cube_limit | 7 | 9.09 | 1.78 | 751.23 |
| 2 | EURUSD | H4 | cube_market | 6 | inf | 0.95 | 441.28 |
| 3 | GBPUSD | H4 | combined | 8 | 2.46 | 2.43 | 260.14 |
| 4 | XAUUSD | H1 | liquidity | 15 | 3.82 | 0.93 | 257.02 |
| 5 | EURUSD | H4 | combined | 5 | 3.54 | 1.15 | 240.60 |
| 6 | GBPUSD | H4 | cube_market | 6 | 1.96 | 2.07 | 182.87 |
| 7 | GBPUSD | H1 | combined | 20 | 1.19 | 3.93 | 107.54 |
| 8 | USTEC | H1 | cross | 2 | 22.19 | 1.87 | 70.41 |
| 9 | USTEC | H1 | combined | 2 | 22.19 | 1.87 | 70.41 |
| 10 | EURUSD | H1 | liquidity | 10 | 1.12 | 1.33 | 22.95 |

## Detailed results

### XAUUSD

Data: Yahoo Finance GC=F (COMEX gold futures; not spot XAUUSD).

#### H1

Bars: 1122; data range: 2026-10-15 04:00:00+00:00 through 2026-12-24 18:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 3 | 3 | 0.00 | 0.00 | 2.58 | -206.51 | 89.61 | -68.84 | -0.08 |
| cross walk-forward OOS | 3 | 3 | 0.00 | 0.00 | 2.55 | -207.50 | 90.39 | -69.17 | -0.08 |
| cube_market fixed holdout | 18 | 15 | 16.67 | 0.39 | 6.57 | -569.81 | 64.62 | -31.66 | -0.50 |
| cube_market walk-forward OOS | 27 | 21 | 29.63 | 0.68 | 5.58 | -359.15 | 99.38 | -13.30 | -0.06 |
| cube_limit fixed holdout | 16 | 13 | 18.75 | 0.61 | 5.81 | -310.35 | 50.99 | -19.40 | -0.23 |
| cube_limit walk-forward OOS | 22 | 17 | 22.73 | 0.77 | 5.85 | -220.72 | 68.08 | -10.03 | -0.11 |
| liquidity fixed holdout | 10 | 6 | 40.00 | 1.39 | 1.71 | 59.77 | 8.73 | 5.98 | 0.25 |
| liquidity walk-forward OOS | 15 | 8 | 53.33 | 3.82 | 0.93 | 257.02 | 10.22 | 17.13 | 0.49 |
| combined fixed holdout | 21 | 15 | 33.33 | 1.07 | 4.17 | 44.75 | 85.47 | 2.13 | 0.18 |
| combined walk-forward OOS | 29 | 21 | 31.03 | 0.92 | 3.99 | -71.79 | 106.93 | -2.48 | 0.04 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-85.48 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-65.01 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-57.01 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=9, net PnL=-60.31 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=11, net PnL=-217.85 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=7, net PnL=-80.99 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=7, net PnL=75.94 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=9, net PnL=-386.29 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=6, net PnL=89.64 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=True; OOS trades=8, net PnL=184.11 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=2, wick=True; OOS trades=2, net PnL=52.29 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=2, wick=True; OOS trades=5, net PnL=20.61 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=9, net PnL=136.52 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=2, wick=False; OOS trades=11, net PnL=-176.95 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=9, net PnL=-31.36 USDT

#### H4

Bars: 305; data range: 2026-10-15 04:00:00+00:00 through 2026-12-24 16:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cross walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market fixed holdout | 2 | 2 | 0.00 | 0.00 | 2.11 | -150.76 | 3.04 | -75.38 | -2.03 |
| cube_market walk-forward OOS | 2 | 2 | 0.00 | 0.00 | 1.30 | -150.76 | 3.04 | -75.38 | -2.03 |
| cube_limit fixed holdout | 2 | 2 | 0.00 | 0.00 | 2.62 | -127.52 | 2.34 | -63.76 | -1.23 |
| cube_limit walk-forward OOS | 2 | 2 | 0.00 | 0.00 | 2.06 | -127.52 | 2.34 | -63.76 | -1.23 |
| liquidity fixed holdout | 4 | 3 | 50.00 | 0.26 | 1.92 | -142.33 | 2.38 | -35.58 | -0.64 |
| liquidity walk-forward OOS | 4 | 3 | 50.00 | 0.26 | 1.91 | -142.33 | 2.38 | -35.58 | -0.64 |
| combined fixed holdout | 5 | 4 | 40.00 | 0.20 | 3.08 | -199.16 | 4.62 | -39.83 | -0.83 |
| combined walk-forward OOS | 5 | 4 | 40.00 | 0.22 | 1.53 | -174.00 | 3.86 | -34.80 | -0.70 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-69.27 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-81.49 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-71.20 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-56.32 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=-191.07 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=48.74 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-69.27 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=-153.47 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=48.74 USDT

### EURUSD

Data: Yahoo Finance EURUSD=X.

#### H1

Bars: 1405; data range: 2026-10-04 23:00:00+00:00 through 2026-12-25 01:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cross walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market fixed holdout | 6 | 6 | 0.00 | 0.00 | 5.50 | -550.38 | 94.73 | -91.73 | -0.19 |
| cube_market walk-forward OOS | 10 | 8 | 30.00 | 0.99 | 5.50 | -3.55 | 124.15 | -0.35 | 0.15 |
| cube_limit fixed holdout | 13 | 11 | 15.38 | 0.31 | 5.62 | -562.13 | 165.98 | -43.24 | -0.09 |
| cube_limit walk-forward OOS | 10 | 9 | 10.00 | 0.22 | 4.50 | -567.24 | 142.73 | -56.72 | -0.10 |
| liquidity fixed holdout | 12 | 7 | 41.67 | 1.39 | 1.74 | 74.86 | 78.04 | 6.24 | 0.03 |
| liquidity walk-forward OOS | 10 | 6 | 40.00 | 1.12 | 1.33 | 22.95 | 70.42 | 2.30 | 0.02 |
| combined fixed holdout | 9 | 8 | 11.11 | 0.08 | 5.91 | -591.11 | 109.99 | -65.68 | -0.17 |
| combined walk-forward OOS | 19 | 14 | 26.32 | 0.49 | 4.54 | -395.62 | 201.43 | -20.82 | -0.03 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=6, net PnL=-550.38 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=336.25 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=210.58 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=3, net PnL=-274.51 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=7, net PnL=-292.73 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=4, net PnL=-132.52 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=4, net PnL=94.14 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=2, wick=False; OOS trades=2, net PnL=61.33 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=8, net PnL=-449.22 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=7, net PnL=-60.55 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=4, net PnL=114.15 USDT

#### H4

Bars: 357; data range: 2026-10-04 20:00:00+00:00 through 2026-12-24 20:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cross walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market fixed holdout | 2 | 1 | 100.00 | inf | 0.69 | 213.16 | 5.76 | 106.58 | 1.83 |
| cube_market walk-forward OOS | 6 | 3 | 100.00 | inf | 0.95 | 441.28 | 20.83 | 73.55 | 0.73 |
| cube_limit fixed holdout | 3 | 3 | 0.00 | 0.00 | 3.17 | -278.42 | 34.79 | -92.81 | -0.18 |
| cube_limit walk-forward OOS | 3 | 3 | 0.00 | 0.00 | 2.25 | -280.42 | 35.01 | -93.47 | -0.18 |
| liquidity fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| liquidity walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| combined fixed holdout | 2 | 1 | 100.00 | inf | 0.69 | 213.16 | 5.76 | 106.58 | 1.83 |
| combined walk-forward OOS | 5 | 3 | 80.00 | 3.54 | 1.15 | 240.60 | 28.07 | 48.12 | 0.64 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=118.09 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=217.39 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=105.80 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=-186.35 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-94.07 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=118.09 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=217.39 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; liquidity impulse ATR=2, wick=False; OOS trades=1, net PnL=-94.88 USDT

### GBPUSD

Data: Yahoo Finance GBPUSD=X.

#### H1

Bars: 1406; data range: 2026-10-04 23:00:00+00:00 through 2026-12-25 01:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 1 | 1 | 0.00 | 0.00 | 0.78 | -77.58 | 46.26 | -77.58 | -0.03 |
| cross walk-forward OOS | 1 | 1 | 0.00 | 0.00 | 0.78 | -77.58 | 46.26 | -77.58 | -0.03 |
| cube_market fixed holdout | 2 | 1 | 100.00 | inf | 1.21 | 325.87 | 10.52 | 162.94 | 1.82 |
| cube_market walk-forward OOS | 20 | 16 | 30.00 | 0.48 | 5.12 | -486.89 | 238.06 | -24.34 | -0.05 |
| cube_limit fixed holdout | 21 | 15 | 28.57 | 0.79 | 3.84 | -175.60 | 230.18 | -8.36 | 0.01 |
| cube_limit walk-forward OOS | 17 | 12 | 29.41 | 0.89 | 3.33 | -74.05 | 168.49 | -4.36 | 0.01 |
| liquidity fixed holdout | 11 | 7 | 45.45 | 0.88 | 2.08 | -33.77 | 84.25 | -3.07 | 0.09 |
| liquidity walk-forward OOS | 11 | 7 | 54.55 | 0.99 | 1.94 | -3.03 | 81.01 | -0.28 | 0.11 |
| combined fixed holdout | 2 | 1 | 100.00 | inf | 1.21 | 325.87 | 10.52 | 162.94 | 1.82 |
| combined walk-forward OOS | 20 | 13 | 45.00 | 1.19 | 3.93 | 107.54 | 206.47 | 5.38 | 0.09 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-77.58 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=6, net PnL=-133.58 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=8, net PnL=84.92 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=6, net PnL=-438.23 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=8, net PnL=-148.59 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=7, net PnL=264.98 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=1, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=-190.44 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=6, net PnL=-78.89 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=2, wick=False; OOS trades=3, net PnL=-41.23 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=2, wick=False; OOS trades=2, net PnL=117.08 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=10, net PnL=-94.46 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=2, wick=False; OOS trades=8, net PnL=84.92 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=117.08 USDT

#### H4

Bars: 357; data range: 2026-10-04 20:00:00+00:00 through 2026-12-24 20:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 1 | 1 | 0.00 | 0.00 | 2.43 | -85.45 | 29.21 | -85.45 | -0.06 |
| cross walk-forward OOS | 1 | 1 | 0.00 | 0.00 | 2.43 | -85.45 | 29.21 | -85.45 | -0.06 |
| cube_market fixed holdout | 2 | 1 | 100.00 | inf | 0.63 | 257.16 | 8.50 | 128.58 | 1.76 |
| cube_market walk-forward OOS | 6 | 4 | 66.67 | 1.96 | 2.07 | 182.87 | 39.34 | 30.48 | 0.39 |
| cube_limit fixed holdout | 2 | 1 | 100.00 | inf | 1.78 | 743.15 | 11.92 | 371.58 | 1.85 |
| cube_limit walk-forward OOS | 7 | 4 | 71.43 | 9.09 | 1.78 | 751.23 | 37.92 | 107.32 | 0.48 |
| liquidity fixed holdout | 1 | 1 | 0.00 | 0.00 | 1.23 | -95.95 | 7.90 | -95.95 | -0.25 |
| liquidity walk-forward OOS | 1 | 1 | 0.00 | 0.00 | 1.23 | -95.95 | 7.90 | -95.95 | -0.25 |
| combined fixed holdout | 2 | 1 | 100.00 | inf | 0.63 | 257.16 | 8.50 | 128.58 | 1.76 |
| combined walk-forward OOS | 8 | 5 | 62.50 | 2.46 | 2.43 | 260.14 | 63.70 | 32.52 | 0.36 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-85.45 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=123.35 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=-189.82 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=249.33 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=462.80 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=3, net PnL=10.92 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=277.51 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=1, net PnL=-95.95 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=2, wick=False; OOS trades=2, net PnL=123.35 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=3, net PnL=10.92 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=3, net PnL=125.87 USDT

### USTEC

Data: Yahoo Finance NQ=F (CME Nasdaq-100 futures; not MT5 USTEC CFD).

#### H1

Bars: 1123; data range: 2026-10-15 04:00:00+00:00 through 2026-12-24 18:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 2 | 1 | 50.00 | 22.19 | 1.87 | 70.41 | 16.59 | 35.20 | 0.07 |
| cross walk-forward OOS | 2 | 1 | 50.00 | 22.19 | 1.87 | 70.41 | 16.59 | 35.20 | 0.07 |
| cube_market fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| liquidity fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| liquidity walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| combined fixed holdout | 2 | 1 | 50.00 | 22.19 | 1.87 | 70.41 | 16.59 | 35.20 | 0.07 |
| combined walk-forward OOS | 2 | 1 | 50.00 | 22.19 | 1.87 | 70.41 | 16.59 | 35.20 | 0.07 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=70.41 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=2, net PnL=70.41 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

#### H4

Bars: 305; data range: 2026-10-15 04:00:00+00:00 through 2026-12-24 16:00:00+00:00.

| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cross walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_market walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| cube_limit walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| liquidity fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| liquidity walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| combined fixed holdout | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| combined walk-forward OOS | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

Selected walk-forward parameters (inner train only):

- **cross**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_market**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **cube_limit**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=limit, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **liquidity**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

- **combined**
  - Fold 1: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 2: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT
  - Fold 3: cross ATR=0, boundary=close, reversal=False; cube ATR=0, entry=market, reward=1.75; liquidity impulse ATR=1.5, wick=False; OOS trades=0, net PnL=0.00 USDT

## Data quality and limitations

- All requested instrument/timeframe data preparations completed; proxy limitations above still apply.
- Yahoo OHLC bars are normalized to M15/H1/H4 and the current incomplete bar is removed. H4 rows are derived from closed H1 rows by the downloader. No tick-level path, queue, slippage distribution, swap or rollover is available.
- Instrument tick values and spreads are explicit research assumptions in `data.py`; recalibrate them to the exact MT5 broker specification before using the EA.
- The MQL5 source is supplied for MetaEditor review. A MetaEditor compiler is not available in this sandbox, so local compilation is required; no 0-error/0-warning claim is made here.

## Reproduce

```bash
python -m sorokafin.cli run --data-dir /tmp/sorokafin_data --output docs/SOROKAFIN_MT5_REPORT.md --timeframes H1 H4
pytest sorokafin/tests
```
