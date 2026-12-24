import pandas as pd
import pytest

from goldbot.backtest import run_backtest
from goldbot.config import ExecutionConfig, RiskConfig, StrategyConfig


def strategy_config():
    return StrategyConfig(weekdays_only=False, start_hour_utc=0, end_hour_utc=24)


def risk_config():
    return RiskConfig(
        equity=10000,
        risk_per_trade_pct=1.0,
        max_daily_loss_pct=100,
        max_drawdown_pct=100,
    )


def injected_signals(frame, side_at_zero="LONG"):
    signals = pd.DataFrame("", index=frame.index, columns=["side", "reason"])
    signals["atr"] = 1.0
    signals.iloc[0, signals.columns.get_loc("side")] = side_at_zero
    signals.iloc[0, signals.columns.get_loc("reason")] = "test"
    return signals


def test_entry_uses_next_open_and_same_bar_sl_has_priority(ohlcv_factory):
    frame = ohlcv_factory(
        close=[100.5, 103, 102, 102],
        open=[100, 100, 103, 102],
        high=[101, 104, 104, 103],
        low=[99, 98, 101, 101],
    )
    result = run_backtest(
        frame,
        strategy_config(),
        risk_config(),
        ExecutionConfig(commission_bps=0, slippage_bps=0),
        signals=injected_signals(frame),
    )
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["entry"] == 100
    assert trade["exit"] == 98.5
    assert trade["reason"] == "SL"
    assert trade["pnl"] == pytest.approx(-100, abs=0.01)


def test_costs_reduce_pnl(ohlcv_factory):
    frame = ohlcv_factory(
        close=[100.5, 101, 102, 104],
        open=[100, 100, 101, 102],
        high=[101, 102, 103, 105],
        low=[99, 99.5, 100.5, 101.5],
    )
    signals = injected_signals(frame)
    without_costs = run_backtest(
        frame,
        strategy_config(),
        risk_config(),
        ExecutionConfig(commission_bps=0, slippage_bps=0),
        signals=signals,
    )
    with_costs = run_backtest(
        frame,
        strategy_config(),
        risk_config(),
        ExecutionConfig(commission_bps=10, slippage_bps=10),
        signals=signals,
    )
    assert with_costs["trades"][0]["pnl"] < without_costs["trades"][0]["pnl"]
