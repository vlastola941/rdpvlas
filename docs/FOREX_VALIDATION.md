# Forex and gold validation

## Scope and merge base

This research branch was created from `vibe/martin-luk-research-a17126` after PR #12 was merged into that branch at merge commit `8d055800c56bb805daa4dcf455c548ee1926ba5e`.

The validation compares exactly four configurations on five Yahoo Finance daily instruments:

- `baseline`
- `regime` — SMA200 regime filter enabled.
- `closing_range_0.60+regime` — Closing Range `0.60` plus SMA200.
- `anti_tilt+closing_range_0.60+regime` — the same entry filters plus anti-tilt risk reduction.

All new strategy flags remain default-off in the configuration. Pyramiding is not enabled in this validation.

## Data and execution protocol

- **Source:** Yahoo Finance public chart API, `query2.finance.yahoo.com`, using the requested tickers `EURUSD=X`, `GBPUSD=X`, `USDJPY=X`, `USDCAD=X` and `GC=F`.
- **Snapshot:** downloaded on 2026-12-27; daily raw prices (`--raw-prices`). Yahoo can revise historical data, so a later rerun may differ.
- **Coverage:** the four FX tickers have 3,118 bars from 2015-01-01 through 2026-12-24. GC=F has 3,013 bars from 2015-01-02 through 2026-12-24.
- **Folds:** five contiguous evaluation folds per configuration, with prior bars available for indicators. No parameters are fitted on a training fold.
- **Costs:** `fee_bps=1`, `spread_bps=1`, `slippage_bps=2` per execution. These are research assumptions, not broker quotes.
- **Account:** initial equity 10,000 and the engine's default one-contract-unit sizing. No instrument-specific lot size, futures multiplier, roll adjustment or margin model was supplied.
- **Research only:** no real orders, credentials or live deployment were used.

The exact command shape used for each ticker was:

```bash
python -m martin_luk_sorokafin_research.compare \
  --ticker '<ticker>' --raw-prices --start 2015-01-01 --end 2026-12-27 \
  --interval 1d --folds 5 --validation-study \
  --fee-bps 1 --spread-bps 1 --slippage-bps 2 \
  --output /tmp/<ticker>-validation.json
```

`--validation-study` runs only the four configurations listed above. Each instrument produced 20 fold records; the complete run produced 100 fold records.

## Metric definitions

Net Profit is the sum of fold net PnL in the backtest account's USD units. Winrate, Profit Factor and Sharpe are pooled across all round trips. Max DD is the worst fold equity-curve drawdown. `P/N/Z` is the count of positive, negative and zero-PnL folds. Sharpe is not annualized.

**Important:** the default one-unit sizing makes FX net PnL very small and makes net PnL values unsuitable for cross-instrument economic comparison. PF, trade count and fold signs are more informative here, but filtered FX variants often have only 2–5 round trips. An infinite PF means that no losing round trip was observed; it is not a reliable performance estimate.

## Summary table

