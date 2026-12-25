import pandas as pd
import pytest

from sorokafin.backtest import BacktestConfig, RiskConfig, run_backtest
from sorokafin.models import CrossConfig, CubeConfig


def _risk():
    return RiskConfig(initial_equity=10000, risk_percent=1.0, max_daily_loss_pct=100, max_drawdown_pct=100)


def test_cross_limit_fill_and_four_r_target(cross_frame, spec):
    result = run_backtest(cross_frame, spec, BacktestConfig(models=("cross",)), _risk())
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["direction"] == "SELL"
    assert trade["entry_time"] == cross_frame.index[9]
    assert trade["raw_entry_price"] == pytest.approx(103.0)
    assert trade["raw_exit_price"] == pytest.approx(101.0)
    assert trade["reason"] == "TP"
    assert trade["net_pnl"] > 0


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


def test_cross_reversal_opens_only_one_opposite_trade(cross_frame, spec):
    frame = cross_frame.copy()
    frame.loc[frame.index[9], ["open", "high", "low", "close"]] = [102.5, 103.6, 102.0, 103.4]
    frame.loc[frame.index[10], ["open", "high", "low", "close"]] = [100.0, 100.6, 99.8, 100.4]
    config = BacktestConfig(models=("cross",), cross=CrossConfig(reversal=True))
    result = run_backtest(frame, spec, config, _risk())
    assert [trade["model"] for trade in result["trades"]] == ["cross", "cross_reversal"]
    assert result["trades"][0]["reason"] == "SL"
    assert result["trades"][1]["direction"] == "BUY"
    assert result["trades"][1]["reason"] == "TP"


def test_cube_partial_exit_and_breakeven_trailing_stop(cube_frame, spec):
    config = BacktestConfig(
        models=("cube",),
        cube=CubeConfig(entry_mode="market", reward_multiple=0.1, stop_buffer_atr=0.0),
    )
    result = run_backtest(cube_frame, spec, config, _risk())
    assert len(result["trades"]) == 2
    first, second = result["trades"]
    assert first["reason"] == "TP1"
    assert first["partial"]
    assert second["reason"] == "TRAIL_SL"
    assert first["volume"] == pytest.approx(second["volume"] * 4)
    assert first["position_id"] == second["position_id"]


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
