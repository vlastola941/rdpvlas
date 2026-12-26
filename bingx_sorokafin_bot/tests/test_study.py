import pandas as pd

from bingx_sorokafin_bot.backtest import walk_forward_backtest
from bingx_sorokafin_bot.config import StrategyConfig
from bingx_sorokafin_bot.study import build_report, qualified


def test_walk_forward_inner_selection_never_crosses_outer_boundary(monkeypatch):
    index = pd.date_range("2024-01-01", periods=120, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1.0},
        index=index,
    )
    calls = []

    def fake_run(frame, spec, config, execution, risk_config, funding, start_index=0, end_index=None, prepared=None):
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

    monkeypatch.setattr("bingx_sorokafin_bot.backtest.run_backtest", fake_run)
    result = walk_forward_backtest(
        frame,
        object(),
        [StrategyConfig(model="cube"), StrategyConfig(model="liquidity")],
        fold_count=2,
    )
    outer_start = len(frame) // 2
    assert len(result["folds"]) == 2
    for start, end in calls:
        if start < outer_start:
            assert end <= outer_start
        else:
            assert start >= outer_start


def test_strict_qualification_requires_positive_every_fold():
    item = {
        "eligible": True,
        "walk": {
            "metrics": {
                "round_trips": 5,
                "net_pnl_usdt": 100.0,
                "profit_factor": 2.0,
                "expectancy_usdt": 10.0,
                "max_drawdown_pct": 2.0,
                "positive_folds": 3,
            },
            "folds": [{}, {}, {}],
        }
    }
    assert qualified(item)
    item["walk"]["metrics"]["positive_folds"] = 2
    assert not qualified(item)
    item["walk"]["metrics"]["positive_folds"] = 3
    item["eligible"] = False
    assert not qualified(item)


def test_empty_report_does_not_approve_additional_live_combinations():
    report = build_report({"results": [], "errors": {}, "folds": 3, "start": "start", "end": "end"}, [])
    assert "no additional live combinations are approved" in report
