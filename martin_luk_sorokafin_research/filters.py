from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

import numpy as np
import pandas as pd

from .indicators import ensure_indicators, prepare_frame, volume_spike


@dataclass(frozen=True)
class HybridFilterConfig:
    use_clustered_ema: bool = False
    use_ema_pullback: bool = False
    use_parabolic_guard: bool = False
    use_slow_scale_risk: bool = False
    use_volume_confirmation: bool = False
    use_utad_fakeout: bool = False
    use_option_levels: bool = False
    max_ema_spread_atr: float = 1.0
    parabolic_atr: float = 4.0
    volume_multiplier: float = 1.8
    volume_period: int = 20
    atr_period: int = 14
    symbol: str = ""
    option_max_age_seconds: int = 900
    option_min_reward_r: float = 1.5
    use_closing_range: bool = False
    closing_range_threshold: float = 0.8
    use_regime_filter: bool = False
    regime_period: int = 200

    def __post_init__(self):
        if self.max_ema_spread_atr < 0 or self.parabolic_atr <= 0 or self.volume_multiplier <= 0:
            raise ValueError("invalid Martin Luk filter thresholds")
        if self.volume_period < 1 or self.atr_period < 1 or self.option_max_age_seconds < 0 or self.option_min_reward_r <= 0:
            raise ValueError("invalid Martin Luk lookback or option settings")
        if self.regime_period < 2:
            raise ValueError("regime period must be at least two bars")
        if not 0 < self.closing_range_threshold <= 1:
            raise ValueError("closing range threshold must be between zero and one")


@dataclass(frozen=True)
class OptionLevels:
    symbol: str
    call_wall: float
    put_wall: float
    fetched_at: float | datetime
    max_pain: float | None = None
    expiration_timestamp: float | None = None


@dataclass(frozen=True)
class FilterDecision:
    allowed: bool
    reasons: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return self.allowed


def _direction(value: str) -> str:
    normalized = value.upper()
    if normalized in {"LONG", "BUY"}:
        return "LONG"
    if normalized in {"SHORT", "SELL"}:
        return "SHORT"
    raise ValueError("direction must be LONG or SHORT")


def _timestamp(value: Any) -> float:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.timestamp()
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("invalid timestamp")
    if result > 1e12:
        result /= 1000.0
    return result


def _valid_indicator(row, name: str) -> bool:
    value = float(row[name])
    return math.isfinite(value) and value > 0


def clustered_ema_allows(frame: pd.DataFrame, index: int, direction: str, max_spread_atr: float = 1.0, atr_period: int = 14) -> bool:
    direction = _direction(direction)
    if index < 0 or index >= len(frame) or max_spread_atr < 0:
        return False
    data = ensure_indicators(frame, atr_period)
    row = data.iloc[index]
    if not _valid_indicator(row, "atr") or not all(_valid_indicator(row, name) for name in ("ema9", "ema21", "ema50")):
        return False
    compressed = float(row["ema_spread_atr"]) <= max_spread_atr
    if index > 0:
        previous = data.iloc[index - 1]
        compressed = compressed or (
            _valid_indicator(previous, "atr")
            and float(previous["ema_spread_atr"]) <= max_spread_atr
        )
    close = float(row["close"])
    exit_direction = close > float(row["ema9"]) if direction == "LONG" else close < float(row["ema9"])
    return compressed and exit_direction


def ema_pullback_reclaim(frame: pd.DataFrame, index: int, direction: str, atr_period: int = 14) -> bool:
    direction = _direction(direction)
    if index < 1 or index >= len(frame):
        return False
    data = ensure_indicators(frame, atr_period)
    previous = data.iloc[index - 1]
    current = data.iloc[index]
    if not all(_valid_indicator(item, name) for item in (previous, current) for name in ("ema9", "ema21")):
        return False
    previous_zone_low = min(float(previous["ema9"]), float(previous["ema21"]))
    previous_zone_high = max(float(previous["ema9"]), float(previous["ema21"]))
    previous_low = float(previous["low"])
    previous_high = float(previous["high"])
    touched = previous_low <= previous_zone_high and previous_high >= previous_zone_low
    if direction == "LONG":
        return touched and float(current["close"]) > float(current["ema9"])
    return touched and float(current["close"]) < float(current["ema9"])


