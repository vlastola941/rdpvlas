import pytest

from betbot.math_engine import (
    devig,
    estimate_integer_push_prob,
    expected_value,
    expected_value_dnb,
    expected_value_total,
    kelly_stake_pct,
)


def test_devig_normalizes_probabilities():
    assert devig([1.9, 1.9]) == pytest.approx([0.5, 0.5])


def test_expected_value_with_and_without_push():
    assert expected_value(0.6, 2.0) == pytest.approx(0.2)
    assert expected_value(0.4, 3.0, prob_loss=0.3, prob_push=0.3) == pytest.approx(0.5)


def test_dnb_and_total_expected_values():
    assert expected_value_dnb(0.5, 0.2, 0.3, 2.2) == pytest.approx(0.3)
    assert expected_value_total(0.55, 0.35, 0.1, 1.9, "over") == pytest.approx(0.145)
    assert expected_value_total(0.55, 0.35, 0.1, 1.9, "under") == pytest.approx(-0.235)


def test_kelly_supports_push():
    assert kelly_stake_pct(0.6, 2.0, fraction=1.0, max_stake_pct=100.0) == pytest.approx(20.0)
    assert kelly_stake_pct(0.4, 3.0, prob_loss=0.3, prob_push=0.3, fraction=1.0, max_stake_pct=100.0) == pytest.approx(35.7142857)


def test_push_estimate_requires_model_inputs():
    assert estimate_integer_push_prob(2.5, "Football", mean=5.2) == 0.0
    assert estimate_integer_push_prob(3.0, "Football", mean=5.2) > 0.0
    assert estimate_integer_push_prob(220.0, "NBA", mean=220.0) == 0.0
