import pandas as pd

from pairsbot.config import RiskConfig
from pairsbot.risk import RiskManager


def test_daily_loss_locks_new_baskets():
    manager = RiskManager(RiskConfig(equity=10000, max_daily_loss_pct=2.0))
    timestamp = pd.Timestamp("2024-01-02 12:00", tz="UTC")
    manager.register_pnl(-300, timestamp)
    assert not manager.can_trade(timestamp)
