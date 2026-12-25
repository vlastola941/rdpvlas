# Sorokafin Models EA for MetaTrader 5

`Sorokafin_Models_EA.mq5` is a research Expert Advisor for M15 and H1 charts. It implements the two formalized candle models described in `docs/SOROKAFIN_MT5_REPORT.md`.

## Included controls

- Independent switches for Cross, Cube and the optional one-time 1R reversal.
- Cross entry levels, SL/TP lines and a body rectangle.
- Cube 1 and Cube 2 rectangles with target text.
- Market or limit Cube entries; Cross uses expiry-dated pending limit orders.
- Risk-per-trade lot sizing through `OrderCalcProfit`, volume-step normalization and broker min/max limits.
- Maximum spread, daily loss, total drawdown, maximum position and unique Magic Number guards.
- `SYMBOL_FILLING_MODE` selection for IOC, FOK or RETURN.
- Cube 80/20 partial exit, breakeven and ATR trailing management on hedging accounts. On netting accounts the position is closed at Cube 2 because partial closing is not supported.

## Build and test

1. Copy the `.mq5` file into a MetaTrader 5 MQL5 Experts directory.
2. Open it in MetaEditor and compile with the terminal's x64 builder.
3. Test on M15 and H1 in Strategy Tester, then on a demo account.

A MetaEditor compiler is not available in the development sandbox. Static source checks are included, but they do not prove a 0-error/0-warning build. Compile locally before use.

## Risk and data limitations

The EA can submit real orders when attached to a live terminal. Sandbox/demo testing is strongly recommended. Calibrate spread, tick value, commission, slippage and contract specifications to the exact broker symbol. Public Yahoo proxy data used in the Python report are not certified MT5 data, and XAUUSD/USTEC results are explicitly proxy results.

No strategy profitability is guaranteed. Validate out-of-sample performance and risk behavior before real-money deployment.
