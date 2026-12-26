from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from options_sorokafin import hybrid


NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
HEADER = ";".join(hybrid.CSV_FIELDS)


def row(**changes):
    values = {
        "updated": "2026.12.26 11:30:00",
        "symbol": "EURUSD",
        "cme_code": "6E",
        "call_wall": "1.10000",
        "put_wall": "1.00000",
        "max_pain": "1.04000",
        "call_oi": "244",
        "put_oi": "186",
        "bias": "CALL_OI_GT_PUT",
        "source": "YAHOO_ETF_FXE@2027-01-15",
    }
    values.update(changes)
    return ";".join(values[field] for field in hybrid.CSV_FIELDS)


def csv_text(**changes):
    return HEADER + "\n" + row(**changes) + "\n"


def option(**changes):
    values = {
        "symbol": "EURUSD",
        "updated": NOW,
        "call_wall": 1.10,
        "put_wall": 1.00,
        "max_pain": 1.04,
        "call_oi": 244,
        "put_oi": 186,
        "bias": "CALL_OI_GT_PUT",
        "source": "YAHOO_ETF_FXE",
    }
    values.update(changes)
    return hybrid.OptionMap(**values)


def test_csv_parser_accepts_valid_row_and_canonical_symbol():
    parsed = hybrid.parse_option_map(csv_text(symbol="EURUSD.pro"), "EURUSD", NOW)
    assert parsed.call_wall == 1.10
    assert parsed.put_wall == 1.00
    assert parsed.max_pain == 1.04
    assert parsed.call_oi == 244
    assert parsed.put_oi == 186
    assert parsed.source.startswith("YAHOO_ETF")


def test_csv_parser_rejects_missing_file(tmp_path):
    with pytest.raises(hybrid.DataValidationError):
        hybrid.parse_option_map_file(tmp_path / "missing.csv", "EURUSD", NOW)


def test_csv_parser_allows_blank_max_pain_with_opposite_wall():
    parsed = hybrid.parse_option_map(
        csv_text(symbol="USDCAD", max_pain="", source="CME_PUBLIC_SPOT_WALLS@Z6"),
        "USDCAD",
        NOW,
    )
    assert parsed.max_pain is None


def test_csv_parser_rejects_duplicate_symbol_rows():
    with pytest.raises(hybrid.DataValidationError):
        hybrid.parse_option_map(HEADER + "\n" + row() + "\n" + row() + "\n", "EURUSD", NOW)


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "ERROR"},
        {"bias": "NO_DATA"},
        {"call_wall": ""},
        {"max_pain": "0"},
        {"call_oi": "-1"},
        {"updated": "2026.12.01 11:30:00"},
        {"updated": "2026.12.26 12:10:00"},
    ],
)
def test_csv_parser_fails_closed(changes):
    with pytest.raises(hybrid.DataValidationError):
        hybrid.parse_option_map(csv_text(**changes), "EURUSD", NOW)


def test_csv_parser_enforces_utc_offset():
    with pytest.raises(hybrid.DataValidationError):
        hybrid.parse_option_map(csv_text(), "EURUSD", NOW, server_utc_offset_hours=2)


def test_poi_zones_and_ambiguous_zone():
    map_ = option()
    assert hybrid.determine_poi(1.095, 0.01, map_) == -1
    assert hybrid.determine_poi(1.005, 0.01, map_) == 1
    assert hybrid.determine_poi(1.05, 0.01, map_) == 0
    assert hybrid.determine_poi(1.095, 0.01, option(call_wall=1.005, put_wall=1.10)) == 0


def test_target_uses_max_pain_and_rejects_too_small_reward():
    map_ = option(max_pain=1.06)
    target = hybrid.choose_target(1.08, 1.09, -1, map_, 0.01)
    assert target == pytest.approx(1.0615)
    assert hybrid.choose_target(1.08, 1.09, -1, option(max_pain=1.079), 0.01) is None


def test_target_falls_back_to_fixed_r_only_without_natural_target():
    map_ = option(call_wall=1.10, put_wall=1.09, max_pain=1.12)
    target = hybrid.choose_target(1.08, 1.09, -1, map_, 0.01)
    assert target == pytest.approx(1.0625)


def test_oi_bias_filter_is_optional_and_directional():
    assert hybrid.oi_bias_allowed(-1, "PUT_OI_GT_CALL", required=False)
    assert hybrid.oi_bias_allowed(-1, "CALL_OI_GT_PUT", required=True)
    assert not hybrid.oi_bias_allowed(-1, "PUT_OI_GT_CALL", required=True)
    assert hybrid.oi_bias_allowed(1, "PUT_OI_GT_CALL", required=True)


