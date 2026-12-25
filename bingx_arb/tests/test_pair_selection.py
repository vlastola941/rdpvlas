import numpy as np
import pandas as pd
import pytest

from pairsbot.config import ExecutionConfig, PairConfig, RiskConfig
from pairsbot.market_data import BingxPublicClient, LiquidCoin, historical_daily_volume_usdt, select_liquid_universe, write_ohlcv_cache
from pairsbot.screening import ScreenConfig, round_trip_cost_pct, screen_pair
from pairsbot.sectors import sector_for_symbol
from pairsbot.validation import calculate_funding_pnl, run_walk_forward
from pairsbot.backtest import Basket
from pairsbot.research import PairModel


def test_sector_universe_filters_synthetic_and_reserves_mandatory():
    tickers = {
        "BTC/USDT:USDT": {"quoteVolume": 100_000_000},
        "ETH/USDT:USDT": {"quoteVolume": 90_000_000},
        "NCCOGOLD2USD/USDT:USDT": {"quoteVolume": 1_000_000_000},
        "AVAX/USDT:USDT": {"quoteVolume": 20_000_000},
        "LINK/USDT:USDT": {"quoteVolume": 20_000_000},
    }
    coins = select_liquid_universe(tickers, max_coins=2, mandatory_symbols=["AVAX/USDT:USDT"])
    assert "NCCOGOLD2USD/USDT:USDT" not in {coin.symbol for coin in coins}
    assert "AVAX/USDT:USDT" in {coin.symbol for coin in coins}
    assert sector_for_symbol("1000PEPE/USDT:USDT") == "Meme"


def test_historical_volume_uses_only_supplied_screen_frame():
    index = pd.date_range("2024-01-01", periods=4, freq="15min", tz="UTC")
    frame = pd.DataFrame({"close": [100.0, 100.0, 200.0, 200.0], "volume": [1.0, 2.0, 3.0, 4.0]}, index=index)
    volume = historical_daily_volume_usdt(frame, index[0], index[-1])
    assert volume == pytest.approx(1700 / (60 / 1440))


def test_round_trip_cost_includes_fees_slippage_and_funding():
    execution = ExecutionConfig(taker_fee_bps=5, slippage_bps=5, funding_cost_bps_per_day=3)
    assert round_trip_cost_pct(execution, 1.0) == pytest.approx(0.46)


def _close_frame(log_a, log_b):
    index = pd.date_range("2024-01-01", periods=len(log_a), freq="15min", tz="UTC")
    return pd.DataFrame({"close": np.exp(log_a)}, index=index), pd.DataFrame({"close": np.exp(log_b)}, index=index)


def test_screen_accepts_cointegrated_pair_without_weakening_filters():
    rng = np.random.default_rng(7)
    periods = 300
    log_b = np.linspace(4.0, 4.8, periods) + rng.normal(0, 0.02, periods)
    noise = np.zeros(periods)
    for index in range(1, periods):
        noise[index] = 0.4 * noise[index - 1] + rng.normal(0, 0.01)
    log_a = 0.3 + 1.4 * log_b + noise
    frame_a, frame_b = _close_frame(log_a, log_b)
    config = ScreenConfig(
        lookback=100,
        entry_z=2.0,
        stop_z=3.0,
        min_expected_move_pct=0.0,
        taker_fee_bps=0,
        slippage_bps=0,
        require_funding_history=False,
    )
    candidate = screen_pair(frame_a, frame_b, "A/USDT:USDT", "B/USDT:USDT", config)
    assert candidate.passed
    assert candidate.model.coint_pvalue <= 0.05
    assert candidate.config.min_expected_move_pct >= candidate.required_move_pct


def test_screen_config_rejects_weakened_pvalue():
    with pytest.raises(ValueError):
        ScreenConfig(coint_p_max=0.10)


