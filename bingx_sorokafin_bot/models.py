from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import StrategyConfig


@dataclass(frozen=True)
class Signal:
    model: str
    direction: str
    entry_mode: str
    limit_price: float | None
    stop: float
    target_offset: float
    signal_index: int
    setup_index: int


@dataclass
class CubeSetup:
    direction: str
    engulfing_index: int
    engulfing_high: float
    engulfing_low: float
    local_extreme: float


@dataclass
class LiquiditySetup:
    direction: str
    impulse_index: int
    impulse_high: float
    impulse_low: float
    body_high: float
    body_low: float
    wave_height: float


def body_range(row) -> tuple[float, float]:
    return min(float(row["open"]), float(row["close"])), max(float(row["open"]), float(row["close"]))


def candle_color(row) -> int:
    if float(row["close"]) > float(row["open"]):
        return 1
    if float(row["close"]) < float(row["open"]):
        return -1
    return 0


def calculate_indicators(frame: pd.DataFrame, config: StrategyConfig) -> pd.DataFrame:
    data = frame.copy()
    previous_close = data["close"].shift(1)
    true_range = pd.concat(
        [
            data["high"] - data["low"],
            (data["high"] - previous_close).abs(),
            (data["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    data["atr"] = true_range.rolling(config.atr_period, min_periods=config.atr_period).mean()
    up_move = data["high"].diff()
    down_move = -data["low"].diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    smooth = config.atr_period
    plus_di = 100 * plus_dm.ewm(alpha=1 / smooth, adjust=False).mean() / data["atr"].replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / smooth, adjust=False).mean() / data["atr"].replace(0, np.nan)
    dx = (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan) * 100
    data["adx"] = dx.ewm(alpha=1 / smooth, adjust=False).mean()
    data["ema_fast"] = data["close"].ewm(span=config.fast_ema, adjust=False, min_periods=config.fast_ema).mean()
    data["ema_slow"] = data["close"].ewm(span=config.slow_ema, adjust=False, min_periods=config.slow_ema).mean()
    data["atr_pct"] = data["atr"] / data["close"] * 100
    return data


def regime_allows(direction: str, row, config: StrategyConfig) -> bool:
    if config.min_atr_pct > 0:
        if not np.isfinite(float(row["atr_pct"])) or float(row["atr_pct"]) < config.min_atr_pct:
            return False
    if config.min_adx > 0:
        if not np.isfinite(float(row["adx"])) or float(row["adx"]) < config.min_adx:
            return False
    if config.trend_filter:
        fast = float(row["ema_fast"])
        slow = float(row["ema_slow"])
        if not np.isfinite(fast) or not np.isfinite(slow):
            return False
        if direction == "LONG" and fast <= slow:
            return False
        if direction == "SHORT" and fast >= slow:
            return False
    return True


def detect_engulfing(frame: pd.DataFrame, index: int, config: StrategyConfig, indicators: pd.DataFrame) -> CubeSetup | None:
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
    atr = float(indicators.iloc[index]["atr"])
    if not np.isfinite(atr) or atr <= 0:
        return None
    body_size = abs(float(current["close"]) - float(current["open"]))
    if config.min_body_atr > 0 and body_size < config.min_body_atr * atr:
        return None
    return CubeSetup(
        direction=direction,
        engulfing_index=index,
        engulfing_high=float(current["high"]),
        engulfing_low=float(current["low"]),
        local_extreme=float(current["low"] if direction == "LONG" else current["high"]),
    )


def _cube_signal(setup: CubeSetup, frame: pd.DataFrame, index: int, config: StrategyConfig, indicators: pd.DataFrame) -> Signal | None:
    row = frame.iloc[index]
    atr = float(indicators.iloc[index]["atr"])
    if not np.isfinite(atr) or atr <= 0:
        return None
    if setup.direction == "LONG":
        cube_height = float(row["close"]) - setup.local_extreme
        stop = float(row["low"]) - config.cube_stop_buffer_atr * atr
        limit_price = setup.engulfing_high
    else:
        cube_height = setup.local_extreme - float(row["close"])
        stop = float(row["high"]) + config.cube_stop_buffer_atr * atr
        limit_price = setup.engulfing_low
    if cube_height <= 0:
        return None
    return Signal(
        model="cube",
        direction=setup.direction,
        entry_mode=config.cube_entry_mode,
        limit_price=limit_price if config.cube_entry_mode == "limit" else None,
        stop=stop,
        target_offset=cube_height * config.cube_reward_multiple,
        signal_index=index,
        setup_index=setup.engulfing_index,
    )


def _cube_signals(frame: pd.DataFrame, config: StrategyConfig, indicators: pd.DataFrame) -> dict[int, list[Signal]]:
    output = defaultdict(list)
    setups: dict[str, CubeSetup | None] = {"LONG": None, "SHORT": None}
    for index in range(1, len(frame)):
        row = frame.iloc[index]
        for direction in ("LONG", "SHORT"):
            setup = setups[direction]
            if setup is not None:
                if index - setup.engulfing_index > config.cube_max_wait_bars:
                    setups[direction] = None
                else:
                    if direction == "LONG":
                        setup.local_extreme = min(setup.local_extreme, float(row["low"]))
                        confirmed = float(row["close"]) > setup.engulfing_high
                    else:
                        setup.local_extreme = max(setup.local_extreme, float(row["high"]))
                        confirmed = float(row["close"]) < setup.engulfing_low
                    if confirmed:
                        signal = _cube_signal(setup, frame, index, config, indicators)
                        if signal is not None and regime_allows(direction, indicators.iloc[index], config):
                            output[index].append(signal)
                        setups[direction] = None
            if setups[direction] is None:
                new_setup = detect_engulfing(frame, index, config, indicators)
                if new_setup is not None and new_setup.direction == direction:
                    setups[direction] = new_setup
    return output


def detect_liquidity_impulse(frame: pd.DataFrame, index: int, config: StrategyConfig, indicators: pd.DataFrame) -> LiquiditySetup | None:
    if index < config.liquidity_fractal_bars:
        return None
    row = frame.iloc[index]
    atr = float(indicators.iloc[index]["atr"])
    if not np.isfinite(atr) or atr <= 0:
        return None
    impulse_range = float(row["high"]) - float(row["low"])
    if impulse_range <= config.liquidity_impulse_atr * atr:
        return None
    previous = frame.iloc[index - config.liquidity_fractal_bars : index]
    color = candle_color(row)
    if color == 1 and float(row["high"]) > float(previous["high"].max()):
        direction = "SHORT"
    elif color == -1 and float(row["low"]) < float(previous["low"].min()):
        direction = "LONG"
    else:
        return None
    body_low, body_high = body_range(row)
    return LiquiditySetup(
        direction=direction,
        impulse_index=index,
        impulse_high=float(row["high"]),
        impulse_low=float(row["low"]),
        body_high=body_high,
        body_low=body_low,
        wave_height=impulse_range,
    )


def _liquidity_signal(setup: LiquiditySetup, frame: pd.DataFrame, index: int, config: StrategyConfig, indicators: pd.DataFrame) -> Signal | None:
    row = frame.iloc[index]
    atr = float(indicators.iloc[index]["atr"])
    if not np.isfinite(atr) or atr <= 0:
        return None
    buffer = config.liquidity_stop_buffer_atr * atr
    if setup.direction == "SHORT":
        if float(row["close"]) >= setup.impulse_low:
            return None
        direction = "SHORT"
        limit_price = setup.impulse_low if config.liquidity_use_wick else setup.body_low
        stop = setup.impulse_high + buffer
    else:
        if float(row["close"]) <= setup.impulse_high:
            return None
        direction = "LONG"
        limit_price = setup.impulse_high if config.liquidity_use_wick else setup.body_high
        stop = setup.impulse_low - buffer
    return Signal(
        model="liquidity",
        direction=direction,
        entry_mode=config.liquidity_entry_mode,
        limit_price=limit_price,
        stop=stop,
        target_offset=setup.wave_height,
        signal_index=index,
        setup_index=setup.impulse_index,
    )


def _liquidity_signals(frame: pd.DataFrame, config: StrategyConfig, indicators: pd.DataFrame) -> dict[int, list[Signal]]:
    output = defaultdict(list)
    setups: dict[str, LiquiditySetup | None] = {"LONG": None, "SHORT": None}
    for index in range(len(frame)):
        row = frame.iloc[index]
        for direction in ("LONG", "SHORT"):
            setup = setups[direction]
            if setup is None:
                continue
            if index - setup.impulse_index > config.liquidity_max_wait_bars:
                setups[direction] = None
                continue
            signal = _liquidity_signal(setup, frame, index, config, indicators)
            if signal is not None:
                if regime_allows(direction, indicators.iloc[index], config):
                    output[index].append(signal)
                setups[direction] = None
        if index >= config.liquidity_fractal_bars:
            for direction in ("LONG", "SHORT"):
                if setups[direction] is not None:
                    continue
                setup = detect_liquidity_impulse(frame, index, config, indicators)
                if setup is not None and setup.direction == direction:
                    setups[direction] = setup
    return output


def prepare_signals(frame: pd.DataFrame, config: StrategyConfig) -> tuple[dict[int, list[Signal]], pd.DataFrame]:
    required = {"open", "high", "low", "close"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("OHLC frame is empty or missing columns")
    data = frame.sort_index().copy()
    if data.index.has_duplicates:
        raise ValueError("OHLC timestamps must be unique")
    for column in required:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data = data.dropna(subset=list(required))
    indicators = calculate_indicators(data, config)
    signals = defaultdict(list)
    if config.model in {"cube", "combined"}:
        for index, items in _cube_signals(data, config, indicators).items():
            signals[index].extend(items)
    if config.model in {"liquidity", "combined"}:
        for index, items in _liquidity_signals(data, config, indicators).items():
            signals[index].extend(items)
    ordered = {
        index: sorted(items, key=lambda item: (0 if item.model == "cube" else 1, item.direction))
        for index, items in signals.items()
    }
    return ordered, indicators
