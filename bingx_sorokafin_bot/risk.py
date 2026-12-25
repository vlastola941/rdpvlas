import math

import pandas as pd

from .config import ExecutionConfig, InstrumentSpec, RiskConfig


def utc_date(timestamp) -> str:
    value = pd.Timestamp(timestamp)
    if value.tzinfo is None:
        value = value.tz_localize("UTC")
    else:
        value = value.tz_convert("UTC")
    return value.date().isoformat()


def floor_to_step(value: float, step: float) -> float:
    if value <= 0 or step <= 0:
        return 0.0
    digits = max(0, min(12, int(round(-math.log10(step))) + 2))
    return round(math.floor((value + 1e-12) / step) * step, digits)


def round_to_step(value: float, step: float) -> float:
    if value <= 0 or step <= 0:
        return value
    digits = max(0, min(12, int(round(-math.log10(step))) + 2))
    return round(round(value / step) * step, digits)


def calculate_position_size(
    equity: float,
    entry_price: float,
    stop_price: float,
    spec: InstrumentSpec,
    execution: ExecutionConfig,
    risk_percent: float,
) -> float | None:
    if equity <= 0 or entry_price <= 0 or stop_price <= 0 or risk_percent <= 0:
        return None
    stop_distance = abs(entry_price - stop_price)
    if stop_distance <= 0:
        return None
    notional_per_unit = entry_price * spec.contract_size
    estimated_cost_per_unit = (
        stop_distance * spec.contract_size
        + 2 * notional_per_unit * (execution.taker_fee_bps + execution.spread_bps) / 10000
        + notional_per_unit * (execution.market_slippage_bps + execution.exit_slippage_bps) / 10000
    )
    if estimated_cost_per_unit <= 0:
        return None
    risk_money = equity * risk_percent / 100
    quantity = floor_to_step(risk_money / estimated_cost_per_unit, spec.quantity_step)
    quantity = min(quantity, spec.max_quantity)
    if quantity < spec.min_quantity:
        return None
    return quantity


class RiskManager:
    def __init__(self, config: RiskConfig, equity: float | None = None):
        self.config = config
        self.equity = config.initial_equity if equity is None else float(equity)
        if self.equity <= 0:
            raise ValueError("equity must be positive")
        self.peak_equity = self.equity
        self.day_start_equity = self.equity
        self.current_day = None

    def _roll_day(self, timestamp):
        day = utc_date(timestamp)
        if self.current_day != day:
            self.current_day = day
            self.day_start_equity = self.equity

    def can_trade(self, timestamp) -> bool:
        self._roll_day(timestamp)
        if self.equity <= 0:
            return False
        daily_loss = self.day_start_equity - self.equity
        drawdown = self.peak_equity - self.equity
        daily_limit = self.day_start_equity * self.config.max_daily_loss_pct / 100
        drawdown_limit = self.peak_equity * self.config.max_drawdown_pct / 100
        return daily_loss < daily_limit and drawdown < drawdown_limit

    def register_pnl(self, pnl: float, timestamp):
        self._roll_day(timestamp)
        self.equity += pnl
        self.peak_equity = max(self.peak_equity, self.equity)

    def sync_equity(self, equity: float, timestamp=None):
        if equity <= 0:
            return
        if timestamp is not None:
            self._roll_day(timestamp)
        self.equity = float(equity)
        self.peak_equity = max(self.peak_equity, self.equity)
