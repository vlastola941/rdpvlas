import numpy as np
import pandas as pd
import pytest

from martin_luk_sorokafin_research.backtest import ActiveTrade, BacktestConfig, BacktestEngine, run_backtest, summarize_trades
from martin_luk_sorokafin_research.compare import real_data_variant_configs, validation_variant_configs, tweak_combination_configs, variant_configs
from martin_luk_sorokafin_research.filters import HybridFilterConfig, closing_range_allows, regime_allows
from martin_luk_sorokafin_research.pyramiding import PyramidingConfig, pyramid_trigger_reached, weighted_entry
from martin_luk_sorokafin_research.risk import AntiTiltConfig, RiskTracker, SlowScaleConfig
from martin_luk_sorokafin_research.synthetic import synthetic_frame

from .conftest import make_frame


def test_anti_tilt_reduces_risk_until_first_profit():
    tracker = RiskTracker(SlowScaleConfig(), 10000.0, AntiTiltConfig(enabled=True, loss_streak=3, risk_multiplier=0.5))
    for _ in range(3):
        tracker.register_round_trip(-10.0)
    assert tracker.anti_tilt_active
    assert tracker.risk_percent(use_slow_scale=False) == 0.5
    tracker.register_round_trip(0.0)
    assert tracker.anti_tilt_active
    tracker.register_round_trip(10.0)
    assert not tracker.anti_tilt_active
    assert tracker.consecutive_losses == 0
    assert tracker.risk_percent(use_slow_scale=False) == 1.0


def test_anti_tilt_is_disabled_by_default():
    tracker = RiskTracker(SlowScaleConfig(), 10000.0)
    for _ in range(4):
        tracker.register_round_trip(-10.0)
    assert not tracker.anti_tilt_active
    assert tracker.risk_percent(use_slow_scale=False) == 1.0


def test_closing_range_long_short_and_zero_range():
    frame = make_frame(10)
    frame.loc[frame.index[4], ["high", "low", "close"]] = [110.0, 100.0, 109.0]
    assert closing_range_allows(frame, 4, "LONG", 0.8)
    assert not closing_range_allows(frame, 4, "SHORT", 0.8)
    frame.loc[frame.index[4], "close"] = 101.0
    assert closing_range_allows(frame, 4, "SHORT", 0.8)
    assert not closing_range_allows(frame, 4, "LONG", 0.8)
    frame.loc[frame.index[4], ["high", "low", "close"]] = [100.0, 100.0, 100.0]
    assert not closing_range_allows(frame, 4, "LONG", 0.8)


def test_pyramiding_atr_r_and_weighted_entry():
    atr_config = PyramidingConfig(enabled=True, trigger="ATR", atr_trigger=1.0, r_trigger=3.0)
    assert pyramid_trigger_reached("LONG", 100.0, 90.0, 102.0, 1.0, atr_config)
    assert not pyramid_trigger_reached("LONG", 100.0, 90.0, 101.0, 2.0, atr_config)
    r_config = PyramidingConfig(enabled=True, trigger="R", r_trigger=0.2)
    assert pyramid_trigger_reached("LONG", 100.0, 90.0, 102.0, 1.0, r_config)
    assert weighted_entry(100.0, 10.0, 110.0, 5.0) == pytest.approx(103.3333333333)


def test_pyramiding_backtest_moves_total_stop_to_weighted_breakeven():
    result = run_backtest(synthetic_frame(600, seed=0), BacktestConfig(pyramiding=PyramidingConfig(enabled=True)))
    assert result["pyramid_events"]
    for event in result["pyramid_events"]:
        assert event["execution_index"] == event["trigger_index"] + 1
        assert event["stop_after"] == pytest.approx(event["entry_after"])
        old_quantity = event["total_quantity"] - event["added_quantity"]
        expected = (event["entry_before"] * old_quantity + event["add_price"] * event["added_quantity"]) / event["total_quantity"]
        assert event["entry_after"] == pytest.approx(expected)


def test_multiple_pyramiding_additions_keep_breakeven_reference():
    result = run_backtest(
        synthetic_frame(600, seed=0),
        BacktestConfig(pyramiding=PyramidingConfig(enabled=True, max_additions=2)),
    )
    assert any(trade["pyramid_count"] == 2 for trade in result["trades"])
    assert all(event["stop_after"] == pytest.approx(event["entry_after"]) for event in result["pyramid_events"])


def test_anti_tilt_and_closing_range_are_active_in_backtest():
    frame = synthetic_frame(600, seed=4)
    baseline = run_backtest(frame, BacktestConfig())
    anti_tilt = run_backtest(frame, BacktestConfig(anti_tilt=AntiTiltConfig(enabled=True)))
    assert any(trade["risk_pct"] == 0.5 for trade in anti_tilt["trades"])
    assert all(trade["risk_pct"] == 1.0 for trade in baseline["trades"])
    filtered_frame = synthetic_frame(600, seed=0)
    filtered = run_backtest(filtered_frame, BacktestConfig(filters=HybridFilterConfig(use_closing_range=True)))
    baseline_filtered = run_backtest(filtered_frame, BacktestConfig())
    assert filtered["metrics"]["trades"] <= baseline_filtered["metrics"]["trades"]
    assert filtered["rejections"].get("CLOSING_RANGE", 0) > 0


