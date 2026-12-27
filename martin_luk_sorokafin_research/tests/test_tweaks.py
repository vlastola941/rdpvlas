import pytest

from martin_luk_sorokafin_research.backtest import BacktestConfig, run_backtest, summarize_trades
from martin_luk_sorokafin_research.compare import tweak_combination_configs, variant_configs
from martin_luk_sorokafin_research.filters import HybridFilterConfig, closing_range_allows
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
