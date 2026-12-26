import json
import time
from datetime import datetime, timezone

import pytest

import msr_bot.live as live_module
from msr_bot.config import DEFAULT_RISK_BY_PAIR, RESEARCH_RISK_BY_PAIR, load_safety_settings
from msr_bot.live import MSNRBot
from msr_bot.risk import calculate_position_size


class FakeExchange:
    def __init__(self, positions=None, orders=None):
        self.positions = list(positions or [])
        self.orders = list(orders or [])
        self.cancelled = []
        self.leverage_calls = []
        self.created = []
        self.balance = {"total": {}}
        self.order_results = {}

    def fetch_order(self, order_id, symbol):
        return self.order_results.get(str(order_id), {"status": "open", "filled": 0})

    def fetch_balance(self):
        return self.balance

    def fetch_positions(self):
        return self.positions

    def fetch_open_orders(self, symbol=None):
        if symbol is None:
            return self.orders
        return [order for order in self.orders if order.get("symbol") == symbol]

    def cancel_order(self, order_id, symbol):
        self.cancelled.append((str(order_id), symbol))
        return {"id": order_id, "status": "canceled"}

    def set_leverage(self, leverage, symbol, params=None):
        self.leverage_calls.append((leverage, symbol, (params or {}).get("side")))

    def amount_to_precision(self, symbol, amount):
        return amount

    def price_to_precision(self, symbol, price):
        return price

    def create_order(self, symbol, kind, side, amount, price=None, params=None):
        order = {"id": f"own-{len(self.created)}", "symbol": symbol, "type": kind, "amount": amount}
        self.created.append(order)
        return order

    def fetch_ticker(self, symbol):
        return {"last": self.ticker_price}


def make_bot(exchange=None):
    bot = MSNRBot.__new__(MSNRBot)
    bot.ex = exchange or FakeExchange()
    bot.symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    bot.clusters = {"BTC/USDT": "majors", "ETH/USDT": "majors", "SOL/USDT": "alts"}
    bot.open_trades = {}
    bot.pending = {}
    bot._owned_orders = {}
    bot.recent_order_ttl = 86400
    bot._positions_cache = {"ts": 0, "data": [], "ok": True}
    bot.max_positions = 2
    bot.max_per_cluster = 1
    bot.leverage = 5
    bot.hedge_mode = False
    return bot


def order(order_id, symbol="BTC/USDT:USDT", kind="limit"):
    return {"id": order_id, "symbol": symbol, "type": kind, "info": {}}


def test_count_positions_ignores_foreign_account_positions():
    exchange = FakeExchange(positions=[
        {"symbol": "SOL/USDT:USDT", "contracts": 10, "side": "long"},
        {"symbol": "BTC/USDT:USDT", "contracts": 20, "side": "short"},
    ])
    bot = make_bot(exchange)
    bot.open_trades = {"BTC/USDT": {"side": "BUY"}}
    bot.pending = {"ETH/USDT": {"side": "SELL"}}
    assert bot.count_positions() == 2


def test_foreign_position_does_not_count_as_owned_or_open():
    bot = make_bot(FakeExchange(positions=[
        {"symbol": "BTC/USDT:USDT", "contracts": 20, "side": "long"},
    ]))
    assert bot.count_positions() == 0
    assert not bot.has_open_position("BTC/USDT")


def test_cluster_filter_ignores_foreign_positions_but_counts_own_pending():
    bot = make_bot(FakeExchange(positions=[
        {"symbol": "ETH/USDT:USDT", "contracts": 20, "side": "long"},
    ]))
    assert bot._cluster_allows("BTC/USDT", "BUY")
    bot.pending["BTC/USDT"] = {"side": "BUY"}
    assert not bot._cluster_allows("BTC/USDT", "BUY")


def test_cleanup_cancels_only_own_nonprotective_orders():
    exchange = FakeExchange(orders=[
        order("own-limit"),
        order("foreign-limit"),
        order("own-stop", kind="STOP_MARKET"),
        order("foreign-stop", kind="STOP_MARKET"),
    ])
    bot = make_bot(exchange)
    bot._owned_orders = {
        "own-limit": {"symbol": "BTC/USDT:USDT", "ts": time.time(), "active": False},
        "own-stop": {"symbol": "BTC/USDT:USDT", "ts": time.time(), "active": False},
    }
    bot._cleanup_orphans()
    assert exchange.cancelled == [("own-limit", "BTC/USDT:USDT")]


def test_cleanup_preserves_own_pending_and_foreign_orders():
    exchange = FakeExchange(orders=[order("own-pending"), order("foreign-limit")])
    bot = make_bot(exchange)
    bot.pending["BTC/USDT"] = {"order_id": "own-pending", "side": "BUY"}
    bot._cleanup_orphans()
    assert exchange.cancelled == []