| Instrument | Variant | Trades | Net Profit | Winrate % | Profit Factor | Max DD % (worst fold) | Sharpe | P/N/Z folds |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| EURUSD=X | baseline | 15 | +3.51 | 53.33 | 1.393 | 0.05 | +0.411 | 3/1/1 |
| EURUSD=X | regime | 11 | +0.50 | 45.45 | 1.063 | 0.04 | -0.009 | 3/1/1 |
| EURUSD=X | closing_range_0.60+regime | 4 | +2.78 | 50.00 | 2.345 | 0.02 | +0.649 | 2/1/2 |
| EURUSD=X | anti_tilt+closing_range_0.60+regime | 4 | +2.78 | 50.00 | 2.345 | 0.02 | +0.649 | 2/1/2 |
| GBPUSD=X | baseline | 21 | -5.04 | 38.10 | 0.816 | 0.07 | -0.188 | 1/4/0 |
| GBPUSD=X | regime | 12 | +2.09 | 50.00 | 1.191 | 0.04 | +0.344 | 2/3/0 |
| GBPUSD=X | closing_range_0.60+regime | 2 | +1.17 | 50.00 | 2.332 | 0.01 | +0.430 | 1/1/3 |
| GBPUSD=X | anti_tilt+closing_range_0.60+regime | 2 | +1.17 | 50.00 | 2.332 | 0.01 | +0.430 | 1/1/3 |
| USDJPY=X | baseline | 26 | -62.38 | 46.15 | 0.951 | 3.78 | +0.046 | 2/3/0 |
| USDJPY=X | regime | 13 | -143.19 | 46.15 | 0.765 | 1.97 | -0.048 | 2/3/0 |
| USDJPY=X | closing_range_0.60+regime | 5 | -262.57 | 20.00 | 0.159 | 1.97 | -1.828 | 1/2/2 |
| USDJPY=X | anti_tilt+closing_range_0.60+regime | 5 | -262.57 | 20.00 | 0.159 | 1.97 | -1.828 | 1/2/2 |
| USDCAD=X | baseline | 13 | -0.21 | 38.46 | 0.986 | 0.06 | -0.049 | 2/2/1 |
| USDCAD=X | regime | 5 | -6.51 | 20.00 | 0.241 | 0.06 | -1.323 | 1/3/1 |
| USDCAD=X | closing_range_0.60+regime | 2 | -2.51 | 0.00 | 0.000 | 0.02 | -2.786 | 0/2/3 |
| USDCAD=X | anti_tilt+closing_range_0.60+regime | 2 | -2.51 | 0.00 | 0.000 | 0.02 | -2.786 | 0/2/3 |
| GC=F | baseline | 93 | +1416.72 | 44.09 | 1.265 | 5.72 | -0.046 | 4/1/0 |
| GC=F | regime | 65 | +1370.49 | 46.15 | 1.391 | 5.77 | +0.638 | 3/2/0 |
| GC=F | closing_range_0.60+regime | 56 | +1428.97 | 46.43 | 1.478 | 4.83 | +0.645 | 3/2/0 |
| GC=F | anti_tilt+closing_range_0.60+regime | 56 | +1285.78 | 46.43 | 1.437 | 4.35 | +0.645 | 3/2/0 |

## Fold stability and conclusion

- **EURUSD=X:** baseline is positive (`+3.51`, pooled PF `1.393`, `3/1/1` folds). The filtered variants are also positive but contain only four round trips and have two zero-PnL folds. This is a weak positive research result, not enough for production.
- **GBPUSD=X:** baseline is negative (`-5.04`, PF `0.816`, only `1/4` positive folds). Regime is positive (`+2.09`, PF `1.191`) but has three negative folds; the filtered variants have just two trades. GBPUSD is therefore not consistently profitable across variants or folds.
- **USDJPY=X:** all four variants are negative. Baseline net is `-62.38`; regime and the filtered variants are worse. There is no positive result to report for this pair in this run.
- **USDCAD=X:** all four variants are negative. The filtered variants have two losing trades, zero positive folds and PF `0.000`.
- **GC=F (gold, not a currency pair):** all variants have positive net PnL. `closing_range_0.60+regime` has the highest net (`+1428.97`) and pooled PF (`1.478`), but still has two negative folds. GC=F is a continuous futures series with roll gaps and no contract-roll or futures-spec adjustment, so this result cannot be transferred directly to a tradable gold position.

**Answer by currency pair under this exact research configuration:** EURUSD has positive net results, and GBPUSD is positive only with regime/filtered variants rather than baseline. USDJPY and USDCAD are negative in every tested variant. No currency pair is approved for production: the FX samples are small, filtered trade counts are very low, position sizing is generic, and fold results are not uniformly positive.

## Verification

```bash
PYTHONDONTWRITEBYTECODE=1 /tmp/martin-luk-test-venv/bin/python -m pytest \
  -p no:cacheprovider martin_luk_sorokafin_research/tests -q
```

Offline suite: **47 passed**. The five real-data CLI runs were executed separately with five folds and explicit costs; unit tests use mocked data and place no orders.
