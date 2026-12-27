# Risk and entry tweaks research

## Scope

This branch tests independent, default-off additions to the Martin Luk/Sorokafin research engine:

1. Anti-tilt dynamic risk reduction after a losing streak.
2. Closing Range entry filter, including the `0.60`, `0.65` and `0.70` grid.
3. Pyramiding into profit with a mandatory total breakeven stop.
4. An optional SMA regime filter (`use_regime_filter`), evaluated on closed bars only.

The main result in this report is a real-market QQQ daily study with explicit execution costs. It is research only: no real orders, credentials or live deployment were used, and no production flag is approved.

## Configuration and architecture

Settings are in `BacktestConfig` and `HybridFilterConfig`, and are re-exported from `martin_luk_sorokafin_research.config`:

```python
BacktestConfig(
    fee_bps=1.0,          # commission per execution
    spread_bps=1.0,       # spread cost per execution
    slippage_bps=2.0,     # adverse slippage per execution
    anti_tilt=AntiTiltConfig(enabled=True, loss_streak=3, risk_multiplier=0.5),
    filters=HybridFilterConfig(
        use_closing_range=True,
        closing_range_threshold=0.60,
        use_regime_filter=True,
        regime_period=200,
    ),
    pyramiding=PyramidingConfig(
        enabled=True,
        trigger="ATR",
        atr_trigger=1.0,
        r_trigger=1.0,
        add_fraction=0.5,
        max_additions=1,
    ),
)
```

Defaults preserve the baseline: `anti_tilt.enabled=false`, `use_closing_range=false`, `pyramiding.enabled=false` and `use_regime_filter=false`.

- **Anti-tilt:** after three losing round trips, the next position size is multiplied by `risk_multiplier=0.5`. The reduced risk remains active until the first profitable round trip; a break-even trade does not reset the losing streak.
- **Closing Range:** for LONG, `(Close - Low) / (High - Low) >= threshold`; for SHORT, `(High - Close) / (High - Low) >= threshold`. Zero-range candles fail closed. The old default remains `0.8`; the real-data study explicitly tests `0.60`, `0.65` and `0.70` without changing that default.
- **Pyramiding:** ATR, R or ANY trigger can be selected. A trigger is evaluated on a closed bar and the addition executes at the next bar's open. The total stop becomes the volume-weighted average entry. Pyramiding is restricted to one open position, before partial exit, with one addition by default.
- **Regime filter:** LONG requires `Close > SMA(Close, regime_period)` and SHORT requires `Close < SMA(Close, regime_period)` on the signal's closed bar. Insufficient history, equality and invalid data fail closed. `regime_period=200` is SMA200 on daily bars; `regime_period=30` can be used with weekly bars for a 30-week MA. Future bars are never used.

Execution accounting was corrected while adding real costs. Entry and pyramid-add fills receive adverse slippage; exits receive adverse slippage in the opposite direction. Commissions and spread are allocated to the actual entry/add/exit quantities, including partial exits. Slippage is reported separately and is not subtracted a second time in `_pnl`.

## Real-data protocol

- **Instrument/timeframe:** QQQ, daily bars.
- **Source:** Yahoo Finance public chart API, `query2.finance.yahoo.com`; no API key.
- **Fixed cache:** `martin_luk_sorokafin_research/data/QQQ_1d.csv`.
- **Metadata:** `martin_luk_sorokafin_research/data/QQQ_1d.meta.json`.
- **Coverage:** 3,013 bars from 2015-01-02 through 2026-12-24.
- **SHA-256:** `642f32683b1aa950fb34328c4e6d49d9d30d2a23e2fd961aa5bfcd442dafcab8`.
- **Prices:** adjusted OHLC using `Yahoo adjclose / raw close` for open, high, low and close. There are no separate dividend cash flows. Use `--raw-prices` for an unadjusted sensitivity run; raw and adjusted results are not interchangeable.
- **Costs:** `fee_bps=1`, `spread_bps=1`, `slippage_bps=2` per execution. These are explicit research assumptions, not a broker quote or a guarantee of achievable execution.
- **Account:** initial equity 10,000; one contract unit; existing risk, partial-exit, breakeven and trailing settings are unchanged.
- **Folds:** five contiguous walk-forward evaluation folds with prior bars available for indicators. No strategy parameters are fitted on a training fold. Thus this is fold/OOS analysis, not a trained walk-forward optimization or a guarantee of future performance.

