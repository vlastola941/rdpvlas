# Sorokafin Models EA for MetaTrader 5

`Sorokafin_Models_EA.mq5` is the **v2.20 reference** research Expert Advisor for H1 and H4 charts. It implements the Cross, Cube and Liquidity candle models described in `docs/SOROKAFIN_MT5_REPORT.md`.

## Reference defaults

- Cross and Cube are disabled by default; Liquidity is enabled for the XAUUSD H1 reference configuration.
- `InpLiquidityUseWick=false` (body entry), `InpLiquidityRewardMultiple=1.5`, `InpPartialCloseRatio=0.60`, and `InpLiquidityTrailATR=1.5`.
- Pending-order session filter is **07:00–21:00 server time**; EMA trend period is **100**.
- Total drawdown uses the fixed peak of `ACCOUNT_BALANCE`, with `InpMaxDrawdownPct=20.0` by default; daily loss remains based on daily equity.
- The rejected v2.30 `InpLiquidityMinRR` and `InpPartialBeBufferATR` changes are not part of this source.

## Models and controls

- Independent switches for Cross, Cube, Liquidity and the optional one-time Cross reversal.
- Cross entry, SL/TP levels and a body rectangle. The initial target is 3.75R; `InpPartialCloseRatio` controls the partial exit and the remainder moves to breakeven.
- Cross reversal is a fourth-candle-level limit retest with a 2.5R target and 1R stop. It is never converted into a market order when the limit is invalid.
- Cube 1 and Cube 2 rectangles with target text. Cube stops are behind the breakout candle extreme; the partial exit and optional ATR trailing are configurable.
- Liquidity impulse/fractal levels, body or wick entry, SL and wave-height target lines plus a body rectangle. `InpLiquidityRewardMultiple` scales the first target.
- Market or limit Cube entries; Cross and Liquidity use expiry-dated pending limit orders.
- Optional server-time session filtering for new pending orders and an optional EMA trend filter (`InpTrendEmaPeriod=100`; set to 0 to disable).
- Risk-per-trade lot sizing through `OrderCalcProfit`, volume-step normalization and broker min/max limits. Default risk is 1.0% of equity **per EA instance**, not a shared portfolio risk limit.
- Maximum spread, daily equity loss, total drawdown, maximum position and unique Magic Number guards.
- `SYMBOL_FILLING_MODE` selection for IOC, FOK or RETURN, with `ORDER_FILLING_RETURN` as the fallback.
- Partial exits use `PositionClosePartial` on hedging accounts and an opposing reducing order on netting accounts when broker volume rules permit them.
- Event logging to `Sorokafin_EA_Trades.csv` and numeric risk-state persistence through `GlobalVariableSet`/`GlobalVariableGet`.
- Visual objects are trimmed to the latest `InpMaxVisualObjects` Sorokafin objects (10 by default).

## Ready presets

The `mt5_ea/presets/` directory contains UTF-8 MT5 input presets with unique Magic Numbers:

- `XAUUSD_H1_Liquidity.set` — magic `20269925`.
- `GBPUSD_H4_CubeLimit.set` — magic `20269923`.
- `EURUSD_H4_CubeLimit.set` — magic `20269924`.

The Cube presets explicitly enable Cube Limit and set `InpCubeTrailATR=1.5`; the XAUUSD preset enables Liquidity with body entry. Load a preset in the MT5 Inputs tab and verify all values, especially the broker symbol, timeframe, session timezone and spread units.

The supplied two-year MT5 results and their limitations are recorded in [docs/MT5_TICK_BACKTEST_REPORT.md](../docs/MT5_TICK_BACKTEST_REPORT.md). The portfolio total in that report is an arithmetic sum of supplied individual runs, not a jointly verified portfolio backtest.

## Build and test

1. Copy the `.mq5` file into a MetaTrader 5 MQL5 Experts directory.
2. Open it in MetaEditor and compile with the terminal's x64 builder.
3. Test each preset on H1/H4 in Strategy Tester, then on a demo account.

A MetaEditor compiler is not available in the development sandbox. Static source checks are included, but they do not prove a 0-error/0-warning build. Compile locally before use.

## Risk and data limitations

The EA can submit real orders when attached to a live terminal. Sandbox/demo testing is strongly recommended. Calibrate spread, tick value, commission, slippage, swaps and contract specifications to the exact broker symbol. Public Yahoo proxy data used in the Python report are not certified MT5 data, and XAUUSD/USTEC results are explicitly proxy results. H4 research bars are derived from closed H1 bars.

The supplied MT5 tester results motivate the reference configuration but are not a guarantee of future performance. Validate combined portfolio behavior, out-of-sample performance, session behavior, swaps and risk controls before real-money deployment.
