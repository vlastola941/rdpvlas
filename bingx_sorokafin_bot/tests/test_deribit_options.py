from datetime import datetime, timezone

import pytest

from bingx_sorokafin_bot.deribit_options import (
    DERIBIT_BOOK_SUMMARY_URL,
    DeribitOptionsFetcher,
    DeribitOptionLevels,
    calculate_hybrid_signal,
    deribit_filter_allowed,
    parse_book_summaries,
    parse_instrument_name,
)


NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
EXPIRATION = int((NOW.timestamp() + 86400))


def contract(strike, option_type, open_interest, expiration=EXPIRATION, name=None):
    return {
        "instrument_name": name or f"BTC-27DEC26-{strike}-{option_type}",
        "strike": strike,
        "option_type": "call" if option_type == "C" else "put",
        "open_interest": open_interest,
        "expiration_timestamp": expiration * 1000,
        "underlying_price": 60000.0,
        "kind": "option",
    }


def book_data():
    return {
        "result": [
            contract(59000, "C", 100),
            contract(60000, "C", 200),
            contract(61000, "C", 50),
            contract(59000, "P", 50),
            contract(60000, "P", 150),
            contract(61000, "P", 300),
            contract(60000, "C", 99999, expiration=EXPIRATION + 86400),
            contract(60000, "P", 99999, expiration=EXPIRATION + 86400),
        ]
    }


def levels(**changes):
    values = {
        "currency": "BTC",
        "expiration_timestamp": EXPIRATION,
        "call_wall": 110.0,
        "put_wall": 90.0,
        "max_pain": 100.0,
        "call_oi": 350.0,
        "put_oi": 500.0,
        "oi_bias": "PUT_OI_GT_CALL",
        "underlying_price": 100.0,
    }
    values.update(changes)
    return DeribitOptionLevels(**values)


@pytest.mark.parametrize(
    "name, currency, strike, option_type",
    [
        ("BTC-29JAN27-90000-C", "BTC", 90000.0, "C"),
        ("BTC_27DEC2025_100000_P", "BTC", 100000.0, "P"),
        ("ETH-22FEB19-140-P", "ETH", 140.0, "P"),
    ],
)
def test_instrument_name_formats(name, currency, strike, option_type):
    parsed = parse_instrument_name(name)
    assert parsed is not None
    assert parsed[:3] == (currency, strike, option_type)


def test_parser_selects_nearest_expiration_and_computes_levels():
    parsed = parse_book_summaries(book_data(), "BTC", NOW)
    assert parsed.expiration_timestamp == EXPIRATION
    assert parsed.call_wall == 60000
    assert parsed.put_wall == 61000
    assert parsed.max_pain == 60000
    assert parsed.call_oi == 350
    assert parsed.put_oi == 500
    assert parsed.oi_bias == "PUT_OI_GT_CALL"


def test_parser_supports_instrument_name_fallback():
    expiration = int(datetime(2026, 12, 27, 8, tzinfo=timezone.utc).timestamp())
    data = {
        "result": [
            {"instrument_name": "ETH-27DEC26-4000-C", "base_currency": "ETH", "open_interest": 10},
            {"instrument_name": "ETH-27DEC26-3000-P", "base_currency": "ETH", "open_interest": 20},
        ]
    }
    parsed = parse_book_summaries(data, "ETH", NOW)
    assert parsed.expiration_timestamp == expiration
    assert parsed.call_wall == 4000
    assert parsed.put_wall == 3000


def test_fetcher_uses_public_url_cache_and_fail_safe(monkeypatch, caplog):
    calls = []

    def fake_fetch(url, timeout):
        calls.append((url, timeout))
        return book_data()

    fetcher = DeribitOptionsFetcher(fetcher=fake_fetch, clock=lambda: NOW.timestamp())
    first = fetcher.get_levels("BTC")
    second = fetcher.get_levels("BTC", now=NOW.timestamp() + 60)
    assert first == second
    assert len(calls) == 1
    assert calls[0][0] == f"{DERIBIT_BOOK_SUMMARY_URL}?currency=BTC&kind=option"
    fetcher.get_levels("BTC", now=NOW.timestamp() + 901)
    assert len(calls) == 2

    def failed_fetch(url, timeout):
        raise OSError("offline")

    fetcher.fetcher = failed_fetch
    assert fetcher.get_levels("BTC", now=NOW.timestamp() + 1802, force_refresh=True) is None
    assert "option levels withheld" in caplog.text


def test_filter_blocks_close_long_and_short_but_allows_distance():
    map_ = levels()
    assert deribit_filter_allowed(map_, "LONG", 109.0, 2.0)
    assert not deribit_filter_allowed(map_, "LONG", 109.5, 2.0)
    assert deribit_filter_allowed(map_, "SHORT", 91.0, 2.0)
    assert not deribit_filter_allowed(map_, "SHORT", 90.5, 2.0)
    assert not deribit_filter_allowed(None, "LONG", 100.0, 2.0)


def hybrid_bars():
    prior = [
        {"open": 108.0, "high": 109.0, "low": 105.0, "close": 108.5}
        for _ in range(5)
    ]
    impulse = {"open": 108.0, "high": 112.0, "low": 107.0, "close": 111.0}
    confirmation = {"open": 111.0, "high": 112.0, "low": 105.0, "close": 109.0}
    return prior + [impulse, confirmation]


def test_hybrid_liquidity_sweep_requires_reward_to_max_pain():
    signal = calculate_hybrid_signal(hybrid_bars(), levels(), atr=2.0)
    assert signal is not None
    assert signal.direction == "SHORT"
    assert signal.trigger == "LIQUIDITY_SWEEP"
    assert signal.entry == 109.0
    assert signal.stop == 113.0
    assert signal.target == 100.0
    assert calculate_hybrid_signal(hybrid_bars(), levels(max_pain=108.5), atr=2.0) is None


def test_cube_break_at_wall_is_supported():
    bars = [
        {"open": 108.0, "high": 109.0, "low": 107.0, "close": 108.5},
        {"open": 108.0, "high": 109.5, "low": 107.5, "close": 109.0},
        {"open": 109.5, "high": 111.0, "low": 107.0, "close": 107.5},
        {"open": 108.0, "high": 109.0, "low": 105.0, "close": 106.0},
    ]
    signal = calculate_hybrid_signal(bars, levels(max_pain=95.0), atr=2.0)
    assert signal is not None
    assert signal.trigger == "CUBE_BREAK"
    assert signal.direction == "SHORT"
