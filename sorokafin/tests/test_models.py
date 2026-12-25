import pandas as pd
import pytest

from sorokafin.models import (
    CrossConfig,
    CubeConfig,
    LiquidityConfig,
    atr_at,
    detect_cross,
    detect_engulfing,
    detect_liquidity_impulse,
    update_cube_setup,
    update_liquidity_setup,
)


def _frame(values, periods=12):
    index = pd.date_range("2024-01-01", periods=periods, freq="15min", tz="UTC")
    rows = []
    for position in range(periods):
        rows.append({"open": 100 + position * 0.1, "high": 100.5 + position * 0.1, "low": 99.5 + position * 0.1, "close": 100.2 + position * 0.1})
    frame = pd.DataFrame(rows, index=index)
    for position, values_row in values.items():
        frame.loc[index[position], ["open", "high", "low", "close"]] = values_row
    return frame, index


def _cross_frame():
    return _frame(
        {
            5: [100.0, 101.2, 99.8, 101.0],
            6: [101.0, 102.2, 100.8, 102.0],
            7: [102.0, 103.2, 101.8, 103.0],
            8: [103.2, 103.5, 99.4, 99.5],
        }
    )


def _liquidity_frame():
    index = pd.date_range("2024-01-01", periods=12, freq="1h", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.2} for _ in range(12)],
        index=index,
    )
    frame.loc[index[6], ["open", "high", "low", "close"]] = [100.0, 103.2, 99.8, 103.0]
    frame.loc[index[7], ["open", "high", "low", "close"]] = [100.0, 100.2, 98.5, 98.7]
    return frame


def test_cross_requires_body_cover_and_close_beyond_first_open():
    frame, _ = _cross_frame()
    signal = detect_cross(frame, 8, CrossConfig())
    assert signal is not None
    assert signal.direction == "SELL"
    assert signal.entry == 103.0
    assert signal.stop == 103.5
    assert signal.target == pytest.approx(101.125)
    assert signal.breakout_level == 103.5
    invalid = frame.copy()
    invalid.loc[invalid.index[8], "close"] = 100.5
    assert detect_cross(invalid, 8, CrossConfig()) is None


def test_cross_atr_filter_can_reject_small_fourth_body():
    frame, _ = _cross_frame()
    assert detect_cross(frame, 8, CrossConfig(min_body_atr=100.0)) is None


def test_cube_reverse_breakout_uses_closed_confirmation():
    frame, index = _frame(
        {
            4: [100.0, 101.0, 99.0, 100.5],
            5: [101.0, 101.5, 98.0, 98.5],
            6: [99.0, 100.0, 98.5, 99.5],
            7: [100.0, 103.0, 99.0, 102.5],
        }
    )
    setup = detect_engulfing(frame, 5, CubeConfig())
    assert setup is not None and setup.direction == "LONG"
    assert update_cube_setup(setup, frame, 6, CubeConfig()) is None
    config = CubeConfig(reward_multiple=1.5)
    signal = update_cube_setup(setup, frame, 7, config)
    assert signal is not None
    assert signal.direction == "LONG"
    assert signal.cube_height == 4.5
    assert signal.target_offset == 6.75
    assert signal.limit_price is None
    assert signal.stop == pytest.approx(99.0 - config.stop_buffer_atr * atr_at(frame, 7, 14))


def test_cube_setup_expires_before_late_breakout():
    frame, _ = _frame(
        {
            4: [100.0, 101.0, 99.0, 100.5],
            5: [101.0, 101.5, 98.0, 98.5],
            7: [100.0, 103.0, 99.0, 102.5],
        }
    )
    setup = detect_engulfing(frame, 5, CubeConfig(max_wait_bars=1))
    assert setup is not None
    assert update_cube_setup(setup, frame, 7, CubeConfig(max_wait_bars=1)) is None


def test_liquidity_impulse_and_structure_change():
    frame = _liquidity_frame()
    config = LiquidityConfig(stop_buffer_atr=0.0)
    setup = detect_liquidity_impulse(frame, 6, config)
    assert setup is not None
    assert setup.direction == "SHORT"
    assert setup.wave_height == pytest.approx(3.4)
    signal = update_liquidity_setup(setup, frame, 7, config)
    assert signal is not None
    assert signal.direction == "SELL"
    assert signal.limit_price == pytest.approx(100.0)
    assert signal.stop == pytest.approx(103.2)
    assert signal.target_offset == pytest.approx(3.4)
    assert update_liquidity_setup(setup, frame, 6, config) is None


def test_liquidity_fractal_accepts_first_full_lookback():
    frame = _liquidity_frame()
    frame.loc[frame.index[5], ["open", "high", "low", "close"]] = [100.0, 103.2, 99.8, 103.0]
    setup = detect_liquidity_impulse(frame, 5, LiquidityConfig())
    assert setup is not None
    assert setup.impulse_index == 5


def test_liquidity_atr_threshold_and_wick_selection():
    frame = _liquidity_frame()
    assert detect_liquidity_impulse(frame, 6, LiquidityConfig(impulse_atr_mult=100.0)) is None
    setup = detect_liquidity_impulse(frame, 6, LiquidityConfig())
    assert setup is not None
    signal = update_liquidity_setup(setup, frame, 7, LiquidityConfig(use_wick=True, stop_buffer_atr=0.0))
    assert signal is not None
    assert signal.limit_price == pytest.approx(99.8)
