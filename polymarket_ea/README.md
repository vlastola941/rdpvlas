# Polymarket Macro MT5 EA

`Polymarket_Forex_EA.mq5` is version 3.30 of the Polymarket macro-signal Expert Advisor.

## Fixes in this version

- Parses the top-level market array and nested JSON values without splitting on every `"id"` occurrence.
- Handles escaped strings, whitespace, nested arrays/objects, and numeric prices supplied as JSON strings or numbers.
- Finds the actual `yes` outcome index instead of assuming its position.
- Parses ISO-8601 dates with explicit UTC epoch conversion, fractional seconds, `Z`, and numeric timezone offsets. Missing or invalid `endDate` values are rejected.
- Preserves market history when the API response is malformed.
- Validates symbol trade mode, volume step/min/max, filling mode, normalized SL/TP distances, and order retcodes. Any submitted order request receives a cooldown, including timeout or uncertain outcomes, to reduce duplicate-order risk.
- Adds UTC weekend handling, daily-loss and drawdown blocks, and cooldown/history cleanup.

## Build and use

1. Open the `.mq5` file in MetaEditor for MetaTrader 5 x64 and compile it.
2. Allow `https://gamma-api.polymarket.com` in terminal **Tools → Options → Expert Advisors**.
3. Test in Strategy Tester and on a demo account before using real funds.

The EA can submit market orders. `TRADE_RETCODE_PLACED` and `TRADE_RETCODE_DONE_PARTIAL` are treated as accepted requests, not proof of a fully filled position; check the terminal position after such a retcode.

## Strategy limitation

The macro-question-to-asset mapping and probability-jump thresholds are heuristics, not a validated predictive model. This change fixes implementation and execution safeguards; it does not establish or guarantee profitability. Validate the strategy with out-of-sample data, costs, slippage, and risk limits before real-money use.
