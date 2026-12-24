import pytest

from betbot.config import BotConfig


@pytest.fixture
def config():
    return BotConfig(
        min_ev_pct=0.0,
        max_realistic_ev_pct=100.0,
        kelly_fraction=0.25,
        max_stake_pct=10.0,
        max_daily_exposure_pct=100.0,
        max_bets_per_sport=10,
    )


@pytest.fixture
def soccer_match():
    return {
        "sport": "Football",
        "home": "Arsenal",
        "away": "Chelsea",
        "commence_time": "2024-01-02 12:00:00+00:00",
        "odds": {
            "home": 2.0,
            "draw": 3.0,
            "away": 3.0,
            "dnb_home": 2.2,
            "dnb_away": 2.2,
            "over": 1.9,
            "under": 1.9,
            "spread_home": 2.2,
            "spread_away": 2.2,
        },
        "lines": {"total": 2.5, "spread_home": -1.0, "spread_away": 1.0},
        "probabilities": {
            "home": 0.5,
            "draw": 0.2,
            "away": 0.3,
            "over": 0.55,
            "under": 0.35,
            "push": 0.1,
            "spread_home_win": 0.45,
            "spread_home_loss": 0.35,
            "spread_home_push": 0.2,
            "spread_away_win": 0.4,
            "spread_away_loss": 0.4,
            "spread_away_push": 0.2,
        },
        "home_score": 2.0,
        "away_score": 1.0,
    }
