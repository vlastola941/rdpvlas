# MSNR Bot

Self-contained port of the supplied MSNRBot v1.9.6 methodology: cluster/SNR/OCL zones, FVG limit entries, QM/V-shape/inversion market confirmations, ADX hysteresis, and a research risk model for nine pairs.

## Safety

- `USE_SANDBOX=True` is the default.
- Real trading requires both `USE_SANDBOX=False` and `ALLOW_LIVE_TRADING=True`.
- `BINGX_LEVERAGE` defaults to `5` and can be overridden in `~/.env`.
- Only MSNRBot-owned positions and order IDs are counted or cleaned up. Positions and orders belonging to other bots are not cancelled or counted.
- Hedge Mode sets leverage separately for `LONG` and `SHORT`; One-Way mode uses `BOTH`.
- The full research risk map is preserved in `RESEARCH_RISK_BY_PAIR`; live `DEFAULT_RISK_BY_PAIR` and `self.symbols` are filtered to OOS-qualified coins only.
- The current OOS study qualified no coins, so the live universe and risk map are intentionally empty and entries are blocked.
- Default limits: two owned open/pending positions, three consecutive stop losses, and 3% daily loss.
- Partial TP is 50% at 1.5R; the remainder moves to breakeven immediately and is managed by ATR trailing (the 2.0R fallback remains).

## Run

```bash
python -m msr_bot
```

Copy `.env.example` to `~/.env` and fill credentials only for an intended sandbox deployment. State, logs, and Telegram spool are local files. No profitability is guaranteed; research qualification is not approval for real-money deployment.

## OOS audit

`docs/MSNR_AUDIT_REPORT.md` contains the 90-day BingX walk-forward results, costs, funding coverage, fold metrics, and exclusion reasons. Reproduce it with public cached data outside git:

```bash
python -m msr_bot.research --cache-dir /tmp/msnr_data --output docs/MSNR_AUDIT_REPORT.md --jobs 3
```

## Tests

```bash
pytest msr_bot/tests
```
