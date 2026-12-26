import pandas as pd
import pytest

from bingx_sorokafin_bot.backtest import ActivePosition, FundingCalendar, run_backtest
from bingx_sorokafin_bot.config import ExecutionConfig, StrategyConfig
from bingx_sorokafin_bot.models import Signal


def _config(entry_mode="market"):
    return StrategyConfig(
        model="cube",
        cube_entry_mode=entry_mode,
        atr_period=2,
        cube_reward_multiple=0.1,
        cube_stop_buffer_atr=0.0,
        trail_atr_mult=0.0,
    )


def _execution():
    return ExecutionConfig(
        maker_fee_bps=2.0,
        taker_fee_bps=5.0,
        limit_slippage_bps=0.0,
        market_slippage_bps=0.0,
        exit_slippage_bps=0.0,
        spread_bps=0.0,
    )


def _prepare_frame(cube_frame, entry_mode):
    frame = cube_frame.copy()
    if entry_mode == "market":
        values = {
            8: [102.0, 102.2, 101.8, 102.1],
            9: [102.1, 102.5, 101.9, 102.2],
            10: [102.0, 102.1, 101.9, 102.0],
        }
    else:
        values = {
            8: [102.0, 102.2, 101.4, 102.1],
            9: [102.0, 102.0, 101.6, 101.8],
            10: [101.8, 102.0, 101.4, 101.6],
        }
    for position, row in values.items():
        frame.loc[frame.index[position], ["open", "high", "low", "close"]] = row
    return frame


def test_market_partial_exit_and_breakeven(cube_frame, spec, risk_config):
    frame = _prepare_frame(cube_frame, "market")
    result = run_backtest(frame, spec, _config("market"), _execution(), risk_config)
    assert len(result["trades"]) == 2
    first, second = result["trades"]
    assert first["reason"] == "TP1"
    assert first["partial"]
    assert first["entry_fee_bps"] == 5.0
    assert first["exit_fee_bps"] == 5.0
    assert second["reason"] == "BREAKEVEN_SL"
    assert first["position_id"] == second["position_id"]
    assert first["quantity"] == pytest.approx(second["quantity"] * 4)
    assert first["exit_time"] > first["entry_time"]


def test_limit_entry_uses_maker_fee(cube_frame, spec, risk_config):
    frame = _prepare_frame(cube_frame, "limit")
    result = run_backtest(frame, spec, _config("limit"), _execution(), risk_config)
    assert result["trades"]
    first = result["trades"][0]
    assert first["raw_entry_price"] == pytest.approx(101.5)
    assert first["entry_fee_bps"] == 2.0
    assert first["exit_fee_bps"] == 5.0


def test_funding_calendar_is_signed_for_long_and_short(spec):
    entry = pd.Timestamp("2024-01-01T00:00:00Z")
    funding_time = entry + pd.Timedelta(hours=8)
    calendar = FundingCalendar(pd.DataFrame({"rate": [0.001]}, index=[funding_time]))
    signal = Signal("cube", "LONG", "market", None, 99.0, 10.0, 0, 0)
    active = ActivePosition(
        position_id=1,
        signal=signal,
        direction="LONG",
        spec=spec,
        entry_index=0,
        entry_time=entry,
        raw_entry_price=100.0,
        entry_price=100.0,
        stop=99.0,
        target=110.0,
        original_volume=2.0,
        remaining_volume=2.0,
        entry_fee_total=0.0,
        entry_slippage_total=0.0,
        entry_spread_total=0.0,
        funding_index=calendar.index_after(entry),
    )
    calendar.accrue(active, funding_time)
    assert active.funding_accrued == pytest.approx(0.2)
    active.direction = "SHORT"
    active.funding_accrued = 0.0
    active.funding_index = 0
    calendar.accrue(active, funding_time)
    assert active.funding_accrued == pytest.approx(-0.2)


def test_funding_is_allocated_once_across_partial_exit(cube_frame, spec, risk_config):
    frame = _prepare_frame(cube_frame, "market")
    funding = pd.DataFrame({"rate": [0.001]}, index=[frame.index[9]])
    result = run_backtest(frame, spec, _config(), _execution(), risk_config, funding)
    first, second = result["trades"]
    original_quantity = first["quantity"] + second["quantity"]
    assert first["funding_cost"] == pytest.approx(second["funding_cost"] * 4)
    assert first["funding_cost"] + second["funding_cost"] == pytest.approx(original_quantity * 102.0 * 0.001)


def test_future_bars_do_not_change_prior_trade(cube_frame, spec, risk_config):
    frame = _prepare_frame(cube_frame, "market")
    baseline = run_backtest(frame, spec, _config(), _execution(), risk_config)
    changed = frame.copy()
    changed.loc[changed.index[15]:, ["open", "high", "low", "close"]] = 1000.0
    result = run_backtest(changed, spec, _config(), _execution(), risk_config)
    assert baseline["trades"][0]["entry_time"] == result["trades"][0]["entry_time"]
    assert baseline["trades"][0]["exit_time"] == result["trades"][0]["exit_time"]
    assert baseline["trades"][0]["net_pnl"] == pytest.approx(result["trades"][0]["net_pnl"])
