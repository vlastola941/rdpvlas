from __future__ import annotations

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = {"open", "high", "low", "close"}
INDICATOR_COLUMNS = {"ema9", "ema21", "ema50", "atr", "ema_spread", "ema_spread_atr", "clustered", "extension_atr"}


def prepare_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("OHLC frame is empty")
    if not REQUIRED_COLUMNS.issubset(frame.columns):
        raise ValueError("OHLC frame is missing required columns")
    if frame.index.has_duplicates:
        raise ValueError("OHLC timestamps must be unique")
    data = frame.sort_index().copy()
    for column in REQUIRED_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="raise")
    if data[list(REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError("OHLC values cannot be NaN")
    return data


def ema(values: pd.Series, period: int) -> pd.Series:
    if period < 1:
        raise ValueError("EMA period must be positive")
    return values.astype(float).ewm(span=period, adjust=False, min_periods=period).mean()


def true_range(frame: pd.DataFrame) -> pd.Series:
    previous_close = frame["close"].shift(1)
    return pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)


def atr(frame: pd.DataFrame, period: int = 14) -> pd.Series:
    if period < 1:
        raise ValueError("ATR period must be positive")
    return true_range(frame).ewm(alpha=1 / period, adjust=False, min_periods=1).mean()


def add_indicators(frame: pd.DataFrame, atr_period: int = 14) -> pd.DataFrame:
    data = prepare_frame(frame)
    data["ema9"] = ema(data["close"], 9)
    data["ema21"] = ema(data["close"], 21)
    data["ema50"] = ema(data["close"], 50)
    data["atr"] = atr(data, atr_period)
    data["ema_spread"] = data[["ema9", "ema21", "ema50"]].max(axis=1) - data[["ema9", "ema21", "ema50"]].min(axis=1)
    data["ema_spread_atr"] = data["ema_spread"] / data["atr"].replace(0, np.nan)
    data["clustered"] = data["ema_spread_atr"].le(1.0) & data["atr"].gt(0)
    data["extension_atr"] = (data["close"] - data["ema50"]) / data["atr"].replace(0, np.nan)
    return data


def ensure_indicators(frame: pd.DataFrame, atr_period: int = 14) -> pd.DataFrame:
    if INDICATOR_COLUMNS.issubset(frame.columns):
        return frame
    return add_indicators(frame, atr_period)


def calculate_emas(frame: pd.DataFrame) -> pd.DataFrame:
    data = add_indicators(frame)
    return data[["ema9", "ema21", "ema50"]]


def clustered_ema(frame: pd.DataFrame, max_spread_atr: float = 1.0, atr_period: int = 14) -> pd.DataFrame:
    if max_spread_atr < 0:
        raise ValueError("max spread cannot be negative")
    data = add_indicators(frame, atr_period)
    data["clustered"] = data["ema_spread_atr"].le(max_spread_atr) & data["atr"].gt(0)
    return data


def volume_series(frame: pd.DataFrame) -> pd.Series | None:
    for column in ("tick_volume", "volume", "real_volume"):
        if column in frame.columns:
            return pd.to_numeric(frame[column], errors="coerce")
    return None


def volume_spike(frame: pd.DataFrame, index: int, period: int = 20, multiplier: float = 1.8) -> bool:
    if period < 1 or multiplier <= 0 or index < period - 1 or index >= len(frame):
        return False
    volumes = volume_series(frame)
    if volumes is None:
        return False
    window = volumes.iloc[index - period + 1 : index + 1]
    if len(window) != period or window.isna().any() or window.iloc[-1] <= 0:
        return False
    average = float(window.mean())
    return average > 0 and float(window.iloc[-1]) >= multiplier * average
