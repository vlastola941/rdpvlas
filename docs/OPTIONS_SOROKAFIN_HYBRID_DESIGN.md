# Options Sorokafin Hybrid EA

## Status and safety

`mt5_ea/Options_Sorokafin_Hybrid_EA.mq5` is a research-only Expert Advisor. Live orders are blocked unless both `InpEnableTrading` and `InpValidationApproved` are explicitly enabled. Both inputs default to `false`; no real-money deployment is approved by this change. `InpSimulatedTrading=true` permits orders only inside MT5 Strategy Tester (`MQL_TESTER`), so the strategy can be validated without live execution.

The EA reads an existing `MQL5/Files/cme_levels.csv`. This branch does not include or modify a CSV producer. The producer must emit the 10-column schema described below. Yahoo ETF rows are theoretical proxy levels, not equivalent CME contracts.

## Files

- `mt5_ea/Options_Sorokafin_Hybrid_EA.mq5` — MT5 research EA.
- `options_sorokafin/hybrid.py` — CSV validation, POI/trigger calculations, rule comparison, and a simplified bar backtest.
- `options_sorokafin/tests/test_hybrid.py` — offline unit and static checks.
- `docs/OPTIONS_SOROKAFIN_HYBRID_DESIGN.md` — this design and validation plan.

## Fail-closed option map

The CSV is UTF-8, semicolon-delimited, with exactly these columns:

```text
updated;symbol;cme_code;call_wall;put_wall;max_pain;call_oi;put_oi;bias;source
```

`updated` uses UTC `YYYY.MM.DD HH:MM:SS`. `InpServerUtcOffsetHours` converts the MT5 server clock to UTC. A new entry is blocked when any of the following is true:

- `cme_levels.csv` is missing, unreadable, empty, malformed, or contains duplicate rows for the symbol;
- the row is not for the current EURUSD, GBPUSD, USDCAD, or XAUUSD symbol;
- a required number is missing, non-numeric, non-finite, negative, or invalid;
- `call_wall` or `put_wall` is not positive, both OI values are zero, or the source/bias is unknown;
- `source` contains `ERROR` or `NO_DATA`, or `bias` is `NO_DATA`;
- the timestamp is invalid, older than `InpMaxDataAgeMinutes`, or more than 300 seconds in the future;
- ATR, prices, risk checks, or broker volume normalization are unavailable.

A blank `max_pain` is allowed for the reciprocal CME USDCAD path; the opposite wall can be used instead. A blank or invalid required wall never falls back to a synthetic level. Failure to reload the map sets `g_option_map.valid=false` and blocks new signals. Existing positions remain subject to their stops and position management; the failure does not open a recovery trade.

Accepted source prefixes are `CME_PUBLIC`, `CME_LIVE`, and `YAHOO_ETF`. Accepted bias values are `CALL_OI_GT_PUT`, `PUT_OI_GT_CALL`, and `OI_BALANCED`.

## Option zone and reward filter

Let `ATR` be the closed-bar ATR and `zone = InpWallZoneATR * ATR` (default `0.75 ATR`).

- SHORT POI: middle price is at or above `CALL WALL - zone`.
- LONG POI: middle price is at or below `PUT WALL + zone`.
- If both zones are active or neither is active, the EA returns no direction and blocks the entry.

The optional `InpRequireOiBias` filter is `false` by default. When enabled, SHORT requires `CALL_OI_GT_PUT`, LONG requires `PUT_OI_GT_CALL`; balanced or missing bias blocks the entry. This is a heuristic filter, not a claim that OI predicts direction.

After a confirmed trigger, the stop is beyond the impulse/engulfing extreme plus `InpStopBufferATR * ATR` (default `0.5 ATR`). The natural target is MAX PAIN with `InpMaxPainBufferATR` (default `0.15 ATR`) short of the magnet, or the opposite wall if MAX PAIN is not on the trade side. The natural target must provide at least `InpMinRewardToStop * stopDistance` (default `1.5R`); otherwise the entry is rejected. Fixed `InpTargetR` (default `1.75R`) is used only when no natural target exists. This prevents simply jumping through a nearby magnet to obtain a synthetic R multiple.

## Sorokafin confirmation triggers

MQL5 rates are series with index `0` forming, index `1` confirmation, index `2` impulse/engulfing, and indices `3...` prior fractal bars.

### A — Liquidity Sweep

