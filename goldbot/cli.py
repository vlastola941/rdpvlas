import argparse
import logging

import pandas as pd

from .backtest import run_backtest
from .config import ExecutionConfig, RiskConfig, StrategyConfig
from .data import load_ohlcv
from .paper import PaperBot


def print_metrics(label: str, metrics: dict):
    print(f"[{label}]")
    for key, value in metrics.items():
        print(f"  {key}: {value}")


def add_strategy_arguments(parser):
    parser.add_argument("--entry-mode", choices=["both", "pullback", "breakout"], default="both")
    parser.add_argument("--adx-min", type=float, default=20.0)
    parser.add_argument("--atr-sl-mult", type=float, default=1.5)
    parser.add_argument("--target-rr", type=float, default=2.5)
    parser.add_argument("--no-tp", action="store_true")
    parser.add_argument("--use-trailing", action="store_true")
    parser.add_argument("--trail-atr-mult", type=float, default=2.0)
    parser.add_argument("--ema-exit", action="store_true")
    parser.add_argument("--no-rsi-filter", action="store_true")


def strategy_from_args(args) -> StrategyConfig:
    return StrategyConfig(
        entry_mode=args.entry_mode,
        adx_min=args.adx_min,
        atr_sl_mult=args.atr_sl_mult,
        target_rr=None if args.no_tp else args.target_rr,
        use_trailing=args.use_trailing,
        trail_atr_mult=args.trail_atr_mult,
        use_ema_exit=args.ema_exit,
        use_rsi_filter=not args.no_rsi_filter,
    )


def run_backtest_command(args):
    data = load_ohlcv(args.csv)
    risk_config = RiskConfig(equity=args.equity, risk_per_trade_pct=args.risk_pct)
    execution_config = ExecutionConfig(commission_bps=args.commission_bps, slippage_bps=args.slippage_bps)
    strategy_config = strategy_from_args(args)
    full_result = run_backtest(data, strategy_config, risk_config, execution_config)
    print_metrics("FULL", full_result["metrics"])
    split_index = int(len(data) * (1 - args.holdout_pct))
    if 0 < split_index < len(data):
        split_time = data.index[split_index]
        holdout_result = run_backtest(
            data,
            strategy_config,
            risk_config,
            execution_config,
            entry_not_before=split_time,
        )
        print_metrics("HOLDOUT", holdout_result["metrics"])
    if args.trades_output:
        trades = pd.DataFrame(full_result["trades"])
        trades.to_csv(args.trades_output, index=False)
        print(f"Trades written to {args.trades_output}")


def main():
    parser = argparse.ArgumentParser(prog="goldbot")
    subparsers = parser.add_subparsers(dest="command", required=True)

    backtest_parser = subparsers.add_parser("backtest")
    backtest_parser.add_argument("--csv", required=True)
    backtest_parser.add_argument("--holdout-pct", type=float, default=0.2)
    backtest_parser.add_argument("--equity", type=float, default=10000.0)
    backtest_parser.add_argument("--risk-pct", type=float, default=0.5)
    backtest_parser.add_argument("--commission-bps", type=float, default=5.0)
    backtest_parser.add_argument("--slippage-bps", type=float, default=5.0)
    backtest_parser.add_argument("--trades-output")
    add_strategy_arguments(backtest_parser)

    paper_parser = subparsers.add_parser("paper")
    paper_parser.add_argument("--once", action="store_true")
    paper_parser.add_argument("--equity", type=float, default=10000.0)
    paper_parser.add_argument("--risk-pct", type=float, default=0.5)
    paper_parser.add_argument("--log-file", default="trades_log.csv")
    add_strategy_arguments(paper_parser)

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.command == "backtest":
        run_backtest_command(args)
    elif args.command == "paper":
        risk_config = RiskConfig(equity=args.equity, risk_per_trade_pct=args.risk_pct)
        bot = PaperBot(
            strategy_config=strategy_from_args(args),
            risk_config=risk_config,
            log_file=args.log_file,
        )
        if args.once:
            bot.run_once()
        else:
            bot.run_forever()


if __name__ == "__main__":
    main()
