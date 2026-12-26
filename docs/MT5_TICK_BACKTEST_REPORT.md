# MT5 tick backtest report — Sorokafin Models EA

> **Data status:** the results in this document are transcribed from the reports and figures supplied with the task. They were not rerun in the development sandbox. They are research records, not a guarantee of future performance or approval for real-money deployment.

## Test conditions

- Terminal: MetaQuotes-Demo, MetaTrader 5.
- Period: **2024.11.03–2026.12.18** (two years).
- Modeling quality: **99%**; real tick data as reported.
- Initial deposit: **$10,000**.
- Risk setting in the supplied runs: **InpRiskPercent = 1.0% per trade**.
- Reported tick counts: XAUUSD **145.8M**, GBPUSD **67.1M**, EURUSD **53.4M**.
- The EA source in this branch is restored to the **v2.20 reference logic**. The v2.30 MinRR and partial-buffer changes were rejected and removed.

## Complete results table

| Instrument / run | Model and important settings | Trades | Win rate | Net PnL | PnL before swaps | Profit Factor | Sharpe | Max balance DD | Average win / loss |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| XAUUSD H1 — v2.10 | Liquidity; UseWick=true; Reward=1.0; Partial=0.80; TrailATR=1.5; MaxDD=15% | 257 | 66.54% | +$99.71 | +$153.21 | 1.01 | — | — | +$43.49 / -$85.32 |
| XAUUSD H1 — v2.20, wick entry | UseWick=true; Reward=1.5; Partial=0.60; EMA=100; Session 07–21 | 133 | — | +$159.52 | +$210.98 | — | — | 7.72% | — |
| **XAUUSD H1 — reference** | **UseWick=false; Reward=1.5; Partial=0.60; TrailATR=1.5; EMA=100; Session 07–21; OrderExpiry=240** | **108** | **59.26% (64/44)** | **+$939.05** | **+$985.60** | **1.23** | **2.04** | **6.93% ($801.78)** | **+$79.62 / -$94.47** |
| XAUUSD H1 — v2.30, rejected | MinRR=1.25; Session 08–19 | 62 | — | **-$736.22** | — | 0.72 | — | — | — |
| GBPUSD H4 — erroneous run | Liquidity model with H1 logic applied to H4 | 30 | — | -$1,012.42 | — | 0.40 | — | — | — |
| **GBPUSD H4 — reference** | **Cube Limit; Cross=false; Cube=true; Liquidity=false; CubeUseLimit=true; CubeReward=1.75; CubeStopBuffer=0.5; CubeTrailATR=1.5; Partial=0.60; EMA=100; Session 07–21; MaxDD=20%** | **59** | **57.63% (34/25)** | **+$845.98** | **+$881.47** | **1.32** | **1.06** | **4.79% ($519.92)** | **+$101.98 / -$104.85** |
| EURUSD H4 — erroneous run | Cross enabled | 3 | — | +$119.04 | — | — | — | — | Statistically insignificant |
| **EURUSD H4 — reference** | **Cube Limit; Cross=false; Cube=true; Liquidity=false; CubeUseLimit=true; CubeReward=1.75; CubeStopBuffer=0.5; CubeTrailATR=1.5; Partial=0.60; EMA=100; Session 07–21; MaxDD=20%** | **73** | **52.05% (38/35)** | **+$704.41** | **+$740.59** | **1.19** | **0.87** | **14.29% ($1,587.89)** | **+$114.58 / -$104.28** |

### Additional supplied details

- **XAUUSD reference:** balance peak **$11,570.14** (**+15.7%**); maximum winning trade **+$281.78**; 108 trades comprise 64 winners and 44 losers.
- **XAUUSD v2.30 rejection:** the supplied diagnostic says the MinRR/session change removed 46 trades with a 78% win rate and turned the result negative. This run is retained here only to document why v2.30 was not kept.
- **GBPUSD reference:** maximum winning trade **+$255.46**; 59 trades comprise 34 winners and 25 losers.
- **EURUSD reference:** maximum winning trade **+$290.25**; 73 trades comprise 38 winners and 35 losers.
- A dash means that the metric was not supplied; no value has been inferred.

## Portfolio summary

The supplied three-instrument summary is:

- **Combined net PnL: +$2,489.44**, or **+24.89%** on the initial $10,000 deposit.
- **240 trades** and average Profit Factor **approximately 1.24**.
- Risk setting: **1.0% per trade**, not a verified 1% portfolio-level risk cap.

**Important:** +$2,489.44 is the arithmetic sum of the three supplied individual net results (`939.05 + 845.98 + 704.41`). It is not, by itself, evidence of a jointly simulated portfolio backtest with shared equity, correlated drawdowns, margin constraints, or account-level risk limits. A combined portfolio test is still required before drawing portfolio-level conclusions.

## MT5 presets

The following UTF-8 `.set` files use MT5's plain `InputName=value` format and contain the complete input set:

| File | Model / timeframe | Magic Number |
|---|---|---:|
| `mt5_ea/presets/XAUUSD_H1_Liquidity.set` | XAUUSD H1, Liquidity | `20269925` |
| `mt5_ea/presets/GBPUSD_H4_CubeLimit.set` | GBPUSD H4, Cube Limit | `20269923` |
| `mt5_ea/presets/EURUSD_H4_CubeLimit.set` | EURUSD H4, Cube Limit | `20269924` |

The presets use session **07:00–21:00**, EMA period **100**, partial close ratio **0.60**, spread limit **60 points**, order expiry **240 minutes**, and MaxDD **20%**. The Cube presets explicitly set `InpCubeUseLimit=true` and `InpCubeTrailATR=1.5`; the XAUUSD preset explicitly sets `InpLiquidityUseWick=false`. Numeric timeframe values are `16385` for H1 and `16386` for H4. The rejected v2.30 `InpLiquidityMinRR` and `InpPartialBeBufferATR` inputs are not present.

## Verification and use limitations

1. Compile the exact `.mq5` source in MetaEditor and confirm the build result locally; the sandbox has no MetaEditor/Wine compiler.
2. Load each preset in the MT5 Inputs tab and verify every value, especially symbol, timeframe, magic number, session timezone, and broker spread units.
3. Repeat the combined portfolio backtest with the exact preset files and actual broker costs, swaps, slippage, order filling, and account margin mode.
4. Forward-test on demo and verify restart recovery, pending-order handling, partial exits, trailing, and CSV logging before considering any live deployment.
5. No real-money deployment is approved by this document. Past supplied backtest results do not guarantee future profits.
