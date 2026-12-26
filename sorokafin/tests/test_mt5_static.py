from pathlib import Path
import re


SOURCE = Path(__file__).parents[2] / "mt5_ea" / "Sorokafin_Models_EA.mq5"


def source_text() -> str:
    return SOURCE.read_text(encoding="utf-8")


def test_v230_liquidity_defaults_and_rr_filter():
    text = source_text()
    assert '#property version "2.30"' in text
    assert "input bool InpLiquidityUseWick = false;" in text
    assert "input double InpLiquidityImpulseATR = 1.5;" in text
    assert "input double InpLiquidityRewardMultiple = 1.5;" in text
    assert "input double InpPartialCloseRatio = 0.60;" in text
    assert "input double InpLiquidityMinRR = 1.25;" in text
    assert "input int InpSessionStartHour = 8;" in text
    assert "input int InpSessionEndHour = 19;" in text
    assert "double target_offset = wave_height * InpLiquidityRewardMultiple;" in text
    assert "target_offset / MathAbs(entry_limit - stop) < InpLiquidityMinRR" in text
    assert text.count("ClosePartialPosition(ticket, volume * InpPartialCloseRatio)") == 3
    assert "volume * 0.8" not in text


def test_liquidity_partial_buffer_delays_breakeven_arming():
    text = source_text()
    assert "input double InpPartialBeBufferATR = 0.25;" in text
    assert "entry - direction * InpPartialBeBufferATR * atr" in text
    assert "partial_price = close_price;" in text
    assert "partial_atr = atr;" in text
    assert "be_ready = false;" in text
    assert "partial_price + direction * 0.5 * position_atr" in text
    assert "MathMax(g_liquidity_positions[i].entry, candidate)" in text
    assert "MathMin(g_liquidity_positions[i].entry, candidate)" in text
    liquidity = text.split("void ManageLiquidityPositions()", 1)[1].split("void TrailOne()", 1)[0]
    assert "g_liquidity_positions[i].stop = g_liquidity_positions[i].entry;" not in liquidity


def test_risk_drawdown_uses_balance_peak_and_daily_loss_uses_equity():
    text = source_text()
    assert "input double InpMaxDrawdownPct = 10.0;" in text
    assert "double balance = AccountInfoDouble(ACCOUNT_BALANCE);" in text
    assert "double drawdown = (g_peak_balance - balance) / g_peak_balance * 100.0;" in text
    assert "double daily_loss = (g_day_start_equity - equity) / g_day_start_equity * 100.0;" in text
    assert "g_peak_equity" not in text
    assert "GlobalVariableSet(StateKey(\"PEAK_BALANCE\"), g_peak_balance);" in text


def test_session_and_trend_filters_protect_order_submission():
    text = source_text()
    assert "input bool InpUseSessionFilter = true;" in text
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
    assert "InpTrailThrottleSec" in text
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
    for signature in re.findall(r"\b(?:void|bool|int|double|string)\s+\w+\s*\([^)]*\)", text, re.S):
        if "MqlRates" in signature:
            assert "MqlRates &rates[]" in signature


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
