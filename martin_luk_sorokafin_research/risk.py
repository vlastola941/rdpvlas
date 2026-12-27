from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class AntiTiltConfig:
    enabled: bool = False
    loss_streak: int = 3
    risk_multiplier: float = 0.5

    def __post_init__(self):
        if self.loss_streak < 1 or not 0 < self.risk_multiplier <= 1:
            raise ValueError("invalid anti-tilt configuration")


@dataclass(frozen=True)
class SlowScaleConfig:
    base_risk_pct: float = 1.0
    reduced_risk_pct: float = 0.5
    win_streak: int = 3
    equity_growth_pct: float = 5.0

    def __post_init__(self):
        if self.base_risk_pct <= 0 or self.reduced_risk_pct <= 0 or self.reduced_risk_pct > self.base_risk_pct:
            raise ValueError("invalid slow-scale risk percentages")
        if self.win_streak < 1 or self.equity_growth_pct < 0:
            raise ValueError("invalid slow-scale thresholds")


def scaled_risk_percent(
    consecutive_wins: int,
    equity: float,
    reference_equity: float,
    config: SlowScaleConfig | None = None,
) -> float:
    config = config or SlowScaleConfig()
    if consecutive_wins < 0 or equity <= 0 or reference_equity <= 0:
        raise ValueError("invalid risk state")
    threshold = reference_equity * (1.0 + config.equity_growth_pct / 100.0)
    if consecutive_wins >= config.win_streak or equity > threshold:
        return config.reduced_risk_pct
    return config.base_risk_pct


def calculate_position_size(
    equity: float,
    entry_price: float,
    stop_price: float,
    risk_percent: float,
    contract_size: float = 1.0,
    volume_step: float = 0.001,
    min_volume: float = 0.001,
    max_volume: float = 100.0,
    fee_bps: float = 0.0,
    slippage_bps: float = 0.0,
    spread_bps: float = 0.0,
) -> float:
    if min(equity, entry_price, stop_price, risk_percent, contract_size, volume_step, min_volume) <= 0:
        return 0.0
    if max_volume < min_volume or min(fee_bps, slippage_bps, spread_bps) < 0:
        return 0.0
    stop_distance = abs(entry_price - stop_price)
    if stop_distance <= 0:
        return 0.0
    notional = entry_price * contract_size
    estimated_cost = stop_distance * contract_size + 2 * notional * (fee_bps + slippage_bps + spread_bps) / 10000
    if estimated_cost <= 0:
        return 0.0
    requested = equity * risk_percent / 100.0 / estimated_cost
    quantity = math.floor((requested + 1e-12) / volume_step) * volume_step
    quantity = min(quantity, max_volume)
    if quantity < min_volume:
        return 0.0
    digits = max(0, min(12, int(round(-math.log10(volume_step))) + 2))
    return round(quantity, digits)


class RiskTracker:
    def __init__(self, config: SlowScaleConfig, initial_equity: float, anti_tilt: AntiTiltConfig | None = None):
        if initial_equity <= 0:
            raise ValueError("initial equity must be positive")
        self.config = config
        self.anti_tilt = anti_tilt or AntiTiltConfig()
        self.initial_equity = float(initial_equity)
        self.equity = float(initial_equity)
        self.consecutive_wins = 0
        self.consecutive_losses = 0
        self.anti_tilt_active = False

    def sync_equity(self, equity: float):
        if equity <= 0:
            raise ValueError("equity must be positive")
        self.equity = float(equity)

    def register_round_trip(self, pnl: float):
        if pnl > 0:
            self.consecutive_wins += 1
            self.consecutive_losses = 0
            self.anti_tilt_active = False
        elif pnl < 0:
            self.consecutive_wins = 0
            self.consecutive_losses += 1
            if self.anti_tilt.enabled and self.consecutive_losses >= self.anti_tilt.loss_streak:
                self.anti_tilt_active = True
        else:
            self.consecutive_wins = 0

    def risk_percent(self, use_slow_scale: bool = True) -> float:
        risk = scaled_risk_percent(self.consecutive_wins, self.equity, self.initial_equity, self.config) if use_slow_scale else self.config.base_risk_pct
        if self.anti_tilt_active:
            risk *= self.anti_tilt.risk_multiplier
        return risk
