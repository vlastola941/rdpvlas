# BingX limit-arb research

**Security:** the uploaded original contained hardcoded BingX API credentials. They were not committed or used. Revoke/rotate them and keep credentials only in environment variables.

**Trading:** research modules use public market data and do not place orders. The optional live module can send exchange orders only after explicit configuration; sandbox mode remains the default and still sends sandbox orders.

## What changed

- Engle–Granger cointegration test instead of correlation alone.
- Log-log OLS hedge ratio and frozen train/holdout model.
- Closed-bar signals and next-open execution in `validation.py` to reduce lookahead.
- Taker fee, slippage and optional funding-cost assumptions.
- Daily loss and drawdown locks.
- No execution of one leg without the other.

## Original bot review

See [docs/ORIGINAL_REVIEW.md](docs/ORIGINAL_REVIEW.md).

## Usage

```bash
cd bingx_arb
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Backtest:

```bash
python -m pairsbot backtest --csv-a data/eth_usdt_15m.csv --csv-b data/btc_usdt_15m.csv --pair-name BTC_ETH
```

Current signal from CSV, without orders:

```bash
python -m pairsbot signal --csv-a data/eth_usdt_15m.csv --csv-b data/btc_usdt_15m.csv --pair-name BTC_ETH
```

CSV format for each leg: `timestamp,close` or `time,close`.

## Pair selection and walk-forward validation

`python -m pairsbot.pair_selection` (or `python -m pairsbot pair-select`) screens liquid USDT-M perpetuals by sector using only screen-window liquidity, correlation and Engle–Granger filters. It then runs continuous walk-forward validation with closed-bar signals, next-open execution, taker fees, slippage and signed historical funding cash flows.

The generated [pair selection report](docs/PAIR_SELECTION_REPORT.md) covers 60 days of M15 data. No candidate had a positive out-of-sample result after costs, so `DEFAULT_PORTFOLIO` is intentionally empty. Do not repopulate it without a new validated report.

```bash
python -m pairsbot.pair_selection \
  --data-dir /tmp/bingx_pair_cache \
  --days 60 \
  --max-coins 56 \
  --top-pairs 20 \
  --end 2026-12-25T01:00:00Z \
  --report docs/PAIR_SELECTION_REPORT.md
```

Raw OHLCV/funding caches belong outside the repository. The report contains aggregate results only.

## Higher-timeframe comparative study

`python -m pairsbot.comparative_study` runs a 120-day, end-exclusive H1/H4 Kalman + Maker/taker-fallback study and H4/D1 Donchian/ATR trend study on the same OOS boundary. It preserves the strict cointegration, correlation, entry-z and cost-coverage filters; screen-rejected pairs receive diagnostics only and cannot be selected.

```bash
python -m pairsbot.comparative_study \
  --data-dir /tmp/bingx_pair_cache \
  --days 120 \
  --end-exclusive 2026-12-25T00:00:00Z \
  --max-coins 28 \
  --top-pairs 20 \
  --trend-coins 20 \
  --report docs/PAIR_SELECTION_REPORT.md
```

The completed run evaluated 50 pair-timeframe diagnostics and 44 asset-timeframe trend tests. No pair or directional module met the positive-OOS, per-fold, funding and drawdown criteria, so `DEFAULT_PORTFOLIO` remains empty and no trend module was connected. See the appended comparison in [PAIR_SELECTION_REPORT.md](docs/PAIR_SELECTION_REPORT.md).

## Live module

`live.py` contains `AdaptiveMultiArbBot`; `DEFAULT_PORTFOLIO` is empty until pairs pass the report's out-of-sample criteria. `LiveArbBot` remains as a single-pair compatibility wrapper. Maximum two active baskets and adaptive z-score entries remain unchanged.

Credentials are read from `~/.env` by default; `BINGX_ENV_FILE` can override the path. Never commit the `.env` file. With the empty default portfolio, the live CLI exits without connecting to the exchange; supply newly validated configs programmatically before running it.

```bash
cp bingx_arb/.env.example ~/.env
# Edit ~/.env with your keys
python -m pairsbot.live --once
python -m pairsbot.live
```

- `USE_SANDBOX=True` is the default for demo VST; sandbox still sends exchange orders.
- Real trading additionally requires `ALLOW_LIVE_TRADING=True`.
- State is stored outside the repository in `~/.bingx_adaptive_multi_state.json`.
- A basket is created before leg A. Any order failure, partial hedge or position mismatch triggers `EMERGENCY` and flatten of both legs.
- `CLOSING` and `EMERGENCY` baskets are reconciled on every scan, not only at startup.
- Realized PnL, fees and optional funding are registered in `RiskManager`; daily loss and drawdown locks now receive PnL.
- Balance uses the correct sandbox/real currency and distinguishes total equity from free balance.
- Notifications are cross-platform; Telegram is disabled unless `ENABLE_TELEGRAM=True`.
- A basket is removed only after both exchange positions are confirmed flat. Invalid state blocks new entries.
- Live entries use market orders for both legs; limit-order queue/adverse-selection modeling remains a separate research task.

## Limitations

- The original `backtest.py` is a single-pair research implementation; `validation.py` provides continuous walk-forward validation and next-open execution.
- Adaptive z-score entries and multi-pair live logic still require separate forward validation.
- The M15 `validation.py` research assumes next-open fills. The H1/H4 `limit_execution.py` model references limit prices to the signal-bar close, requires both next-bar limit legs for Maker pricing, and uses execution-bar-close taker fallback/flattening otherwise; order-book queue and adverse selection remain unmodeled.
- Live funding defaults to zero and must be set explicitly for perps; walk-forward research uses historical funding events instead.
- Contract multipliers, liquidation and borrow costs are not modeled.
- No real-money deployment is recommended without out-of-sample evidence.

## Sources

- [Pairs trading based on cointegration](https://databento.com/docs/examples/algo-trading/pairs-trading)
- [The Market Maker’s Dilemma: fill probability vs post-fill returns](https://arxiv.org/html/2502.18625v2)
