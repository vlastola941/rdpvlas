import pandas as pd
import pytest

from flat1234_bot.backtest import run_backtest
from flat1234_bot.config import ExecutionConfig, StrategyConfig
from flat1234_bot.models import Signal, prepare_signals


def _frame(direction="SHORT"):
    index = pd.date_range("2024-01-01", periods=20, freq="1h", tz="UTC")
    rows = []
    for position in range(20):
        if position < 12:
            row = [90.0, 100.0, 89.0, 95.0, 1.0] if position % 2 == 0 else [90.0, 91.0, 80.0, 85.0, 1.0]
        elif position == 12 and direction == "SHORT":
            row = [99.0, 103.0, 94.0, 102.0, 1.0]
        elif position == 12:
            row = [81.0, 86.0, 77.0, 78.0, 1.0]
        elif position == 13 and direction == "SHORT":
            row = [102.0, 103.0, 98.0, 99.0, 1.0]
        elif position == 13:
            row = [78.0, 82.0, 79.0, 81.0, 1.0]
        else:
            row = [90.0, 100.0, 89.0, 95.0, 1.0] if position % 2 == 0 else [90.0, 91.0, 80.0, 85.0, 1.0]
        rows.append(row)
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=index)


def _config(entry_mode="market", model="flat_1234"):
    return StrategyConfig(
        model=model,
        atr_period=2,
        flat_entry_mode=entry_mode,
        flat_min_bars=10,
        flat_range_atr_max=3.5,
        flat_max_wait_bars=3,
        flat_stop_buffer_atr=0.0,
        flat_min_rr=2.0,
    )


def test_flat_upper_breakout_market_signal_uses_opposite_boundary():
    signals, _ = prepare_signals(_frame(), _config())
    assert 12 not in signals
    signal = signals[13][0]
    assert signal.model == "flat_1234"
    assert signal.direction == "SHORT"
    assert signal.entry_mode == "market"
    assert signal.stop == pytest.approx(103.0)
    assert signal.target_price == pytest.approx(80.0)
    assert signal.min_reward_risk == pytest.approx(2.0)


def test_flat_lower_breakout_limit_signal_uses_broken_boundary():
    signals, _ = prepare_signals(_frame("LONG"), _config("limit"))
    signal = signals[13][0]
    assert signal.direction == "LONG"
    assert signal.entry_mode == "limit"
    assert signal.limit_price == pytest.approx(80.0)
    assert signal.stop == pytest.approx(77.0)
    assert signal.target_price == pytest.approx(100.0)


def test_flat_full_combined_contains_flat_signals():
    signals, _ = prepare_signals(_frame(), _config(model="full_combined"))
    assert any(signal.model == "flat_1234" for signal in signals[13])


def test_flat_expired_return_and_weak_rr_are_rejected():
    frame = _frame()
    for position in (13, 14, 15):
        frame.loc[frame.index[position], ["open", "high", "low", "close"]] = [102.0, 103.0, 101.0, 102.0]
    frame.loc[frame.index[16], ["open", "high", "low", "close"]] = [102.0, 103.0, 98.0, 99.0]
    signals, _ = prepare_signals(frame, _config())
    assert all(signal.setup_index != 12 for items in signals.values() for signal in items)
    strict, _ = prepare_signals(_frame(), StrategyConfig(**{**_config().__dict__, "flat_min_rr": 100.0}))
    assert all(signal.setup_index != 12 for items in strict.values() for signal in items)


def test_flat_future_bars_do_not_change_prior_signal():
    baseline, _ = prepare_signals(_frame(), _config())
    changed_frame = _frame()
    changed_frame.loc[changed_frame.index[14] :, ["open", "high", "low", "close"]] = 1000.0
    changed, _ = prepare_signals(changed_frame, _config())
    assert baseline[13][0] == changed[13][0]


def test_backtest_rejects_actual_fill_below_minimum_rr(spec, risk_config):
    frame = _frame()
    config = _config()
    _, indicators = prepare_signals(frame, config)
    signal = Signal(
        model="flat_1234",
        direction="SHORT",
        entry_mode="market",
        limit_price=None,
        stop=103.0,
        target_offset=1.0,
        signal_index=13,
        setup_index=12,
        target_price=101.0,
        min_reward_risk=2.0,
    )
    frame.loc[frame.index[14], ["open", "high", "low", "close"]] = [102.0, 103.0, 101.0, 102.0]
    execution = ExecutionConfig(
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        limit_slippage_bps=0.0,
        market_slippage_bps=0.0,
        exit_slippage_bps=0.0,
        spread_bps=0.0,
    )
    result = run_backtest(
        frame,
        spec,
        config,
        execution,
        risk_config,
        prepared=({13: [signal]}, indicators),
    )
    assert result["trades"] == []
    assert result["rejections"]["MIN_REWARD_RISK_BLOCKED"] == 1
