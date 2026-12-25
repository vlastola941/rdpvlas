import numpy as np
import pandas as pd
import pytest

from pairsbot.config import ExecutionConfig, PairConfig, RiskConfig
from pairsbot.kalman import KalmanHedge
from pairsbot.kalman_validation import run_kalman_walk_forward
from pairsbot.limit_execution import LimitExecutionConfig, close_limit_basket, hedge_fail_trade, limit_pair, open_limit_basket
from pairsbot.research import PairModel
from pairsbot.risk import RiskManager
from pairsbot.trend import TrendConfig, TrendPosition, funding_pnl, run_trend_walk_forward


def _pair_row(timestamp, **overrides):
    values = {
        "A_open": 100.0,
        "A_high": 101.0,
        "A_low": 99.0,
        "A_close": 100.0,
        "B_open": 200.0,
        "B_high": 202.0,
        "B_low": 198.0,
        "B_close": 200.0,
    }
    values.update(overrides)
    return pd.DataFrame(values, index=[timestamp]).iloc[0]


def _pair_config():
    return PairConfig(notional_per_leg_usdt=100.0, min_expected_move_pct=0.0)


def _risk_config():
    return RiskConfig(equity=10000.0, max_daily_loss_pct=100.0, max_drawdown_pct=100.0)


def test_limit_entry_and_exit_use_maker_fees_only_when_both_legs_fill():
    timestamp = pd.Timestamp("2024-01-01", tz="UTC")
    execution = LimitExecutionConfig(maker_fee_bps=2.0, taker_fee_bps=5.0, slippage_bps=0.0, limit_offset_bps=100.0)
    model = PairModel(0.0, 1.0, 0.0, 1.0, 1.0, 0.01)
    entry_row = _pair_row(timestamp)
    basket, quotes = open_limit_basket(
        entry_row, timestamp, 0, 2.2, "LONG_A_SHORT_B", model, _pair_config(), execution, reference_row=entry_row
    )
    assert basket is not None
    assert quotes["both_filled"]
    assert basket.entry_mode == "MAKER"
    exit_timestamp = timestamp + pd.Timedelta(hours=1)
    exit_row = _pair_row(exit_timestamp, A_open=100.0, A_high=101.0, B_open=200.0, B_low=198.0)
    trade = close_limit_basket(
        basket,
        exit_row,
        exit_timestamp,
        "TP",
        RiskManager(_risk_config()),
        execution,
        None,
        pd.DataFrame(),
        reference_row=exit_row,
    )
    assert trade["exit_mode"] == "MAKER"
    expected_exit_notional = 101.0 * (100.0 / 99.0) + 198.0 * (100.0 / 202.0)
    assert trade["fees"] == pytest.approx((200.0 + expected_exit_notional) * 2.0 / 10000)


def test_one_sided_limit_fill_is_flattened_with_taker_exit():
    timestamp = pd.Timestamp("2024-01-01", tz="UTC")
    execution = LimitExecutionConfig(maker_fee_bps=2.0, taker_fee_bps=5.0, slippage_bps=0.0, limit_offset_bps=100.0)
    model = PairModel(0.0, 1.0, 0.0, 1.0, 1.0, 0.01)
    row = _pair_row(timestamp, B_high=201.0)
    basket, quotes = open_limit_basket(
        row, timestamp, 0, 2.2, "LONG_A_SHORT_B", model, _pair_config(), execution, reference_row=row
    )
    assert basket is None
    trade = hedge_fail_trade(
        row, timestamp, 2.2, "LONG_A_SHORT_B", quotes, model, _pair_config(), execution, RiskManager(_risk_config())
    )
    assert trade["reason"] == "HEDGE_FAIL"
    assert trade["qty_a"] > 0
    assert trade["qty_b"] == 0
    assert trade["exit_mode"] == "TAKER"


