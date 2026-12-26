import csv
from dataclasses import asdict, replace

import pandas as pd
import pytest

from bingx_sorokafin_bot.config import StrategyConfig
from bingx_sorokafin_bot.deribit_options import DeribitOptionLevels
from bingx_sorokafin_bot.live import (
    CSV_FIELDS,
    DEFAULT_PORTFOLIO,
    BingxSorokafinLiveBot,
    LiveCombination,
    LivePending,
    LivePosition,
    LiveSettings,
    append_csv_log,
    close_market,
    create_protected_order,
    deribit_hybrid_combinations,
    load_live_settings,
    normalize,
    portfolio_for_settings,
)


class FakeExchange:
    def __init__(self):
        self.positions = {}
        self.orders = []
        self.order_info = {}
        self.trades = []
        self.closed_orders = []
        self.leverage_calls = []
        self.price = 110.0

    def fetch_balance(self):
        return {"total": {"VST": 10000.0, "USDT": 20000.0}}

    def market(self, symbol):
        return {
            "contractSize": 1.0,
            "precision": {"amount": 3, "price": 2},
            "limits": {"amount": {"min": 0.001, "max": 10000.0}},
        }

    def amount_to_precision(self, symbol, amount):
        return amount

    def fetch_positions(self, symbols=None):
        selected = symbols or list(self.positions)
        return [self.positions.get(symbol, {"symbol": symbol, "positionSide": "", "contracts": 0}) for symbol in selected]

    def fetch_ticker(self, symbol):
        return {"bid": self.price, "ask": self.price, "last": self.price}

    def create_order(self, symbol, type_, side, amount, price=None, params=None):
        params = params or {}
        self.orders.append({"symbol": symbol, "side": side, "amount": amount, "params": params})
        current = self.positions.get(symbol, {"positionSide": "", "contracts": 0.0, "entryPrice": 100.0})
        remaining = max(float(current["contracts"]) - amount, 0.0) if params.get("reduceOnly") else amount
        self.positions[symbol] = {
            "symbol": symbol,
            "positionSide": current["positionSide"] if remaining > 0 else "",
            "contracts": remaining,
            "entryPrice": current.get("entryPrice", 100.0),
        }
        order_id = str(len(self.orders))
        self.order_info[order_id] = {"id": order_id, "status": "closed", "filled": amount, "average": 110.0}
        return self.order_info[order_id]

    def fetch_order(self, order_id, symbol):
        return self.order_info[order_id]

    def set_leverage(self, leverage, symbol, params=None):
        self.leverage_calls.append((leverage, symbol, params or {}))

    def fetch_my_trades(self, symbol=None, since=None, limit=None):
        return self.trades

    def fetch_closed_orders(self, symbol=None, since=None, limit=None):
        return self.closed_orders

    def cancel_order(self, order_id, symbol):
        return None


def settings(tmp_path):
    return LiveSettings(
        api_key="test-key",
        secret_key="test-secret",
        state_file=tmp_path / "state.json",
        log_file=tmp_path / "trades.csv",
    )


def combination():
    return LiveCombination(
        coin="BTC",
        symbol="BTC/USDT:USDT",
        timeframe="H1",
        strategy=StrategyConfig(model="cube", atr_period=2),
        net_pnl_usdt=100.0,
        profit_factor=2.0,
        round_trips=5,
        positive_folds=3,
        fold_count=3,
        max_drawdown_pct=2.0,
    )


def test_default_portfolio_contains_only_approved_combinations():
    assert all(item.oos_approved for item in DEFAULT_PORTFOLIO)


def test_default_portfolio_contains_six_demo_combinations():
    assert len(DEFAULT_PORTFOLIO) == 6
    assert {(item.coin, item.timeframe) for item in DEFAULT_PORTFOLIO} == {
        ("LINK", "H1"),
        ("ETH", "M15"),
        ("BTC", "H1"),
        ("XRP", "H1"),
        ("LINK", "H4"),
        ("NEAR", "H1"),
    }
    assert all(item.oos_approved for item in DEFAULT_PORTFOLIO)


def test_empty_portfolio_blocks_live_entries(tmp_path):
    bot = BingxSorokafinLiveBot(FakeExchange(), [], settings(tmp_path))
    assert not bot.entries_enabled
    bot.run_once()


