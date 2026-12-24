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

## Limitations

- Single-pair backtest; portfolio `MAX_ACTIVE_BASKETS` is not modeled.
- Both legs are assumed to fill at next open; order-book queue, partial fills and adverse selection are not modeled.
- Funding defaults to zero and must be set explicitly for perps.
- Contract multipliers, liquidation and borrow costs are not modeled.
- No real-money deployment is recommended without out-of-sample evidence.

## Sources

- [Pairs trading based on cointegration](https://databento.com/docs/examples/algo-trading/pairs-trading)
- [The Market Maker’s Dilemma: fill probability vs post-fill returns](https://arxiv.org/html/2502.18625v2)
