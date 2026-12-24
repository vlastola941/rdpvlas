from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class CLVPending:
    sport: str
    match: str
    pick: str
    signal_odd: float
    signal_time: datetime
    commence_time: datetime
    last_odd: float | None = None
    last_time: datetime | None = None
    captured: bool = False


def raw_clv(signal_odd: float, closing_odd: float) -> float:
    if signal_odd <= 1 or closing_odd <= 1:
        raise ValueError("odds must be greater than 1")
    return (signal_odd / closing_odd - 1) * 100


def fair_clv(signal_odd: float, closing_probability: float) -> float:
    if signal_odd <= 1 or not 0 < closing_probability <= 1:
        raise ValueError("invalid odds or probability")
    return (signal_odd * closing_probability - 1) * 100


def closing_cutoff(commence_time: datetime, minutes: int) -> datetime:
    if minutes < 0:
        raise ValueError("cutoff minutes cannot be negative")
    return commence_time - timedelta(minutes=minutes)


def is_closing_snapshot(now: datetime, commence_time: datetime, cutoff: datetime) -> bool:
    if cutoff > commence_time:
        return False
    return now <= cutoff


def finalize_clv(
    entry: CLVPending,
    closing_odd: float,
    closing_time: datetime,
    closing_probability: float | None = None,
    cutoff_minutes: int = 10,
) -> dict:
    if closing_time > entry.commence_time:
        return {"status": "post_start_excluded", "raw_clv_pct": None, "fair_clv_pct": None}
    cutoff = closing_cutoff(entry.commence_time, cutoff_minutes)
    if closing_time > cutoff:
        return {"status": "post_cutoff_excluded", "raw_clv_pct": None, "fair_clv_pct": None}
    return {
        "status": "ok",
        "raw_clv_pct": raw_clv(entry.signal_odd, closing_odd),
        "fair_clv_pct": fair_clv(entry.signal_odd, closing_probability) if closing_probability is not None else None,
        "closing_time": closing_time.isoformat(),
        "cutoff_time": cutoff.isoformat(),
    }
