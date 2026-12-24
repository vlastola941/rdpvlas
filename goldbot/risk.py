import math
from dataclasses import dataclass

import pandas as pd

from .config import RiskConfig


@dataclass
class Position:
    side: str
    entry: float
    quantity: float
    initial_sl: float
    sl: float
    tp: float
    be_trigger: float
    atr: float
    entry_time: pd.Timestamp
    be_moved: bool = False
    extreme: float | None = None


def utc_date(timestamp) -> str:
    value = pd.Timestamp(timestamp)
    if value.tzinfo is None:
        value = value.tz_localize("UTC")
    else:
        value = value.tz_convert("UTC")
    return value.date().isoformat()


class RiskManager:
    def __init__(self, config: RiskConfig):
        self.config = config
        self.equity = config.equity
        self.peak_equity = config.equity
        self.day_start_equity = config.equity
        self.current_day = None

    def _roll_day(self, timestamp):
        day = utc_date(timestamp)
        if self.current_day is None or day != self.current_day:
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

    def position_size(self, entry: float, stop: float) -> float:
        if entry <= 0 or stop <= 0:
            return 0.0
        risk_per_unit = abs(entry - stop)
        if risk_per_unit <= 0:
            return 0.0
        risk_budget = self.equity * self.config.risk_per_trade_pct / 100
        raw_quantity = risk_budget / risk_per_unit
        quantity = math.floor(raw_quantity / self.config.quantity_step) * self.config.quantity_step
        quantity = round(quantity, 12)
        if quantity < self.config.min_quantity:
            return 0.0
        return quantity

    def register_pnl(self, pnl: float, timestamp):
        self._roll_day(timestamp)
        self.equity += pnl
        self.peak_equity = max(self.peak_equity, self.equity)
