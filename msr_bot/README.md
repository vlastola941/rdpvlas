# MSNR Bot

Self-contained port of the supplied MSNRBot v1.9.6 methodology: cluster/SNR/OCL zones, FVG limit entries, QM/V-shape/inversion market confirmations, ADX hysteresis, and differentiated risk for nine pairs.

## Safety

- `USE_SANDBOX=True` is the default.
- Real trading requires both `USE_SANDBOX=False` and `ALLOW_LIVE_TRADING=True`.
- `BINGX_LEVERAGE` defaults to `5` and can be overridden in `~/.env`.
- Only MSNRBot-owned positions and order IDs are counted or cleaned up. Positions and orders belonging to other bots are not cancelled or counted.
- Hedge Mode sets leverage separately for `LONG` and `SHORT`; One-Way mode uses `BOTH`.
- Default risk by pair: DOGE 0.40%, BTC/BNB/LINK/HYPE 0.30%, ADA/AVAX/SOL 0.25%, ETH 0.20%.
- Default limits: two owned open/pending positions, three consecutive stop losses, and 3% daily loss.
- Partial TP is 50% at 1.5R; the remaining position moves to breakeven at 2.0R.

## Run

```bash
python -m msr_bot
```

Copy `.env.example` to `~/.env` and fill credentials only for an intended sandbox deployment. State, logs, and Telegram spool are local files. No profitability is guaranteed; research qualification is not approval for real-money deployment.

## Tests

```bash
pytest msr_bot/tests
```
