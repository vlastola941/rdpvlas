# Original BingX bot review

## Critical execution risks

- If leg B hedge fails after leg A fills, the original code does not create a tracked basket, leaving an unhedged leg.
- If either closing order fails, the original code still deletes the basket from state and logs it as closed.
- Failed or unfilled limit entries can be posted again on the next scan without a pending-order state or cooldown.
- State is restored from JSON without reconciling actual exchange positions after restart.
- `create_order` success is treated as a fill without verifying final order status.

## Strategy and data risks

- Correlation is not cointegration and can be spurious for trending prices.
- Log spread with a fixed ratio does not estimate a hedge ratio.
- The forming M15 candle can repaint signals.
- Funding, borrow, liquidation, contract multiplier and adverse-selection costs are not modeled.
- `expected_move_pct` is a heuristic, not expected PnL.
- Frequent OHLCV requests and repeated limit orders create rate-limit and execution risks.

## Security

The uploaded file contained plaintext API credentials. Do not commit it. Rotate the exposed keys and use environment variables or a secret manager. Telegram tokens should also be kept out of source and logs.
