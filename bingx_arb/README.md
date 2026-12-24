# BingX limit-arb research

**Security:** the uploaded original contained hardcoded BingX API credentials. They were not committed or used. Revoke/rotate them and keep credentials only in environment variables.

**Trading:** this is a CSV research and signal tool. It does not connect to BingX, send Telegram messages or place real orders.

## What changed

- Engle–Granger cointegration test instead of correlation alone.
- Log-log OLS hedge ratio and frozen train/holdout model.
- Closed bars and next-open entries/exits to reduce lookahead.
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

## Live module

`live.py` contains `AdaptiveMultiArbBot` with a five-pair `DEFAULT_PORTFOLIO`, maximum two active baskets and adaptive z-score entries. `LiveArbBot` remains as a single-pair compatibility wrapper.

Credentials are read from `~/.env` by default; `BINGX_ENV_FILE` can override the path. Never commit the `.env` file.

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

- Single-pair backtest; portfolio `MAX_ACTIVE_BASKETS` is not modeled in research backtest.
- Adaptive z-score entries and multi-pair live logic require separate walk-forward validation.
- Both legs are assumed to fill at next open; order-book queue, partial fills and adverse selection are not modeled.
- Funding defaults to zero and must be set explicitly for perps.
- Contract multipliers, liquidation and borrow costs are not modeled.
- No real-money deployment is recommended without out-of-sample evidence.

## Sources

- [Pairs trading based on cointegration](https://databento.com/docs/examples/algo-trading/pairs-trading)
- [The Market Maker’s Dilemma: fill probability vs post-fill returns](https://arxiv.org/html/2502.18625v2)