def test_real_mode_requires_explicit_approval(monkeypatch, tmp_path):
    monkeypatch.setenv("BINGX_ENV_FILE", str(tmp_path / "missing.env"))
    monkeypatch.setenv("BINGX_API_KEY", "test-key")
    monkeypatch.setenv("BINGX_SECRET_KEY", "test-secret")
    monkeypatch.setenv("USE_SANDBOX", "False")
    monkeypatch.delenv("ALLOW_LIVE_TRADING", raising=False)
    with pytest.raises(RuntimeError):
        load_live_settings()
    monkeypatch.setenv("ALLOW_LIVE_TRADING", "True")
    with pytest.raises(RuntimeError):
        load_live_settings()
    monkeypatch.setenv("BINGX_REAL_PORTFOLIO_APPROVED", "True")
    loaded = load_live_settings()
    assert not loaded.use_sandbox
    assert loaded.allow_live_trading
    assert loaded.real_portfolio_approved


def test_bot_real_mode_requires_fixed_holdout_approval(tmp_path):
    config = settings(tmp_path)
    config.use_sandbox = False
    config.allow_live_trading = True
    with pytest.raises(RuntimeError):
        BingxSorokafinLiveBot(FakeExchange(), [combination()], config)
    config.real_portfolio_approved = True
    bot = BingxSorokafinLiveBot(FakeExchange(), [combination()], config)
    assert bot.entries_enabled


def test_live_combination_rejects_unapproved_or_weak_results():
    with pytest.raises(ValueError):
        LiveCombination(**{**asdict(combination()), "oos_approved": False})
    with pytest.raises(ValueError):
        LiveCombination(**{**asdict(combination()), "positive_folds": 2})


def test_live_rejects_weakened_risk_limits(tmp_path):
    config = settings(tmp_path)
    config.risk_config = replace(config.risk_config, max_drawdown_pct=7.0)
    with pytest.raises(ValueError):
        BingxSorokafinLiveBot(FakeExchange(), [combination()], config)


def test_protected_order_requires_atomic_sl_tp_support():
    class ProtectedExchange:
        def create_order_with_take_profit_and_stop_loss(self, symbol, type_, side, amount, price, takeProfit, stopLoss, params):
            return {"symbol": symbol, "type": type_, "side": side, "amount": amount, "price": price, "takeProfit": takeProfit, "stopLoss": stopLoss, "params": params}

    order = create_protected_order(ProtectedExchange(), "BTC/USDT", "market", "buy", 1.0, None, 90.0, 110.0, True, "LONG")
    assert order["takeProfit"] == 110.0
    assert order["stopLoss"] == 90.0
    assert order["params"]["positionSide"] == "LONG"
    class FallbackExchange:
        def create_order(self, symbol, type_, side, amount, price=None, params=None):
            return {"symbol": symbol, "type": type_, "side": side, "amount": amount, "price": price, "params": params or {}}

    fallback = create_protected_order(FallbackExchange(), "BTC/USDT", "market", "buy", 1.0, None, 90.0, 110.0, True, "LONG", reduce_only=True)
    assert fallback["params"]["positionSide"] == "LONG"
    assert "reduceOnly" not in fallback["params"]
    assert fallback["params"]["STOP_MARKET"]["stopLossPrice"] == 90.0
    assert fallback["params"]["TAKE_PROFIT_MARKET"]["takeProfitPrice"] == 110.0
    with pytest.raises(RuntimeError):
        create_protected_order(object(), "BTC/USDT", "market", "buy", 1.0, None, 90.0, 110.0, False, "LONG")


def test_hedge_close_omits_reduce_only():
    exchange = FakeExchange()
    close_market(exchange, "BTC/USDT", "LONG", 1.0, True)
    assert exchange.orders[0]["params"] == {"positionSide": "LONG"}


def test_corrupted_state_blocks_entries(tmp_path):
    state = tmp_path / "state.json"
    state.write_text("not-json", encoding="utf-8")
    config = settings(tmp_path)
    bot = BingxSorokafinLiveBot(FakeExchange(), [combination()], config)
    assert not bot.state_valid
    bot.run_once()


def test_partial_close_leaves_twenty_percent_at_breakeven(tmp_path):
    exchange = FakeExchange()
    symbol = normalize("BTC/USDT")
    exchange.positions[symbol] = {"symbol": symbol, "positionSide": "LONG", "contracts": 10.0, "entryPrice": 100.0}
    config = settings(tmp_path)
    bot = BingxSorokafinLiveBot(exchange, [combination()], config)
    item = LivePosition(
        position_id="p1",
        combination=asdict(combination()),
        symbol=symbol,
        direction="LONG",
        entry_price=100.0,
        stop=90.0,
        target=110.0,
        volume=10.0,
        remaining_volume=10.0,
        entry_time="2024-01-01T00:00:00Z",
    )
    bot.positions[item.position_id] = item
    bot._close_or_partial(item, "TP1")
    assert item.partial_done
    assert item.remaining_volume == pytest.approx(2.0)
    assert item.stop == item.entry_price
    assert exchange.orders[0]["amount"] == pytest.approx(8.0)
    assert exchange.orders[0]["params"]["reduceOnly"] is True