def closing_range_allows(frame: pd.DataFrame, index: int, direction: str, threshold: float = 0.8) -> bool:
    direction = _direction(direction)
    if index < 0 or index >= len(frame) or not 0 < threshold <= 1:
        return False
    row = prepare_frame(frame).iloc[index]
    high = float(row["high"])
    low = float(row["low"])
    close = float(row["close"])
    range_ = high - low
    if range_ <= 0:
        return False
    if direction == "LONG":
        return (close - low) / range_ >= threshold
    return (high - close) / range_ >= threshold


def regime_allows(frame: pd.DataFrame, index: int, direction: str, period: int = 200) -> bool:
    direction = _direction(direction)
    if index < 0 or index >= len(frame) or period < 2 or index + 1 < period:
        return False
    data = prepare_frame(frame)
    close = float(data["close"].iloc[index])
    sma = float(data["close"].iloc[index + 1 - period : index + 1].mean())
    if not math.isfinite(sma) or sma <= 0:
        return False
    if direction == "LONG":
        return close > sma
    return close < sma


def parabolic_extension_atr(frame: pd.DataFrame, index: int, atr_period: int = 14) -> float:
    if index < 0 or index >= len(frame):
        return float("nan")
    data = ensure_indicators(frame, atr_period)
    row = data.iloc[index]
    if not _valid_indicator(row, "atr") or not _valid_indicator(row, "ema50"):
        return float("nan")
    return (float(row["close"]) - float(row["ema50"])) / float(row["atr"])


def parabolic_overheated(frame: pd.DataFrame, index: int, threshold_atr: float = 4.0, atr_period: int = 14) -> bool:
    if threshold_atr <= 0:
        return False
    extension = parabolic_extension_atr(frame, index, atr_period)
    return math.isfinite(extension) and abs(extension) > threshold_atr


def parabolic_reversal_confirmation(frame: pd.DataFrame, index: int, direction: str, atr_period: int = 14) -> bool:
    direction = _direction(direction)
    if index < 1 or index >= len(frame):
        return False
    data = ensure_indicators(frame, atr_period)
    current = data.iloc[index]
    if not all(_valid_indicator(current, name) for name in ("ema9", "ema21", "atr")):
        return False
    previous = data.iloc[max(0, index - 3) : index]
    if previous.empty:
        return False
    if direction == "SHORT":
        return (
            float(current["close"]) < float(current["ema9"])
            and float(current["close"]) < float(current["ema21"])
            and float(current["low"]) < float(previous["low"].min())
        )
    return (
        float(current["close"]) > float(current["ema9"])
        and float(current["close"]) > float(current["ema21"])
        and float(current["high"]) > float(previous["high"].max())
    )


def parabolic_guard_allows(frame: pd.DataFrame, index: int, direction: str, threshold_atr: float = 4.0, atr_period: int = 14) -> bool:
    direction = _direction(direction)
    if threshold_atr <= 0:
        return False
    extension = parabolic_extension_atr(frame, index, atr_period)
    if not math.isfinite(extension):
        return False
    if abs(extension) <= threshold_atr:
        return True
    if direction == "LONG" and extension > threshold_atr:
        return False
    if direction == "SHORT" and extension < -threshold_atr:
        return False
    return parabolic_reversal_confirmation(frame, index, direction, atr_period)


