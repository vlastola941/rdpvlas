from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class CrossConfig:
    entry_boundary: str = "close"
    min_body_atr: float = 0.0
    stop_buffer_atr: float = 0.0
    take_profit_r: float = 4.0
    reversal: bool = False

    def __post_init__(self):
        if self.entry_boundary not in {"close", "open"}:
            raise ValueError("entry_boundary must be close or open")
        if self.min_body_atr < 0 or self.stop_buffer_atr < 0 or self.take_profit_r <= 0:
            raise ValueError("invalid cross parameters")


@dataclass(frozen=True)
class CubeConfig:
    entry_mode: str = "market"
    min_body_atr: float = 0.0
    stop_buffer_atr: float = 0.5
    reward_multiple: float = 1.75
    max_wait_bars: int = 12
    trail_atr_mult: float = 1.0
    partial_fraction: float = 0.8

    def __post_init__(self):
        if self.entry_mode not in {"market", "limit"}:
            raise ValueError("entry_mode must be market or limit")
        if self.min_body_atr < 0 or self.stop_buffer_atr < 0 or self.trail_atr_mult <= 0:
            raise ValueError("invalid cube parameters")
        if not 0 < self.partial_fraction < 1 or self.reward_multiple <= 0 or self.max_wait_bars < 1:
            raise ValueError("invalid cube target parameters")


@dataclass(frozen=True)
class CrossSignal:
    direction: str
    entry: float
    stop: float
    target: float
    signal_index: int
    fourth_index: int


@dataclass(frozen=True)
class CubeSignal:
    direction: str
    entry_mode: str
    limit_price: float | None
    stop: float
    cube_height: float
    target_offset: float
    signal_index: int
    engulfing_index: int
    local_extreme: float


@dataclass
class CubeSetup:
    direction: str
    engulfing_index: int
    engulfing_high: float
    engulfing_low: float
    local_extreme: float


def body_range(row) -> tuple[float, float]:
    return min(float(row["open"]), float(row["close"])), max(float(row["open"]), float(row["close"]))


def candle_color(row) -> int:
    if float(row["close"]) > float(row["open"]):
        return 1
    if float(row["close"]) < float(row["open"]):
        return -1
    return 0


def atr_at(frame: pd.DataFrame, index: int, period: int = 14) -> float:
    if index <= 0 or period < 1:
        return 0.0
    start = max(1, index - period + 1)
    values = []
    for current in range(start, index + 1):
        row = frame.iloc[current]
        previous_close = float(frame.iloc[current - 1]["close"])
        values.append(
            max(
                float(row["high"]) - float(row["low"]),
                abs(float(row["high"]) - previous_close),
                abs(float(row["low"]) - previous_close),
            )
        )
    return float(np.mean(values)) if values else 0.0


def detect_cross(frame: pd.DataFrame, index: int, config: CrossConfig, atr_period: int = 14) -> CrossSignal | None:
    if index < 3:
        return None
    rows = [frame.iloc[index - offset] for offset in (3, 2, 1, 0)]
    colors = [candle_color(row) for row in rows]
    if colors[0] == 0 or any(color != colors[0] for color in colors[:3]) or colors[3] == 0 or colors[3] == colors[0]:
        return None
    ranges = [body_range(row) for row in rows]
    combined_low = min(item[0] for item in ranges[:3])
    combined_high = max(item[1] for item in ranges[:3])
    fourth_low, fourth_high = ranges[3]
    if fourth_low > combined_low or fourth_high < combined_high:
        return None
    first_open = float(rows[0]["open"])
    third = rows[2]
    fourth = rows[3]
    if colors[0] == 1:
        if float(fourth["open"]) < float(third["close"]) or float(fourth["close"]) >= first_open:
            return None
        direction = "SELL"
    else:
        if float(fourth["open"]) > float(third["close"]) or float(fourth["close"]) <= first_open:
            return None
        direction = "BUY"
    atr = atr_at(frame, index, atr_period)
    fourth_body = abs(float(fourth["close"]) - float(fourth["open"]))
    if atr <= 0 or (config.min_body_atr > 0 and fourth_body < config.min_body_atr * atr):
        return None
    entry = float(third["close"] if config.entry_boundary == "close" else third["open"])
    if direction == "SELL":
        stop = float(fourth["high"]) + config.stop_buffer_atr * atr
    else:
        stop = float(fourth["low"]) - config.stop_buffer_atr * atr
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    sign = 1 if direction == "BUY" else -1
    target = entry + sign * config.take_profit_r * risk
    return CrossSignal(direction, entry, stop, target, index, index)


def detect_engulfing(frame: pd.DataFrame, index: int, config: CubeConfig, atr_period: int = 14) -> CubeSetup | None:
    if index < 1:
        return None
    previous = frame.iloc[index - 1]
    current = frame.iloc[index]
    previous_low, previous_high = body_range(previous)
    current_low, current_high = body_range(current)
    previous_color = candle_color(previous)
    current_color = candle_color(current)
    direction = None
    if previous_color == 1 and current_color == -1 and current_high >= previous_high and current_low <= previous_low:
        direction = "LONG"
    elif previous_color == -1 and current_color == 1 and current_low <= previous_low and current_high >= previous_high:
        direction = "SHORT"
    if direction is None:
        return None
    atr = atr_at(frame, index, atr_period)
    body_size = abs(float(current["close"]) - float(current["open"]))
    if atr <= 0 or (config.min_body_atr > 0 and body_size < config.min_body_atr * atr):
        return None
    return CubeSetup(
        direction=direction,
        engulfing_index=index,
        engulfing_high=float(current["high"]),
        engulfing_low=float(current["low"]),
        local_extreme=float(current["low"] if direction == "LONG" else current["high"]),
    )


def update_cube_setup(setup: CubeSetup, frame: pd.DataFrame, index: int, config: CubeConfig, atr_period: int = 14) -> CubeSignal | None:
    if index - setup.engulfing_index > config.max_wait_bars:
        return None
    row = frame.iloc[index]
    if setup.direction == "LONG":
        setup.local_extreme = min(setup.local_extreme, float(row["low"]))
        confirmed = float(row["close"]) > setup.engulfing_high
    else:
        setup.local_extreme = max(setup.local_extreme, float(row["high"]))
        confirmed = float(row["close"]) < setup.engulfing_low
    if not confirmed:
        return None
    atr = atr_at(frame, index, atr_period)
    if setup.direction == "LONG":
        cube_height = float(row["close"]) - setup.local_extreme
        stop = setup.local_extreme - config.stop_buffer_atr * atr
        limit_price = setup.engulfing_high
    else:
        cube_height = setup.local_extreme - float(row["close"])
        stop = setup.local_extreme + config.stop_buffer_atr * atr
        limit_price = setup.engulfing_low
    if cube_height <= 0 or atr <= 0:
        return None
    return CubeSignal(
        direction=setup.direction,
        entry_mode=config.entry_mode,
        limit_price=limit_price if config.entry_mode == "limit" else None,
        stop=stop,
        cube_height=cube_height,
        target_offset=cube_height * config.reward_multiple,
        signal_index=index,
        engulfing_index=setup.engulfing_index,
        local_extreme=setup.local_extreme,
    )
