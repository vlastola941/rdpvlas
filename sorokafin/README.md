# Sorokafin Python research

Causal OHLC backtester for the Cross and Cube candle models. It supports M15/H1 CSV data, public Yahoo downloads, fixed holdout evaluation and inner-train walk-forward parameter selection.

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
  --folds 3
```

Use `--instruments EURUSD GBPUSD` and `--timeframes M15 H1` to limit a run. Place broker-certified CSV files named `SYMBOL_TIMEFRAME.csv` in the data directory to use them instead of Yahoo data. CSV columns must include `timestamp,open,high,low,close`; `volume` and `spread_ticks` are optional.

Raw downloads stay outside the repository. XAUUSD and USTEC results use explicitly labeled futures proxies, not spot XAUUSD or the MT5 USTEC CFD. See the report for formal pattern rules, costs, walk-forward results and limitations.
