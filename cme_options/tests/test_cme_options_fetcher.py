import csv
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from cme_options import cme_options_fetcher as subject


NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
FUTURE_DATA = {
    "quotes": [
        {"expirationDate": "2026-12-18", "expirationCode": "Z6", "last": 1.1000},
        {"expirationDate": "2027-01-15", "expirationCode": "F7", "last": 1.1100},
    ]
}
EXPIRATION_DATA = [
    {
        "productId": "9958",
        "optionType": "AME",
        "daily": False,
        "weekly": False,
        "sto": False,
        "expirations": [
            {"expiration": "2026-12-18", "code": "Z6"},
            {"expiration": "2027-01-15", "code": "F7"},
        ],
    }
]
CHAIN_DATA = {
    "optionContractQuotes": [
        {"change": {"strikePrice": "1.0900"}, "callOpenInterest": 100, "putOpenInterest": 50},
        {"change": {"strikePrice": "1.1000"}, "callOpenInterest": 200, "putOpenInterest": 150},
        {"change": {"strikePrice": "1.1100"}, "callOpenInterest": 50, "putOpenInterest": 300},
    ]
}


def cme_fetcher(calls):
    def fake_fetch(url, timeout):
        calls.append(url)
        if "/Quotes/Future/" in url:
            return FUTURE_DATA
        if "TradeDateAndExpirations" in url:
            return EXPIRATION_DATA
        if "/Quotes/Option/" in url:
            return CHAIN_DATA
        raise AssertionError(f"unexpected URL: {url}")

    return fake_fetch


def spot_fetcher(calls):
    def fake_fetch(url, timeout):
        calls.append(url)
        if "query1.finance.yahoo.com" in url:
            return {"chart": {"result": [{"meta": {"regularMarketPrice": 1.1000, "regularMarketTime": 1}}]}}
        return cme_fetcher(calls)(url, timeout)

    return fake_fetch


def test_future_endpoint_expiration_and_front_month_max_pain():
    calls = []
    levels = subject.fetch_cme_live_oi("58", 1.0, 0.0025, fetcher=cme_fetcher(calls), now=NOW)

    assert calls[0] == "https://www.cmegroup.com/CmeWS/mvc/Quotes/Future/58/G"
    assert len([url for url in calls if "/Quotes/Option/" in url]) == 1
    assert "/Quotes/Option/9958/G/Z6/ALL" in calls[2]
    assert levels.call_wall == Decimal("1.1000")
    assert levels.put_wall == Decimal("1.1100")
    assert levels.max_pain == Decimal("1.1000")
    assert levels.call_oi == 350
    assert levels.put_oi == 500
    assert levels.source == "CME_PUBLIC_FUTURES"


def test_max_pain_formula_has_known_result():
    call_oi = {Decimal("1.09"): 100, Decimal("1.10"): 200, Decimal("1.11"): 50}
    put_oi = {Decimal("1.09"): 50, Decimal("1.10"): 150, Decimal("1.11"): 300}
    result = subject.calculate_levels(call_oi, put_oi)
    assert result is not None
    assert result[2] == Decimal("1.10")
    assert subject.calculate_levels({}, put_oi) is None


def test_max_pain_uses_the_full_available_chain():
    call_oi = {Decimal("1.10"): 100, Decimal("2.00"): 1000}
    put_oi = {Decimal("1.10"): 100, Decimal("2.00"): 1000}
    result = subject.calculate_levels(call_oi, put_oi)
    assert result is not None
    assert result[2] == Decimal("2.00")


def test_nested_option_schema_and_reciprocal_walls_without_false_spot_max_pain():
    chain = {
        "optionContractQuotes": [
            {"change": {"strikePrice": "1.1000"}, "call": {"openInterest": 200}, "put": {"openInterest": 150}},
            {"strikePrice": "1.1100", "optionType": "CALL", "openInterest": 50},
            {"strikePrice": "1.1100", "optionType": "PUT", "openInterest": 300},
        ]
    }
    call_oi, put_oi = subject.parse_option_chain(chain, Decimal("1.10"))
    assert call_oi[Decimal("1.10")] == 200
    assert put_oi[Decimal("1.10")] == 150
    assert call_oi[Decimal("1.11")] == 50
    assert put_oi[Decimal("1.11")] == 300

    calls = []
    levels = subject.fetch_cme_live_oi("58", 1.0, 0.0025, fetcher=cme_fetcher(calls), invert=True, now=NOW)
    assert levels.call_wall == Decimal(1) / Decimal("1.1100")
    assert levels.put_wall == Decimal(1) / Decimal("1.1000")
    assert levels.max_pain is None
    assert levels.source == "CME_PUBLIC_SPOT_WALLS"