def test_limit_fallback_uses_execution_close():
    timestamp = pd.Timestamp("2024-01-01", tz="UTC")
    execution = LimitExecutionConfig(maker_fee_bps=2.0, taker_fee_bps=5.0, slippage_bps=0.0, limit_offset_bps=100.0)
    model = PairModel(0.0, 1.0, 0.0, 1.0, 1.0, 0.01)
    entry_row = _pair_row(timestamp)
    basket, _ = open_limit_basket(
        entry_row, timestamp, 0, 2.2, "LONG_A_SHORT_B", model, _pair_config(), execution, reference_row=entry_row
    )
    exit_row = _pair_row(
        timestamp + pd.Timedelta(hours=1),
        A_open=100.0,
        A_high=110.0,
        A_low=90.0,
        A_close=110.0,
        B_open=200.0,
        B_high=210.0,
        B_low=190.0,
        B_close=210.0,
    )
    distant_reference = _pair_row(timestamp, A_close=1000.0, B_close=1000.0)
    trade = close_limit_basket(
        basket,
        exit_row,
        exit_row.name,
        "TP",
        RiskManager(_risk_config()),
        execution,
        None,
        pd.DataFrame(),
        reference_row=distant_reference,
    )
    expected_gross = (110.0 - 99.0) * (100.0 / 99.0) - (210.0 - 202.0) * (100.0 / 202.0)
    assert trade["exit_mode"] == "TAKER_FALLBACK"
    assert trade["gross_pnl"] == pytest.approx(expected_gross)


def test_limit_reference_price_comes_from_signal_close_not_execution_open():
    timestamp = pd.Timestamp("2024-01-01", tz="UTC")
    signal_row = _pair_row(timestamp, A_close=100.0, B_close=200.0)
    execution_row = _pair_row(timestamp + pd.Timedelta(hours=1), A_open=1000.0, A_high=1001.0, A_low=99.0)
    quotes = limit_pair(
        execution_row,
        "LONG_A_SHORT_B",
        LimitExecutionConfig(limit_offset_bps=100.0),
        entering=True,
        reference_row=signal_row,
    )
    assert quotes["A"]["limit"] == pytest.approx(99.0)
    assert quotes["A"]["fill"] == pytest.approx(99.0)
    with pytest.raises(ValueError):
        limit_pair(execution_row, "LONG_A_SHORT_B", LimitExecutionConfig(), entering=True)


def test_kalman_signal_is_executed_on_next_bar_not_signal_close(monkeypatch):
    periods = 40
    index = pd.date_range("2024-01-01", periods=periods, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        {
            "A_open": np.ones(periods),
            "A_high": np.full(periods, 1.1),
            "A_low": np.full(periods, 0.9),
            "A_close": np.ones(periods),
            "B_open": np.ones(periods),
            "B_high": np.full(periods, 1.1),
            "B_low": np.full(periods, 0.9),
            "B_close": np.ones(periods),
        },
        index=index,
    )
    frame.loc[index[30], "A_close"] = 2.0
    frame.loc[index[30], "A_high"] = 2.1

    class FakeKalman:
        beta = 1.0
        spread_std = 0.01

        def update_row(self, row):
            return None

        def zscore(self, row):
            return 3.0 if row.name == index[30] else 0.0

    fake = FakeKalman()
    monkeypatch.setattr(
        "pairsbot.kalman_validation._fold_models",
        lambda *args: [
            {
                "start_index": 30,
                "end_index": periods,
                "start": index[30],
                "end": index[-1],
                "model": fake,
                "model_passed": True,
                "coint_pvalue": 0.01,
                "error": "",
            }
        ],
    )
    config = PairConfig(
        lookback=30,
        entry_z=2.1,
        exit_z=-1.0,
        stop_z=3.6,
        min_expected_move_pct=0.0,
        cooldown_minutes=0,
        notional_per_leg_usdt=100.0,
    )
    result = run_kalman_walk_forward(
        frame,
        config,
        LimitExecutionConfig(slippage_bps=0.0),
        _risk_config(),
        index[30],
        fold_count=1,
    )
    assert result["trades"]
    assert result["trades"][0]["entry_time"] == index[31]
    assert all(trade["entry_time"] != index[30] for trade in result["trades"])


