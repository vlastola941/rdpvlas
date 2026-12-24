from dataclasses import dataclass


@dataclass(frozen=True)
class StrategyConfig:
    fast_ema_period: int = 20
    h1_ema_period: int = 50
    adx_period: int = 14
    adx_min: float = 20.0
    rsi_period: int = 14
    atr_period: int = 14
    atr_sl_mult: float = 1.5
    target_rr: float | None = 2.5
    be_trigger_r: float = 1.0
    use_ema_exit: bool = False
    use_trailing: bool = False
    trail_atr_mult: float = 2.0
    entry_mode: str = "both"
    use_rsi_filter: bool = True
    breakout_lookback: int = 20
    start_hour_utc: int = 7
    end_hour_utc: int = 18
    weekdays_only: bool = True

    def __post_init__(self):
        if self.entry_mode not in {"both", "pullback", "breakout"}:
            raise ValueError("unknown entry_mode")
        if self.atr_sl_mult <= 0 or self.trail_atr_mult <= 0:
            raise ValueError("ATR multipliers must be positive")
        if self.target_rr is not None and self.target_rr <= 0:
            raise ValueError("target_rr must be positive or None")


@dataclass(frozen=True)
class RiskConfig:
    equity: float = 10000.0
    risk_per_trade_pct: float = 0.5
    max_daily_loss_pct: float = 2.0
    max_drawdown_pct: float = 6.0
    quantity_step: float = 0.001
    min_quantity: float = 0.001

    def __post_init__(self):
        if self.equity <= 0:
            raise ValueError("equity must be positive")
        if not 0 < self.risk_per_trade_pct <= 100:
            raise ValueError("risk_per_trade_pct must be in (0, 100]")
        if self.max_daily_loss_pct <= 0 or self.max_drawdown_pct <= 0:
            raise ValueError("loss limits must be positive")
        if self.quantity_step <= 0 or self.min_quantity <= 0:
            raise ValueError("quantity settings must be positive")


@dataclass(frozen=True)
class ExecutionConfig:
    commission_bps: float = 5.0
    slippage_bps: float = 5.0

    def __post_init__(self):
        if self.commission_bps < 0 or self.slippage_bps < 0:
            raise ValueError("costs cannot be negative")
