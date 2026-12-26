# Sorokafin Models EA for MetaTrader 5

`Sorokafin_Models_EA.mq5` is version 2.30, a research Expert Advisor for H1 and H4 charts. It implements the three formalized candle models described in `docs/SOROKAFIN_MT5_REPORT.md`: Cross, Cube and Liquidity.

## Included controls

- Independent switches for Cross, Cube, Liquidity and the optional one-time Cross reversal.
- Cross entry, SL/TP levels and a body rectangle. The initial target is 3.75R; `InpPartialCloseRatio` (60% default) exits there and the remainder moves to breakeven.
- Cross reversal is a fourth-candle-level limit retest with a 2.5R target and 1R stop. It is never converted into a market order when the limit is invalid.
- Cube 1 and Cube 2 rectangles with target text. Cube stops are behind the breakout candle extreme; the configurable partial exit is 60% by default and the remainder moves to breakeven. ATR trailing is optional and off by default.
- Liquidity impulse/fractal levels, body entry by default (`InpLiquidityUseWick=false`), SL and wave-height target lines plus a body rectangle. `InpLiquidityRewardMultiple` (1.5 default) scales the first target, `InpPartialCloseRatio` controls the partial exit, and `InpLiquidityMinRR=1.25` rejects weak reward/risk setups. The impulse threshold remains 1.5 ATR by default.
- After the Liquidity TP1 partial exit, the remainder uses `InpPartialBeBufferATR=0.25` below/above entry instead of an immediate breakeven stop. `TrailOne` arms breakeven trailing only after a further 0.5 ATR favorable move from the TP1 execution price, then trails with system `iATR`; `InpLiquidityTrailATR` defaults to 1.5 and `InpTrailThrottleSec` limits modifications to 2.5 seconds by default. Cube trailing remains optional.
- Market or limit Cube entries; Cross and Liquidity use expiry-dated pending limit orders.
- Optional server-time session filtering for new pending orders (`InpUseSessionFilter=true`, 08:00–19:00 default) and an optional EMA trend filter (`InpTrendEmaPeriod=100`; set to 0 to disable).
- Risk-per-trade lot sizing through `OrderCalcProfit`, volume-step normalization and broker min/max limits. Default risk is 1.0% of equity.
- Maximum spread, daily equity loss (2% default), total drawdown (10% default), maximum position and unique Magic Number guards. Total drawdown is measured from the fixed peak of `ACCOUNT_BALANCE`; daily loss uses daily equity.
- `SYMBOL_FILLING_MODE` selection for IOC, FOK or RETURN only.
- Partial exits use `PositionClosePartial` on hedging accounts and an opposing reducing order on netting accounts when broker volume rules permit them.
- Event logging to `Sorokafin_EA_Trades.csv` and numeric risk-state persistence through `GlobalVariableSet`/`GlobalVariableGet`.
- Visual objects are trimmed to the latest `InpMaxVisualObjects` Sorokafin objects (10 by default).

## Build and test

1. Copy the `.mq5` file into a MetaTrader 5 MQL5 Experts directory.
2. Open it in MetaEditor and compile with the terminal's x64 builder.
3. Test on H1 and H4 in Strategy Tester, then on a demo account.

A MetaEditor compiler is not available in the development sandbox. Static source checks are included, but they do not prove a 0-error/0-warning build. Compile locally before use.

## Risk and data limitations

The EA can submit real orders when attached to a live terminal. Sandbox/demo testing is strongly recommended. Calibrate spread, tick value, commission, slippage, swaps and contract specifications to the exact broker symbol. Public Yahoo proxy data used in the Python report are not certified MT5 data, and XAUUSD/USTEC results are explicitly proxy results. H4 research bars are derived from closed H1 bars.

The supplied two-year tester results motivate these changes but are not a guarantee of future performance. Validate out-of-sample performance, session behavior, swaps and risk behavior before real-money deployment.