def test_all_eight_tweak_combinations_are_independent():
    configs = tweak_combination_configs(BacktestConfig())
    assert len(configs) == 8
    combined = configs["anti_tilt+closing_range+pyramiding"]
    assert combined.anti_tilt.enabled
    assert combined.filters.use_closing_range
    assert combined.pyramiding.enabled
    assert not configs["baseline"].anti_tilt.enabled
    assert not configs["baseline"].filters.use_closing_range
    assert not configs["baseline"].pyramiding.enabled
    enabled_base = BacktestConfig(
        anti_tilt=AntiTiltConfig(enabled=True),
        filters=HybridFilterConfig(use_closing_range=True),
        pyramiding=PyramidingConfig(enabled=True),
    )
    clean = variant_configs(enabled_base)["clean_combined"]
    assert not clean.anti_tilt.enabled
    assert not clean.filters.use_closing_range
    assert not clean.pyramiding.enabled


def test_default_configuration_preserves_baseline():
    frame = synthetic_frame(600, seed=0)
    baseline = run_backtest(frame, BacktestConfig())
    explicit_baseline = run_backtest(frame, tweak_combination_configs(BacktestConfig())["baseline"])
    assert baseline["metrics"] == explicit_baseline["metrics"]
    assert baseline["pyramid_events"] == []


def test_sharpe_is_reported_for_trade_returns():
    trades = [
        {"net_pnl": 100.0, "return_pct": 10.0, "costs": 0.0},
        {"net_pnl": -50.0, "return_pct": -5.0, "costs": 0.0},
    ]
    metrics = summarize_trades(trades, 10000.0)
    assert metrics["sharpe"] > 0


def test_regime_filter_uses_only_closed_sma_and_fails_closed():
    close = np.linspace(100.0, 200.0, 250)
    frame = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close})
    assert regime_allows(frame, 199, "LONG", period=200)
    assert not regime_allows(frame, 199, "SHORT", period=200)
    assert not regime_allows(frame, 198, "LONG", period=200)
    changed_future = frame.copy()
    changed_future.iloc[200:, changed_future.columns.get_loc("close")] -= 1000
    assert regime_allows(changed_future, 199, "LONG", period=200)
    decreasing = frame.iloc[::-1].reset_index(drop=True)
    decreasing.index = pd.date_range("2024-01-01", periods=250, freq="1D", tz="UTC")
    assert regime_allows(decreasing, 199, "SHORT", period=200)
    flat = frame.copy()
    flat["close"] = 100.0
    assert not regime_allows(flat, 199, "LONG", period=200)
    assert not regime_allows(flat, 199, "SHORT", period=200)


@pytest.mark.parametrize(
    "direction,expected_entry,expected_exit",
    [("LONG", 101.0, 108.9), ("SHORT", 99.0, 111.1)],
)
def test_execution_costs_use_actual_fills_without_double_counting(direction, expected_entry, expected_exit):
    config = BacktestConfig(models=("cube",), fee_bps=10.0, slippage_bps=100.0, spread_bps=5.0)
    engine = BacktestEngine(make_frame(20), config)
    entry_costs = expected_entry * 0.0015
    trade = ActiveTrade(
        position_id=1,
        model="cube",
        direction=direction,
        entry=expected_entry,
        stop=90.0 if direction == "LONG" else 110.0,
        target=120.0 if direction == "LONG" else 80.0,
        quantity=1.0,
        remaining=1.0,
        entry_index=0,
        risk_pct=1.0,
        entry_costs=entry_costs,
        entry_slippage_costs=1.0,
        entry_notional=expected_entry,
    )
    engine._register_exit(trade, 110.0, 1.0)
    record = engine.trades[0]
    assert record["entry_price"] == pytest.approx(expected_entry)
    assert record["exit_price"] == pytest.approx(expected_exit)
    gross = (1 if direction == "LONG" else -1) * (expected_exit - expected_entry)
    assert record["net_pnl"] == pytest.approx(gross - record["costs"])
    assert record["slippage_cost"] == pytest.approx(2.1)
    assert record["total_costs"] == pytest.approx(record["costs"] + record["slippage_cost"])


def test_real_study_grid_has_independent_regime_and_tweak_flags():
    configs = real_data_variant_configs(BacktestConfig(), thresholds=(0.60, 0.65, 0.70), regime_period=30)
    assert len(configs) == 32
    assert {config.filters.closing_range_threshold for config in configs.values() if config.filters.use_closing_range} == {0.60, 0.65, 0.70}
    assert all(config.filters.regime_period == 30 for config in configs.values())
    assert not configs["baseline"].filters.use_regime_filter
    assert configs["regime"].filters.use_regime_filter
    combined = configs["anti_tilt+pyramiding+closing_range_0.65+regime"]
    assert combined.anti_tilt.enabled and combined.pyramiding.enabled
    assert combined.filters.use_closing_range and combined.filters.use_regime_filter


def test_validation_study_contains_only_the_four_requested_variants():
    configs = validation_variant_configs(BacktestConfig())
    assert tuple(configs) == (
        "baseline",
        "regime",
        "closing_range_0.60+regime",
        "anti_tilt+closing_range_0.60+regime",
    )
    assert not configs["baseline"].filters.use_regime_filter
    assert configs["regime"].filters.use_regime_filter
    assert configs["closing_range_0.60+regime"].filters.use_closing_range
    assert not configs["closing_range_0.60+regime"].anti_tilt.enabled
    combined = configs["anti_tilt+closing_range_0.60+regime"]
    assert combined.anti_tilt.enabled
    assert combined.filters.use_closing_range
    assert combined.filters.closing_range_threshold == pytest.approx(0.60)
    assert combined.filters.use_regime_filter
    assert not combined.pyramiding.enabled
