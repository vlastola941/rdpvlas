from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionConfig:
    maker_fee_bps: float = 2.0
    taker_fee_bps: float = 5.0
    limit_slippage_bps: float = 2.0
    market_slippage_bps: float = 5.0
    exit_slippage_bps: float = 5.0
    spread_bps: float = 1.0

    def __post_init__(self):
        values = (
            self.maker_fee_bps,
            self.taker_fee_bps,
            self.limit_slippage_bps,
            self.market_slippage_bps,
            self.exit_slippage_bps,
            self.spread_bps,
        )
        if any(value < 0 for value in values):
            raise ValueError("execution costs cannot be negative")
        if self.maker_fee_bps > self.taker_fee_bps:
            raise ValueError("maker fee cannot exceed taker fee")


@dataclass(frozen=True)
class RiskConfig:
    initial_equity: float = 10000.0
    risk_percent: float = 1.0
    max_positions: int = 3
    max_daily_loss_pct: float = 2.5
    max_drawdown_pct: float = 6.0

    def __post_init__(self):
        if self.initial_equity <= 0 or not 0 < self.risk_percent <= 2:
            raise ValueError("invalid equity or risk percent")
        if self.max_positions < 1 or self.max_daily_loss_pct <= 0 or self.max_drawdown_pct <= 0:
            raise ValueError("invalid risk limits")


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str
    contract_size: float = 1.0
    min_quantity: float = 0.001
    quantity_step: float = 0.001
    price_step: float = 0.01
    max_quantity: float = 1000000.0

    def __post_init__(self):
        if self.contract_size <= 0 or self.min_quantity <= 0 or self.quantity_step <= 0 or self.price_step <= 0:
            raise ValueError("invalid instrument specification")
        if self.max_quantity < self.min_quantity:
            raise ValueError("invalid maximum quantity")


@dataclass(frozen=True)
class StrategyConfig:
    model: str = "cube"
    cube_entry_mode: str = "market"
    liquidity_entry_mode: str = "limit"
    atr_period: int = 14
    min_body_atr: float = 0.0
    min_atr_pct: float = 0.0
    trend_filter: bool = False
    fast_ema: int = 20
    slow_ema: int = 50
    min_adx: float = 0.0
    cube_reward_multiple: float = 1.75
    cube_stop_buffer_atr: float = 0.5
    cube_max_wait_bars: int = 12
    liquidity_impulse_atr: float = 1.5
    liquidity_fractal_bars: int = 5
    liquidity_use_wick: bool = False
    liquidity_stop_buffer_atr: float = 0.25
    liquidity_max_wait_bars: int = 12
    partial_fraction: float = 0.8
    trail_atr_mult: float = 0.0
    order_expiry_bars: int = 3
    flat_entry_mode: str = "market"
    flat_range_atr_max: float = 3.0
    flat_min_bars: int = 12
    flat_max_wait_bars: int = 3
    flat_stop_buffer_atr: float = 0.25
    flat_min_rr: float = 2.0
    flat_boundary_tolerance_atr: float = 0.1

    def __post_init__(self):
        if self.model not in {"cube", "liquidity", "combined", "flat_1234", "full_combined"}:
            raise ValueError("invalid model")
        if self.cube_entry_mode not in {"market", "limit"} or self.liquidity_entry_mode not in {"market", "limit"}:
            raise ValueError("invalid entry mode")
        if self.flat_entry_mode not in {"market", "limit"}:
            raise ValueError("invalid flat entry mode")
        if self.atr_period < 2 or self.fast_ema < 2 or self.slow_ema <= self.fast_ema:
            raise ValueError("invalid indicator lookback")
        if self.min_body_atr < 0 or self.min_atr_pct < 0 or self.min_adx < 0:
            raise ValueError("invalid regime filter")
        if self.cube_reward_multiple <= 0 or self.cube_stop_buffer_atr < 0 or self.cube_max_wait_bars < 1:
            raise ValueError("invalid cube parameters")
        if self.liquidity_impulse_atr <= 0 or self.liquidity_fractal_bars < 1 or self.liquidity_max_wait_bars < 1:
            raise ValueError("invalid liquidity parameters")
        if self.liquidity_stop_buffer_atr < 0 or self.trail_atr_mult < 0 or self.order_expiry_bars < 1:
            raise ValueError("invalid risk parameters")
        if self.flat_range_atr_max <= 0 or self.flat_min_bars < 2 or self.flat_max_wait_bars < 1:
            raise ValueError("invalid flat setup parameters")
        if self.flat_stop_buffer_atr < 0 or self.flat_boundary_tolerance_atr < 0 or self.flat_min_rr < 2.0:
            raise ValueError("flat risk parameters are too weak")
        if not 0 < self.partial_fraction < 1:
            raise ValueError("partial fraction must be between zero and one")
