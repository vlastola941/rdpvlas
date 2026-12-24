import pandas as pd

from goldbot.data import closed_candles


def test_closed_candles_exclude_forming_candle(ohlcv_factory):
    frame = ohlcv_factory([100, 101, 102])
    now = pd.Timestamp("2024-01-02 10:20", tz="UTC")
    closed = closed_candles(frame, now)
    assert list(closed.index) == [pd.Timestamp("2024-01-02 10:00", tz="UTC")]
