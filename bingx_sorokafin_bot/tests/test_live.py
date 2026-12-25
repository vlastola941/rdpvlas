from dataclasses import asdict, replace

import pytest

from bingx_sorokafin_bot.config import StrategyConfig
from bingx_sorokafin_bot.live import (
    DEFAULT_PORTFOLIO,
    BingxSorokafinLiveBot,
    LiveCombination,
    LivePending,
    LivePosition,
    LiveSettings,
    create_protected_order,
    load_live_settings,
    normalize,
)


class FakeExchange:
    def __init__(self):
        self.positions = {}
        self.orders = []
        self.order_info = {}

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
        return {"bid": 110.0, "ask": 110.0, "last": 110.0}

    def create_order(self, symbol, type_, side, amount, params=None):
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


def test_default_portfolio_waits_for_fixed_configuration_holdout():
    assert DEFAULT_PORTFOLIO == []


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
    loaded = load_live_settings()
    assert not loaded.use_sandbox
    assert loaded.allow_live_trading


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
    with pytest.raises(RuntimeError):
        create_protected_order(object(), "BTC/USDT", "market", "buy", 1.0, None, 90.0, 110.0, False, "LONG")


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