def test_expired_pending_order_is_cancelled(tmp_path):
    exchange = FakeExchange()
    exchange.order_info["open-order"] = {"id": "open-order", "status": "open"}
    bot = BingxSorokafinLiveBot(exchange, [combination()], settings(tmp_path))
    pending = LivePending(
        pending_id="p1",
        combination=asdict(combination()),
        symbol=normalize("BTC/USDT"),
        direction="LONG",
        order_id="open-order",
        entry_price=100.0,
        stop=90.0,
        target_offset=10.0,
        quantity=1.0,
        created_time="2020-01-01T00:00:00Z",
    )
    bot.pending[pending.pending_id] = pending
    bot._reconcile_pending()
    assert bot.pending == {}


def _history_position():
    return LivePosition(
        position_id="p1",
        combination=asdict(combination()),
        symbol=normalize("BTC/USDT"),
        direction="LONG",
        entry_price=100.0,
        stop=90.0,
        target=110.0,
        volume=10.0,
        remaining_volume=10.0,
        entry_time="2024-01-01T00:00:00Z",
        entry_order_id="entry-1",
        registered_pnl_usdt=0.0,
    )


def _history_trades():
    return [
        {
            "id": "trade-entry",
            "order": "entry-1",
            "symbol": normalize("BTC/USDT"),
            "timestamp": 1704067200000,
            "side": "buy",
            "amount": 10.0,
            "price": 100.0,
            "fee": {"cost": 0.05, "currency": "USDT"},
        },
        {
            "id": "trade-exit",
            "order": "exit-1",
            "symbol": normalize("BTC/USDT"),
            "timestamp": 1704070800000,
            "side": "sell",
            "amount": 10.0,
            "price": 110.0,
            "fee": {"cost": 0.055, "currency": "USDT"},
        },
    ]