def volume_confirmed_ema_break(
    frame: pd.DataFrame,
    index: int,
    direction: str,
    volume_period: int = 20,
    multiplier: float = 1.8,
    lookback: int = 5,
    atr_period: int = 14,
) -> bool:
    direction = _direction(direction)
    if index < 2 or lookback < 1 or index >= len(frame):
        return False
    data = ensure_indicators(frame, atr_period)
    current = data.iloc[index]
    if not _valid_indicator(current, "ema9"):
        return False
    candidates = list(range(max(0, index - lookback), index))
    if not candidates:
        return False
    if direction == "SHORT":
        peak = max(candidates, key=lambda item: float(data.iloc[item]["high"]))
        broken = float(current["close"]) < float(current["ema9"])
    else:
        peak = min(candidates, key=lambda item: float(data.iloc[item]["low"]))
        broken = float(current["close"]) > float(current["ema9"])
    return broken and volume_spike(data, peak, volume_period, multiplier)


def utad_fakeout(
    frame: pd.DataFrame,
    index: int,
    direction: str = "SHORT",
    threshold_atr: float = 4.0,
    lookback: int = 12,
    atr_period: int = 14,
) -> bool:
    direction = _direction(direction)
    if index < 3 or lookback < 3 or threshold_atr <= 0 or index >= len(frame):
        return False
    data = ensure_indicators(frame, atr_period)
    current = data.iloc[index]
    if not all(_valid_indicator(current, name) for name in ("ema9", "ema21", "atr")):
        return False
    start = max(1, index - lookback)
    for retrace in range(start, index):
        retrace_row = data.iloc[retrace]
        if not all(_valid_indicator(retrace_row, name) for name in ("ema21", "ema50", "atr")):
            continue
        extension_start = max(1, retrace - lookback)
        extension_found = False
        for extension in range(extension_start, retrace):
            extension_row = data.iloc[extension]
            if not _valid_indicator(extension_row, "atr") or not _valid_indicator(extension_row, "ema50"):
                continue
            extension_value = (float(extension_row["close"]) - float(extension_row["ema50"])) / float(extension_row["atr"])
            if direction == "SHORT" and extension_value <= threshold_atr:
                continue
            if direction == "LONG" and extension_value >= -threshold_atr:
                continue
            wave = data.iloc[extension + 1 : retrace + 1]
            if wave.empty:
                continue
            if direction == "SHORT" and not (wave["close"] < wave["open"]).any():
                continue
            if direction == "LONG" and not (wave["close"] > wave["open"]).any():
                continue
            extension_found = True
            break
        if not extension_found:
            continue
        if direction == "SHORT":
            if float(retrace_row["low"]) > min(float(retrace_row["ema21"]), float(retrace_row["ema50"])):
                continue
            bounce = data.iloc[retrace:index]
            if bounce.empty or float(current["high"]) <= float(bounce["high"].max()):
                continue
            if float(current["close"]) < float(current["ema9"]) and float(current["close"]) < float(current["ema21"]):
                return True
        else:
            if float(retrace_row["high"]) < max(float(retrace_row["ema21"]), float(retrace_row["ema50"])):
                continue
            bounce = data.iloc[retrace:index]
            if bounce.empty or float(current["low"]) >= float(bounce["low"].min()):
                continue
            if float(current["close"]) > float(current["ema9"]) and float(current["close"]) > float(current["ema21"]):
                return True
    return False


def option_levels_allows(
    levels: OptionLevels | None,
    symbol: str,
    frame: pd.DataFrame,
    index: int,
    direction: str,
    now: Any = None,
    max_age_seconds: int = 900,
    min_reward_r: float = 1.5,
    entry: float | None = None,
    stop: float | None = None,
) -> bool:
    direction = _direction(direction)
    if levels is None or index < 1 or index >= len(frame) or max_age_seconds < 0:
        return False
    if levels.symbol.upper() != symbol.upper() or not math.isfinite(levels.call_wall) or not math.isfinite(levels.put_wall):
        return False
    if levels.call_wall <= 0 or levels.put_wall <= 0:
        return False
    try:
        fetched = _timestamp(levels.fetched_at)
        current = time.time() if now is None else _timestamp(now)
    except (TypeError, ValueError):
        return False
    if current < fetched or current - fetched > max_age_seconds:
        return False
    data = ensure_indicators(frame)
    previous = data.iloc[index - 1]
    current_row = data.iloc[index]
    if direction == "SHORT":
        confirmed = float(previous["high"]) >= levels.call_wall and float(current_row["close"]) < levels.call_wall
    else:
        confirmed = float(previous["low"]) <= levels.put_wall and float(current_row["close"]) > levels.put_wall
    if not confirmed:
        return False
    if levels.max_pain is not None and entry is not None and stop is not None:
        if not math.isfinite(levels.max_pain) or levels.max_pain <= 0 or entry <= 0 or stop <= 0:
            return False
        risk = abs(entry - stop)
        if risk <= 0:
            return False
        reward = entry - levels.max_pain if direction == "SHORT" else levels.max_pain - entry
        if reward < min_reward_r * risk:
            return False
    return True