For SHORT at CALL WALL, the impulse bar must be bullish, break above the wall and the prior fractal high, meet the minimum ATR range, and the next closed bar must close back below the wall. LONG is the inverse at PUT WALL. Entry is market-only after this confirmation; there are no blind limit orders.

### B — Cube Break

For SHORT, a bearish engulfing bar touches CALL WALL and the following bar breaks and closes below its low. LONG uses bullish engulfing at PUT WALL and a break/close above its high. The stop is beyond the engulfing extreme plus the ATR buffer.

## Gamma-squeeze protection

`InpGammaSqueezeRangeATR` (default `2.0`) and `InpGammaSqueezeVolumeRatio` (default `2.0`) block a signal when the impulse bar breaks the option barrier with both an ATR-range expansion and tick volume above the lookback average (`InpGammaSqueezeLookback`, default `20`). Missing volume history on such a breakout also blocks the signal. Setting the volume ratio to zero enables range-only protection. This is a risk filter, not a prediction of dealer hedging.

## Position management and state

The EA uses one tracked position by default. On TP1 it attempts to close `InpPartialCloseRatio` (default `60%`), moves the remainder to breakeven, and applies `TrailOne()` with `InpTrailATR` (default `1.5 ATR`) and a throttle. A failed partial close closes the position rather than leaving an unmanaged remainder. A missing TP blocks partial management instead of treating zero as a target.

`Options_Sorokafin_Trades.csv` records `SIGNAL`, `OPEN`, `PARTIAL`, and `CLOSE` events. Position and risk state are stored through `GlobalVariableSet`/`GlobalVariableGet` with keys containing MagicNumber, account login, and symbol. A market-order request that cannot be matched to a position is cleared after `InpPositionSyncTimeoutSec` (default `300` seconds), preventing a permanent entry lock.

## Python analysis and backtest

`options_sorokafin.hybrid` provides:

- strict `parse_option_map` / `parse_option_map_file` validation;
- `determine_poi`, `choose_target`, and OI-bias checks;
- `liquidity_sweep`, `cube_break`, and `gamma_squeeze`;
- `evaluate_signal` for combined rules;
- `backtest_rule` and `compare_triggers` for `LIQUIDITY_SWEEP`, `CUBE_BREAK`, and `both`.

The Python backtest accepts chronological `Bar` objects. It uses the next bar's open as the entry, constructs the signal history without future high/low/close data, and assumes stop-first when stop and target are both touched in one bar. It is a simplified full-position R backtest: it does not model spreads, swaps, slippage, partial closes, ATR trailing, tick gaps, or broker execution. It must not be presented as an MT5 tick backtest.

```python
from datetime import datetime, timezone
from options_sorokafin.hybrid import compare_triggers, parse_option_map_file

option = parse_option_map_file("cme_levels.csv", "EURUSD", datetime.now(timezone.utc))
results = compare_triggers(bars, option, gamma_lookback=20)
```

No historical dataset was supplied with this task, so no objectively best rule for EURUSD, GBPUSD, USDCAD, or XAUUSD is claimed. Run `compare_triggers` separately for each instrument with walk-forward/OOS data and select only after reviewing sample size, drawdown, costs, and stability.

## MT5 validation plan

1. Compile the EA in MetaEditor and resolve every compiler message. The sandbox does not provide MetaEditor/Wine, so this change does not claim `0 errors, 0 warnings`; pytest static checks are not compilation.
2. Install the EA in `MQL5/Experts`, prepare a compatible CSV producer, and verify UTC timestamps and all four symbol mappings.
3. Test in MetaTrader 5 Strategy Tester with `InpSimulatedTrading=true`, real ticks/99% modeling on H1 and H4 for EURUSD, GBPUSD, USDCAD, and XAUUSD. Include spread, commission, swap, slippage, and partial-close behavior. Keep both live-approval inputs `false`.
4. Compare trigger A, trigger B, and both using walk-forward and untouched OOS periods. Require adequate trade counts and report net profit, profit factor, win rate, max drawdown, and exposure.
5. Test missing, stale, future, ERROR, NO_DATA, malformed, duplicate, and wrong-symbol CSV rows. Confirm that every case blocks new entries.
6. Run only on demo after reviewing the results. Real trading requires separate explicit approval and the two research guards must remain disabled until that approval.

## Offline checks

```bash
PYTHONDONTWRITEBYTECODE=1 python -m pytest options_sorokafin/tests -q
```

The tests use synthetic bars and CSV strings only. They do not perform network requests, place orders, or validate live market data.