def test_spot_quote_uses_correct_yahoo_host_and_explicit_stale_fallback():
    calls = []
    cfg = subject.PRODUCTS["EURUSD"]
    quote = subject.fetch_spot_quote(cfg, spot_fetcher(calls))
    assert quote is not None and quote.is_live
    assert calls[0].startswith("https://query1.finance.yahoo.com/")

    def failed_fetch(url, timeout):
        raise OSError("offline")

    assert subject.fetch_spot_quote(cfg, failed_fetch) is None
    with pytest.raises(subject.CmeDataError):
        subject.fetch_spot_price(cfg, failed_fetch)
    stale = subject.fetch_spot_quote(cfg, failed_fetch, allow_stale=True)
    assert stale is not None and stale.source == "FALLBACK_STALE" and not stale.is_live


def test_pascal_case_cme_fields_are_accepted():
    chain = {
        "OptionContractQuotes": [
            {
                "Change": {"StrikePrice": "1.1000"},
                "Call": {"OpenInterest": 200},
                "Put": {"OpenInterest": 150},
            }
        ]
    }
    call_oi, put_oi = subject.parse_option_chain(chain, Decimal("1.10"))
    assert call_oi == {Decimal("1.1000"): 200}
    assert put_oi == {Decimal("1.1000"): 150}


def test_invalid_cme_response_does_not_create_grid_levels():
    def failed_fetch(url, timeout):
        raise OSError("offline")

    with pytest.raises(OSError):
        subject.fetch_cme_live_oi("58", 1.0, 0.0025, fetcher=failed_fetch, now=NOW)


def test_update_all_writes_neutral_ascii_csv_and_no_temp_file(tmp_path, monkeypatch):
    monkeypatch.setattr(subject, "PRODUCTS", {"EURUSD": subject.PRODUCTS["EURUSD"]})
    calls = []
    output = tmp_path / "cme_levels.csv"
    rows = subject.update_all(output, fetcher=spot_fetcher(calls), now=NOW)

    assert rows[0][1] == "EURUSD"
    assert rows[0][8] == "PUT_OI_GT_CALL"
    assert rows[0][9].startswith("CME_PUBLIC_FUTURES@")
    with output.open(encoding="utf-8", newline="") as handle:
        stored = list(csv.DictReader(handle, delimiter=";"))
    assert stored[0]["symbol"] == "EURUSD"
    assert stored[0]["max_pain"] == "1.10000"
    assert stored[0]["bias"] == "PUT_OI_GT_CALL"
    assert list(tmp_path.iterdir()) == [output]


def test_update_all_marks_failures_without_fabricated_levels(tmp_path, monkeypatch):
    monkeypatch.setattr(subject, "PRODUCTS", {"EURUSD": subject.PRODUCTS["EURUSD"]})

    def failed_fetch(url, timeout):
        raise OSError("offline")

    output = tmp_path / "cme_levels.csv"
    rows = subject.update_all(output, fetcher=failed_fetch, now=NOW)
    assert rows[0][3:6] == ["", "", ""]
    assert rows[0][8] == "NO_DATA"
    assert rows[0][9] == "ERROR"
    with output.open(encoding="utf-8", newline="") as handle:
        stored = list(csv.DictReader(handle, delimiter=";"))
    assert stored[0]["call_wall"] == ""
    assert stored[0]["source"] == "ERROR"


def test_mt5_helper_static_safety_checks():
    source = (subject.Path(__file__).parents[1] / "mt5" / "CME_Options_Helper.mq5").read_text(encoding="utf-8")
    assert '#property version   "1.10"' in source
    assert 'FileOpen("cme_levels.csv"' in source
    assert "SourceAllowed(source)" in source
    assert "StringToTime(updated)" in source
    assert "ObjectMove(0, lbl, 0, t, price)" in source
    assert "MathAbs(call_wall - bid)" in source
    assert "no buy/sell recommendation" in source
    assert "ObjectSetInteger(0, lbl, OBJPROP_TIME" not in source
    assert "const datetime &time[]" in source
    assert "const double &close[]" in source
