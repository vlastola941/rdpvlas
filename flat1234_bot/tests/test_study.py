import pandas as pd

from flat1234_bot.backtest import walk_forward_backtest
from flat1234_bot.config import StrategyConfig
from flat1234_bot.study import VARIANTS, _candidates, build_report, qualified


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

    monkeypatch.setattr("flat1234_bot.backtest.run_backtest", fake_run)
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


def _qualified_item():
    return {
        "walk": {
            "metrics": {
                "round_trips": 5,
                "net_pnl_usdt": 100.0,
                "profit_factor": 1.3,
                "expectancy_usdt": 10.0,
                "max_drawdown_pct": 2.0,
            },
            "folds": [{"metrics": {"net_pnl_usdt": value}} for value in (10.0, 20.0, 30.0)],
        }
    }


def test_strict_qualification_requires_positive_every_fold_and_pf_1_2():
    item = _qualified_item()
    assert qualified(item)
    item["walk"]["folds"][1]["metrics"]["net_pnl_usdt"] = -1.0
    assert not qualified(item)
    item = _qualified_item()
    item["walk"]["metrics"]["profit_factor"] = 1.2
    assert not qualified(item)
    item = _qualified_item()
    item["walk"]["metrics"]["round_trips"] = 4
    assert not qualified(item)
    item = _qualified_item()
    item["walk"]["metrics"]["max_drawdown_pct"] = 6.01
    assert not qualified(item)


def test_requested_variants_have_strict_flat_risk_parameters():
    assert VARIANTS == ("flat_1234", "full_combined")
    for variant in VARIANTS:
        candidates = _candidates(variant)
        assert candidates
        assert all(candidate.flat_min_rr >= 2.0 for candidate in candidates)
        assert all(candidate.flat_stop_buffer_atr == 0.25 for candidate in candidates)
        assert all(candidate.partial_fraction == 0.8 for candidate in candidates)


def test_empty_report_blocks_live_portfolio():
    report = build_report({"results": [], "errors": {}, "folds": 3, "start": "start", "end": "end"}, [])
    assert "live portfolio must remain empty" in report
    assert "DEFAULT_PORTFOLIO" in report
