# Risk and entry tweaks research

## Scope

This branch tests three independent, default-off additions to the existing Martin Luk/Sorokafin research engine:

1. Anti-tilt dynamic risk reduction after a losing streak.
2. Closing Range entry filter.
3. Pyramiding into profit with a mandatory total breakeven stop.

No real-market data, real orders or live deployment were used. The results below are deterministic synthetic smoke tests, not evidence of live profitability.

## Configuration and architecture

All settings are in `BacktestConfig`, `HybridFilterConfig` and `RiskTracker`, and are re-exported from `martin_luk_sorokafin_research.config`:

```python
BacktestConfig(
    anti_tilt=AntiTiltConfig(
        enabled=True,
        loss_streak=3,
        risk_multiplier=0.5,
    ),
    filters=HybridFilterConfig(
        use_closing_range=True,
        closing_range_threshold=0.8,
    ),
    pyramiding=PyramidingConfig(
        enabled=True,
        trigger="ATR",       # ATR, R or ANY
        atr_trigger=1.0,
        r_trigger=1.0,
        add_fraction=0.5,
        max_additions=1,
    ),
)
```

Defaults preserve the baseline: `anti_tilt.enabled=false`, `use_closing_range=false` and `pyramiding.enabled=false`.

- **Anti-tilt:** after three losing round trips, the next position size is multiplied by `risk_multiplier=0.5`. The reduced risk remains active until the first profitable round trip; a break-even trade does not reset the losing streak. Slow-scale risk and anti-tilt can be combined multiplicatively when both are enabled.
- **Closing Range:** for LONG, `(Close - Low) / (High - Low) >= 0.8`; for SHORT, `(High - Close) / (High - Low) >= 0.8`. Thus LONG requires the close in the upper 20% of the signal candle and SHORT in the lower 20%. Zero-range candles fail closed.
- **Pyramiding:** ATR, R or ANY trigger can be selected. A trigger is evaluated on a closed bar using the favorable high/low, and the addition executes at the next bar's open. The default addition is 50% of the initial quantity, capped by volume and risk checks. After addition, the total stop becomes the volume-weighted average entry (total breakeven). Pyramiding is restricted to one open position, before partial exit, with one addition by default.

The backtest records each pyramid event with trigger/execution indexes, old/new average entry, added quantity and resulting stop for offline verification.

## Backtest protocol

The comparison uses the seeded synthetic OHLCV generator with 600 bars and seed 4. Seed 4 was selected to exercise a losing streak for anti-tilt testing; this is a software smoke test and may be selection-biased.

- Full-period metrics: `--folds 1`.
- Walk-forward stability: three contiguous folds with `--folds 3`.
- Initial equity: 10,000; zero fees/slippage and one contract unit for this smoke test.
- Signals and entries retain the existing closed-bar/next-open rules; exits remain SL-first.
- Net Profit is summed net PnL. Winrate and Profit Factor use round trips. Max Drawdown uses the equity curve. Sharpe is `mean(trade return_pct) / sample_std(trade return_pct) * sqrt(N)`, without annualization.
- Configurations with only one trade are shown for completeness but are not considered statistically comparable.

## Full-period comparison

Command actually run:

```bash
python -m martin_luk_sorokafin_research.compare \
  --synthetic-smoke --periods 600 --seed 4 --folds 1 --tweaks-only \
  --output /tmp/risk-entry-tweaks-seed4-full.json
```

| Configuration | Trades | Net Profit | Winrate % | Profit Factor | Max Drawdown % | Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 13 | -62.93 | 46.15 | 0.911 | 5.443 | 0.503 |
| anti_tilt | 13 | 9.36 | 46.15 | 1.015 | 4.755 | 0.503 |
| closing_range | 1 | 105.44 | 100.00 | ∞ | 0.000 | 0.000 |
| anti_tilt + closing_range | 1 | 105.44 | 100.00 | ∞ | 0.000 | 0.000 |
| pyramiding | 13 | 462.45 | 46.15 | 2.118 | 2.970 | 1.302 |
| anti_tilt + pyramiding | 13 | 432.93 | 46.15 | 2.046 | 2.970 | 1.302 |
| closing_range + pyramiding | 1 | 145.39 | 100.00 | ∞ | 0.000 | 0.000 |
| anti_tilt + closing_range + pyramiding | 1 | 145.39 | 100.00 | ∞ | 0.000 | 0.000 |

The infinite PF values for one-trade configurations mean no losing round trip was observed; they are not meaningful performance estimates.

## Walk-forward check

Command actually run:

```bash
python -m martin_luk_sorokafin_research.compare \
  --synthetic-smoke --periods 600 --seed 4 --folds 3 --tweaks-only \
  --output /tmp/risk-entry-tweaks-seed4.json
```

- Baseline fold net PnL: `+179.12`, `-394.03`, `+162.64`.
- Anti-tilt fold net PnL: `+179.12`, `-345.51`, `+162.64`; it reduced the middle-fold loss but did not change the other folds.
- Pyramiding fold net PnL: `+323.47`, `-198.99`, `+340.40`; the middle fold remained negative.
- Closing Range produced zero trades in folds 1–2 and one trade in fold 3.

## Conclusion and recommendation

Among configurations with at least five round trips, **pyramiding-only was the best full-period synthetic configuration**: Net Profit `462.45`, PF `2.118`, Max DD `2.970%`, Sharpe `1.302`, versus baseline `-62.93`, `0.911`, `5.443%`, `0.503`. Anti-tilt+pyramiding was slightly worse than pyramiding-only on this sample.

The practical research interpretation is:

- **Pyramiding:** promising candidate for further OOS testing, but not approved for live use because the walk-forward middle fold was negative and synthetic results are not market evidence.
- **Anti-tilt:** reasonable optional risk guard for further validation; it reduced the tested losing-streak loss and did not suppress entries, but its effect was mixed in additional synthetic seeds.
- **Closing Range:** leave disabled at the 0.8 threshold for now; it reduced the sample to one trade and cannot establish PF or drawdown improvement.
- **All three together:** not the best configuration on this sample. The best full-period configuration was pyramiding with the other two flags off; no robust combined configuration was established.

No change is approved for real-money deployment. Real instrument/timeframe OOS tests with costs, sufficient trade counts and fold-level review are required before keeping any of these features enabled.

## Verification

```bash
PYTHONDONTWRITEBYTECODE=1 pytest -p no:cacheprovider martin_luk_sorokafin_research/tests -q
```

Current result: **37 passed**. Tests cover default-off baseline equivalence, anti-tilt streak/reset, long/short Closing Range, ATR/R triggers, next-bar pyramid events, weighted breakeven, multiple additions, all eight flag combinations and Sharpe reporting. Tests are offline and place no real orders.
