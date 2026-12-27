# Martin Luk ideas over Sorokafin Cube and Liquidity

## Status and scope

This is an offline research module, not a production trading system. It covers the requested Forex/gold/crypto instrument families: EURUSD, GBPUSD, USDCAD, XAUUSD, BTC, ETH, LINK, XRP and NEAR. No real market dataset was supplied or downloaded for this report, no real orders were placed, and no live deployment is approved.

The Python implementation is in `martin_luk_sorokafin_research/`. The companion research EA is `mt5_ea/Sorokafin_MartinLuk_Hybrid_EA.mq5`.

## Formalized ideas

### 1. Clustered EMAs

For each closed bar, calculate EMA 9, EMA 21 and EMA 50 and ATR. The spread is:

```text
spread = max(EMA9, EMA21, EMA50) - min(EMA9, EMA21, EMA50)
clustered = spread <= InpMaxEmaSpreadATR * ATR
```

The default research threshold is 1.0 ATR; 0.8–1.2 ATR can be tested as a separate parameter sweep on real data. A LONG signal also requires the closed price to be above EMA 9; a SHORT signal requires it below EMA 9. Compression on the current or immediately preceding closed bar is allowed, but the directional exit is still required. This is intended to reject late entries into an already extended trend.

### 2. Pullback / Undercut & Reclaim

For Cube and Liquidity signals, the prior closed bar must touch/probe the EMA 9–EMA 21 zone. The signal bar must then reclaim EMA 9 in the trade direction: close above EMA 9 for LONG and below EMA 9 for SHORT. Only information through the signal bar is used; execution occurs on the next bar.

### 3. Parabolic Extension / Fakeout Guard

The signed extension is:

```text
extension_ATR = (close - EMA50) / ATR
```

When `abs(extension_ATR) > InpParabolicATR` (default 4.0), an entry in the same direction as the extension is blocked. An opposite-direction entry is allowed only with a reversal confirmation: a close back through EMA 9/EMA 21 and a break of the local impulse extreme. The optional UTAD path additionally requires a prior parabolic leg, a retracement to EMA 21/EMA 50, a failed bounce extremum and a close back through EMA 9/EMA 21.

### 4. Size up slower than your account

Risk for the next trade is reduced when either condition holds:

```text
consecutive_wins >= InpRiskWinStreak
OR equity > reference_equity * (1 + InpEquityGrowthThresholdPct / 100)
```

Defaults are a 1.0% base risk, 0.5% reduced risk, three consecutive winners and 5% equity growth. A losing round trip resets the win streak. Position size remains stop-distance based; the filter does not increase size after losses.

### Additional gold/silver clarifications

- **Volume confirmation:** on the peak candle before the EMA 9 break, `TickVolume >= 1.8 * SMA(Volume, 20)`. The SMA is trailing and includes only the peak candle and earlier candles. The Python input aliases are `tick_volume`, `volume` and `real_volume`; MQL5 uses `iVolume` as tick volume.
- **UTAD / repeated short:** after a parabolic leg and a retracement to EMA 21/EMA 50, a false break of the bounce high followed by a close back below EMA 9/EMA 21 is required. The inverse pattern is implemented for LONG as well.

### Optional CME option levels

`InpUseOptionLevels=false` by default. When enabled, the EA requires a fresh matching row in `MQL5/Files/cme_levels.csv`, a prior touch of `call_wall` for SHORT or `put_wall` for LONG, and a close back through that wall. If `max_pain` is present, the reward to it must be at least `InpOptionMinRewardR` (default 1.5R). Missing, malformed, future, stale or symbol-mismatched data fails closed; there are no hardcoded fallback walls.

## Backtest and ablation protocol

- Signals use closed bars only and execute at the next bar's open. Future bars are never used to approve a signal.
- The engine supports clean Cube, clean Liquidity and clean Combined baselines, each individual filter, `all_core` (the four requested ideas), and `all_filters` (including volume, UTAD and option levels).
- Walk-forward evaluation uses contiguous folds. Each fold is reported separately and pooled; there is no parameter fitting inside a fold.
- Exits use SL-first handling when stop and target are both touched in one bar. The engine supports 60%/80% partial selection, breakeven after partial and ATR trailing.
- Fees, slippage, contract size, volume steps, daily loss and drawdown limits are configurable. The synthetic smoke run uses zero costs and one contract unit so that its output is only a software smoke test.
- Real evaluation must be repeated separately for every instrument and timeframe with sufficient OOS trades. Profit factor, max drawdown, trade count and fold stability must all be inspected; a high PF from one or two trades is not evidence.

## Synthetic smoke ablation — not market evidence

Command actually run:

```bash
python -m martin_luk_sorokafin_research.compare \
  --synthetic-smoke --periods 600 --seed 0 --folds 3 \
  --output /tmp/martin_luk_synthetic.json
```