def test_kalman_basket_and_model_continue_across_fold_boundary(monkeypatch):
    periods = 40
    index = pd.date_range("2024-01-01", periods=periods, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        {
            "A_open": np.ones(periods),
            "A_high": np.full(periods, 1.1),
            "A_low": np.full(periods, 0.9),
            "A_close": np.ones(periods),
            "B_open": np.ones(periods),
            "B_high": np.full(periods, 1.1),
            "B_low": np.full(periods, 0.9),
            "B_close": np.ones(periods),
        },
        index=index,
    )

    class FakeKalman:
        beta = 1.0
        spread_std = 0.01

        def __init__(self):
            self.updates = []

        def update_row(self, row):
            self.updates.append(row.name)

        def zscore(self, row):
            if row.name == index[30]:
                return 3.0
            if row.name == index[35]:
                return 4.0
            return 0.0

    first = FakeKalman()
    second = FakeKalman()
    monkeypatch.setattr(
        "pairsbot.kalman_validation._fold_models",
        lambda *args: [
            {"start_index": 30, "end_index": 35, "start": index[30], "end": index[34], "model": first, "model_passed": True, "coint_pvalue": 0.01, "error": ""},
            {"start_index": 35, "end_index": 40, "start": index[35], "end": index[39], "model": second, "model_passed": True, "coint_pvalue": 0.01, "error": ""},
        ],
    )
    config = PairConfig(
        lookback=30,
        entry_z=2.1,
        exit_z=-1.0,
        stop_z=3.6,
        min_expected_move_pct=0.0,
        cooldown_minutes=0,
        notional_per_leg_usdt=100.0,
    )
    result = run_kalman_walk_forward(
        frame,
        config,
        LimitExecutionConfig(slippage_bps=0.0),
        _risk_config(),
        index[30],
        fold_count=2,
    )
    assert len(result["trades"]) == 1
    assert result["trades"][0]["entry_time"] == index[31]
    assert result["trades"][0]["exit_time"] == index[36]
    assert index[35] in first.updates
    assert result["folds"][1]["trades"] == 1


def test_kalman_state_updates_dynamic_beta():
    model = KalmanHedge(0.0, 1.0, 0.0, 1.0, 0.01, 1.0, np.diag([0.01, 0.01]), process_noise=0.0)
    before = model.beta
    model.update(np.log(1.2), np.log(2.0))
    assert model.beta != before


def _trend_frame():
    periods = 40
    index = pd.date_range("2024-01-01", periods=periods, freq="4h", tz="UTC")
    frame = pd.DataFrame(
        {"open": 99.5, "high": 100.0, "low": 99.0, "close": 99.5, "volume": 1.0}, index=index
    )
    frame.loc[index[30]] = [100.0, 101.0, 100.0, 100.5, 1.0]
    frame.loc[index[31]] = [100.5, 104.0, 100.0, 104.0, 1.0]
    frame.loc[index[32]] = [104.0, 105.0, 103.0, 104.0, 1.0]
    for position in range(33, periods):
        frame.loc[index[position]] = [104.0, 105.0, 103.0, 104.0, 1.0]
    frame.loc[index[-1]] = [90.0, 105.0, 90.0, 104.0, 1.0]
    return frame, index


def test_trend_breakout_uses_next_open_and_partial_tp3r_lot():
    frame, index = _trend_frame()
    config = TrendConfig(
        donchian_bars=5,
        atr_period=3,
        stop_atr_mult=1.0,
        trail_atr_mult=1.0,
        partial_r=3.0,
        final_r=5.0,
        max_hold_bars=24,
        cooldown_bars=2,
        notional_usdt=100.0,
    )
    result = run_trend_walk_forward(
        frame,
        config,
        ExecutionConfig(taker_fee_bps=0.0, slippage_bps=0.0),
        _risk_config(),
        index[30],
        fold_count=1,
    )
    assert len(result["trades"]) >= 2
    partial = result["trades"][0]
    assert partial["reason"] == "TP3R"
    assert partial["entry_time"] == index[31]
    assert partial["exit_time"] == index[32]
    assert partial["qty"] == pytest.approx((100.0 / 100.5) / 3.0)
    assert result["trades"][-1]["reason"] == "END_OF_DATA"
    assert result["trades"][-1]["exit_price"] == pytest.approx(104.0)


def test_trend_funding_sign_for_long_and_short():
    index = pd.date_range("2024-01-01", periods=3, freq="8h", tz="UTC")
    close = pd.Series(100.0, index=index)
    funding = pd.DataFrame({"rate": [0.001]}, index=[index[1]])
    position = TrendPosition("BTC", "LONG", 1.0, 1.0, 100.0, index[0], 0, 1.0, 99.0, 0.0)
    pnl, complete = funding_pnl(position, 1.0, index[2], funding, close)
    assert complete
    assert pnl == pytest.approx(-0.1)
    position.direction = "SHORT"
    pnl, _ = funding_pnl(position, 1.0, index[2], funding, close)
    assert pnl == pytest.approx(0.1)
