from datetime import datetime, timedelta, timezone

import pytest

from betbot.clv import CLVPending, fair_clv, finalize_clv, is_closing_snapshot, raw_clv


def test_raw_and_fair_clv():
    assert raw_clv(2.2, 2.0) == pytest.approx(10.0)
    assert fair_clv(2.2, 0.5) == pytest.approx(10.0)


def test_post_start_close_is_excluded():
    commence = datetime(2024, 1, 2, 12, 0, tzinfo=timezone.utc)
    entry = CLVPending(
        sport="Football",
        match="A - B",
        pick="Home",
        signal_odd=2.2,
        signal_time=commence - timedelta(days=1),
        commence_time=commence,
    )
    result = finalize_clv(entry, 2.0, commence + timedelta(minutes=1), 0.5)
    assert result["status"] == "post_start_excluded"
    assert result["raw_clv_pct"] is None


def test_closing_snapshot_window():
    commence = datetime(2024, 1, 2, 12, 0, tzinfo=timezone.utc)
    cutoff = commence - timedelta(minutes=10)
    assert is_closing_snapshot(cutoff, commence, cutoff)
    assert not is_closing_snapshot(commence, commence, cutoff)
    assert not is_closing_snapshot(commence + timedelta(minutes=1), commence, cutoff)


def test_post_cutoff_close_is_excluded():
    commence = datetime(2024, 1, 2, 12, 0, tzinfo=timezone.utc)
    entry = CLVPending(
        sport="Football",
        match="A - B",
        pick="Home",
        signal_odd=2.2,
        signal_time=commence - timedelta(days=1),
        commence_time=commence,
    )
    result = finalize_clv(entry, 2.0, commence - timedelta(minutes=5), 0.5)
    assert result["status"] == "post_cutoff_excluded"
    assert result["raw_clv_pct"] is None
