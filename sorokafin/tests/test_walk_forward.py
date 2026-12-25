import pandas as pd

from sorokafin.backtest import BacktestConfig, RiskConfig, walk_forward_backtest


def test_walk_forward_inner_selection_never_crosses_outer_training_boundary(monkeypatch):
    index = pd.date_range("2024-01-01", periods=120, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        index=index,
    )
    calls = []

    def fake_run(frame, spec, config, risk, start_index=0, end_index=None):
        end_index = len(frame) if end_index is None else end_index
        calls.append((start_index, end_index))
        return {
            "trades": [],
            "metrics": {
                "trades": 0,
                "round_trips": 0,
                "net_pnl_usdt": 0.0,
                "profit_factor": 0.0,
                "max_drawdown_pct": 0.0,
            },
            "start": frame.index[start_index],
            "end": frame.index[end_index - 1],
        }

    monkeypatch.setattr("sorokafin.backtest.run_backtest", fake_run)
    result = walk_forward_backtest(
        frame,
        object(),
        [BacktestConfig(models=("cross",)), BacktestConfig(models=("cube",))],
        RiskConfig(),
        fold_count=2,
    )
    outer_start = len(frame) // 2
    assert len(result["folds"]) == 2
    for start, end in calls:
        if start < outer_start:
            assert end <= outer_start
        else:
            assert start >= outer_start
