import pytest

from martin_luk_sorokafin_research.risk import RiskTracker, SlowScaleConfig, calculate_position_size, scaled_risk_percent


def test_slow_scale_trigger_by_win_streak_and_equity_growth():
    config = SlowScaleConfig(base_risk_pct=1.0, reduced_risk_pct=0.5, win_streak=3, equity_growth_pct=5.0)
    assert scaled_risk_percent(2, 10000.0, 10000.0, config) == 1.0
    assert scaled_risk_percent(3, 10000.0, 10000.0, config) == 0.5
    assert scaled_risk_percent(0, 10500.0, 10000.0, config) == 1.0
    assert scaled_risk_percent(0, 10500.01, 10000.0, config) == 0.5


def test_position_size_uses_scaled_risk_and_volume_step():
    full = calculate_position_size(10000.0, 100.0, 90.0, 1.0, volume_step=0.001)
    reduced = calculate_position_size(10000.0, 100.0, 90.0, 0.5, volume_step=0.001)
    assert full == pytest.approx(10.0)
    assert reduced == pytest.approx(5.0)
    assert calculate_position_size(10000.0, 100.0, 100.0, 1.0) == 0.0


def test_tracker_resets_win_streak_after_loss():
    tracker = RiskTracker(SlowScaleConfig(), 10000.0)
    tracker.register_round_trip(10.0)
    tracker.register_round_trip(10.0)
    tracker.register_round_trip(10.0)
    assert tracker.risk_percent() == 0.5
    tracker.register_round_trip(-5.0)
    assert tracker.consecutive_wins == 0
    assert tracker.risk_percent() == 1.0