def sweep_bars(volume=100):
    prior = [hybrid.Bar(1.08, 1.09, 1.07, 1.085, volume) for _ in range(5)]
    impulse = hybrid.Bar(1.09, 1.12, 1.085, 1.115, volume)
    confirmation = hybrid.Bar(1.11, 1.115, 1.08, 1.09, volume)
    current = hybrid.Bar(1.09, 1.095, 1.085, 1.09, volume)
    return [current, confirmation, impulse] + prior


def test_liquidity_sweep_short_and_long():
    bars = sweep_bars()
    assert hybrid.liquidity_sweep(bars, 1.10, -1, 0.01)
    long_bars = [
        hybrid.Bar(1.00, 1.005, 0.995, 1.00),
        hybrid.Bar(0.99, 1.00, 0.985, 0.995),
        hybrid.Bar(0.99, 1.00, 0.97, 0.975),
    ] + [hybrid.Bar(1.00, 1.01, 0.99, 1.005) for _ in range(5)]
    assert hybrid.liquidity_sweep(long_bars, 0.99, 1, 0.01)


def test_cube_break_short():
    bars = [
        hybrid.Bar(1.07, 1.075, 1.06, 1.065),
        hybrid.Bar(1.08, 1.085, 1.06, 1.065),
        hybrid.Bar(1.095, 1.11, 1.07, 1.075),
        hybrid.Bar(1.08, 1.095, 1.075, 1.09),
    ]
    assert hybrid.cube_break(bars, 1.10, -1)
    assert not hybrid.cube_break(bars, 1.10, 1)


def test_gamma_squeeze_requires_high_range_and_volume():
    bars = sweep_bars(volume=100) + [hybrid.Bar(1.08, 1.09, 1.07, 1.085, 100) for _ in range(15)]
    bars[2] = hybrid.Bar(1.09, 1.12, 1.085, 1.115, 300)
    assert hybrid.gamma_squeeze(bars, 1.10, -1, 0.01, lookback=20)
    bars[2] = hybrid.Bar(1.09, 1.12, 1.085, 1.115, 150)
    assert not hybrid.gamma_squeeze(bars, 1.10, -1, 0.01, lookback=20)


def test_evaluate_signal_combines_zone_trigger_bias_and_target():
    bars = sweep_bars()
    signal = hybrid.evaluate_signal(bars, option(), price=1.095, entry_price=1.095, atr=0.01, gamma_lookback=5)
    assert signal is not None
    assert signal.direction == -1
    assert signal.trigger == "LIQUIDITY_SWEEP"
    assert signal.target == pytest.approx(1.0415)
    assert hybrid.evaluate_signal(bars, option(bias="PUT_OI_GT_CALL"), 1.095, 0.01, require_oi_bias=True) is None


def test_backtest_rule_uses_next_open_and_conservative_exit():
    bars = [hybrid.Bar(1.08, 1.09, 1.07, 1.085, 100, 0.01) for _ in range(20)]
    bars[15] = hybrid.Bar(1.09, 1.12, 1.085, 1.115, 100, 0.01)
    bars[16] = hybrid.Bar(1.11, 1.115, 1.08, 1.09, 100, 0.01)
    bars[17] = hybrid.Bar(1.095, 1.10, 1.09, 1.095, 100, 0.01)
    bars[18] = hybrid.Bar(1.05, 1.10, 1.04, 1.05, 100, 0.01)
    result = hybrid.backtest_rule(bars, option(), trigger="LIQUIDITY_SWEEP", gamma_lookback=5)
    assert result["signals"] == 1
    assert result["wins"] == 1
    assert result["average_r"] == pytest.approx((1.095 - 1.0415) / 0.03)
    assert set(hybrid.compare_triggers(bars, option())) == {"LIQUIDITY_SWEEP", "CUBE_BREAK", "both"}


def test_mt5_static_api_and_fail_closed_checks():
    source = (Path(__file__).parents[2] / "mt5_ea" / "Options_Sorokafin_Hybrid_EA.mq5").read_text(encoding="utf-8")
    required = [
        'input bool InpEnableTrading = false;',
        'input bool InpValidationApproved = false;',
        'input bool InpSimulatedTrading = true;',
        "MQLInfoInteger(MQL_TESTER)",
        "InpPositionSyncTimeoutSec",
        'FileOpen("cme_levels.csv"',
        "InpMaxDataAgeMinutes",
        "InpRequireOiBias",
        "GammaSqueeze",
        "LiquiditySweep",
        "CubeBreak",
        "TrailOne",
        "Options_Sorokafin_Trades.csv",
        "GlobalVariableSet",
        "MqlRates &rates[]",
        "ORDER_FILLING_RETURN",
        "TIME_MINUTES",
        "ObjectDelete(0, name)",
        "PositionSelectByTicket(ticket)",
        "HistoryDealGetTicket(i)",
    ]
    for token in required:
        assert token in source
    assert "HistoryDealGetTicket(i," not in source
    assert source.count("{") == source.count("}")
    assert source.count("(") == source.count(")")