The generator is a seeded random walk with synthetic OHLCV. It is included only to test the comparison pipeline. Deltas below are versus `clean_combined`; `n/a` means the variant had no comparable trades.

| Variant | Trades | Profit Factor | Max DD % | Δ PF | Δ Max DD % |
|---|---:|---:|---:|---:|---:|
| clean_cube | 9 | 2.053 | 1.000 | -0.000 | -0.332 |
| clean_liquidity | 2 | 0.000 | 1.000 | -2.053 | -0.332 |
| clean_combined | 10 | 2.053 | 1.332 | 0.000 | 0.000 |
| clustered_ema | 8 | 1.855 | 1.000 | -0.198 | -0.332 |
| ema_pullback | 7 | 1.277 | 1.332 | -0.776 | 0.000 |
| parabolic_guard | 10 | 2.053 | 1.332 | 0.000 | 0.000 |
| slow_scale_risk | 10 | 2.053 | 1.332 | 0.000 | 0.000 |
| volume_confirmation | 0 | 0.000 | 0.000 | n/a | n/a |
| utad_fakeout | 0 | 0.000 | 0.000 | n/a | n/a |
| option_levels | 0 | 0.000 | 0.000 | n/a | n/a |
| all_core | 6 | ∞ | 1.000 | ∞ | -0.332 |
| all_filters | 0 | 0.000 | 0.000 | n/a | n/a |

The infinite PF in `all_core` means there were no losing round trips in this tiny synthetic sample; it is not a meaningful performance claim. `option_levels` and `all_filters` had no fresh option-level input and correctly produced no trades.

## Honest conclusions

- **Real Forex/gold/crypto improvement is not established.** No real-market backtest was run for this report, so it would be incorrect to claim that any Martin Luk filter improves live Profit Factor or reduces live Max Drawdown.
- In the synthetic smoke sample, Clustered EMA and EMA Pullback reduced PF; Parabolic Guard and Slow Scale Risk had no aggregate effect. `all_core` reduced synthetic Max DD but also produced an infinite-PF small-sample artifact. These observations do not transfer to real markets.
- Volume, UTAD and option-level variants produced zero trades in the smoke run. Zero trades is a fail-closed result, not evidence that a filter works or fails economically.
- A real-data study must report per-instrument fold results, pooled PF, max DD, trade count and parameter sensitivity. Only after that study can a filter be called beneficial.

## MT5 research EA

Install `mt5_ea/Sorokafin_MartinLuk_Hybrid_EA.mq5` in `MQL5/Experts/` and compile it in MetaEditor.

Safety defaults:

- `InpEnableTrading=false` and `InpValidationApproved=false` block live entries.
- `MQLInfoInteger(MQL_TESTER)` permits Strategy Tester simulation only; it is not a live-trading approval.
- Live use requires both `InpEnableTrading=true` and `InpValidationApproved=true`, plus the repository's separate validation/approval process.
- `InpUseClusteredEma`, `InpUseEmaPullback`, `InpUseParabolicGuard` and `InpUseSlowScaleRisk` are switchable. Volume and UTAD filters are optional and default false; `InpUseOptionLevels` defaults false.
- `InpPartialCloseRatio=0.60` and `InpAlternativePartialCloseRatio=0.80` support both requested partial-close choices. Breakeven and ATR trailing are included. Slow-scale state is persisted with Global Variables.

For option levels, place the CSV at `MQL5/Files/cme_levels.csv` with this fixed comma-separated schema:

```text
updated,symbol,cme_code,call_wall,put_wall,max_pain,call_oi,put_oi,bias,source
```

`updated` uses `YYYY.MM.DD HH:MM:SS` UTC. Set `InpOptionSymbol` when the CSV symbol differs from the chart symbol, `InpOptionMaxDataAgeMinutes` (default 90), and `InpServerUtcOffsetHours` for the server timezone. The EA does not trade on missing or stale option data when this filter is enabled.

MetaEditor and Wine were not available in the sandbox. The MQL5 file has passed static delimiter/API/input audits, but **MetaEditor compilation and a 0-errors/0-warnings claim have not been performed**. Compile it in MetaEditor and run Strategy Tester validation before any further use.

## Verification

```bash
PYTHONDONTWRITEBYTECODE=1 pytest -p no:cacheprovider martin_luk_sorokafin_research/tests -q
```

Current result on this branch: **47 passed**. Tests cover deterministic indicators, all filters, volume/UTAD, option freshness and fail-closed behavior, risk scaling, next-bar backtest execution, walk-forward/ablation, synthetic CLI, real-data parsing with mocked responses, and static MQL5 safety/API checks. No network requests or real orders are used by the tests.
