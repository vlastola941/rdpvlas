import pandas as pd
import pytest

from bingx_sorokafin_bot.config import ExecutionConfig, RiskConfig
from bingx_sorokafin_bot.risk import RiskManager, calculate_position_size, round_to_step


def test_price_rounding_uses_exchange_step():
    assert round_to_step(101.234, 0.01) == 101.23
    assert round_to_step(0.123456, 0.0001) == 0.1235


def test_position_size_uses_stop_and_lot_step(spec):
    execution = ExecutionConfig(maker_fee_bps=0, taker_fee_bps=0, limit_slippage_bps=0, market_slippage_bps=0, exit_slippage_bps=0, spread_bps=0)
    quantity = calculate_position_size(10000, 100.0, 99.0, spec, execution, 1.0)
    assert quantity == pytest.approx(100.0)
    costly = ExecutionConfig()
    assert calculate_position_size(10000, 100.0, 99.0, spec, costly, 1.0) < quantity


def test_daily_loss_lock():
    config = RiskConfig(initial_equity=1000, risk_percent=1, max_daily_loss_pct=2.5, max_drawdown_pct=100)
    risk = RiskManager(config)
    timestamp = pd.Timestamp("2024-01-01T12:00:00Z")
    risk.register_pnl(-20, timestamp)
    assert risk.can_trade(timestamp)
    risk.register_pnl(-10, timestamp)
    assert not risk.can_trade(timestamp)


def test_balance_sync_feeds_drawdown_lock():
    config = RiskConfig(initial_equity=1000, risk_percent=1, max_daily_loss_pct=100, max_drawdown_pct=6)
    risk = RiskManager(config)
    timestamp = pd.Timestamp("2024-01-01T12:00:00Z")
    risk.sync_equity(900, timestamp)
    assert not risk.can_trade(timestamp)


def test_drawdown_lock_uses_peak_equity():
    config = RiskConfig(initial_equity=1000, risk_percent=1, max_daily_loss_pct=100, max_drawdown_pct=6)
    risk = RiskManager(config)
    timestamp = pd.Timestamp("2024-01-01T12:00:00Z")
    risk.register_pnl(100, timestamp)
    risk.register_pnl(-70, timestamp)
    assert not risk.can_trade(timestamp)
