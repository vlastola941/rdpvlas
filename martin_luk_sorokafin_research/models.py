from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .indicators import ensure_indicators


@dataclass(frozen=True)
class ModelConfig:
    atr_period: int = 14
    cube_reward_multiple: float = 1.75
    cube_stop_buffer_atr: float = 0.5
    cube_max_wait_bars: int = 12
    liquidity_impulse_atr: float = 1.5
    liquidity_reward_multiple: float = 1.5
    liquidity_stop_buffer_atr: float = 0.25
    liquidity_fractal_bars: int = 5
    liquidity_max_wait_bars: int = 12
    symbol: str = ""

    def __post_init__(self):
        if self.atr_period < 1 or self.cube_reward_multiple <= 0 or self.cube_stop_buffer_atr < 0 or self.cube_max_wait_bars < 1:
            raise ValueError("invalid Cube configuration")
        if self.liquidity_impulse_atr <= 0 or self.liquidity_reward_multiple <= 0 or self.liquidity_stop_buffer_atr < 0:
            raise ValueError("invalid Liquidity configuration")
        if self.liquidity_fractal_bars < 1 or self.liquidity_max_wait_bars < 1:
            raise ValueError("invalid Liquidity lookback")


@dataclass(frozen=True)
class Signal:
    model: str
    direction: str
    signal_index: int
    setup_index: int
    stop: float
    target_offset: float
    symbol: str = ""
    entry_mode: str = "market"

    def __post_init__(self):
        if self.model not in {"cube", "liquidity"} or self.direction not in {"LONG", "SHORT"}:
            raise ValueError("invalid Sorokafin signal")
        if self.signal_index < 0 or self.setup_index < 0 or self.stop <= 0 or self.target_offset <= 0:
            raise ValueError("invalid signal levels")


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


def detect_engulfing(frame: pd.DataFrame, index: int, config: ModelConfig) -> CubeSetup | None:
    if index < 1:
        return None
    data = ensure_indicators(frame, config.atr_period)
    previous = data.iloc[index - 1]
    current = data.iloc[index]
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
    atr_value = float(current["atr"])
    if atr_value <= 0:
        return None
    return CubeSetup(
        direction=direction,
        engulfing_index=index,
        engulfing_high=current_high,
        engulfing_low=current_low,
        local_extreme=float(current["low"] if direction == "LONG" else current["high"]),
    )


def detect_liquidity_impulse(frame: pd.DataFrame, index: int, config: ModelConfig) -> LiquiditySetup | None:
    if index < config.liquidity_fractal_bars:
        return None
    data = ensure_indicators(frame, config.atr_period)
    row = data.iloc[index]
    atr_value = float(row["atr"])
    if atr_value <= 0 or float(row["high"]) - float(row["low"]) <= config.liquidity_impulse_atr * atr_value:
        return None
    previous = data.iloc[index - config.liquidity_fractal_bars : index]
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
        wave_height=float(row["high"]) - float(row["low"]),
    )


def generate_base_signals(
    frame: pd.DataFrame,
    models: tuple[str, ...] = ("cube", "liquidity"),
    config: ModelConfig | None = None,
) -> list[Signal]:
    config = config or ModelConfig()
    if not models or any(model not in {"cube", "liquidity"} for model in models):
        raise ValueError("models must contain cube and/or liquidity")
    data = ensure_indicators(frame, config.atr_period)
    cube_setups: dict[str, CubeSetup] = {}
    liquidity_setups: dict[str, LiquiditySetup] = {}
    signals: list[Signal] = []
    for index in range(1, len(data)):
        row = data.iloc[index]
        atr_value = float(row["atr"])
        if atr_value <= 0:
            continue
        if "cube" in models:
            for direction in ("LONG", "SHORT"):
                setup = cube_setups.get(direction)
                if setup is not None:
                    if index - setup.engulfing_index > config.cube_max_wait_bars:
                        del cube_setups[direction]
                        setup = None
                    else:
                        if direction == "LONG":
                            setup.local_extreme = min(setup.local_extreme, float(row["low"]))
                            confirmed = float(row["close"]) > setup.engulfing_high
                            height = float(row["close"]) - setup.local_extreme
                            stop = float(row["low"]) - config.cube_stop_buffer_atr * atr_value
                        else:
                            setup.local_extreme = max(setup.local_extreme, float(row["high"]))
                            confirmed = float(row["close"]) < setup.engulfing_low
                            height = setup.local_extreme - float(row["close"])
                            stop = float(row["high"]) + config.cube_stop_buffer_atr * atr_value
                        if confirmed and height > 0 and stop > 0:
                            signals.append(
                                Signal(
                                    model="cube",
                                    direction=direction,
                                    signal_index=index,
                                    setup_index=setup.engulfing_index,
                                    stop=stop,
                                    target_offset=height * config.cube_reward_multiple,
                                    symbol=config.symbol,
                                )
                            )
                            del cube_setups[direction]
                            setup = None
                if setup is None:
                    new_setup = detect_engulfing(data, index, config)
                    if new_setup is not None and new_setup.direction == direction:
                        cube_setups[direction] = new_setup
        if "liquidity" in models:
            for direction in ("LONG", "SHORT"):
                setup = liquidity_setups.get(direction)
                if setup is not None:
                    if index - setup.impulse_index > config.liquidity_max_wait_bars:
                        del liquidity_setups[direction]
                        setup = None
                    else:
                        buffer = config.liquidity_stop_buffer_atr * atr_value
                        if direction == "SHORT":
                            confirmed = float(row["close"]) < setup.impulse_low
                            stop = setup.impulse_high + buffer
                        else:
                            confirmed = float(row["close"]) > setup.impulse_high
                            stop = setup.impulse_low - buffer
                        if confirmed and stop > 0:
                            signals.append(
                                Signal(
                                    model="liquidity",
                                    direction=direction,
                                    signal_index=index,
                                    setup_index=setup.impulse_index,
                                    stop=stop,
                                    target_offset=setup.wave_height * config.liquidity_reward_multiple,
                                    symbol=config.symbol,
                                )
                            )
                            del liquidity_setups[direction]
                            setup = None
                if setup is None:
                    new_setup = detect_liquidity_impulse(data, index, config)
                    if new_setup is not None and new_setup.direction == direction:
                        liquidity_setups[direction] = new_setup
    return sorted(signals, key=lambda signal: (signal.signal_index, signal.model, signal.direction))


prepare_signals = generate_base_signals
