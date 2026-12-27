import pandas as pd
import pytest

from martin_luk_sorokafin_research.backtest import BacktestConfig, aggregate_walk_forward, run_backtest, walk_forward
from martin_luk_sorokafin_research.compare import compare_variants, summarize_comparison, variant_configs
from martin_luk_sorokafin_research.filters import HybridFilterConfig
from martin_luk_sorokafin_research.models import ModelConfig, generate_base_signals
from martin_luk_sorokafin_research.synthetic import synthetic_frame

from .conftest import make_frame


def test_cube_and_liquidity_signals_use_closed_confirmation(cube_frame, liquidity_frame):
    cube_signals = generate_base_signals(cube_frame, models=("cube",), config=ModelConfig())
    assert cube_signals
    assert cube_signals[0].model == "cube"
    assert cube_signals[0].signal_index == 7
    liquidity_signals = generate_base_signals(liquidity_frame, models=("liquidity",), config=ModelConfig())
    assert liquidity_signals
    assert liquidity_signals[0].direction == "SHORT"


def test_future_data_does_not_change_existing_signals(cube_frame):
    before = generate_base_signals(cube_frame, models=("cube",))
    changed = cube_frame.copy()
    changed.iloc[12:, changed.columns.get_loc("close")] += 50
    after = generate_base_signals(changed, models=("cube",))
    assert [signal for signal in before if signal.signal_index < 12] == [signal for signal in after if signal.signal_index < 12]


def test_backtest_executes_on_next_bar_and_calculates_metrics(cube_frame):
    result = run_backtest(cube_frame, BacktestConfig(models=("cube",)))
    assert result["metrics"]["trades"] == 1
    trade = result["trades"][0]
    assert trade["entry_price"] == pytest.approx(cube_frame.iloc[8]["open"])
    assert result["metrics"]["net_pnl_usdt"] == pytest.approx(trade["net_pnl"])


def test_walk_forward_and_ablation_are_deterministic(cube_frame):
    config = BacktestConfig(models=("cube",), filters=HybridFilterConfig())
    first = walk_forward(cube_frame, config, folds=2)
    second = walk_forward(cube_frame, config, folds=2)
    assert len(first) == 2
    assert [item["metrics"] for item in first] == [item["metrics"] for item in second]
    assert aggregate_walk_forward(first)["folds"] == 2
    rows = compare_variants(cube_frame, config, folds=2)
    summary = summarize_comparison(rows)
    names = {item["variant"] for item in summary}
    assert {"clean_cube", "clean_liquidity", "clean_combined", "clustered_ema", "ema_pullback", "parabolic_guard", "slow_scale_risk", "all_core"} <= names
    assert len(variant_configs(config)) >= 10


def test_empty_backtest_has_no_fabricated_profit_or_drawdown():
    frame = make_frame(30)
    result = run_backtest(frame, BacktestConfig(models=("cube",)))
    if result["metrics"]["trades"] == 0:
        assert result["metrics"]["profit_factor"] == 0.0
        assert result["metrics"]["max_drawdown_pct"] == 0.0


def test_slow_scale_risk_changes_next_trade_size():
    result = run_backtest(
        synthetic_frame(600, seed=0),
        BacktestConfig(filters=HybridFilterConfig(use_slow_scale_risk=True)),
    )
    assert any(trade["risk_pct"] == 0.5 for trade in result["trades"])


def test_missing_option_levels_fail_closed_in_backtest():
    result = run_backtest(
        synthetic_frame(600, seed=0),
        BacktestConfig(filters=HybridFilterConfig(use_option_levels=True, symbol="EURUSD")),
    )
    assert result["metrics"]["trades"] == 0
    assert result["rejections"].get("OPTION_LEVELS", 0) > 0
