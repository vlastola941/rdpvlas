import pandas as pd
import pytest


@pytest.fixture
def ohlcv_factory():
    def factory(close, open=None, high=None, low=None, volume=None, start="2024-01-02 10:00:00"):
        close = list(close)
        count = len(close)
        open = close.copy() if open is None else list(open)
        if high is None:
            high = [max(o, c) * 1.001 for o, c in zip(open, close)]
        else:
            high = list(high)
        if low is None:
            low = [min(o, c) * 0.999 for o, c in zip(open, close)]
        else:
            low = list(low)
        volume = [1000.0] * count if volume is None else list(volume)
        index = pd.date_range(start=start, periods=count, freq="15min", tz="UTC")
        return pd.DataFrame(
            {"open": open, "high": high, "low": low, "close": close, "volume": volume},
            index=index,
        )

    return factory
