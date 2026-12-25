import pytest

from pairsbot.backtest import run_backtest
from pairsbot.config import ExecutionConfig, PairConfig, RiskConfig
from pairsbot.research import PairModel


def config():
    return PairConfig(
        lookback=30,
        min_correlation=0.0,
        coint_p_max=1.0,
        entry_z=2.0,
        exit_z=0.5,
        stop_z=3.0,
        min_expected_move_pct=0.0,
        notional_per_leg_usdt=250.0,
    )


def model():
    return PairModel(
        alpha=0.0,
        beta=1.0,
        spread_mean=0.0,
        spread_std=1.0,
        correlation=1.0,
        coint_pvalue=0.0,
    )


def risk():
    return RiskConfig(equity=10000, max_daily_loss_pct=100, max_drawdown_pct=100)


def test_next_open_entry_and_tp_exit(pair_frame_factory):
    frame = pair_frame_factory([2.2, 2.2, 0.2, 0.2, 0.2])
    result = run_backtest(frame, model(), config(), ExecutionConfig(taker_fee_bps=0, slippage_bps=0), risk())
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["direction"] == "SHORT_A_LONG_B"
    assert trade["reason"] == "TP"
    assert trade["entry_time"] == frame.index[1]
    assert trade["exit_time"] == frame.index[3]
    assert trade["pnl"] > 0


def test_stop_z_exit(pair_frame_factory):
    frame = pair_frame_factory([2.2, 2.2, 3.7, 3.7, 3.7])
    result = run_backtest(frame, model(), config(), ExecutionConfig(taker_fee_bps=0, slippage_bps=0), risk())
    assert result["trades"][0]["reason"] == "SL"


def test_costs_reduce_pnl(pair_frame_factory):
    frame = pair_frame_factory([2.2, 2.2, 0.2, 0.2, 0.2])
    without_costs = run_backtest(frame, model(), config(), ExecutionConfig(taker_fee_bps=0, slippage_bps=0), risk())
    with_costs = run_backtest(frame, model(), config(), ExecutionConfig(taker_fee_bps=10, slippage_bps=10), risk())
    assert with_costs["trades"][0]["pnl"] < without_costs["trades"][0]["pnl"]


def test_model_rejected(pair_frame_factory):
    frame = pair_frame_factory([2.2, 2.2, 0.2, 0.2, 0.2])
    rejected_model = PairModel(0.0, -1.0, 0.0, 1.0, 1.0, 0.0)
    result = run_backtest(frame, rejected_model, config(), ExecutionConfig(), risk())
    assert result["model_rejected"] is True
    assert result["trades"] == []
