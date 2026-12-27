import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def cube_frame():
    index = pd.date_range("2024-01-01", periods=20, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100 + i * 0.2, "high": 100.5 + i * 0.2, "low": 99.5 + i * 0.2, "close": 100.2 + i * 0.2} for i in range(20)],
        index=index,
    )
    values = {
        4: [100.0, 101.0, 99.0, 100.5],
        5: [101.0, 101.5, 98.0, 98.5],
        6: [99.0, 100.0, 98.5, 99.5],
        7: [100.0, 103.0, 99.0, 102.5],
        8: [102.0, 102.5, 101.0, 102.0],
        9: [101.5, 103.0, 100.0, 102.0],
        10: [102.0, 104.0, 101.0, 103.0],
    }
    for position, row in values.items():
        frame.loc[index[position], ["open", "high", "low", "close"]] = row
    return frame


@pytest.fixture
def liquidity_frame():
    index = pd.date_range("2024-01-01", periods=20, freq="1h", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.2, "volume": 100.0} for _ in range(20)],
        index=index,
    )
    frame.loc[index[6], ["open", "high", "low", "close"]] = [100.0, 103.2, 99.8, 103.0]
    frame.loc[index[7], ["open", "high", "low", "close"]] = [100.0, 100.2, 98.5, 98.7]
    return frame


def make_frame(periods=100):
    index = pd.date_range("2024-01-01", periods=periods, freq="1h", tz="UTC")
    positions = np.arange(periods, dtype=float)
    close = 100 + np.sin(positions / 7) * 2 + positions * 0.01
    return pd.DataFrame(
        {
            "open": close - 0.2,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 100.0 + (positions % 5) * 10,
        },
        index=index,
    )


def set_indicator_row(frame, index, atr=2.0, ema9=100.0, ema21=100.2, ema50=100.4, close=None):
    frame.loc[frame.index[index], "atr"] = atr
    frame.loc[frame.index[index], "ema9"] = ema9
    frame.loc[frame.index[index], "ema21"] = ema21
    frame.loc[frame.index[index], "ema50"] = ema50
    frame.loc[frame.index[index], "ema_spread"] = max(ema9, ema21, ema50) - min(ema9, ema21, ema50)
    frame.loc[frame.index[index], "ema_spread_atr"] = frame.loc[frame.index[index], "ema_spread"] / atr
    frame.loc[frame.index[index], "clustered"] = frame.loc[frame.index[index], "ema_spread_atr"] <= 1.0
    frame.loc[frame.index[index], "extension_atr"] = ((close if close is not None else frame.loc[frame.index[index], "close"]) - ema50) / atr
    if close is not None:
        frame.loc[frame.index[index], "close"] = close
    return frame
