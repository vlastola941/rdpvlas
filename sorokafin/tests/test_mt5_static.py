from pathlib import Path
import re


SOURCE = Path(__file__).parents[2] / "mt5_ea" / "Sorokafin_Models_EA.mq5"


def test_mt5_source_contains_required_controls_and_filling_modes():
    text = SOURCE.read_text(encoding="utf-8")
    assert "#property strict" in text
    assert "#include <Trade/Trade.mqh>" in text
    for name in (
        "InpEnableCross",
        "InpEnableCube",
        "InpEnableLiquidity",
        "InpEnableReversal",
        "InpRiskPercent",
        "InpMaxSpreadPoints",
        "InpMaxDailyLossPct",
        "InpMaxDrawdownPct",
        "InpMagicNumber",
        "InpLiquidityImpulseATR",
        "InpLiquidityFractalBars",
        "InpReversalTargetR",
    ):
        assert name in text
    for mode in ("SYMBOL_FILLING_IOC", "SYMBOL_FILLING_FOK", "SYMBOL_FILLING_RETURN"):
        assert mode in text
    assert "PositionClosePartial" in text
    assert "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING" in text
    assert "CheckCubePendingExpiry" in text
    assert "CheckLiquidityPendingExpiry" in text
    assert "ProcessCrossReversalRequest" in text
    assert "DrawLiquidityVisual" in text
    assert "OBJ_RECTANGLE" in text
    assert "input double InpRiskPercent = 1.0;" in text
    assert "input double InpCrossTPR = 3.75;" in text
    assert "input double InpCubeTrailATR = 0.0;" in text


def test_mt5_source_has_balanced_delimiters_and_no_secret_assignments():
    text = SOURCE.read_text(encoding="utf-8")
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
