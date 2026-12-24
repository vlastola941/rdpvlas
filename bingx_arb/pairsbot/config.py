from dataclasses import dataclass


@dataclass(frozen=True)
class PairConfig:
    name: str = "BTC_ETH"
    symbol_a: str = "ETH/USDT"
    symbol_b: str = "BTC/USDT"
    lookback: int = 144
    min_correlation: float = 0.80
    coint_p_max: float = 0.05
    entry_z: float = 2.1
    exit_z: float = 0.0
    stop_z: float = 3.6
    min_expected_move_pct: float = 0.65
    max_hold_bars: int = 56
    cooldown_minutes: int = 30
    notional_per_leg_usdt: float = 250.0

    def __post_init__(self):
        if self.lookback < 30 or self.max_hold_bars < 1:
            raise ValueError("invalid lookback or holding period")
        if self.entry_z <= 0 or self.stop_z <= self.entry_z:
            raise ValueError("stop_z must be greater than entry_z")
        if self.notional_per_leg_usdt <= 0:
            raise ValueError("notional must be positive")


@dataclass(frozen=True)
class ExecutionConfig:
    taker_fee_bps: float = 5.0
    slippage_bps: float = 5.0
    funding_cost_bps_per_day: float = 0.0

    def __post_init__(self):
        if self.taker_fee_bps < 0 or self.slippage_bps < 0 or self.funding_cost_bps_per_day < 0:
            raise ValueError("costs cannot be negative")


@dataclass(frozen=True)
class RiskConfig:
    equity: float = 10000.0
    max_daily_loss_pct: float = 2.0
    max_drawdown_pct: float = 6.0

    def __post_init__(self):
        if self.equity <= 0 or self.max_daily_loss_pct <= 0 or self.max_drawdown_pct <= 0:
            raise ValueError("risk settings must be positive")
