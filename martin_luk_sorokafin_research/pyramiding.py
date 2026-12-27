from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class PyramidingConfig:
    enabled: bool = False
    trigger: str = "ATR"
    atr_trigger: float = 1.0
    r_trigger: float = 1.0
    add_fraction: float = 0.5
    max_additions: int = 1

    def __post_init__(self):
        if self.trigger not in {"ATR", "R", "ANY"}:
            raise ValueError("pyramiding trigger must be ATR, R or ANY")
        if self.atr_trigger <= 0 or self.r_trigger <= 0:
            raise ValueError("pyramiding triggers must be positive")
        if not 0 < self.add_fraction <= 1 or self.max_additions < 0:
            raise ValueError("invalid pyramiding size or addition limit")


def pyramid_trigger_reached(
    direction: str,
    entry: float,
    stop: float,
    favorable_extreme: float,
    atr: float,
    config: PyramidingConfig | None = None,
) -> bool:
    config = config or PyramidingConfig()
    if direction not in {"LONG", "SHORT"} or min(entry, stop, favorable_extreme, atr) <= 0:
        return False
    risk = abs(entry - stop)
    if risk <= 0:
        return False
    sign = 1 if direction == "LONG" else -1
    profit = sign * (favorable_extreme - entry)
    if profit <= 0:
        return False
    atr_reached = profit >= config.atr_trigger * atr
    r_reached = profit / risk >= config.r_trigger
    if config.trigger == "ATR":
        return atr_reached
    if config.trigger == "R":
        return r_reached
    return atr_reached or r_reached


def weighted_entry(entry: float, quantity: float, add_price: float, add_quantity: float) -> float:
    if min(entry, quantity, add_price, add_quantity) <= 0:
        raise ValueError("invalid pyramiding entry")
    total = quantity + add_quantity
    return (entry * quantity + add_price * add_quantity) / total


def pyramid_add_quantity(original_quantity: float, config: PyramidingConfig, volume_step: float = 0.001) -> float:
    if original_quantity <= 0 or volume_step <= 0:
        return 0.0
    requested = original_quantity * config.add_fraction
    quantity = math.floor((requested + 1e-12) / volume_step) * volume_step
    return round(quantity, max(0, min(12, int(round(-math.log10(volume_step))) + 2)))