def test_close_cleanup_cancels_only_owned_protective_order():
    exchange = FakeExchange(orders=[
        order("own-stop", kind="STOP_MARKET"),
        order("foreign-limit"),
    ])
    bot = make_bot(exchange)
    bot.open_trades["BTC/USDT"] = {"side": "BUY", "sl_order_id": "own-stop"}
    bot._cancel_orphan_orders("BTC/USDT")
    assert exchange.cancelled == [("own-stop", "BTC/USDT:USDT")]


@pytest.mark.parametrize("hedge_mode,expected_sides", [
    (True, ["LONG", "SHORT"]),
    (False, ["BOTH"]),
])
def test_leverage_uses_hedge_specific_sides(hedge_mode, expected_sides):
    exchange = FakeExchange()
    bot = make_bot(exchange)
    bot.symbols = ["BTC/USDT"]
    bot.hedge_mode = hedge_mode
    bot._set_leverage_once()
    assert [call[2] for call in exchange.leverage_calls] == expected_sides
    assert all(call[0] == 5 and call[1] == "BTC/USDT:USDT" for call in exchange.leverage_calls)


def test_safety_defaults_and_real_trading_opt_in():
    settings = load_safety_settings({})
    assert settings.use_sandbox is True
    assert settings.allow_live_trading is False
    assert settings.leverage == 5
    with pytest.raises(RuntimeError):
        load_safety_settings({"USE_SANDBOX": "False"})
    settings = load_safety_settings({
        "USE_SANDBOX": "False",
        "ALLOW_LIVE_TRADING": "True",
        "BINGX_LEVERAGE": "10",
    })
    assert settings.use_sandbox is False
    assert settings.allow_live_trading is True
    assert settings.leverage == 10


def test_differentiated_risk_by_pair():
    assert RESEARCH_RISK_BY_PAIR == {
        "DOGE/USDT": 0.40,
        "BTC/USDT": 0.30,
        "BNB/USDT": 0.30,
        "LINK/USDT": 0.30,
        "HYPE/USDT": 0.30,
        "ADA/USDT": 0.25,
        "AVAX/USDT": 0.25,
        "SOL/USDT": 0.25,
        "ETH/USDT": 0.20,
    }
    assert DEFAULT_RISK_BY_PAIR == {}
    for symbol, risk_pct in RESEARCH_RISK_BY_PAIR.items():
        size, risk_usdt, distance = calculate_position_size(
            10000, 100, 99, risk_pct, 100000, lambda value: value,
        )
        assert risk_usdt == pytest.approx(10000 * risk_pct / 100)
        assert size == pytest.approx(risk_usdt / distance / 100)
        assert distance == pytest.approx(0.01)


def test_three_stop_streak_blocks_entries_before_signal_generation():
    bot = make_bot()
    bot.current_utc_day = datetime.now(timezone.utc).date()
    bot.sl_streak = 3
    bot.sl_streak_max = 3
    bot._streak_logged = bot.current_utc_day
    bot.last_signal_times = {}
    bot.cooldown_min = 30
    bot.trade_weekends = True
    bot._msnr_signal = lambda symbol: pytest.fail("signal generation must not run")
    assert bot.analyze("BTC/USDT", 0) is None


def test_partial_tp_is_half_at_1_5r():
    exchange = FakeExchange()
    bot = make_bot(exchange)
    bot.use_partial_tp = True
    bot.partial_r = 1.5
    bot.partial_pct = 0.5
    sl_id, rest, tp1 = bot._place_bracket("BTC/USDT", "BUY", 10, 100, 90, 130)
    assert rest == 5
    assert tp1 == 115
    assert [item["type"] for item in exchange.created] == [
        "STOP_MARKET", "TAKE_PROFIT_MARKET", "TAKE_PROFIT_MARKET",
    ]
    assert exchange.created[1]["amount"] == 5
    assert exchange.created[2]["amount"] == 5


def test_breakeven_trigger_is_2r():
    exchange = FakeExchange()
    exchange.ticker_price = 120
    bot = make_bot(exchange)
    bot.open_trades["BTC/USDT"] = {"side": "BUY", "entry": 100, "sl": 90, "be_done": False}
    bot.be_trigger_r = 2.0
    bot._get_actual_position_size = lambda symbol: 5
    calls = []
    bot._move_sl_to_breakeven = lambda symbol, trade, actual: calls.append((symbol, actual)) or True
    bot._manage_breakeven()
    assert calls == [("BTC/USDT", 5)]


