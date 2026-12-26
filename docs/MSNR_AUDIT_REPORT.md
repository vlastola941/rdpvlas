# MSNR strategy audit and walk-forward OOS

## Data and execution

- Public BingX USDT-M M15 bars: 2026-09-26 through 2026-12-25 UTC (90 days); H1/H4 are closed-bar resamples.
- Initial expanding train/warmup: 40 days; three disjoint OOS folds of approximately 16.7 days each.
- Costs: Maker 2 bps, Taker 5 bps, slippage 3 bps per entry/exit, spread assumption 1 bps per entry/exit.
- Signed 8h funding is accrued on remaining notional; positive rate is a cost for longs and revenue for shorts.
- Execution is next-bar; limit fills require a touch; market fills at next open; SL-first is assumed when stop and target are both touched.
- Spread is an explicit research assumption, not order-book measurement. No real orders or credentials were used.

## Strict OOS filter

At least 5 OOS round trips, positive aggregate Net PnL, PF > 1.2, Max DD <= 6%, and positive Net PnL in every OOS fold.

## Coin results

| Coin | Bars | Funding events | OOS round trips | Win rate % | PF | Max DD % | Net PnL USDT | Qualified |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| BTC | 8640 | 271 | 2 | 100.00 | inf | 0.00 | 84.91 | NO |
| ETH | 8640 | 271 | 1 | 0.00 | 0.00 | 0.22 | -21.57 | NO |
| SOL | 8640 | 271 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | NO |
| BNB | 8640 | 271 | 4 | 75.00 | 4.20 | 0.33 | 106.14 | NO |
| ADA | 8640 | 271 | 2 | 50.00 | 1.23 | 0.27 | 6.42 | NO |
| DOGE | 8640 | 271 | 1 | 100.00 | inf | 0.00 | 49.64 | NO |
| LINK | 8640 | 271 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | NO |
| HYPE | 8640 | 541 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | NO |
| AVAX | 8640 | 271 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | NO |

**OOS-qualified universe:** NONE — live entries must be blocked

Live action: `DEFAULT_RISK_BY_PAIR` and `self.symbols` are filtered to this list; an empty list blocks all entries.

## Fold detail

### BTC

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 84.91 | inf | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 84.91 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 84.91 | 0.00 | 0.00 | 0.00 |

### ETH

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 0.00 | -21.57 | 0.00 | 0.22 |

### SOL

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |

### BNB

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | -34.75 | 139.34 | inf | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 104.19 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 104.19 | -33.20 | 0.00 | 0.33 |

### ADA

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 33.77 | inf | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 33.77 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 33.77 | -27.36 | 0.00 | 0.27 |

### DOGE

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 49.64 | inf | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 49.64 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 49.64 | 0.00 | 0.00 | 0.00 |

### LINK

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |

### HYPE

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |

### AVAX

| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | 2026-11-05 00:00:00+00:00 | 2026-11-21 16:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 2 | 2026-11-21 16:00:00+00:00 | 2026-12-08 08:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |
| 3 | 2026-12-08 08:00:00+00:00 | 2026-12-25 00:00:00+00:00 | base | 0.00 | 0.00 | 0.00 | 0.00 |

## Loss and rejection diagnostics

- **BTC**
  - OOS costs: fees 3.65, slippage 3.14, spread 1.05, funding -0.99 USDT.
  - Top signal rejections: NO_PROX=4657, NO_ZONE=3856, NO_DISCOUNT=3466, NO_LATE=583, LOW_VOLUME=385
- **ETH**
  - OOS costs: fees 0.79, slippage 0.67, spread 0.22, funding -0.07 USDT.
  - Losses by exit reason: SL=21.57 USDT
  - Top signal rejections: NO_ZONE=4095, NO_DISCOUNT=3535, NO_PROX=2265, NO_LATE=395, NO_FLOW=251
- **SOL**
  - No OOS round trips; strict sample-size filter failed.
  - Top signal rejections: NO_ZONE=4112, NO_DISCOUNT=3817, NO_PROX=1807, NO_LATE=293, NO_FLOW=207
- **BNB**
  - OOS costs: fees 7.05, slippage 6.06, spread 2.02, funding -0.37 USDT.
  - Losses by exit reason: SL=33.20 USDT
  - Top signal rejections: NO_ZONE=4064, NO_PROX=3980, NO_DISCOUNT=3279, NO_LATE=614, LOW_VOLUME=397
- **ADA**
  - OOS costs: fees 2.05, slippage 1.76, spread 0.59, funding -0.46 USDT.
  - Losses by exit reason: SL=27.36 USDT
  - Top signal rejections: NO_ZONE=4128, NO_DISCOUNT=3965, NO_PROX=1125, NO_LATE=261, LOW_VOLUME=132
- **DOGE**
  - OOS costs: fees 1.38, slippage 1.19, spread 0.40, funding 0.00 USDT.
  - Top signal rejections: NO_ZONE=4352, NO_DISCOUNT=3516, NO_PROX=2856, NO_LATE=354, NO_CONFIRM=206
- **LINK**
  - No OOS round trips; strict sample-size filter failed.
  - Top signal rejections: NO_ZONE=4592, NO_DISCOUNT=3399, NO_PROX=1899, NO_LATE=303, LOW_VOLUME=167
- **HYPE**
  - No OOS round trips; strict sample-size filter failed.
  - Top signal rejections: NO_ZONE=4143, NO_DISCOUNT=3478, NO_PROX=1497, NO_LATE=510, NO_CHOP=470
- **AVAX**
  - No OOS round trips; strict sample-size filter failed.
  - Top signal rejections: NO_ZONE=4320, NO_DISCOUNT=3595, NO_PROX=1483, NO_LATE=373, NO_CONFIRM=225

Research qualification is not approval for real-money deployment; no profitability is guaranteed.
