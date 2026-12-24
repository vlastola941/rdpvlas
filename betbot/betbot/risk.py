from dataclasses import dataclass, replace
from datetime import datetime

import pandas as pd

from .config import BotConfig


@dataclass
class RiskManager:
    config: BotConfig
    equity: float = 100.0
    peak_equity: float = 100.0
    day_start_equity: float = 100.0
    current_day: str | None = None
    max_drawdown_pct: float = 0.0

    def _roll_day(self, timestamp):
        value = pd.Timestamp(timestamp)
        if value.tzinfo is None:
            value = value.tz_localize("UTC")
        else:
            value = value.tz_convert("UTC")
        day = value.date().isoformat()
        if self.current_day is None or day != self.current_day:
            self.current_day = day
            self.day_start_equity = self.equity

    def can_place(self, timestamp) -> bool:
        self._roll_day(timestamp)
        if self.equity <= 0:
            return False
        daily_loss = self.day_start_equity - self.equity
        drawdown = self.peak_equity - self.equity
        daily_limit = self.day_start_equity * self.config.max_daily_loss_pct / 100
        drawdown_limit = self.peak_equity * self.config.max_drawdown_pct / 100
        return daily_loss < daily_limit and drawdown < drawdown_limit

    def register_pnl(self, pnl_pct: float, timestamp: datetime):
        self._roll_day(timestamp)
        self.equity += pnl_pct
        self.peak_equity = max(self.peak_equity, self.equity)
        if self.peak_equity > 0:
            drawdown = (self.peak_equity - self.equity) / self.peak_equity * 100
            self.max_drawdown_pct = max(self.max_drawdown_pct, drawdown)


def select_top_candidates(candidates: list, config: BotConfig) -> list:
    ordered = sorted(candidates, key=lambda candidate: candidate.ev_pct, reverse=True)
    selected = []
    per_sport = {}
    seen_matches = set()
    for candidate in ordered:
        match_key = (candidate.sport, candidate.match)
        if match_key in seen_matches:
            continue
        if per_sport.get(candidate.sport, 0) >= config.max_bets_per_sport:
            continue
        selected.append(candidate)
        seen_matches.add(match_key)
        per_sport[candidate.sport] = per_sport.get(candidate.sport, 0) + 1
    total_stake = sum(candidate.stake_pct for candidate in selected)
    if total_stake > config.max_daily_exposure_pct and total_stake > 0:
        scale = config.max_daily_exposure_pct / total_stake
        selected = [replace(candidate, stake_pct=candidate.stake_pct * scale) for candidate in selected]
    return selected
