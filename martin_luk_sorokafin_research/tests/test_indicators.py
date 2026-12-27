import numpy as np
import pandas as pd
import pytest

from martin_luk_sorokafin_research.indicators import add_indicators, ema, volume_spike

from .conftest import make_frame, set_indicator_row


def test_ema_and_indicators_are_deterministic_and_causal():
    frame = make_frame(80)
    first = add_indicators(frame)
    second = add_indicators(frame)
    pd.testing.assert_frame_equal(first, second)
    expected = frame["close"].ewm(span=9, adjust=False, min_periods=9).mean()
    assert first["ema9"].equals(expected)
    changed = frame.copy()
    changed.iloc[70:, changed.columns.get_loc("close")] += 1000
    changed_first = add_indicators(changed)
    pd.testing.assert_series_equal(first["ema9"].iloc[:70], changed_first["ema9"].iloc[:70])


def test_clustered_spread_uses_all_three_emas():
    frame = add_indicators(make_frame(80))
    set_indicator_row(frame, 60, atr=2.0, ema9=100.0, ema21=100.4, ema50=101.0)
    assert frame.iloc[60]["ema_spread"] == pytest.approx(1.0)
    assert frame.iloc[60]["ema_spread_atr"] == pytest.approx(0.5)
    set_indicator_row(frame, 61, atr=2.0, ema9=100.0, ema21=100.4, ema50=104.0)
    assert frame.iloc[61]["ema_spread_atr"] == pytest.approx(2.0)


def test_volume_spike_uses_only_trailing_sma():
    frame = make_frame(30)
    frame["volume"] = 100.0
    frame.iloc[25, frame.columns.get_loc("volume")] = 400.0
    assert volume_spike(frame, 25, period=20, multiplier=1.8)
    assert not volume_spike(frame, 24, period=20, multiplier=1.8)
    frame.iloc[25, frame.columns.get_loc("volume")] = 100.0
    assert not volume_spike(frame, 25, period=20, multiplier=1.8)