def _option_for_signal(option_levels: Any, signal: Any, config: HybridFilterConfig) -> OptionLevels | None:
    if option_levels is None:
        return None
    if isinstance(option_levels, OptionLevels):
        return option_levels
    if not isinstance(option_levels, Mapping):
        return None
    symbol = getattr(signal, "symbol", "") or config.symbol
    if not symbol and len(option_levels) == 1:
        return next(iter(option_levels.values()))
    return option_levels.get(symbol)


def _apply_hybrid_filters_unchecked(
    frame: pd.DataFrame,
    signal: Any,
    config: HybridFilterConfig | None = None,
    option_levels: Any = None,
    now: Any = None,
    entry: float | None = None,
    stop: float | None = None,
) -> FilterDecision:
    config = config or HybridFilterConfig()
    index = int(getattr(signal, "signal_index"))
    direction = _direction(getattr(signal, "direction"))
    symbol = getattr(signal, "symbol", "") or config.symbol
    reasons: list[str] = []
    if config.use_clustered_ema and not clustered_ema_allows(frame, index, direction, config.max_ema_spread_atr, config.atr_period):
        reasons.append("CLUSTERED_EMA")
    if config.use_ema_pullback and not ema_pullback_reclaim(frame, index, direction, config.atr_period):
        reasons.append("EMA_PULLBACK")
    if config.use_closing_range and not closing_range_allows(frame, index, direction, config.closing_range_threshold):
        reasons.append("CLOSING_RANGE")
    if config.use_regime_filter and not regime_allows(frame, index, direction, config.regime_period):
        reasons.append("REGIME_FILTER")
    if config.use_parabolic_guard and not parabolic_guard_allows(frame, index, direction, config.parabolic_atr, config.atr_period):
        reasons.append("PARABOLIC_GUARD")
    if config.use_volume_confirmation and not volume_confirmed_ema_break(
        frame,
        index,
        direction,
        config.volume_period,
        config.volume_multiplier,
        atr_period=config.atr_period,
    ):
        reasons.append("VOLUME_CONFIRMATION")
    if config.use_utad_fakeout and not utad_fakeout(frame, index, direction, config.parabolic_atr, atr_period=config.atr_period):
        reasons.append("UTAD_FAKEOUT")
    if config.use_option_levels:
        levels = _option_for_signal(option_levels, signal, config)
        if not option_levels_allows(
            levels,
            symbol,
            frame,
            index,
            direction,
            now,
            config.option_max_age_seconds,
            config.option_min_reward_r,
            entry,
            stop,
        ):
            reasons.append("OPTION_LEVELS")
    return FilterDecision(not reasons, tuple(reasons))


def apply_hybrid_filters(
    frame: pd.DataFrame,
    signal: Any,
    config: HybridFilterConfig | None = None,
    option_levels: Any = None,
    now: Any = None,
    entry: float | None = None,
    stop: float | None = None,
) -> FilterDecision:
    try:
        return _apply_hybrid_filters_unchecked(frame, signal, config, option_levels, now, entry, stop)
    except (AttributeError, KeyError, TypeError, ValueError, IndexError):
        return FilterDecision(False, ("INVALID_DATA",))


filter_signal = apply_hybrid_filters