def test_partial_tp_moves_to_breakeven_immediately():
    bot = make_bot()
    bot.use_partial_tp = True
    bot.partial_pct = 0.5
    bot.partial_r = 1.5
    bot.open_trades["BTC/USDT"] = {
        "side": "BUY", "entry": 100, "sl": 90, "size_rest": 5, "partial_done": False,
    }
    bot._get_actual_position_size = lambda symbol: 5
    bot._resize_sl = lambda *args, **kwargs: pytest.fail("partial must use breakeven resize")
    be_calls = []
    bot._move_sl_to_breakeven = lambda symbol, trade, actual: be_calls.append((symbol, actual)) or True
    bot.reject_stats = {"PARTIAL": 0}
    bot.send_tg = lambda message: None
    bot._save_state = lambda: None
    bot._manage_partial()
    assert be_calls == [("BTC/USDT", 5)]
    assert bot.open_trades["BTC/USDT"]["partial_done"] is True


def test_real_mode_is_rejected_before_exchange_creation(monkeypatch):
    monkeypatch.setenv("USE_SANDBOX", "False")
    monkeypatch.delenv("ALLOW_LIVE_TRADING", raising=False)

    def forbidden_client(*args, **kwargs):
        raise AssertionError("exchange client must not be created")

    monkeypatch.setattr(live_module.ccxt, "bingx", forbidden_client)
    with pytest.raises(RuntimeError):
        MSNRBot()


def test_state_reloads_active_trades_from_previous_day(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({
        "current_utc_day": "2000-01-01",
        "open_trades": {"BTC/USDT": {"side": "BUY", "sl_order_id": "own-stop"}},
        "pending": {"ETH/USDT": {"order_id": "own-pending", "side": "SELL"}},
        "owned_orders": {
            "own-stop": {"symbol": "BTC/USDT:USDT", "ts": time.time(), "active": True},
        },
    }), encoding="utf-8")
    monkeypatch.setattr(live_module, "STATE_FILE", str(path))
    bot = make_bot()
    bot.reject_stats = {}
    bot._load_state()
    assert bot.open_trades["BTC/USDT"]["sl_order_id"] == "own-stop"
    assert bot.pending["ETH/USDT"]["order_id"] == "own-pending"
    assert bot._owned_orders["own-stop"]["active"] is True


def test_balance_uses_usdt_in_real_mode_not_vst():
    exchange = FakeExchange()
    exchange.balance = {"total": {"VST": 100, "USDT": 200}}
    bot = make_bot(exchange)
    bot.use_sandbox = False
    assert bot.get_balance() == 200
    bot.use_sandbox = True
    assert bot.get_balance() == 100


def test_atr_trailing_moves_only_favorably_after_partial():
    exchange = FakeExchange()
    exchange.ticker_price = 120
    bot = make_bot(exchange)
    bot.be_offset_pct = 0.0007
    bot.atr_trail_mult = 1.0
    bot.open_trades["BTC/USDT"] = {
        "side": "BUY", "entry": 100, "sl": 100.07, "partial_done": True,
    }
    bot._get_actual_position_size = lambda symbol: 5
    bot._current_atr = lambda symbol: 2.0
    trail_calls = []
    bot._resize_sl = lambda symbol, trade, actual, stop_price=None: trail_calls.append(stop_price) or True
    bot._save_state = lambda: None
    bot._manage_atr_trailing()
    assert trail_calls == [118.0]
    exchange.ticker_price = 101
    bot._manage_atr_trailing()
    assert trail_calls == [118.0]


def test_pending_foreign_position_is_not_adopted():
    exchange = FakeExchange(
        positions=[{"symbol": "BTC/USDT:USDT", "contracts": 20, "side": "long"}],
        orders=[order("own-pending")],
    )
    exchange.order_results["own-pending"] = {"status": "open", "filled": 0}
    bot = make_bot(exchange)
    bot.pending["BTC/USDT"] = {"order_id": "own-pending", "side": "BUY"}
    bot._place_stop_only = lambda *args: pytest.fail("foreign position must not receive an MSNR stop")
    bot._on_limit_filled = lambda *args: pytest.fail("foreign position must not be adopted")
    bot._monitor_pending()
    assert bot.ex.cancelled == []
    assert "BTC/USDT" in bot.pending


def test_empty_oos_universe_blocks_analyze_and_open_trade(monkeypatch):
    monkeypatch.setenv("USE_SANDBOX", "True")
    monkeypatch.setenv("ALLOW_LIVE_TRADING", "False")
    bot = MSNRBot(exchange=object(), binance_exchange=object(), initialize=False)
    assert bot.symbols == []
    assert bot.risk_by_pair == {}
    assert bot.analyze("BTC/USDT", 0) is None
    assert not bot.open_trade({"symbol": "BTC/USDT", "side": "BUY"})
