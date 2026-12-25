# Sorokafin Models EA for MetaTrader 5

`Sorokafin_Models_EA.mq5` is a research Expert Advisor for H1 and H4 charts. It implements the three formalized candle models described in `docs/SOROKAFIN_MT5_REPORT.md`: Cross, Cube and Liquidity.

## Included controls

- Independent switches for Cross, Cube, Liquidity and the optional one-time Cross reversal.
- Cross entry, SL/TP levels and a body rectangle. The initial target is 3.75R; 80% exits there and the remaining 20% moves to breakeven.
- Cross reversal is a fourth-candle-level limit retest with a 2.5R target and 1R stop. It is never converted into a market order when the limit is invalid.
- Cube 1 and Cube 2 rectangles with target text. Cube stops are behind the breakout candle extreme; 80% exits at Cube 2 and the remainder moves to breakeven. ATR trailing is optional and off by default.
- Liquidity impulse/fractal levels, body or wick entry, SL and wave-height target lines plus a body rectangle. Liquidity also uses an 80/20 exit.
- Market or limit Cube entries; Cross and Liquidity use expiry-dated pending limit orders.
- Risk-per-trade lot sizing through `OrderCalcProfit`, volume-step normalization and broker min/max limits. Default risk is 1.0% of equity.
- Maximum spread, daily loss (2% default), total drawdown (5% default), maximum position and unique Magic Number guards.
- `SYMBOL_FILLING_MODE` selection for IOC, FOK or RETURN only.
- Partial exits use `PositionClosePartial` on hedging accounts and an opposing reducing order on netting accounts when broker volume rules permit them.

## Build and test

1. Copy the `.mq5` file into a MetaTrader 5 MQL5 Experts directory.
2. Open it in MetaEditor and compile with the terminal's x64 builder.
3. Test on H1 and H4 in Strategy Tester, then on a demo account.

A MetaEditor compiler is not available in the development sandbox. Static source checks are included, but they do not prove a 0-error/0-warning build. Compile locally before use.

## Risk and data limitations

The EA can submit real orders when attached to a live terminal. Sandbox/demo testing is strongly recommended. Calibrate spread, tick value, commission, slippage and contract specifications to the exact broker symbol. Public Yahoo proxy data used in the Python report are not certified MT5 data, and XAUUSD/USTEC results are explicitly proxy results. H4 research bars are derived from closed H1 bars.

No strategy profitability is guaranteed. Validate out-of-sample performance and risk behavior before real-money deployment.
