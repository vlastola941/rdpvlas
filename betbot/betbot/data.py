from datetime import datetime, timezone

import pandas as pd


def parse_datetime(value) -> datetime | None:
    if value is None or pd.isna(value) or not str(value).strip():
        return None
    try:
        timestamp = pd.Timestamp(value)
    except Exception:
        return None
    if pd.isna(timestamp):
        return None
    if timestamp.tzinfo is None:
        return timestamp.tz_localize("UTC").to_pydatetime()
    return timestamp.tz_convert("UTC").to_pydatetime()


def is_prematch_future(value, now: datetime | None = None) -> bool:
    timestamp = parse_datetime(value)
    if timestamp is None:
        return False
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    else:
        current = current.astimezone(timezone.utc)
    return timestamp > current + pd.Timedelta(minutes=2).to_pytimedelta()


def load_matches_csv(path: str) -> list[dict]:
    frame = pd.read_csv(path)
    required = {"sport", "home", "away", "commence_time"}
    if not required.issubset(frame.columns):
        raise ValueError(f"CSV must contain {sorted(required)}")
    matches = []
    for row in frame.to_dict("records"):
        odds = {}
        for key in ["home", "draw", "away", "dnb_home", "dnb_away", "over", "under", "spread_home", "spread_away"]:
            value = row.get(f"odds_{key}")
            if pd.notna(value) and float(value) > 1:
                odds[key] = float(value)
        lines = {}
        for key in ["total", "spread_home", "spread_away"]:
            value = row.get(f"line_{key}")
            if pd.notna(value):
                lines[key] = float(value)
        probabilities = {}
        probability_keys = [
            "home",
            "draw",
            "away",
            "over",
            "under",
            "push",
            "spread_home_win",
            "spread_home_loss",
            "spread_home_push",
            "spread_away_win",
            "spread_away_loss",
            "spread_away_push",
        ]
        for key in probability_keys:
            value = row.get(f"prob_{key}")
            if pd.notna(value):
                probabilities[key] = float(value)
        match = {
            "sport": str(row["sport"]),
            "home": str(row["home"]),
            "away": str(row["away"]),
            "commence_time": row["commence_time"],
            "odds": odds,
            "lines": lines,
            "probabilities": probabilities,
        }
        for key in ["home_score", "away_score"]:
            value = row.get(key)
            if pd.notna(value):
                match[key] = float(value)
        matches.append(match)
    return matches
