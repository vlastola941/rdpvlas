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

The default-off anti-tilt, Closing Range and pyramiding flags can be tested independently or in all eight combinations:

```bash
python -m martin_luk_sorokafin_research.compare \
  --synthetic-smoke --periods 600 --seed 4 --folds 1 --tweaks-only \
  --output /tmp/risk-entry-tweaks-full.json
```

Use `--folds 3` for walk-forward stability. See [the tweaks report](../docs/RISK_AND_ENTRY_TWEAKS_RESEARCH.md) for metric definitions, the full comparison table and the honest recommendation. Current offline suite: **37 passed**.

## Main API

- `indicators.py`: EMA 9/21/50, ATR, clustered spread and volume spike.
- `filters.py`: pullback reclaim, parabolic guard, Closing Range, UTAD fakeout, option levels and filter decisions.
- `models.py`: closed-bar Cube/Liquidity signal generation.
- `risk.py`: slow-scale/anti-tilt risk and stop-based position sizing.
- `pyramiding.py`: ATR/R triggers, addition sizing and weighted-entry calculation.
- `backtest.py`: next-bar execution, SL-first exits, partial/breakeven/trailing, pyramiding events and walk-forward folds.
- `compare.py`: reproducible ablation CLI.
- `config.py`: unified config imports for backtests and feature flags.

The companion EA is `mt5_ea/Sorokafin_MartinLuk_Hybrid_EA.mq5`. Its live trading and validation flags default to false; only `MQLInfoInteger(MQL_TESTER)` enables Strategy Tester simulation. MetaEditor compilation was not available in the research sandbox and must be performed before any tester or live use.