def test_reconcile_on_start_uses_actual_history_pnl_and_is_idempotent(tmp_path):
    exchange = FakeExchange()
    exchange.trades = _history_trades()
    symbol = normalize("BTC/USDT")
    exchange.positions[symbol] = {"symbol": symbol, "positionSide": "", "contracts": 0.0}
    bot = BingxSorokafinLiveBot(exchange, [combination()], settings(tmp_path))
    bot.positions["p1"] = _history_position()
    bot.reconcile_on_start()
    assert "p1" not in bot.positions
    assert bot.state_valid
    assert bot.risk.equity == pytest.approx(10000.0 + 99.895)
    with (tmp_path / "trades.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert rows[-1]["action"] == "RECONCILED_CLOSE"
    assert float(rows[-1]["pnl_usdt"]) == pytest.approx(99.895)
    equity = bot.risk.equity
    bot.reconcile_on_start()
    assert bot.risk.equity == pytest.approx(equity)


def test_reconcile_closed_orders_fallback(tmp_path):
    exchange = FakeExchange()
    symbol = normalize("BTC/USDT")
    exchange.closed_orders = [
        {
            "id": "entry-1",
            "symbol": symbol,
            "status": "closed",
            "timestamp": 1704067200000,
            "side": "buy",
            "filled": 10.0,
            "average": 100.0,
            "fee": {"cost": 0.05, "currency": "USDT"},
        },
        {
            "id": "exit-1",
            "symbol": symbol,
            "status": "closed",
            "timestamp": 1704070800000,
            "side": "sell",
            "filled": 10.0,
            "average": 110.0,
            "fee": {"cost": 0.055, "currency": "USDT"},
        },
    ]
    exchange.positions[symbol] = {"symbol": symbol, "positionSide": "", "contracts": 0.0}
    bot = BingxSorokafinLiveBot(exchange, [combination()], settings(tmp_path))
    bot.positions["p1"] = _history_position()
    assert bot._reconcile_closed_position(bot.positions["p1"])
    assert bot.risk.equity == pytest.approx(10000.0 + 99.895)


def test_partial_position_reconciliation_adjusts_remaining_pnl(tmp_path):
    exchange = FakeExchange()
    entry, partial_exit = _history_trades()
    partial_exit["amount"] = 8.0
    partial_exit["fee"] = {"cost": 0.044, "currency": "USDT"}
    residual_exit = {
        "id": "trade-residual",
        "order": "exit-residual",
        "symbol": normalize("BTC/USDT"),
        "timestamp": 1704074400000,
        "side": "sell",
        "amount": 2.0,
        "price": 105.0,
        "fee": {"cost": 0.011, "currency": "USDT"},
    }
    exchange.trades = [entry, partial_exit, residual_exit]
    bot = BingxSorokafinLiveBot(exchange, [combination()], settings(tmp_path))
    position = _history_position()
    position.partial_done = True
    position.remaining_volume = 2.0
    bot.positions["p1"] = position
    bot._register_close_pnl(position, 110.0, 8.0)
    assert bot._reconcile_closed_position(position)
    assert bot.risk.equity == pytest.approx(10000.0 + 89.895)


def test_runtime_position_manager_uses_history_for_external_close(tmp_path):
    exchange = FakeExchange()
    exchange.trades = _history_trades()
    symbol = normalize("BTC/USDT")
    exchange.positions[symbol] = {"symbol": symbol, "positionSide": "", "contracts": 0.0}
    bot = BingxSorokafinLiveBot(exchange, [combination()], settings(tmp_path))
    bot.positions["p1"] = _history_position()
    bot._manage_positions()
    assert "p1" not in bot.positions
    assert bot.risk.equity == pytest.approx(10000.0 + 99.895)


def test_reconcile_missing_history_fails_closed(tmp_path):
    exchange = FakeExchange()
    symbol = normalize("BTC/USDT")
    exchange.positions[symbol] = {"symbol": symbol, "positionSide": "", "contracts": 0.0}
    bot = BingxSorokafinLiveBot(exchange, [combination()], settings(tmp_path))
    bot.positions["p1"] = _history_position()
    bot.reconcile_on_start()
    assert not bot.state_valid
    assert "p1" in bot.positions
    assert bot.risk.equity == pytest.approx(10000.0)


def test_hedge_leverage_sets_long_and_short(tmp_path):
    exchange = FakeExchange()
    BingxSorokafinLiveBot(exchange, [combination()], settings(tmp_path), hedge_mode=True)
    symbol = normalize("BTC/USDT")
    assert exchange.leverage_calls == [
        (5, symbol, {"side": "LONG"}),
        (5, symbol, {"side": "SHORT"}),
    ]


def test_atr_trailing_respects_activation_and_entry_floor(tmp_path):
    exchange = FakeExchange()
    config = settings(tmp_path)
    bot = BingxSorokafinLiveBot(exchange, [combination()], config)
    bot._fetch_atr = lambda combination, period=14: 2.0
    position = _history_position()
    position.partial_done = True
    position.stop = 100.0
    position.target = None
    exchange.price = 110.0
    assert bot._update_trailing_stop(position, combination())
    assert position.stop == pytest.approx(108.0)
    exchange.price = 100.5
    position.stop = 90.0
    config.trail_activation_atr = 0.0
    assert bot._update_trailing_stop(position, combination())
    assert position.stop == pytest.approx(100.0)


def test_atr_trailing_short_respects_entry_ceiling(tmp_path):
    exchange = FakeExchange()
    config = settings(tmp_path)
    config.trail_activation_atr = 0.0
    bot = BingxSorokafinLiveBot(exchange, [combination()], config)
    bot._fetch_atr = lambda combination, period=14: 2.0
    position = _history_position()
    position.direction = "SHORT"
    position.partial_done = True
    position.stop = 100.0
    position.target = None
    exchange.price = 90.0
    assert bot._update_trailing_stop(position, combination())
    assert position.stop == pytest.approx(92.0)


def test_expanded_csv_schema_and_legacy_migration(tmp_path):
    path = tmp_path / "trades.csv"
    path.write_text("time_utc,symbol\nold,BTC\n", encoding="utf-8")
    append_csv_log(path, {"time_utc": "now", "symbol": "BTC", "state": "OPEN"})
    assert (tmp_path / "trades.csv.legacy").exists()
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.reader(handle, delimiter=";"))
    assert rows[0] == CSV_FIELDS
    assert len(rows[1]) == 14
    assert rows[1][CSV_FIELDS.index("state")] == "OPEN"


