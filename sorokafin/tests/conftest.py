import pandas as pd
import pytest

from sorokafin.backtest import InstrumentSpec


@pytest.fixture
def cross_frame():
    index = pd.date_range("2024-01-01", periods=20, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100 + i * 0.1, "high": 100.5 + i * 0.1, "low": 99.5 + i * 0.1, "close": 100.2 + i * 0.1} for i in range(20)],
        index=index,
    )
    values = {
        5: [100.0, 101.2, 99.8, 101.0],
        6: [101.0, 102.2, 100.8, 102.0],
        7: [102.0, 103.2, 101.8, 103.0],
        8: [103.2, 103.5, 99.4, 99.5],
        9: [102.5, 103.2, 102.0, 102.2],
        10: [101.5, 102.0, 100.5, 101.0],
        11: [100.5, 101.0, 99.5, 100.0],
    }
    for position, row in values.items():
        frame.loc[index[position], ["open", "high", "low", "close"]] = row
    return frame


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
def spec():
    return InstrumentSpec("TEST", tick_size=0.01, tick_value=1.0, spread_ticks=0.0, slippage_bps=0.0)