def _funding_frame(rate_a=0.001, rate_b=0.0):
    index = pd.DatetimeIndex(["2024-01-01 08:00"], tz="UTC")
    return pd.DataFrame({"A_rate": [rate_a], "B_rate": [rate_b]}, index=index)


def test_ohlcv_cache_merge_uses_index_deduplication(tmp_path):
    index = pd.date_range("2024-01-01", periods=3, freq="15min", tz="UTC")
    cached = pd.DataFrame({"open": [1.0], "high": [1.0], "low": [1.0], "close": [1.0], "volume": [1.0]}, index=index[:1])
    write_ohlcv_cache(tmp_path / "BTC_USDT_USDT_15m.csv", cached)

    class Exchange:
        def fetch_ohlcv(self, symbol, timeframe, since, limit):
            return [[int(index[1].timestamp() * 1000), 2.0, 2.0, 2.0, 2.0, 2.0]]

    client = BingxPublicClient(exchange=Exchange())
    frame = client.fetch_ohlcv("BTC/USDT:USDT", index[0].to_pydatetime(), index[2].to_pydatetime(), tmp_path)
    assert len(frame) == 2
    assert frame.index.is_unique


def test_funding_pnl_uses_long_short_sign():
    close_frame = pd.DataFrame(
        {"A_close": [100.0, 100.0, 100.0], "B_close": [100.0, 100.0, 100.0]},
        index=pd.date_range("2024-01-01", periods=3, freq="8h", tz="UTC"),
    )
    basket = Basket("SHORT_A_LONG_B", 1.0, 1.0, 100.0, 100.0, close_frame.index[0], 0, 2.0)
    pnl, complete = calculate_funding_pnl(basket, close_frame.index[2], _funding_frame(), close_frame)
    assert complete
    assert pnl == pytest.approx(0.1)
    basket.direction = "LONG_A_SHORT_B"
    pnl, _ = calculate_funding_pnl(basket, close_frame.index[2], _funding_frame(), close_frame)
    assert pnl == pytest.approx(-0.1)


def test_walk_forward_uses_next_open_and_does_not_liquidate_at_fold_boundary(monkeypatch):
    periods = 40
    index = pd.date_range("2024-01-01", periods=periods, freq="15min", tz="UTC")
    z = np.zeros(periods)
    z[31] = 2.2
    close_a = np.exp(z)
    frame = pd.DataFrame(
        {
            "A_open": close_a,
            "A_high": close_a,
            "A_low": close_a,
            "A_close": close_a,
            "B_open": np.ones(periods),
            "B_high": np.ones(periods),
            "B_low": np.ones(periods),
            "B_close": np.ones(periods),
        },
        index=index,
    )
    frame.loc[index[32], "A_open"] = 123.0
    model = PairModel(0.0, 1.0, 0.0, 1.0, 1.0, 0.0)
    monkeypatch.setattr("pairsbot.validation.fit_model", lambda *args: model)
    config = PairConfig(
        lookback=30,
        min_correlation=0.80,
        coint_p_max=0.05,
        entry_z=2.0,
        exit_z=0.5,
        stop_z=3.0,
        min_expected_move_pct=0.0,
    )
    result = run_walk_forward(
        frame,
        config,
        ExecutionConfig(taker_fee_bps=0, slippage_bps=0),
        RiskConfig(equity=10000, max_daily_loss_pct=100, max_drawdown_pct=100),
        index[30],
        fold_count=2,
    )
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["entry_time"] == index[32]
    assert trade["exit_time"] == index[33]
    assert trade["entry_a"] == pytest.approx(123.0)
    assert sum(trade["reason"] == "END_OF_DATA" for trade in result["trades"]) == 0


def test_walk_forward_rejects_weakened_filter():
    frame = pd.DataFrame()
    config = PairConfig(lookback=30, min_correlation=0.80, coint_p_max=0.10)
    with pytest.raises(ValueError):
        run_walk_forward(frame, config, ExecutionConfig(), RiskConfig(), pd.Timestamp("2024-01-01", tz="UTC"))
