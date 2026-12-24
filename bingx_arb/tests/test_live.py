import pandas as pd
import pytest

from pairsbot.config import PairConfig
from pairsbot.live import LiveArbBot, LiveBasket, LiveSettings, flatten_symbol, load_live_settings
from pairsbot.research import PairModel


class FakeExchange:
    def __init__(self, positions=None, fail_symbols=None):
        self.positions = positions or {}
        self.fail_symbols = fail_symbols or set()
        self.orders = []
        self.order_info = {}

    def set_leverage(self, *args, **kwargs):
        return None

    def fetch_positions(self, symbols=None):
        result = []
        for symbol in symbols or self.positions:
            side, contracts = self.positions.get(symbol, ("", 0.0))
            result.append({"symbol": symbol, "positionSide": side, "contracts": contracts})
        return result

    def amount_to_precision(self, symbol, amount):
        return amount

    def create_order(self, symbol, type_, side, amount, params=None):
        if symbol in self.fail_symbols:
            raise RuntimeError("order failed")
        params = params or {}
        self.orders.append({"symbol": symbol, "side": side, "amount": amount, "params": params})
        current_side, current_quantity = self.positions.get(symbol, ("", 0.0))
        if params.get("reduceOnly"):
            remaining = max(current_quantity - amount, 0.0)
            self.positions[symbol] = (current_side if remaining > 0 else "", remaining)
        else:
            self.positions[symbol] = ("LONG" if side == "buy" else "SHORT", amount)
        order_id = str(len(self.orders))
        self.order_info[order_id] = {"id": order_id, "status": "closed", "filled": amount, "average": 100.0}
        return self.order_info[order_id]

    def fetch_order(self, order_id, symbol):
        return self.order_info[order_id]

    def cancel_order(self, order_id, symbol):
        return None


def settings(tmp_path):
    return LiveSettings(
        api_key="test-key",
        secret_key="test-secret",
        use_sandbox=True,
        allow_live_trading=False,
        leverage=5,
        poll_seconds=20,
        state_file=tmp_path / "state.json",
    )


def basket(stage="EMERGENCY"):
    return LiveBasket(
        pair_name="BTC_ETH",
        direction="SHORT_A_LONG_B",
        symbol_a="ETH/USDT",
        symbol_b="BTC/USDT",
        qty_a=2.0,
        qty_b=3.0,
        entry_a=100.0,
        entry_b=100.0,
        entry_ts=0.0,
        entry_z=2.2,
        stage=stage,
        model={"alpha": 0.0, "beta": 1.0, "spread_mean": 0.0, "spread_std": 1.0, "correlation": 1.0, "coint_pvalue": 0.0},
    )


def test_flatten_symbol_closes_position(tmp_path):
    exchange = FakeExchange({"ETH/USDT:USDT": ("LONG", 2.0)})
    assert flatten_symbol(exchange, "ETH/USDT", False)
    assert exchange.positions["ETH/USDT:USDT"][1] == 0
    assert exchange.orders[0]["params"]["reduceOnly"] is True


def test_reconcile_removes_basket_only_after_both_legs_flat(tmp_path):
    exchange = FakeExchange({"ETH/USDT:USDT": ("SHORT", 2.0)})
    bot = LiveArbBot(exchange, PairConfig(), settings(tmp_path))
    item = basket()
    bot.baskets[item.pair_name] = item
    assert bot.reconcile_basket(item) is True
    assert item.pair_name not in bot.baskets


def test_failed_second_leg_keeps_emergency_state(tmp_path):
    exchange = FakeExchange(
        {"ETH/USDT:USDT": ("SHORT", 2.0), "BTC/USDT:USDT": ("LONG", 3.0)},
        fail_symbols={"BTC/USDT:USDT"},
    )
    bot = LiveArbBot(exchange, PairConfig(), settings(tmp_path))
    item = basket(stage="CLOSING")
    bot.baskets[item.pair_name] = item
    assert bot.reconcile_basket(item) is False
    assert item.pair_name in bot.baskets
    assert item.stage == "EMERGENCY"


def test_entry_hedge_failure_flattens_first_leg(tmp_path):
    exchange = FakeExchange(fail_symbols={"BTC/USDT:USDT"})
    bot = LiveArbBot(exchange, PairConfig(), settings(tmp_path))
    model = PairModel(0.0, 1.0, 0.0, 1.0, 1.0, 0.0)
    row = pd.Series({"A": 100.0, "B": 100.0})
    timestamp = pd.Timestamp("2024-01-02 12:00", tz="UTC")
    bot.enter("SHORT_A_LONG_B", model, 2.2, row, timestamp)
    assert bot.config.name not in bot.baskets
    assert exchange.positions["ETH/USDT:USDT"][1] == 0


def test_real_mode_requires_explicit_approval(monkeypatch, tmp_path):
    monkeypatch.setenv("BINGX_ENV_FILE", str(tmp_path / "missing.env"))
    monkeypatch.setenv("BINGX_API_KEY", "test-key")
    monkeypatch.setenv("BINGX_SECRET_KEY", "test-secret")
    monkeypatch.setenv("USE_SANDBOX", "False")
    monkeypatch.delenv("ALLOW_LIVE_TRADING", raising=False)
    with pytest.raises(RuntimeError):
        load_live_settings()
    monkeypatch.setenv("ALLOW_LIVE_TRADING", "True")
    loaded = load_live_settings()
    assert loaded.use_sandbox is False
    assert loaded.allow_live_trading is True
