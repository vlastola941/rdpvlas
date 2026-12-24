import pandas as pd

from goldbot.config import StrategyConfig
from goldbot.indicators import adx, atr, ema, rsi
from goldbot.strategy import align_h1, generate_signals


def test_indicators_have_warmup_and_valid_rsi(ohlcv_factory):
    frame = ohlcv_factory([100 + index * 0.1 + (index % 3) * 0.05 for index in range(100)])
    assert ema(frame["close"], 20).iloc[-1] > 0
    assert atr(frame, 14).iloc[-1] > 0
    assert adx(frame, 14).iloc[-1] >= 0
    result = rsi(frame["close"], 14).iloc[-1]
    assert 0 <= result <= 100


def test_h1_candle_becomes_available_only_after_close(ohlcv_factory):
    frame = ohlcv_factory([100, 101, 102, 103, 104, 105, 106, 107])
    aligned = align_h1(frame, StrategyConfig(h1_ema_period=2))
    assert aligned["h1_close"].iloc[:3].isna().all()
    assert pd.notna(aligned["h1_close"].iloc[3])


def test_signals_do_not_depend_on_future_bars(ohlcv_factory):
    frame = ohlcv_factory([100 + index * 0.2 + (index % 5) * 0.1 for index in range(120)])
    config = StrategyConfig(weekdays_only=False, start_hour_utc=0, end_hour_utc=24)
    original = generate_signals(frame, config)
    modified = frame.copy()
    close_column = modified.columns.get_loc("close")
    modified.iloc[-10:, close_column] = modified.iloc[-10:, close_column] * 2
    changed = generate_signals(modified, config)
    pd.testing.assert_frame_equal(original.iloc[:-10], changed.iloc[:-10])
