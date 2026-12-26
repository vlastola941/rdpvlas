from pathlib import Path
import re


ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "mt5_ea" / "Sorokafin_Models_EA.mq5"
PRESET_DIR = ROOT / "mt5_ea" / "presets"
REPORT = ROOT / "docs" / "MT5_TICK_BACKTEST_REPORT.md"


def source_text() -> str:
    return SOURCE.read_text(encoding="utf-8")


def preset_values(filename: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in (PRESET_DIR / filename).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(";"):
            continue
        key, value = line.split("=", 1)
        assert key not in values, f"duplicate preset key: {key}"
        values[key] = value.strip()
    return values


def test_v220_reference_defaults_and_rejected_v230_filters_removed():
    text = source_text()
    assert '#property version "2.20"' in text
    for declaration in (
        "input bool InpEnableCross = false;",
        "input bool InpEnableCube = false;",
        "input bool InpEnableLiquidity = true;",
        "input bool InpLiquidityUseWick = false;",
        "input double InpLiquidityRewardMultiple = 1.5;",
        "input double InpPartialCloseRatio = 0.60;",
        "input int InpSessionStartHour = 7;",
        "input int InpSessionEndHour = 21;",
        "input int InpTrendEmaPeriod = 100;",
        "input double InpMaxDrawdownPct = 20.0;",
    ):
        assert declaration in text
    for rejected in ("InpLiquidityMinRR", "InpPartialBeBufferATR", "partial_price", "partial_atr", "be_ready"):
        assert rejected not in text
    assert "target_offset / MathAbs(entry_limit - stop)" not in text
    assert text.count("ClosePartialPosition(ticket, volume * InpPartialCloseRatio)") == 3
    assert "volume * 0.8" not in text


def test_reference_liquidity_partial_exit_and_trail_are_restored():
    text = source_text()
    liquidity = text.split("void ManageLiquidityPositions()", 1)[1].split("void TrailOne()", 1)[0]
    assert "g_liquidity_positions[i].stop = g_liquidity_positions[i].entry;" in liquidity
    assert "trade.PositionModify(remaining_ticket, g_liquidity_positions[i].entry, 0.0);" in liquidity
    trail = text.split("void TrailOne()", 1)[1].split("void HandleLiquidityConfirmation", 1)[0]
    assert "MathMax(g_liquidity_positions[i].entry, candidate)" in trail
    assert "MathMin(g_liquidity_positions[i].entry, candidate)" in trail
    assert "activation_price" not in trail


def test_risk_drawdown_uses_balance_peak_and_daily_loss_uses_equity():
    text = source_text()
    assert "double balance = AccountInfoDouble(ACCOUNT_BALANCE);" in text
    assert "double drawdown = (g_peak_balance - balance) / g_peak_balance * 100.0;" in text
    assert "double daily_loss = (g_day_start_equity - equity) / g_day_start_equity * 100.0;" in text
    assert "g_peak_equity" not in text
    assert "GlobalVariableSet(StateKey(\"PEAK_BALANCE\"), g_peak_balance);" in text


def test_session_and_trend_filters_protect_order_submission():
    text = source_text()
    assert "input bool InpUseSessionFilter = true;" in text
    assert "input int InpSessionStartHour = 7;" in text
    assert "input int InpSessionEndHour = 21;" in text
    assert "input int InpTrendEmaPeriod = 100;" in text
    assert "TimeToStruct(TimeCurrent(), server_time)" in text
    assert "if(InpTrendEmaPeriod <= 0) return true;" in text
    assert "iMA(_Symbol, InpTimeframe, InpTrendEmaPeriod, 0, MODE_EMA, PRICE_CLOSE)" in text
    pending = text.split("bool SendPending", 1)[1].split("bool SendMarket", 1)[0]
    assert "SessionAllowed()" in pending
    assert "TrendAllowed(direction)" in pending
    market = text.split("bool SendMarket", 1)[1].split("ulong FindPositionByComment", 1)[0]
    assert "TrendAllowed(direction)" in market


def test_tick_atr_trailing_csv_persistence_and_object_retention():
    text = source_text()
    assert "input double InpLiquidityTrailATR = 1.5;" in text
    assert "void TrailOne()" in text
    assert "double atr = SystemATR();" in text
    assert "iATR(_Symbol, InpTimeframe, InpAtrPeriod)" in text
    assert "Sorokafin_EA_Trades.csv" in text
    assert "GlobalVariableSet" in text
    assert "GlobalVariableGet" in text
    assert "input int InpMaxVisualObjects = 10;" in text
    assert "input double InpTrailThrottleSec = 2.5;" in text
    assert "void TrimSorokafinObjects()" in text
    assert "if(kept > InpMaxVisualObjects) ObjectDelete(0, name);" in text
    on_tick = text.split("void OnTick()", 1)[1]
    assert "TrailOne();" in on_tick


def test_mt5_api_compatibility_constraints():
    text = source_text()
    assert "HistoryDealGetTicket(i);" in text
    assert not re.search(r"HistoryDealGetTicket\s*\([^)]*,", text)
    assert "PositionSelectByTicket(ticket)" in text
    assert "PositionSelect(" not in text
    assert "ObjectDelete(0, name);" in text
    assert "ObjectDelete(0, name, 0)" not in text
    assert "TIME_DATE | TIME_MINUTES" in text
    assert not re.search(r"\bTIME_MINUTE\b", text)
    for mode in ("ORDER_FILLING_IOC", "ORDER_FILLING_FOK", "ORDER_FILLING_RETURN"):
        assert mode in text
    assert "return (int)ORDER_FILLING_RETURN;" in text
    for signature in re.findall(r"\b(?:void|bool|int|double|string)\s+\w+\s*\([^)]*\)", text, re.S):
        if "MqlRates" in signature:
            assert "MqlRates &rates[]" in signature


def test_presets_are_complete_and_have_unique_reference_magics():
    expected = {
        "XAUUSD_H1_Liquidity.set": ("20269925", "16385", "false", "true"),
        "GBPUSD_H4_CubeLimit.set": ("20269923", "16386", "true", "false"),
        "EURUSD_H4_CubeLimit.set": ("20269924", "16386", "true", "false"),
    }
    source_inputs = set(re.findall(r"^input\s+\w+\s+(\w+)\s*=", source_text(), re.M))
    magics = set()
    for filename, (magic, timeframe, cube_enabled, liquidity_enabled) in expected.items():
        values = preset_values(filename)
        assert source_inputs <= values.keys(), f"missing inputs in {filename}"
        assert values["InpMagicNumber"] == magic
        assert values["InpTimeframe"] == timeframe
        assert values["InpEnableCross"] == "false"
        assert values["InpEnableCube"] == cube_enabled
        assert values["InpEnableLiquidity"] == liquidity_enabled
        assert values["InpCubeUseLimit"] == "true"
        assert values["InpCubeTrailATR"] == "1.5"
        assert values["InpLiquidityUseWick"] == "false"
        assert values["InpPartialCloseRatio"] == "0.60"
        assert values["InpSessionStartHour"] == "7"
        assert values["InpSessionEndHour"] == "21"
        assert values["InpTrendEmaPeriod"] == "100"
        assert values["InpMaxDrawdownPct"] == "20.0"
        assert values["InpRiskPercent"] == "1.0"
        assert values["InpOrderExpiryMinutes"] == "240"
        assert "InpLiquidityMinRR" not in values
        assert "InpPartialBeBufferATR" not in values
        magics.add(magic)
    assert len(magics) == 3


def test_backtest_report_contains_supplied_results_and_limitations():
    report = REPORT.read_text(encoding="utf-8")
    for value in (
        "2024.11.03–2026.12.18",
        "99%",
        "$10,000",
        "+$939.05",
        "+$845.98",
        "+$704.41",
        "+$2,489.44",
        "-$736.22",
        "20269925",
        "20269923",
        "20269924",
        "not rerun",
        "not a guarantee",
    ):
        assert value in report


def test_mt5_source_has_balanced_delimiters_and_no_secret_assignments():
    text = source_text()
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
