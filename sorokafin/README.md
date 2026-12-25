# Sorokafin Python research

Causal OHLC backtester for the Cross, Cube and Liquidity candle models. It supports M15/H1/H4 CSV data, public Yahoo downloads, fixed holdout evaluation and inner-train walk-forward parameter selection. H4 downloads are derived from closed H1 bars and are labeled as derived in the report.

## Install and test

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r sorokafin/requirements-dev.txt
pytest sorokafin/tests
```

## Run research

```bash
python -m sorokafin.cli run \
  --data-dir /tmp/sorokafin_data \
  --output docs/SOROKAFIN_MT5_REPORT.md \
  --timeframes H1 H4 \
  --folds 3
```

Use `--instruments EURUSD GBPUSD` and `--timeframes H1 H4` to limit a run. Place broker-certified CSV files named `SYMBOL_TIMEFRAME.csv` in the data directory to use them instead of Yahoo data. CSV columns must include `timestamp,open,high,low,close`; `volume` and `spread_ticks` are optional.

The engine uses closed-bar signals, next-bar execution, spread/commission/slippage costs, SL-first OHLC handling and 80/20 partial exits. Cross reversal uses a fourth-level limit retest; Liquidity uses an ATR impulse, prior fractal and reverse-structure confirmation.

Raw downloads stay outside the repository. XAUUSD and USTEC results use explicitly labeled futures proxies, not spot XAUUSD or the MT5 USTEC CFD. See the report for formal pattern rules, costs, walk-forward results and limitations. Research results do not guarantee profitability or approve live deployment.
