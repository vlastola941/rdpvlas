import math


def devig(odds: list[float]) -> list[float]:
    if not odds or any(value <= 1 for value in odds):
        raise ValueError("odds must be greater than 1")
    implied = [1 / value for value in odds]
    total = sum(implied)
    return [value / total for value in implied]


def validate_probabilities(probabilities: list[float]):
    if any(value < 0 for value in probabilities):
        raise ValueError("probabilities cannot be negative")
    if not math.isclose(sum(probabilities), 1.0, rel_tol=0, abs_tol=1e-6):
        raise ValueError("probabilities must sum to 1")


def expected_value(prob_win: float, odds: float, prob_loss: float | None = None, prob_push: float = 0.0) -> float:
    if prob_loss is None:
        prob_loss = 1 - prob_win - prob_push
    validate_probabilities([prob_win, prob_loss, prob_push])
    if odds <= 1:
        raise ValueError("odds must be greater than 1")
    return prob_win * (odds - 1) - prob_loss


def expected_value_dnb(prob_home: float, prob_draw: float, prob_away: float, odds: float) -> float:
    validate_probabilities([prob_home, prob_draw, prob_away])
    if odds <= 1:
        raise ValueError("odds must be greater than 1")
    return prob_home * (odds - 1) - prob_away


def expected_value_total(prob_over: float, prob_under: float, prob_push: float, odds: float, side: str) -> float:
    validate_probabilities([prob_over, prob_under, prob_push])
    if odds <= 1:
        raise ValueError("odds must be greater than 1")
    if side == "over":
        return prob_over * (odds - 1) - prob_under
    if side == "under":
        return prob_under * (odds - 1) - prob_over
    raise ValueError("side must be over or under")


def kelly_stake_pct(
    prob_win: float,
    odds: float,
    prob_loss: float | None = None,
    prob_push: float = 0.0,
    fraction: float = 0.25,
    max_stake_pct: float = 1.0,
) -> float:
    if prob_loss is None:
        prob_loss = 1 - prob_win - prob_push
    validate_probabilities([prob_win, prob_loss, prob_push])
    if not 0 < fraction <= 1 or max_stake_pct <= 0 or odds <= 1:
        raise ValueError("invalid Kelly settings")
    payoff = odds - 1
    decisive = prob_win + prob_loss
    if payoff <= 0 or decisive <= 0:
        return 0.0
    numerator = prob_win * payoff - prob_loss
    if numerator <= 0:
        return 0.0
    full_kelly = numerator / (payoff * decisive)
    return min(max_stake_pct, full_kelly * fraction * 100)


def normal_interval_probability(value: int, mean: float, std: float) -> float:
    if std <= 0:
        return 0.0
    upper = (value + 0.5 - mean) / std
    lower = (value - 0.5 - mean) / std
    phi_upper = 0.5 * (1 + math.erf(upper / math.sqrt(2)))
    phi_lower = 0.5 * (1 + math.erf(lower / math.sqrt(2)))
    return max(0.0, min(1.0, phi_upper - phi_lower))


def estimate_integer_push_prob(line: float, sport: str, mean: float, std: float | None = None) -> float:
    if abs(line - round(line)) > 1e-9:
        return 0.0
    value = int(round(line))
    sport_key = sport.lower()
    if sport_key in {"football", "soccer"}:
        if value < 0 or mean <= 0:
            return 0.0
        return math.exp(-mean) * mean**value / math.factorial(value)
    if std is None:
        return 0.0
    if sport_key == "nba":
        return normal_interval_probability(value, mean, std)
    if sport_key in {"nhl", "hockey"}:
        return normal_interval_probability(value, mean, std)
    return 0.0
