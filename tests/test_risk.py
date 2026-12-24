import pandas as pd

from goldbot.config import RiskConfig
from goldbot.risk import RiskManager


def test_position_size_uses_fixed_fractional_risk():
    manager = RiskManager(RiskConfig(equity=10000, risk_per_trade_pct=1.0))
    assert manager.position_size(100, 98) == 50.0


def test_daily_loss_locks_new_trades():
    manager = RiskManager(RiskConfig(equity=10000, risk_per_trade_pct=1.0, max_daily_loss_pct=2.0))
    timestamp = pd.Timestamp("2024-01-02 12:00", tz="UTC")
    manager.register_pnl(-300, timestamp)
    assert not manager.can_trade(timestamp)
