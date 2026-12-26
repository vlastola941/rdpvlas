import pandas as pd
import pytest

from msr_bot.live import MSNRBot
from msr_bot.strategy import adx_entry_mode


def research_bot(monkeypatch=None):
    if monkeypatch is not None:
        monkeypatch.setenv("USE_SANDBOX", "True")
        monkeypatch.setenv("ALLOW_LIVE_TRADING", "False")
    return MSNRBot(exchange=object(), binance_exchange=object(), initialize=False)


@pytest.mark.parametrize("adx,previous,expected", [
    (19.99, "market", "chop"),
    (20.0, "market", "market"),
    (24.99, "market", "market"),
    (25.0, "market", "limit"),
    (40.0, "market", "limit"),
    (22.0, "invalid", "limit"),
    (None, "market", "unknown"),
    (float("nan"), "market", "unknown"),
])
def test_adx_entry_mode_thresholds(adx, previous, expected):
    assert adx_entry_mode(adx, previous) == expected


def test_ltf_and_stop_buffer_defaults(monkeypatch):
    bot = research_bot(monkeypatch)
    assert bot.ltf == "15m"
    assert bot.sl_zone_buffer_atr == 0.75
    assert bot.partial_r == 1.5
    assert bot.partial_pct == 0.5
    assert bot.be_trigger_r == 2.0
    assert bot.atr_trail_period == 14


def make_ocl_frame(resistance=False, invalid=False):
    n = 40
    frame = pd.DataFrame({
        "open": [100.0] * n,
        "high": [101.0] * n,
        "low": [99.0] * n,
        "close": [100.0] * n,
        "volume": [1.0] * n,
    }, index=pd.date_range("2026-01-01", periods=n, freq="1h", tz="UTC"))
    impulse = 20
    if resistance:
        frame.iloc[impulse, frame.columns.get_loc("low")] = 97.0
        frame.iloc[impulse, frame.columns.get_loc("close")] = 98.0
        for index in range(impulse + 1, n):
            frame.iloc[index, frame.columns.get_loc("close")] = 101.0 if invalid else 99.5
    else:
        frame.iloc[impulse, frame.columns.get_loc("high")] = 103.0
        frame.iloc[impulse, frame.columns.get_loc("close")] = 102.0
        for index in range(impulse + 1, n):
            frame.iloc[index, frame.columns.get_loc("close")] = 99.0 if invalid else 100.5
    frame["high"] = frame[["open", "close", "high"]].max(axis=1)
    frame["low"] = frame[["open", "close", "low"]].min(axis=1)
    return frame


@pytest.mark.parametrize("resistance", [False, True])
@pytest.mark.parametrize("invalid", [False, True])
def test_ocl_zone_is_invalidated_by_later_closes(resistance, invalid):
    bot = research_bot()
    bot.ocl_tf = "1h"
    bot.ocl_impulse_atr = 1.0
    bot.ocl_recency = 48
    bot._closed_bars_only = True
    frame = make_ocl_frame(resistance=resistance, invalid=invalid)
    bot.get_data = lambda symbol, interval, limit=120: frame
    zones = bot._ocl_zones("BTC/USDT")
    expected_type = "resistance" if resistance else "support"
    if invalid:
        assert all(zone["type"] != expected_type for zone in zones)
    else:
        assert any(zone["type"] == expected_type for zone in zones)
