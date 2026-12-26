import pandas as pd
import pytest

from bingx_sorokafin_bot.config import InstrumentSpec, RiskConfig


@pytest.fixture
def spec():
    return InstrumentSpec("TEST/USDT:USDT", contract_size=1.0, min_quantity=0.001, quantity_step=0.001, price_step=0.01)


@pytest.fixture
def risk_config():
    return RiskConfig(initial_equity=10000, risk_percent=1.0, max_positions=3, max_daily_loss_pct=100, max_drawdown_pct=100)


@pytest.fixture
def cube_frame():
    index = pd.date_range("2024-01-01", periods=20, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.2, "volume": 1.0} for _ in range(20)],
        index=index,
    )
    values = {
        4: [100.0, 101.0, 99.0, 100.5],
        5: [101.0, 101.5, 98.0, 98.5],
        6: [99.0, 100.0, 98.5, 99.5],
        7: [100.0, 103.0, 99.0, 102.5],
        8: [102.0, 103.0, 101.4, 102.2],
        9: [102.0, 102.0, 101.6, 101.8],
    }
    for position, row in values.items():
        frame.loc[index[position], ["open", "high", "low", "close"]] = row
    return frame


@pytest.fixture
def liquidity_frame():
    index = pd.date_range("2024-01-01", periods=20, freq="1h", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.2, "volume": 1.0} for _ in range(20)],
        index=index,
    )
    values = {
        6: [100.0, 103.2, 99.8, 103.0],
        7: [100.0, 100.2, 98.5, 98.7],
        8: [99.0, 100.4, 98.8, 99.5],
        9: [99.0, 97.0, 96.0, 96.5],
    }
    for position, row in values.items():
        frame.loc[index[position], ["open", "high", "low", "close"]] = row
    return frame
