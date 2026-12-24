import os
from dataclasses import dataclass


def env_flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_setting(primary: str, legacy: str, default: str) -> str:
    value = os.getenv(primary)
    if value is None:
        value = os.getenv(legacy)
    return default if value is None else value


@dataclass(frozen=True)
class BotConfig:
    paper_mode: bool = True
    enable_notifications: bool = False
    check_interval_min: int = 180
    min_ev_pct: float = 3.0
    max_realistic_ev_pct: float = 12.0
    kelly_fraction: float = 0.25
    max_stake_pct: float = 1.0
    max_daily_exposure_pct: float = 3.0
    max_daily_loss_pct: float = 2.0
    max_drawdown_pct: float = 5.0
    max_bets_per_sport: int = 2
    clv_cutoff_minutes: int = 10
    odds_api_key: str = ""

    def __post_init__(self):
        if self.check_interval_min < 1 or self.clv_cutoff_minutes < 0:
            raise ValueError("invalid interval or CLV cutoff")
        if self.min_ev_pct < 0 or self.max_realistic_ev_pct <= self.min_ev_pct:
            raise ValueError("invalid EV limits")
        if not 0 < self.kelly_fraction <= 1:
            raise ValueError("kelly_fraction must be in (0, 1]")
        if self.max_stake_pct <= 0 or self.max_daily_exposure_pct <= 0:
            raise ValueError("risk limits must be positive")
        if self.max_daily_loss_pct <= 0 or self.max_drawdown_pct <= 0:
            raise ValueError("loss and drawdown limits must be positive")
        if self.max_bets_per_sport < 1:
            raise ValueError("max_bets_per_sport must be positive")

    @classmethod
    def from_env(cls):
        paper_mode = env_flag("PAPER_MODE", True)
        enable_notifications = env_flag("ENABLE_NOTIFICATIONS", False) and not paper_mode
        return cls(
            paper_mode=paper_mode,
            enable_notifications=enable_notifications,
            check_interval_min=int(os.getenv("CHECK_INTERVAL_MIN", "180")),
            min_ev_pct=float(env_setting("MIN_EV_PCT", "MIN_EV_PERCENT", "3.0")),
            max_realistic_ev_pct=float(env_setting("MAX_REALISTIC_EV_PCT", "MAX_REALISTIC_EV", "12.0")),
            kelly_fraction=float(os.getenv("KELLY_FRACTION", "0.25")),
            max_stake_pct=float(os.getenv("MAX_STAKE_PCT", "1.0")),
            max_daily_exposure_pct=float(env_setting("MAX_DAILY_EXPOSURE_PCT", "MAX_DAILY_EXPOSURE", "3.0")),
            max_daily_loss_pct=float(os.getenv("MAX_DAILY_LOSS_PCT", "2.0")),
            max_drawdown_pct=float(os.getenv("MAX_DRAWDOWN_PCT", "5.0")),
            max_bets_per_sport=int(os.getenv("MAX_BETS_PER_SPORT", "2")),
            clv_cutoff_minutes=int(os.getenv("CLV_CUTOFF_MINUTES", "10")),
            odds_api_key=os.getenv("THE_ODDS_API_KEY", "").strip(),
        )
