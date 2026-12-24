from copy import deepcopy

import pytest

from betbot.config import BotConfig
from betbot.pipeline import Candidate, backtest, build_candidates, scan, settle_candidate
from betbot.risk import select_top_candidates


def test_dnb_and_total_use_unconditional_probabilities(config, soccer_match):
    candidates = build_candidates(soccer_match, config)
    dnb_home = next(candidate for candidate in candidates if candidate.market == "DNB" and candidate.side == "home")
    total_over = next(candidate for candidate in candidates if candidate.market == "TOTAL" and candidate.side == "over")
    assert dnb_home.ev_pct == pytest.approx(30.0)
    assert total_over.ev_pct == pytest.approx(14.5)


def test_scan_ranks_by_ev_not_heuristic_reason(config):
    match = {
        "sport": "Football",
        "home": "A",
        "away": "B",
        "commence_time": "2099-01-02 12:00:00+00:00",
        "odds": {"home": 2.0, "away": 3.0},
        "lines": {},
        "probabilities": {"home": 0.6, "away": 0.4},
    }
    candidates, _ = scan([match], config)
    assert candidates
    assert max(candidate.ev_pct for candidate in candidates) == pytest.approx(20.0)


def test_daily_cap_scales_stakes(config):
    config = BotConfig(
        min_ev_pct=0.0,
        max_realistic_ev_pct=100.0,
        max_stake_pct=10.0,
        max_daily_exposure_pct=10.0,
        max_bets_per_sport=10,
    )
    candidates = [
        Candidate("Football", "A - B", "Home", "ML", "home", None, 2.0, 0.6, 0.4, 0.0, 10.0, 6.0, "x"),
        Candidate("Football", "C - D", "Home", "ML", "home", None, 2.0, 0.6, 0.4, 0.0, 20.0, 6.0, "steam"),
    ]
    selected = select_top_candidates(candidates, config)
    assert selected[0].ev_pct == 20.0
    assert sum(candidate.stake_pct for candidate in selected) == pytest.approx(10.0)


def test_scan_rejects_invalid_and_past_timestamps(config):
    match = {
        "sport": "Football",
        "home": "A",
        "away": "B",
        "commence_time": "not-a-date",
        "odds": {"home": 2.0, "away": 3.0},
        "lines": {},
        "probabilities": {"home": 0.6, "away": 0.4},
    }
    assert scan([match], config)[0] == []
    match["commence_time"] = "2024-01-02 12:00:00+00:00"
    assert scan([match], config)[0] == []


def test_only_one_candidate_per_match_is_selected(config, soccer_match):
    candidates = build_candidates(soccer_match, config)
    selected = select_top_candidates(candidates, config)
    assert len(selected) == 1
    assert len({(candidate.sport, candidate.match) for candidate in selected}) == len(selected)


def test_integer_total_requires_explicit_push_probability(config, soccer_match):
    match = deepcopy(soccer_match)
    match["lines"]["total"] = 3.0
    del match["probabilities"]["push"]
    assert not [candidate for candidate in build_candidates(match, config) if candidate.market == "TOTAL"]


def test_backtest_enforces_daily_exposure():
    config = BotConfig(
        min_ev_pct=0.0,
        max_realistic_ev_pct=100.0,
        kelly_fraction=0.25,
        max_stake_pct=10.0,
        max_daily_exposure_pct=6.0,
        max_bets_per_sport=10,
    )
    match = {
        "sport": "Football",
        "home": "A",
        "away": "B",
        "commence_time": "2024-01-02 12:00:00+00:00",
        "odds": {"home": 2.0, "away": 3.0},
        "lines": {},
        "probabilities": {"home": 0.6, "away": 0.4},
        "home_score": 2.0,
        "away_score": 1.0,
    }
    second = deepcopy(match)
    second["home"] = "C"
    second["away"] = "D"
    second["commence_time"] = "2024-01-02 15:00:00+00:00"
    result = backtest([match, second], config)
    assert result["metrics"]["total_stake_pct"] <= 6.0
    assert result["metrics"]["bets"] == 1


def test_ml_without_draw_does_not_settle_as_dnb(config):
    match = {
        "sport": "Basketball",
        "home": "A",
        "away": "B",
        "commence_time": "2024-01-02 12:00:00+00:00",
        "odds": {"home": 2.0, "away": 3.0},
        "lines": {},
        "probabilities": {"home": 0.6, "away": 0.4},
        "home_score": 100.0,
        "away_score": 100.0,
    }
    candidate = next(candidate for candidate in build_candidates(match, config) if candidate.market == "ML" and candidate.side == "home")
    assert settle_candidate(candidate, match) == "loss"


def test_backtest_settles_markets(config, soccer_match):
    candidates = build_candidates(soccer_match, config)
    dnb_home = next(candidate for candidate in candidates if candidate.market == "DNB" and candidate.side == "home")
    total_over = next(candidate for candidate in candidates if candidate.market == "TOTAL" and candidate.side == "over")
    spread_home = next(candidate for candidate in candidates if candidate.market == "SPREAD" and candidate.side == "home")
    assert settle_candidate(dnb_home, soccer_match) == "win"
    assert settle_candidate(total_over, soccer_match) == "win"
    assert settle_candidate(spread_home, soccer_match) == "push"
    result = backtest([soccer_match], config)
    assert result["metrics"]["bets"] > 0
