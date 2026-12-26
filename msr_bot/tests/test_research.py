import pandas as pd
import pytest

from msr_bot.research import (
    CoinBacktest,
    InstrumentSpec,
    MarketData,
    OpenPosition,
    PendingOrder,
    PortfolioBacktest,
    generate_signals,
    make_folds,
    namespace_records,
    resample_closed,
    run_backtest,
)


def frame(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=pd.date_range("2026-09-26", periods=len(rows), freq="15min", tz="UTC"))


def market_data(rows, funding=None):
    data_frame = frame(rows)
    return MarketData(
        symbol="BTC/USDT:USDT",
        m15=data_frame,
        h1=resample_closed(data_frame, 60),
        h4=resample_closed(data_frame, 240),
        funding=funding if funding is not None else pd.DataFrame(columns=["rate"], index=pd.DatetimeIndex([], tz="UTC")),
        spec=InstrumentSpec("BTC/USDT:USDT", min_quantity=0.001, quantity_step=0.001, price_step=0.01),
    )


def signal(mode="market"):
    return {
        "symbol": "BTC/USDT:USDT",
        "side": "BUY",
        "price": 100.0,
        "sl_price": 90.0,
        "tp_price": 110.0,
        "zkey": "zone",
        "entry_mode": mode,
        "mode": mode,
        "decision_index": 0,
    }


def test_quantity_uses_lot_step_once():
    data = market_data([[100, 101, 99, 100, 1]] * 4)
    bot = CoinBacktest(data, [], {}, 0, 4)
    quantity = bot._quantity(signal())
    assert quantity == pytest.approx(3.0)


def test_backtest_deducts_all_entry_and_exit_costs():
    data = market_data([
        [100, 101, 99, 100, 1],
        [100, 101, 99, 100, 1],
        [100, 110, 95, 105, 1],
        [105, 106, 104, 105, 1],
    ])
    result = run_backtest(data, [signal()], {}, 0, 4)
    assert result["metrics"]["round_trips"] == 1
    record = result["records"][0]
    assert record["gross_pnl"] > 0
    assert record["pnl"] < record["gross_pnl"]
    assert record["fees"] > 0
    assert record["slippage"] > 0
    assert record["spread"] > 0


def test_positive_funding_is_cost_for_long_and_revenue_for_short():
    data = market_data([[100, 101, 99, 100, 1]] * 3)
    data.funding = pd.DataFrame({"rate": [0.001]}, index=[data.m15.index[1]])
    bot = CoinBacktest(data, [], {}, 0, 3)
    for side, expected_sign in (("BUY", 1), ("SELL", -1)):
        position = OpenPosition(
            position_id=1,
            signal=signal(),
            side=side,
            entry=100,
            stop=90,
            target=110,
            quantity=1,
            original_quantity=1,
            remaining_quantity=1,
            entry_index=0,
            entry_time=data.m15.index[0],
            risk0=10,
            entry_unit_cost=0,
            funding_index=0,
        )
        bot.active = position
        bot._accrue_funding(data.m15.index[1])
        assert position.funding_accrued * expected_sign > 0
        bot.active = None


def test_resample_drops_incomplete_h1_bar():
    data = frame([[100, 101, 99, 100, 1]] * 5)
    resampled = resample_closed(data, 60)
    assert len(resampled) == 1


def test_walk_forward_folds_are_disjoint_and_cover_oos():
    folds = make_folds(8640)
    assert folds[0]["train_end"] == 3840
    assert [fold["oos_end"] - fold["oos_start"] for fold in folds] == [1600, 1600, 1600]
    assert folds[0]["oos_end"] == folds[1]["oos_start"]
    assert folds[1]["oos_end"] == folds[2]["oos_start"]
    assert folds[-1]["oos_end"] == 8640


def test_oos_position_ids_are_namespaced_by_fold():
    first = namespace_records([{"position_id": 1}], 1)
    second = namespace_records([{"position_id": 1}], 2)
    assert first[0]["position_id"] == 100001
    assert second[0]["position_id"] == 200001


def portfolio_fixture():
    datas = {}
    for coin in ("BTC", "ETH"):
        data = market_data([[100, 101, 99, 100, 1]] * 4)
        data.symbol = f"{coin}/USDT:USDT"
        data.spec = InstrumentSpec(data.symbol, min_quantity=0.001, quantity_step=0.001, price_step=0.01)
        datas[coin] = data
    return PortfolioBacktest(datas, {"BTC": [], "ETH": []}, {}, 0, 4)


def test_portfolio_enforces_cluster_and_owned_capacity():
    portfolio = portfolio_fixture()
    pending = PendingOrder(signal=signal(), quantity=1, created_index=0, entry_mode="market", entry_price=100)
    portfolio.engines["BTC"].pending = pending
    assert not portfolio._allowed("ETH", "BUY")
    assert portfolio._allowed("ETH", "SELL")
    portfolio.engines["ETH"].pending = PendingOrder(signal=signal(), quantity=1, created_index=0, entry_mode="market", entry_price=100)
    assert not portfolio._allowed("BTC", "SELL")


def test_portfolio_collects_shared_equity_once():
    portfolio = portfolio_fixture()
    portfolio.engines["BTC"].records.append({"position_id": 1, "pnl": 10.0, "reason": "TP"})
    portfolio._collect_records()
    assert portfolio.equity == 10010.0
    assert portfolio.records[0]["position_id"] == 1
    portfolio._sync_engines()
    assert portfolio.engines["BTC"].equity == 10010.0
    portfolio._collect_records()
    assert portfolio.equity == 10010.0
