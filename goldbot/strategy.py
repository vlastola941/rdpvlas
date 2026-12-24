import numpy as np
import pandas as pd

from .config import StrategyConfig
from .indicators import adx, atr, ema, rsi


def in_session(timestamp, config: StrategyConfig) -> bool:
    value = pd.Timestamp(timestamp)
    if value.tzinfo is None:
        value = value.tz_localize("UTC")
    else:
        value = value.tz_convert("UTC")
    if config.weekdays_only and value.weekday() >= 5:
        return False
    if config.start_hour_utc <= config.end_hour_utc:
        return config.start_hour_utc <= value.hour < config.end_hour_utc
    return value.hour >= config.start_hour_utc or value.hour < config.end_hour_utc


def add_indicators(frame: pd.DataFrame, config: StrategyConfig) -> pd.DataFrame:
    data = frame.copy().sort_index()
    data["fast_ema"] = ema(data["close"], config.fast_ema_period)
    data["adx"] = adx(data, config.adx_period)
    data["rsi"] = rsi(data["close"], config.rsi_period)
    data["atr"] = atr(data, config.atr_period)
    return data


def closed_h1(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.resample("1h").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    )
    result = result.dropna(subset=["open", "high", "low", "close"])
    result.index = result.index + pd.Timedelta(hours=1)
    return result


def align_h1(frame: pd.DataFrame, config: StrategyConfig) -> pd.DataFrame:
    h1 = closed_h1(frame)
    result = pd.DataFrame(index=frame.index, columns=["h1_close", "h1_ema", "h1_ema_prev"], dtype=float)
    if h1.empty:
        return result
    h1["h1_ema"] = ema(h1["close"], config.h1_ema_period)
    h1["h1_ema_prev"] = h1["h1_ema"].shift(1)
    close_times = (frame.index + pd.Timedelta(minutes=15)).asi8
    h1_times = h1.index.asi8
    positions = np.searchsorted(h1_times, close_times, side="right") - 1
    valid = positions >= 0
    for column in ["close", "h1_ema", "h1_ema_prev"]:
        values = np.full(len(frame), np.nan)
        source = h1[column].to_numpy()
        values[valid] = source[positions[valid]]
        target = "h1_close" if column == "close" else column
        result[target] = values
    return result


def generate_signals(frame: pd.DataFrame, config: StrategyConfig) -> pd.DataFrame:
    data = add_indicators(frame, config)
    data["prior_high"] = data["high"].shift(1).rolling(
        config.breakout_lookback, min_periods=config.breakout_lookback
    ).max()
    data["prior_low"] = data["low"].shift(1).rolling(
        config.breakout_lookback, min_periods=config.breakout_lookback
    ).min()
    h1_values = align_h1(data, config)
    signals = pd.DataFrame("", index=data.index, columns=["side", "reason"])
    for column in ["adx", "rsi", "atr", "fast_ema"]:
        signals[column] = data[column]

    for position in range(1, len(data)):
        row = data.iloc[position]
        previous = data.iloc[position - 1]
        required = [row["fast_ema"], row["adx"], row["rsi"], row["atr"], row["prior_high"], row["prior_low"]]
        if any(pd.isna(value) for value in required) or pd.isna(previous["fast_ema"]):
            continue
        close_time = data.index[position] + pd.Timedelta(minutes=15)
        entry_time = data.index[position + 1] if position + 1 < len(data) else close_time
        if not in_session(entry_time, config):
            continue
        h1_row = h1_values.iloc[position]
        if any(pd.isna(value) for value in h1_row):
            continue
        h1_bullish = (
            h1_row["h1_close"] > h1_row["h1_ema"]
            and h1_row["h1_ema"] > h1_row["h1_ema_prev"]
        )
        h1_bearish = (
            h1_row["h1_close"] < h1_row["h1_ema"]
            and h1_row["h1_ema"] < h1_row["h1_ema_prev"]
        )
        ema_cross_long = previous["close"] <= previous["fast_ema"] and row["close"] > row["fast_ema"]
        ema_cross_short = previous["close"] >= previous["fast_ema"] and row["close"] < row["fast_ema"]
        breakout_long = row["close"] > row["prior_high"]
        breakout_short = row["close"] < row["prior_low"]
        if config.entry_mode == "breakout":
            entry_long = breakout_long
            entry_short = breakout_short
        elif config.entry_mode == "pullback":
            entry_long = ema_cross_long
            entry_short = ema_cross_short
        else:
            entry_long = ema_cross_long or breakout_long
            entry_short = ema_cross_short or breakout_short
        rsi_long = row["rsi"] > 50 if config.use_rsi_filter else True
        rsi_short = row["rsi"] < 50 if config.use_rsi_filter else True
        long_condition = (
            h1_bullish
            and row["close"] > row["fast_ema"]
            and row["adx"] >= config.adx_min
            and rsi_long
            and entry_long
        )
        short_condition = (
            h1_bearish
            and row["close"] < row["fast_ema"]
            and row["adx"] >= config.adx_min
            and rsi_short
            and entry_short
        )
        timestamp = data.index[position]
        if long_condition:
            reason = "EMA cross" if ema_cross_long else "Donchian breakout"
            signals.at[timestamp, "side"] = "LONG"
            signals.at[timestamp, "reason"] = reason
        elif short_condition:
            reason = "EMA cross" if ema_cross_short else "Donchian breakout"
            signals.at[timestamp, "side"] = "SHORT"
            signals.at[timestamp, "reason"] = reason
    return signals