Fold boundaries for the baseline were:

| Fold | Start | End | Baseline trades | Baseline net PnL |
|---|---|---|---:|---:|
| 1 | 2015-01-02 | 2017-05-24 | 22 | -491.20 |
| 2 | 2017-05-25 | 2019-10-15 | 21 | +127.92 |
| 3 | 2019-10-16 | 2022-03-08 | 18 | +147.13 |
| 4 | 2022-03-09 | 2024-07-31 | 16 | +507.11 |
| 5 | 2024-08-01 | 2026-12-24 | 20 | -1,507.07 |

The exact command used for the final fixed-cache study was:

```bash
PYTHONDONTWRITEBYTECODE=1 /tmp/martin-luk-test-venv/bin/python -m \
  martin_luk_sorokafin_research.compare \
  --input martin_luk_sorokafin_research/data/QQQ_1d.csv \
  --folds 5 --real-study --regime-period 200 \
  --fee-bps 1 --slippage-bps 2 --spread-bps 1 \
  --output /tmp/qqq-real-study-final-5folds.json
```

To download a fresh ticker dataset instead of using the cache:

```bash
python -m martin_luk_sorokafin_research.compare \
  --ticker QQQ --interval 1d --start 2015-01-01 --end 2026-12-27 \
  --cache /tmp/QQQ_1d.csv --folds 5 --real-study \
  --fee-bps 1 --slippage-bps 2 --spread-bps 1 \
  --output /tmp/qqq-real-study.json
```

`--closing-range-thresholds 0.60 0.65 0.70` overrides the grid. `--regime-filter` limits a real study to regime-enabled variants. JSON output contains the run metadata, 32 variant summaries and 160 fold records for the default grid.

## Metric definitions

For the tables below, Net Profit is the sum of fold net PnL. Winrate, Profit Factor and Sharpe are pooled across all round trips in the five folds. Max DD is the worst fold equity-curve drawdown, shown as a conservative stability measure. Sharpe is `mean(trade return_pct) / sample_std(trade return_pct) * sqrt(N)`, without annualization. Positive/negative folds count fold net PnL signs. These choices avoid hiding a losing fold behind an average fold PF.

## Real QQQ results without regime filter

| Configuration | Trades | Net Profit | Winrate % | Profit Factor | Max DD % (worst fold) | Sharpe | Positive/negative folds |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 97 | -1216.12 | 36.08 | 0.821 | 17.67 | -0.096 | 3/2 |
| anti_tilt | 97 | -1032.81 | 36.08 | 0.824 | 11.54 | -0.096 | 3/2 |
| pyramiding | 113 | -382.29 | 20.35 | 0.935 | 13.39 | -0.357 | 2/3 |
| anti_tilt+pyramiding | 113 | -579.74 | 20.35 | 0.872 | 8.83 | -0.357 | 2/3 |
| closing_range_0.60 | 84 | +23.17 | 40.48 | 1.004 | 8.63 | +0.362 | 2/3 |
| anti_tilt+closing_range_0.60 | 84 | +8.80 | 40.48 | 1.002 | 7.27 | +0.362 | 3/2 |
| pyramiding+closing_range_0.60 | 96 | +583.88 | 22.92 | 1.130 | 10.16 | -0.147 | 2/3 |
| anti_tilt+pyramiding+closing_range_0.60 | 96 | +136.56 | 22.92 | 1.038 | 6.32 | -0.147 | 2/3 |
| closing_range_0.65 | 84 | -215.10 | 39.29 | 0.961 | 8.63 | +0.098 | 1/4 |
| anti_tilt+closing_range_0.65 | 84 | -280.57 | 39.29 | 0.944 | 7.27 | +0.098 | 2/3 |
| pyramiding+closing_range_0.65 | 95 | +301.81 | 22.11 | 1.066 | 10.13 | -0.464 | 2/3 |
| anti_tilt+pyramiding+closing_range_0.65 | 95 | -42.21 | 22.11 | 0.988 | 6.32 | -0.464 | 3/2 |
| closing_range_0.70 | 82 | -543.49 | 37.80 | 0.900 | 8.63 | -0.048 | 1/4 |
| anti_tilt+closing_range_0.70 | 82 | -585.31 | 37.80 | 0.883 | 6.75 | -0.048 | 1/4 |
| pyramiding+closing_range_0.70 | 93 | -112.13 | 21.51 | 0.976 | 11.00 | -0.608 | 2/3 |
| anti_tilt+pyramiding+closing_range_0.70 | 93 | -464.76 | 21.51 | 0.874 | 6.61 | -0.608 | 2/3 |

