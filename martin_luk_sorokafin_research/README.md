# Martin Luk × Sorokafin research

Self-contained, deterministic research package for Cube and Liquidity signals with optional Martin Luk filters. It is not a live trading system and does not guarantee profitability.

## Install and test

From the repository root:

```bash
python -m pip install -r martin_luk_sorokafin_research/requirements.txt -r martin_luk_sorokafin_research/requirements-dev.txt
PYTHONDONTWRITEBYTECODE=1 pytest -p no:cacheprovider martin_luk_sorokafin_research/tests -q
```

Tests use synthetic fixtures only and make no network requests or real orders.

## Compare models and ablations

Input CSV needs `timestamp` (or `time`/`date`/`datetime`), `open`, `high`, `low`, `close`, and optionally `volume`/`tick_volume`:

```bash
python -m martin_luk_sorokafin_research.compare \
  --input /path/to/closed_bars.csv \
  --output /tmp/martin_luk_ablation.json \
  --folds 3 --symbol EURUSD
```

A deterministic synthetic smoke run, explicitly not market research:

```bash
python -m martin_luk_sorokafin_research.compare \
  --synthetic-smoke --periods 600 --seed 0 --folds 3 \
  --output /tmp/martin_luk_synthetic.json
```

The comparison includes clean Cube, clean Liquidity, clean Combined, each filter separately, `all_core`, and `all_filters`. Option-level variants fail closed when fresh levels are not supplied. See [the analytical report](../docs/MARTIN_LUK_SOROKAFIN_RESEARCH.md) for formulas, synthetic results, limitations, and MT5 installation/safety notes.

## Risk and entry tweaks

The default-off anti-tilt, Closing Range, pyramiding and SMA regime flags can be tested independently. The original eight-combination synthetic smoke command remains available:

```bash
python -m martin_luk_sorokafin_research.compare \
  --synthetic-smoke --periods 600 --seed 4 --folds 1 --tweaks-only \
  --output /tmp/risk-entry-tweaks-full.json
```

For real historical data, `compare` can download a Yahoo Finance ticker or read a fixed OHLCV CSV. Costs are configured per execution with `--fee-bps`, `--spread-bps` and `--slippage-bps`:

```bash
python -m martin_luk_sorokafin_research.compare \
  --ticker QQQ --interval 1d --start 2015-01-01 --end 2026-12-27 \
  --cache /tmp/QQQ_1d.csv --folds 5 --real-study \
  --fee-bps 1 --spread-bps 1 --slippage-bps 2 \
  --output /tmp/qqq-real-study.json
```

`--real-study` runs the `0.60`, `0.65` and `0.70` Closing Range grid with and without `use_regime_filter` (SMA200 by default; set `--regime-period 30` with weekly data for a 30-week MA). `--raw-prices` disables Yahoo adjclose adjustment. The exact fixed QQQ cache and its source/hash are in `data/QQQ_1d.csv` and `data/QQQ_1d.meta.json`; use `--input martin_luk_sorokafin_research/data/QQQ_1d.csv` from the repository root for an offline reproduction. See [the tweaks report](../docs/RISK_AND_ENTRY_TWEAKS_RESEARCH.md) for the real-data tables, fold stability and the no-production-approval verdict. Current offline suite: **47 passed**.

For the four-variant Forex/gold validation, use `--validation-study` with `--folds 5` and the desired Yahoo ticker. The summary and limitations are in [the Forex validation report](../docs/FOREX_VALIDATION.md).

## Main API

- `indicators.py`: EMA 9/21/50, ATR, clustered spread and volume spike.
- `filters.py`: pullback reclaim, parabolic guard, Closing Range, SMA regime filter, UTAD fakeout, option levels and filter decisions.
- `market_data.py`: Yahoo chart OHLCV download, adjusted/raw parsing, closed-bar filtering and CSV cache I/O.
- `models.py`: closed-bar Cube/Liquidity signal generation.
- `risk.py`: slow-scale/anti-tilt risk and stop-based position sizing.
- `pyramiding.py`: ATR/R triggers, addition sizing and weighted-entry calculation.
- `backtest.py`: next-bar execution, SL-first exits, partial/breakeven/trailing, pyramiding events and walk-forward folds.
- `compare.py`: reproducible ablation CLI.
- `config.py`: unified config imports for backtests and feature flags.

The companion EA is `mt5_ea/Sorokafin_MartinLuk_Hybrid_EA.mq5`. Its live trading and validation flags default to false; only `MQLInfoInteger(MQL_TESTER)` enables Strategy Tester simulation. MetaEditor compilation was not available in the research sandbox and must be performed before any tester or live use.
