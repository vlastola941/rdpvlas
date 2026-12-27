from datetime import datetime, timezone

import pytest

from martin_luk_sorokafin_research.filters import (
    HybridFilterConfig,
    OptionLevels,
    apply_hybrid_filters,
    clustered_ema_allows,
    ema_pullback_reclaim,
    option_levels_allows,
    parabolic_guard_allows,
    utad_fakeout,
    volume_confirmed_ema_break,
)
from martin_luk_sorokafin_research.indicators import add_indicators
from martin_luk_sorokafin_research.models import Signal

from .conftest import make_frame, set_indicator_row


NOW = datetime(2024, 1, 1, tzinfo=timezone.utc)


def indicator_frame(periods=80):
    return add_indicators(make_frame(periods))


def test_clustered_filter_requires_compression_and_directional_exit():
    frame = indicator_frame()
    set_indicator_row(frame, 59, atr=2.0, ema9=100.0, ema21=100.2, ema50=100.4, close=100.1)
    set_indicator_row(frame, 60, atr=2.0, ema9=100.0, ema21=100.2, ema50=100.4, close=101.0)
    assert clustered_ema_allows(frame, 60, "LONG", max_spread_atr=1.0)
    frame.loc[frame.index[60], "close"] = 99.0
    assert not clustered_ema_allows(frame, 60, "LONG", max_spread_atr=1.0)
    set_indicator_row(frame, 59, atr=2.0, ema9=100.0, ema21=100.2, ema50=110.0, close=100.1)
    set_indicator_row(frame, 60, atr=2.0, ema9=100.0, ema21=100.2, ema50=110.0, close=101.0)
    assert not clustered_ema_allows(frame, 60, "LONG", max_spread_atr=1.0)


def test_pullback_reclaim_checks_prior_ema_zone_and_current_close():
    frame = indicator_frame()
    set_indicator_row(frame, 59, atr=2.0, ema9=100.0, ema21=101.0, close=100.0)
    frame.loc[frame.index[59], "low"] = 99.0
    frame.loc[frame.index[59], "high"] = 102.0
    set_indicator_row(frame, 60, atr=2.0, ema9=101.0, ema21=101.5, close=102.0)
    assert ema_pullback_reclaim(frame, 60, "LONG")
    frame.loc[frame.index[60], "close"] = 100.0
    assert not ema_pullback_reclaim(frame, 60, "LONG")


def test_parabolic_guard_blocks_same_direction_and_requires_reversal_otherwise():
    frame = indicator_frame()
    set_indicator_row(frame, 60, atr=2.0, ema9=111.0, ema21=112.0, ema50=100.0, close=110.0)
    frame.loc[frame.index[60], "low"] = 90.0
    frame.loc[frame.index[59], "low"] = 95.0
    assert not parabolic_guard_allows(frame, 60, "LONG", threshold_atr=4.0)
    assert parabolic_guard_allows(frame, 60, "SHORT", threshold_atr=4.0)
    frame.loc[frame.index[60], "low"] = 96.0
    assert not parabolic_guard_allows(frame, 60, "SHORT", threshold_atr=4.0)
    set_indicator_row(frame, 60, atr=2.0, ema9=100.0, ema21=100.2, ema50=100.4, close=101.0)
    assert parabolic_guard_allows(frame, 60, "LONG", threshold_atr=4.0)


def test_volume_confirmation_requires_peak_volume_and_ema9_break():
    frame = indicator_frame(40)
    frame["volume"] = 100.0
    for position in range(20, 35):
        frame.loc[frame.index[position], "high"] = 101.0
    frame.loc[frame.index[25], "high"] = 110.0
    frame.loc[frame.index[25], "volume"] = 400.0
    set_indicator_row(frame, 27, atr=2.0, ema9=100.0, ema21=100.2, ema50=100.4, close=99.0)
    assert volume_confirmed_ema_break(frame, 27, "SHORT", volume_period=20, multiplier=1.8, lookback=5)
    frame.loc[frame.index[25], "volume"] = 100.0
    assert not volume_confirmed_ema_break(frame, 27, "SHORT", volume_period=20, multiplier=1.8, lookback=5)


def test_utad_fakeout_detects_parabolic_retrace_then_failed_bounce():
    frame = indicator_frame(20)
    frame["atr"] = 1.0
    frame["ema9"] = 100.0
    frame["ema21"] = 100.0
    frame["ema50"] = 100.0
    frame["ema_spread"] = 0.0
    frame["ema_spread_atr"] = 0.0
    frame["clustered"] = True
    frame["extension_atr"] = 0.0
    frame.loc[frame.index[5], ["open", "close"]] = [109.0, 110.0]
    frame.loc[frame.index[6], ["open", "close"]] = [106.0, 105.0]
    frame.loc[frame.index[7], ["open", "close"]] = [103.0, 102.0]
    frame.loc[frame.index[10], ["open", "high", "low", "close"]] = [102.0, 103.0, 99.0, 102.0]
    frame.loc[frame.index[11], "high"] = 104.0
    frame.loc[frame.index[12], ["open", "high", "low", "close"]] = [104.0, 106.0, 98.0, 99.0]
    assert utad_fakeout(frame, 12, "SHORT", threshold_atr=4.0)
    frame.loc[frame.index[12], "high"] = 103.0
    assert not utad_fakeout(frame, 12, "SHORT", threshold_atr=4.0)


def test_option_levels_are_symbol_fresh_and_fail_closed():
    frame = indicator_frame()
    frame.loc[frame.index[59], "high"] = 110.0
    frame.loc[frame.index[60], "close"] = 104.0
    levels = OptionLevels("EURUSD", 105.0, 90.0, NOW.timestamp() - 60, max_pain=90.0)
    assert option_levels_allows(levels, "EURUSD", frame, 60, "SHORT", NOW.timestamp(), entry=104.0, stop=110.0)
    assert not option_levels_allows(levels, "GBPUSD", frame, 60, "SHORT", NOW.timestamp())
    assert not option_levels_allows(levels, "EURUSD", frame, 60, "SHORT", NOW.timestamp() + 1000)
    assert not option_levels_allows(None, "EURUSD", frame, 60, "SHORT", NOW.timestamp())
    assert not option_levels_allows(levels, "EURUSD", frame, 60, "SHORT", NOW.timestamp(), entry=95.0, stop=100.0)


def test_apply_filters_returns_all_rejection_reasons():
    frame = indicator_frame()
    signal = Signal("cube", "LONG", 60, 59, 99.0, 10.0, symbol="EURUSD")
    decision = apply_hybrid_filters(
        frame,
        signal,
        HybridFilterConfig(use_clustered_ema=True, use_ema_pullback=True, use_option_levels=True, symbol="EURUSD"),
        now=NOW.timestamp(),
    )
    assert not decision.allowed
    assert "CLUSTERED_EMA" in decision.reasons
    assert "EMA_PULLBACK" in decision.reasons
    assert "OPTION_LEVELS" in decision.reasons
