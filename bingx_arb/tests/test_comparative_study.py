import pandas as pd
import pytest

from pairsbot.comparative_study import _funding_coverage, study_window, update_report


def test_study_window_uses_aligned_end_exclusive_boundary():
    window = study_window("2026-12-25T00:00:00Z", "1h", 120)
    assert window["start"] == pd.Timestamp("2026-08-27T00:00:00Z")
    assert window["end"] == pd.Timestamp("2026-12-24T23:00:00Z")
    assert window["screen_end"] == pd.Timestamp("2026-11-15T00:00:00Z")
    with pytest.raises(ValueError):
        study_window("2026-12-25T00:30:00Z", "4h", 120)


def test_funding_coverage_rejects_short_or_late_history():
    window = study_window("2026-12-25T00:00:00Z", "1h", 120)
    index = pd.date_range(window["start"], window["end_exclusive"] - pd.Timedelta(hours=8), freq="8h", tz="UTC")
    frame = pd.DataFrame({"rate": 0.0001}, index=index)
    assert _funding_coverage(frame, window)
    assert not _funding_coverage(frame.iloc[:10], window)
    assert not _funding_coverage(frame.iloc[10:], window)
    assert not _funding_coverage(frame.iloc[0:0], window)


def test_report_update_preserves_m15_baseline_and_replaces_only_appendix(tmp_path):
    path = tmp_path / "report.md"
    path.write_text("# Pair selection report\n\nM15 baseline\n", encoding="utf-8")
    update_report(path, "## Higher-timeframe comparative study\n\nfirst")
    update_report(path, "## Higher-timeframe comparative study\n\nsecond")
    text = path.read_text(encoding="utf-8")
    assert "M15 baseline" in text
    assert "first" not in text
    assert text.count("## Higher-timeframe comparative study") == 1
    assert "second" in text
