import argparse
from pathlib import Path

import pandas as pd

from .backtest import run_backtest
from .config import ExecutionConfig, PairConfig, RiskConfig
from .data import align_pair, load_price_series
from .research import add_zscore, expected_move_pct, fit_model, model_passes


def add_pair_arguments(parser):
    parser.add_argument("--csv-a", required=True)
    parser.add_argument("--csv-b", required=True)
    parser.add_argument("--pair-name", default="BTC_ETH")
    parser.add_argument("--lookback", type=int, default=144)
    parser.add_argument("--min-correlation", type=float, default=0.80)
    parser.add_argument("--coint-p-max", type=float, default=0.05)
    parser.add_argument("--entry-z", type=float, default=2.1)
    parser.add_argument("--exit-z", type=float, default=0.0)
    parser.add_argument("--stop-z", type=float, default=3.6)
    parser.add_argument("--min-expected-move-pct", type=float, default=0.65)
    parser.add_argument("--max-hold-bars", type=int, default=56)
    parser.add_argument("--cooldown-minutes", type=int, default=30)
    parser.add_argument("--notional", type=float, default=250.0)


def pair_from_args(args) -> PairConfig:
    return PairConfig(
        name=args.pair_name,
        lookback=args.lookback,
        min_correlation=args.min_correlation,
        coint_p_max=args.coint_p_max,
        entry_z=args.entry_z,
        exit_z=args.exit_z,
        stop_z=args.stop_z,
        min_expected_move_pct=args.min_expected_move_pct,
        max_hold_bars=args.max_hold_bars,
        cooldown_minutes=args.cooldown_minutes,
        notional_per_leg_usdt=args.notional,
    )


def load_aligned(args) -> pd.DataFrame:
    return align_pair(load_price_series(args.csv_a), load_price_series(args.csv_b))


def print_metrics(label: str, metrics: dict):
    print(f"[{label}]")
    for key, value in metrics.items():
        print(f"  {key}: {value}")


def fit_train_model(frame: pd.DataFrame, config: PairConfig, holdout_pct: float):
    split_index = int(len(frame) * (1 - holdout_pct))
    if split_index < config.lookback or split_index >= len(frame):
        raise ValueError("not enough data for train/holdout split")
    train = frame.iloc[:split_index]
    holdout = frame.iloc[split_index:]
    model = fit_model(train.iloc[-config.lookback :], config)
    return train, holdout, model


def run_backtest_command(args):
    frame = load_aligned(args)
    config = pair_from_args(args)
    train, holdout, model = fit_train_model(frame, config, args.holdout_pct)
    execution = ExecutionConfig(
        taker_fee_bps=args.taker_fee_bps,
        slippage_bps=args.slippage_bps,
        funding_cost_bps_per_day=args.funding_bps_per_day,
    )
    risk = RiskConfig(equity=args.equity)
    print(f"alpha={model.alpha:.6f} beta={model.beta:.6f} corr={model.correlation:.4f} coint_p={model.coint_pvalue:.6g}")
    if not model_passes(model, config):
        print("Model rejected by correlation/cointegration filter")
    train_result = run_backtest(train, model, config, execution, risk)
    holdout_result = run_backtest(holdout, model, config, execution, risk)
    print_metrics("TRAIN", train_result["metrics"])
    print_metrics("HOLDOUT", holdout_result["metrics"])
    if args.trades_output:
        trades = pd.DataFrame(holdout_result["trades"])
        trades.to_csv(args.trades_output, index=False)
        print(f"Holdout trades written to {args.trades_output}")


def run_signal_command(args):
    frame = load_aligned(args)
    config = pair_from_args(args)
    _, _, model = fit_train_model(frame, config, 0.2)
    data = add_zscore(frame, model)
    latest = data.iloc[-1]
    z_score = float(latest["z"])
    expected_move = expected_move_pct(z_score, model, config)
    signal = "NO_SIGNAL"
    if not model_passes(model, config):
        signal = "MODEL_REJECTED"
    elif z_score >= config.entry_z and expected_move >= config.min_expected_move_pct:
        signal = "SHORT_A_LONG_B"
    elif z_score <= -config.entry_z and expected_move >= config.min_expected_move_pct:
        signal = "LONG_A_SHORT_B"
    print(f"time={data.index[-1]} z={z_score:.4f} expected_move_pct={expected_move:.4f} signal={signal}")
    print(f"alpha={model.alpha:.6f} beta={model.beta:.6f} corr={model.correlation:.4f} coint_p={model.coint_pvalue:.6g}")


def main():
    parser = argparse.ArgumentParser(prog="pairsbot")
    subparsers = parser.add_subparsers(dest="command", required=True)

    backtest_parser = subparsers.add_parser("backtest")
    add_pair_arguments(backtest_parser)
    backtest_parser.add_argument("--holdout-pct", type=float, default=0.2)
    backtest_parser.add_argument("--equity", type=float, default=10000.0)
    backtest_parser.add_argument("--taker-fee-bps", type=float, default=5.0)
    backtest_parser.add_argument("--slippage-bps", type=float, default=5.0)
    backtest_parser.add_argument("--funding-bps-per-day", type=float, default=0.0)
    backtest_parser.add_argument("--trades-output")

    signal_parser = subparsers.add_parser("signal")
    add_pair_arguments(signal_parser)

    pair_parser = subparsers.add_parser("pair-select")
    pair_parser.add_argument("--data-dir", type=Path, default=Path.home() / ".bingx_pair_selection_cache")
    pair_parser.add_argument("--days", type=int, default=60)
    pair_parser.add_argument("--max-coins", type=int, default=56)
    pair_parser.add_argument("--top-pairs", type=int, default=20)
    pair_parser.add_argument("--refresh", action="store_true")
    pair_parser.add_argument("--end", help="Inclusive last complete M15 bar, ISO-8601 UTC")
    pair_parser.add_argument("--report", type=Path, default=Path("docs/PAIR_SELECTION_REPORT.md"))

    args = parser.parse_args()
    if args.command == "backtest":
        run_backtest_command(args)
    elif args.command == "signal":
        run_signal_command(args)
    elif args.command == "pair-select":
        from .pair_selection import run_pair_selection

        result = run_pair_selection(
            data_dir=args.data_dir,
            days=args.days,
            max_coins=args.max_coins,
            top_pairs=args.top_pairs,
            refresh=args.refresh,
            report_path=args.report,
            end_time=args.end,
        )
        print(f"Report: {args.report}")
        print("Portfolio:", ", ".join(item["candidate"].name for item in result["portfolio"]) or "NONE")


if __name__ == "__main__":
    main()