## Real QQQ results with SMA200 regime filter

| Configuration | Trades | Net Profit | Winrate % | Profit Factor | Max DD % (worst fold) | Sharpe | Positive/negative folds |
|---|---:|---:|---:|---:|---:|---:|---:|
| regime | 72 | -152.08 | 40.28 | 0.968 | 15.30 | +0.001 | 3/2 |
| anti_tilt+regime | 72 | -1.16 | 40.28 | 1.000 | 9.30 | +0.001 | 3/2 |
| pyramiding+regime | 80 | -280.13 | 20.00 | 0.932 | 10.89 | -0.680 | 2/3 |
| anti_tilt+pyramiding+regime | 80 | -198.03 | 20.00 | 0.936 | 7.04 | -0.680 | 2/3 |
| closing_range_0.60+regime | 63 | +298.43 | 42.86 | 1.077 | 7.83 | +0.337 | 3/2 |
| anti_tilt+closing_range_0.60+regime | 63 | +458.81 | 42.86 | 1.134 | 5.41 | +0.337 | 3/2 |
| pyramiding+closing_range_0.60+regime | 69 | +256.95 | 21.74 | 1.082 | 8.22 | -0.380 | 2/3 |
| anti_tilt+pyramiding+closing_range_0.60+regime | 69 | +173.40 | 21.74 | 1.069 | 5.86 | -0.380 | 2/3 |
| closing_range_0.65+regime | 63 | +80.50 | 41.27 | 1.020 | 7.83 | +0.075 | 3/2 |
| anti_tilt+closing_range_0.65+regime | 63 | +243.09 | 41.27 | 1.069 | 5.41 | +0.075 | 2/3 |
| pyramiding+closing_range_0.65+regime | 68 | -5.15 | 20.59 | 0.998 | 8.20 | -0.717 | 2/3 |
| anti_tilt+pyramiding+closing_range_0.65+regime | 68 | -173.58 | 20.59 | 0.934 | 5.86 | -0.717 | 1/4 |
| closing_range_0.70+regime | 63 | -334.46 | 39.68 | 0.917 | 7.83 | -0.122 | 3/2 |
| anti_tilt+closing_range_0.70+regime | 63 | -172.68 | 39.68 | 0.952 | 5.41 | -0.122 | 2/3 |
| pyramiding+closing_range_0.70+regime | 67 | -181.09 | 20.90 | 0.947 | 9.08 | -0.863 | 2/3 |
| anti_tilt+pyramiding+closing_range_0.70+regime | 67 | -311.05 | 20.90 | 0.887 | 5.83 | -0.863 | 1/4 |

## Fold stability

Fold net PnL values below are in fold order 1–5:

| Configuration | Fold net PnL |
|---|---|
| baseline | -491.20, +127.92, +147.13, +507.11, -1507.07 |
| anti_tilt | -575.22, +238.85, +147.13, +119.14, -962.71 |
| pyramiding | -551.46, -523.72, +294.35, +1302.27, -903.73 |
| closing_range_0.60 | -275.94, -91.83, +248.15, +612.63, -469.84 |
| closing_range_0.65 | -275.94, -91.69, -85.30, +612.63, -374.80 |
| closing_range_0.70 | -177.73, -274.50, -85.30, +612.63, -618.59 |
| regime | -94.97, +403.08, +280.15, +789.94, -1530.28 |
| pyramiding+regime | -538.97, -299.04, +341.80, +1305.31, -1089.23 |
| closing_range_0.60+regime | -159.60, +403.08, +280.15, +557.87, -783.07 |
| anti_tilt+closing_range_0.60+regime | -128.65, +394.40, +176.36, +557.87, -541.18 |
| pyramiding+closing_range_0.60+regime | -320.05, -299.04, +341.80, +1049.52, -515.28 |

No tested configuration is positive in all five folds. `anti_tilt+closing_range_0.60+regime` has the highest pooled PF in this grid (`1.134`), but still has two negative folds and a `-541.18` result in the last fold. `pyramiding+closing_range_0.60` has higher net PnL (`+583.88`) but lower pooled PF (`1.130`) and only `2/5` positive folds. The grid and the fold review use the same QQQ sample, so selecting a combination here is exploratory rather than independent confirmation.

## Verdict

- **Production recommendation: keep all new flags disabled.** The baseline itself has pooled PF `0.821`, negative net PnL and two negative folds. One instrument/timeframe and one cost assumption cannot support a production rollout.
- **Closing Range:** `0.60` is the best of the tested grid on trade count and pooled results, but it is only `2/5` positive folds without regime and `3/5` with regime. `0.65` and `0.70` are not supported as production settings on this sample. Do not interpret the old synthetic one-trade result as validation.
- **Regime filter:** SMA200 reduces the baseline loss and worst-fold DD, but the last fold remains `-1530.28` for regime-only and pooled Sharpe is approximately zero. It did not eliminate the bearish-period drawdown. It is a candidate for fresh OOS testing, not an approved filter.
- **Anti-tilt:** it reduces worst-fold DD from `17.67%` to `11.54%` and improves the baseline net loss, but pooled PF is nearly unchanged (`0.824` versus `0.821`) and fold results remain mixed. Treat it as a risk guard, not a profit enhancer.
- **Pyramiding:** do not enable for production. Pyramiding alone and pyramiding+regime remain negative with only `2/5` positive folds; adding Closing Range can improve pooled results but does not establish fold stability.
- **Best research candidate only:** `anti_tilt + closing_range(0.60) + regime` has pooled PF `1.134`, net `+458.81` and worst-fold DD `5.41%`, but only `3/5` positive folds and a negative last fold. Repeat on a later, untouched dataset and other instruments/timeframes before considering any enablement.

## Synthetic smoke appendix (not market evidence)

The earlier deterministic seed-4, 600-bar, zero-cost smoke test remains useful only for software regression. It produced baseline `13` trades / `-62.93` net / PF `0.911`, anti-tilt `13` / `+9.36` / `1.015`, Closing Range at `0.8` one trade / `+105.44`, and pyramiding `13` / `+462.45` / `2.118`. Those numbers are selection-biased synthetic smoke results and are superseded for investment interpretation by the real QQQ study above.

## Verification

```bash
PYTHONDONTWRITEBYTECODE=1 /tmp/martin-luk-test-venv/bin/python -m pytest \
  -p no:cacheprovider martin_luk_sorokafin_research/tests -q
```

Offline suite: **47 passed**. Tests cover the real-data parser with mocked responses, closed-bar filtering, CSV round trips, regime direction/no-lookahead, Closing Range grid variants, execution cost signs and double-count prevention, default-off baseline equivalence, anti-tilt, pyramiding and all previous research tests. The real QQQ comparison is a separate explicit run; unit tests make no network requests and place no orders.
