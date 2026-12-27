from pathlib import Path
import re


ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "mt5_ea" / "Sorokafin_MartinLuk_Hybrid_EA.mq5"


def source_text() -> str:
    return SOURCE.read_text(encoding="utf-8")


def test_research_safety_defaults_and_tester_only_simulation_override():
    text = source_text()
    assert '#property version "1.00"' in text
    assert "input bool InpEnableTrading = false;" in text
    assert "input bool InpValidationApproved = false;" in text
    assert "input bool InpUseOptionLevels = false;" in text
    assert "MQLInfoInteger(MQL_TESTER)" in text
    assert "return InpEnableTrading && InpValidationApproved;" in text
    assert "input group ===" not in text


def test_all_martin_luk_and_additional_filters_are_present():
    text = source_text()
    for declaration in (
        "input bool InpUseClusteredEma = true;",
        "input bool InpUseEmaPullback = true;",
        "input bool InpUseParabolicGuard = true;",
        "input bool InpUseSlowScaleRisk = true;",
        "input bool InpUseVolumeConfirmation = false;",
        "input bool InpUseUtadFakeout = false;",
        "input double InpMaxEmaSpreadATR = 1.0;",
        "input double InpParabolicATR = 4.0;",
        "input double InpVolumeMultiplier = 1.8;",
        "input int InpVolumePeriod = 20;",
    ):
        assert declaration in text
    for function in ("ClusteredAllowed", "PullbackReclaim", "ParabolicGuard", "VolumeConfirmedBreak", "UtadFakeout", "SlowScaleRiskPercent"):
        assert function in text
    assert "TickVolume(peak) < InpVolumeMultiplier * average" in text
    assert "iMA(_Symbol, InpTimeframe, 9, 0, MODE_EMA, PRICE_CLOSE)" in text
    assert "iMA(_Symbol, InpTimeframe, 21, 0, MODE_EMA, PRICE_CLOSE)" in text
    assert "iMA(_Symbol, InpTimeframe, 50, 0, MODE_EMA, PRICE_CLOSE)" in text


def test_option_csv_is_fail_closed_and_supports_walls_and_max_pain():
    text = source_text()
    assert 'FileOpen("cme_levels.csv", FILE_READ | FILE_ANSI)' in text
    assert "if(handle == INVALID_HANDLE) return false;" in text
    assert "TimeCurrent() - updated > InpOptionMaxDataAgeMinutes * 60" in text
    assert "StringSplit(line, ',', fields)" in text
    assert "g_call_wall = call_wall;" in text
    assert "g_put_wall = put_wall;" in text
    assert "OptionLevelsAllowed" in text
    assert "return false;" in text.split("bool OptionLevelsAllowed", 1)[1].split("bool FiltersAllowed", 1)[0]


def test_risk_scaling_partial_breakeven_and_atr_trailing_are_present():
    text = source_text()
    for declaration in (
        "input double InpReducedRiskPercent = 0.5;",
        "input int InpRiskWinStreak = 3;",
        "input double InpEquityGrowthThresholdPct = 5.0;",
        "input double InpPartialCloseRatio = 0.60;",
        "input double InpAlternativePartialCloseRatio = 0.80;",
        "input bool InpBreakevenAfterPartial = true;",
        "input double InpTrailATR = 1.5;",
    ):
        assert declaration in text
    assert "g_consecutive_wins >= InpRiskWinStreak" in text
    assert "RiskParametersValid" in text
    assert "SaveRiskState" in text
    assert "LoadRiskState" in text
    assert "LastExitDealPnL" in text
    assert "HistoryDealGetTicket(i);" in text
    assert "trade.PositionClosePartial" in text
    assert "trade.PositionModify" in text
    assert "g_position.stop = g_position.entry;" in text
    assert "ReadATR(1)" in text


def test_mt5_api_array_and_delimiter_constraints():
    text = source_text()
    assert "PositionSelectByTicket(ticket)" in text
    assert "PositionSelect(" not in text
    for signature in re.findall(r"\b(?:void|bool|int|double|string|datetime)\s+\w+\s*\([^)]*\)", text, re.S):
        if "MqlRates" in signature:
            assert "MqlRates &rates[]" in signature
    stripped = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
    for left, right in (("(", ")"), ("{", "}"), ("[", "]")):
        depth = 0
        for char in stripped:
            if char == left:
                depth += 1
            elif char == right:
                depth -= 1
            assert depth >= 0
        assert depth == 0
    assert not re.search(r"(?i)(api[_-]?key|secret[_-]?key|password)\s*=\s*[\"'][^\"']+[\"']", text)