def deribit_map():
    return DeribitOptionLevels(
        currency="BTC",
        expiration_timestamp=1,
        call_wall=110.0,
        put_wall=90.0,
        max_pain=100.0,
        call_oi=350.0,
        put_oi=500.0,
        oi_bias="PUT_OI_GT_CALL",
        underlying_price=100.0,
    )


class FakeDeribit:
    def __init__(self, levels):
        self.levels = levels

    def get_levels(self, currency):
        return self.levels


def test_deribit_hybrid_portfolio_is_demo_only_and_default_six_unchanged():
    assert len(DEFAULT_PORTFOLIO) == 6
    demo = LiveSettings()
    portfolio = portfolio_for_settings(demo)
    assert len(portfolio) == 8
    assert [item.coin for item in portfolio[-2:]] == ["BTC", "ETH"]
    assert all(item.research_only and not item.oos_approved for item in portfolio[-2:])
    real = LiveSettings(use_sandbox=False, allow_live_trading=True, real_portfolio_approved=True, enable_deribit_hybrid=False)
    assert len(portfolio_for_settings(real)) == 6
    real.enable_deribit_hybrid = True
    with pytest.raises(RuntimeError):
        portfolio_for_settings(real)


def test_deribit_env_defaults_and_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("BINGX_ENV_FILE", str(tmp_path / "missing.env"))
    monkeypatch.setenv("BINGX_API_KEY", "test-key")
    monkeypatch.setenv("BINGX_SECRET_KEY", "test-secret")
    monkeypatch.setenv("USE_SANDBOX", "True")
    monkeypatch.delenv("BINGX_USE_DERIBIT_FILTER", raising=False)
    monkeypatch.delenv("BINGX_ENABLE_DERIBIT_HYBRID", raising=False)
    loaded = load_live_settings()
    assert loaded.use_deribit_filter
    assert loaded.enable_deribit_hybrid
    monkeypatch.setenv("BINGX_USE_DERIBIT_FILTER", "False")
    monkeypatch.setenv("BINGX_ENABLE_DERIBIT_HYBRID", "False")
    loaded = load_live_settings()
    assert not loaded.use_deribit_filter
    assert not loaded.enable_deribit_hybrid


def test_deribit_filter_integration_fails_closed(tmp_path):
    bot = BingxSorokafinLiveBot(
        FakeExchange(),
        [combination()],
        settings(tmp_path),
        deribit_fetcher=FakeDeribit(deribit_map()),
    )
    assert not bot._deribit_filter_allows(combination(), "LONG", 109.5, 2.0)
    assert bot._deribit_filter_allows(combination(), "LONG", 100.0, 2.0)
    bot.deribit = FakeDeribit(None)
    assert not bot._deribit_filter_allows(combination(), "SHORT", 100.0, 2.0)


def test_hybrid_entry_uses_levels_and_hedge_safe_fallback(tmp_path):
    exchange = FakeExchange()
    symbol = normalize("BTC/USDT")
    exchange.positions[symbol] = {"symbol": symbol, "positionSide": "", "contracts": 0.0, "entryPrice": 109.0}
    config = settings(tmp_path)
    hybrid = deribit_hybrid_combinations()[0]
    bot = BingxSorokafinLiveBot(
        exchange,
        [hybrid],
        config,
        hedge_mode=True,
        deribit_fetcher=FakeDeribit(deribit_map()),
    )
    bot._resolve_atr = lambda combination, value: 2.0
    frame = pd.DataFrame(
        [
            {"open": 108.0, "high": 109.0, "low": 105.0, "close": 108.5, "volume": 100.0}
            for _ in range(20)
        ],
        index=pd.date_range("2026-01-01", periods=20, freq="1h", tz="UTC"),
    )
    frame.iloc[18] = {"open": 108.0, "high": 112.0, "low": 107.0, "close": 111.0, "volume": 100.0}
    frame.iloc[19] = {"open": 111.0, "high": 112.0, "low": 105.0, "close": 109.0, "volume": 100.0}
    assert bot.enter_deribit_hybrid(hybrid, frame)
    params = exchange.orders[0]["params"]
    assert params["positionSide"] == "SHORT"
    assert "reduceOnly" not in params
    assert params["STOP_MARKET"]["stopLossPrice"] == 113.0
    assert params["TAKE_PROFIT_MARKET"]["takeProfitPrice"] == 100.0
    assert len(bot.positions) == 1
    assert next(iter(bot.positions.values())).target == 100.0
    with (tmp_path / "trades.csv").open(encoding="utf-8") as handle:
        rows = list(csv.reader(handle, delimiter=";"))
    assert len(rows[0]) == 14
