from datetime import datetime, timezone

from betbot.config import BotConfig
from betbot.data import is_prematch_future


def test_paper_mode_is_default(monkeypatch):
    monkeypatch.delenv("PAPER_MODE", raising=False)
    monkeypatch.delenv("ENABLE_NOTIFICATIONS", raising=False)
    config = BotConfig.from_env()
    assert config.paper_mode is True
    assert config.enable_notifications is False


def test_notifications_require_non_paper_mode(monkeypatch):
    monkeypatch.setenv("PAPER_MODE", "False")
    monkeypatch.setenv("ENABLE_NOTIFICATIONS", "True")
    monkeypatch.setenv("THE_ODDS_API_KEY", "test-key")
    config = BotConfig.from_env()
    assert config.paper_mode is False
    assert config.enable_notifications is True
    assert config.odds_api_key == "test-key"


def test_documented_env_names_are_supported(monkeypatch):
    monkeypatch.setenv("MIN_EV_PCT", "4.5")
    monkeypatch.setenv("MAX_DAILY_EXPOSURE_PCT", "2.5")
    config = BotConfig.from_env()
    assert config.min_ev_pct == 4.5
    assert config.max_daily_exposure_pct == 2.5


def test_prematch_future_fails_closed():
    now = datetime(2024, 1, 2, 12, 0, tzinfo=timezone.utc)
    assert is_prematch_future("", now) is False
    assert is_prematch_future("not-a-date", now) is False
    assert is_prematch_future("2024-01-02 13:00:00+00:00", now) is True
    assert is_prematch_future("2024-01-02 11:00:00+00:00", now) is False
