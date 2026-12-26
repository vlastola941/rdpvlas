import pandas as pd
import pytest

from bingx_sorokafin_bot.config import StrategyConfig
from bingx_sorokafin_bot.models import detect_liquidity_impulse, prepare_signals


def test_cube_limit_signal_uses_breakout_level_and_breakout_candle_stop(cube_frame):
    config = StrategyConfig(
        model="cube",
        cube_entry_mode="limit",
        atr_period=2,
        cube_reward_multiple=1.5,
        cube_stop_buffer_atr=0.0,
    )
    signals, _ = prepare_signals(cube_frame, config)
    signal = signals[7][0]
    assert signal.model == "cube"
    assert signal.direction == "LONG"
    assert signal.entry_mode == "limit"
    assert signal.limit_price == pytest.approx(101.5)
    assert signal.stop == pytest.approx(99.0)
    assert signal.target_offset == pytest.approx(6.75)


def test_liquidity_signal_uses_body_and_wave_height(liquidity_frame):
    config = StrategyConfig(
        model="liquidity",
        atr_period=2,
        liquidity_impulse_atr=0.5,
        liquidity_stop_buffer_atr=0.0,
    )
    signals, _ = prepare_signals(liquidity_frame, config)
    signal = signals[7][0]
    assert signal.model == "liquidity"
    assert signal.direction == "SHORT"
    assert signal.entry_mode == "limit"
    assert signal.limit_price == pytest.approx(100.0)
    assert signal.stop == pytest.approx(103.2)
    assert signal.target_offset == pytest.approx(3.4)
    wick_config = StrategyConfig(
        model="liquidity",
        atr_period=2,
        liquidity_impulse_atr=0.5,
        liquidity_use_wick=True,
        liquidity_stop_buffer_atr=0.0,
    )
    wick_signals, _ = prepare_signals(liquidity_frame, wick_config)
    assert wick_signals[7][0].limit_price == pytest.approx(99.8)


def test_liquidity_default_atr_threshold_with_full_lookback():
    index = pd.date_range("2024-01-01", periods=30, freq="1h", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.2, "volume": 1.0} for _ in range(30)],
        index=index,
    )
    frame.loc[index[20], ["open", "high", "low", "close"]] = [100.0, 104.0, 99.8, 103.5]
    config = StrategyConfig(model="liquidity", atr_period=14, liquidity_impulse_atr=1.5)
    from bingx_sorokafin_bot.models import calculate_indicators

    indicators = calculate_indicators(frame, config)
    setup = detect_liquidity_impulse(frame, 20, config, indicators)
    assert setup is not None
    assert setup.direction == "SHORT"
    strict = StrategyConfig(model="liquidity", atr_period=14, liquidity_impulse_atr=100.0)
    strict_indicators = calculate_indicators(frame, strict)
    assert detect_liquidity_impulse(frame, 20, strict, strict_indicators) is None


def test_regime_filter_can_reject_flat_market(cube_frame):
    config = StrategyConfig(model="cube", atr_period=2, min_atr_pct=1000.0)
    signals, _ = prepare_signals(cube_frame, config)
    assert signals == {}
