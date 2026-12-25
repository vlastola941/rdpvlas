import pandas as pd
import pytest

from sorokafin.backtest import BacktestConfig, RiskConfig, run_backtest
from sorokafin.models import CrossConfig, CubeConfig, LiquidityConfig


def _risk():
    return RiskConfig(initial_equity=10000, risk_percent=1.0, max_daily_loss_pct=100, max_drawdown_pct=100)


def _liquidity_frame():
    index = pd.date_range("2024-01-01", periods=20, freq="1h", tz="UTC")
    frame = pd.DataFrame(
        [{"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.2} for _ in range(20)],
        index=index,
    )
    values = {
        6: [100.0, 103.2, 99.8, 103.0],
        7: [100.0, 100.2, 98.5, 98.7],
        8: [99.0, 100.4, 98.8, 99.5],
        9: [99.0, 97.0, 96.0, 96.5],
    }
    for position, row in values.items():
        frame.loc[index[position], ["open", "high", "low", "close"]] = row
    return frame


def test_cross_limit_fill_and_partial_target(cross_frame, spec):
    result = run_backtest(cross_frame, spec, BacktestConfig(models=("cross",)), _risk())
    assert len(result["trades"]) == 2
    first, remaining = result["trades"]
    assert first["direction"] == "SELL"
    assert first["entry_time"] == cross_frame.index[9]
    assert first["raw_entry_price"] == pytest.approx(103.0)
    assert first["raw_exit_price"] == pytest.approx(101.125)
    assert first["reason"] == "TP1"
    assert first["partial"]
    assert first["volume"] == pytest.approx(remaining["volume"] * 4)
    assert first["position_id"] == remaining["position_id"]


def test_costs_are_not_double_counted(cross_frame, spec):
    costly = type(spec)(
        name="COSTLY",
        tick_size=spec.tick_size,
        tick_value=spec.tick_value,
        spread_ticks=1.0,
        commission_bps=10.0,
        slippage_bps=10.0,
    )
    result = run_backtest(cross_frame, costly, BacktestConfig(models=("cross",)), _risk())
    trade = result["trades"][0]
    assert trade["spread_cost"] > 0
    assert trade["commission"] > 0
    assert trade["slippage_cost"] >= 0
    assert trade["net_pnl"] == pytest.approx(
        trade["gross_pnl"] - trade["spread_cost"] - trade["commission"] - trade["slippage_cost"]
    )


def test_cross_reversal_uses_fourth_level_limit_and_target(cross_frame, spec):
    frame = cross_frame.copy()
    values = {
        9: [102.5, 103.2, 102.0, 102.2],
        10: [103.6, 103.8, 103.4, 103.7],
        11: [103.7, 103.9, 103.4, 103.6],
        12: [104.9, 105.0, 104.8, 104.95],
    }
    for position, row in values.items():
        frame.loc[frame.index[position], ["open", "high", "low", "close"]] = row
    config = BacktestConfig(models=("cross",), cross=CrossConfig(reversal=True))
    result = run_backtest(frame, spec, config, _risk())
    assert [trade["model"] for trade in result["trades"]] == ["cross", "cross_reversal"]
    assert result["trades"][0]["reason"] == "SL"
    reversal = result["trades"][1]
    assert reversal["direction"] == "BUY"
    assert reversal["raw_entry_price"] == pytest.approx(103.5)
    assert reversal["raw_exit_price"] == pytest.approx(104.75)
    assert reversal["reason"] == "TP"


def test_invalid_reversal_limit_is_not_converted_to_market(cross_frame, spec):
    frame = cross_frame.copy()
    frame.loc[frame.index[9], ["open", "high", "low", "close"]] = [102.5, 103.2, 102.0, 102.2]
    frame.loc[frame.index[10], ["open", "high", "low", "close"]] = [103.6, 103.8, 103.4, 103.4]
    config = BacktestConfig(models=("cross",), cross=CrossConfig(reversal=True))
    result = run_backtest(frame, spec, config, _risk())
    assert [trade["model"] for trade in result["trades"]] == ["cross"]
    assert result["rejections"].get("REVERSAL_INVALID_LIMIT", 0) == 1


def test_cube_partial_exit_and_breakeven_stop(cube_frame, spec):
    config = BacktestConfig(
        models=("cube",),
        cube=CubeConfig(entry_mode="market", reward_multiple=0.1, stop_buffer_atr=0.0, trail_atr_mult=0.0),
    )
    result = run_backtest(cube_frame, spec, config, _risk())
    assert len(result["trades"]) == 2
    first, second = result["trades"]
    assert first["reason"] == "TP1"
    assert first["partial"]
    assert second["reason"] == "BREAKEVEN_SL"
    assert first["volume"] == pytest.approx(second["volume"] * 4)
    assert first["position_id"] == second["position_id"]


def test_liquidity_partial_target_and_breakeven(spec):
    config = BacktestConfig(models=("liquidity",), liquidity=LiquidityConfig(stop_buffer_atr=0.0))
    result = run_backtest(_liquidity_frame(), spec, config, _risk())
    assert [trade["model"] for trade in result["trades"]] == ["liquidity", "liquidity"]
    first, second = result["trades"]
    assert first["direction"] == "SELL"
    assert first["entry_time"] == _liquidity_frame().index[8]
    assert first["raw_entry_price"] == pytest.approx(100.0)
    assert first["raw_exit_price"] == pytest.approx(96.6)
    assert first["reason"] == "TP1"
    assert first["partial"]
    assert first["volume"] == pytest.approx(second["volume"] * 4)
    assert second["reason"] == "BREAKEVEN_SL"


def test_positions_are_managed_only_after_entry_bar(cross_frame, spec):
    result = run_backtest(cross_frame, spec, BacktestConfig(models=("cross",)), _risk())
    assert result["trades"]
    assert all(trade["exit_time"] > trade["entry_time"] for trade in result["trades"])


def test_future_bars_do_not_change_prior_cross_trade(cross_frame, spec):
    baseline = run_backtest(cross_frame, spec, BacktestConfig(models=("cross",)), _risk())
    changed = cross_frame.copy()
    changed.loc[changed.index[15]:, ["open", "high", "low", "close"]] = 1000.0
    result = run_backtest(changed, spec, BacktestConfig(models=("cross",)), _risk())
    assert baseline["trades"][0]["entry_time"] == result["trades"][0]["entry_time"]
    assert baseline["trades"][0]["exit_time"] == result["trades"][0]["exit_time"]
    assert baseline["trades"][0]["net_pnl"] == pytest.approx(result["trades"][0]["net_pnl"])


def test_limit_order_expires_without_fill(cross_frame, spec):
    frame = cross_frame.copy()
    frame.loc[frame.index[9] : frame.index[13], ["open", "high", "low", "close"]] = [100.0, 102.0, 99.0, 100.0]
    result = run_backtest(frame, spec, BacktestConfig(models=("cross",)), _risk())
    assert result["trades"] == []
    assert result["rejections"].get("ORDER_EXPIRED", 0) >= 1
