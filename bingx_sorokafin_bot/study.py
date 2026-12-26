import argparse
from dataclasses import replace
from pathlib import Path
import logging

import numpy as np
import pandas as pd

from .backtest import FundingCalendar, run_backtest, walk_forward_backtest
from .config import ExecutionConfig, InstrumentSpec, RiskConfig, StrategyConfig
from .data import (
    DEFAULT_CACHE_DIR,
    DEFAULT_END,
    DEFAULT_START,
    TIMEFRAME_MINUTES,
    BingxPublicClient,
    resample_closed,
)


VARIANTS = ("cube_market", "cube_limit", "liquidity", "combined")


def _base_config(variant: str) -> StrategyConfig:
    if variant == "cube_market":
        return StrategyConfig(model="cube", cube_entry_mode="market")
    if variant == "cube_limit":
        return StrategyConfig(model="cube", cube_entry_mode="limit")
    if variant == "liquidity":
        return StrategyConfig(model="liquidity", liquidity_entry_mode="limit")
    if variant == "combined":
        return StrategyConfig(model="combined", cube_entry_mode="market", liquidity_entry_mode="limit")
    raise ValueError(f"unknown variant: {variant}")


def _candidates(variant: str) -> list[StrategyConfig]:
    base = _base_config(variant)
    if variant in {"cube_market", "cube_limit"}:
        settings = (
            (0.0, 0.0, 0.0, False),
            (0.05, 0.0, 0.0, False),
            (0.15, 0.0, 0.0, False),
            (0.0, 1.0, 0.0, False),
            (0.05, 1.0, 20.0, False),
            (0.0, 0.0, 20.0, True),
        )
        return [
            replace(base, min_atr_pct=atr, min_body_atr=body, min_adx=adx, trend_filter=trend)
            for atr, body, adx, trend in settings
        ]
    if variant == "liquidity":
        settings = (
            (1.5, False, 0.0, 0.0, False),
            (2.0, False, 0.0, 0.0, False),
            (1.5, True, 0.0, 0.0, False),
            (2.0, True, 0.0, 0.0, False),
            (1.5, False, 0.05, 0.0, False),
            (1.5, False, 0.0, 20.0, True),
        )
        return [
            replace(
                base,
                liquidity_impulse_atr=impulse,
                liquidity_use_wick=wick,
                min_atr_pct=atr,
                min_adx=adx,
                trend_filter=trend,
            )
            for impulse, wick, atr, adx, trend in settings
        ]
    return [
        replace(
            base,
            min_atr_pct=atr,
            min_body_atr=body,
            liquidity_impulse_atr=impulse,
        )
        for atr in (0.0, 0.05)
        for body in (0.0, 1.0)
        for impulse in (1.5, 2.0)
    ]


def load_dataset(
    client: BingxPublicClient,
    start=DEFAULT_START,
    end=DEFAULT_END,
    cache_dir: str | Path = DEFAULT_CACHE_DIR,
    refresh: bool = False,
    min_daily_volume_usdt: float = 20_000_000,
) -> tuple[dict, dict, list]:
    universe = client.fetch_universe(min_daily_volume_usdt)
    dataset = {}
    errors = {}
    for record in universe:
        if record.symbol is None:
            errors[record.coin] = record.error or "market unavailable"
            continue
        try:
            raw = client.fetch_ohlcv_15m(record.symbol, start, end, cache_dir, refresh)
            if raw.empty:
                errors[record.coin] = "no closed 15m bars in the requested window"
                continue
            frames = {timeframe: resample_closed(raw, timeframe, end) for timeframe in TIMEFRAME_MINUTES}
            try:
                funding = client.fetch_funding(record.symbol, start, end, cache_dir, refresh)
            except Exception as exc:
                funding = pd.DataFrame(columns=["rate"], index=pd.DatetimeIndex([], tz="UTC"))
                errors[f"{record.coin}:funding"] = f"{type(exc).__name__}: {exc}"
            dataset[record.coin] = {
                "coin": record.coin,
                "symbol": record.symbol,
                "record": record,
                "spec": record.spec or InstrumentSpec(record.symbol),
                "frames": frames,
                "funding": funding,
                "raw_bars": len(raw),
            }
            logging.info("Loaded %s (%s): %d raw bars", record.coin, record.symbol, len(raw))
        except Exception as exc:
            errors[record.coin] = f"{type(exc).__name__}: {exc}"
            logging.warning("Data failed for %s: %s", record.coin, errors[record.coin])
    return dataset, errors, universe


def run_study(dataset: dict, folds: int = 3, execution: ExecutionConfig | None = None, risk_config: RiskConfig | None = None) -> dict:
    execution = execution or ExecutionConfig()
    risk_config = risk_config or RiskConfig()
    results = []
    errors = {}
    for coin, item in dataset.items():
        for timeframe in TIMEFRAME_MINUTES:
            frame = item["frames"].get(timeframe)
            if frame is None or len(frame) < 100:
                errors[f"{coin}:{timeframe}"] = f"insufficient complete bars: {0 if frame is None else len(frame)}"
                continue
            calendar = FundingCalendar(item["funding"])
            holdout_start = len(frame) // 2
            for variant in VARIANTS:
                key = f"{coin}:{timeframe}:{variant}"
                try:
                    base = _base_config(variant)
                    fixed = run_backtest(
                        frame,
                        item["spec"],
                        base,
                        execution,
                        risk_config,
                        calendar,
                        holdout_start,
                        len(frame),
                    )
                    walk = walk_forward_backtest(
                        frame,
                        item["spec"],
                        _candidates(variant),
                        execution,
                        risk_config,
                        calendar,
                        fold_count=folds,
                    )
                    results.append(
                        {
                            "coin": coin,
                            "symbol": item["symbol"],
                            "timeframe": timeframe,
                            "variant": variant,
                            "bars": len(frame),
                            "data_start": frame.index[0],
                            "data_end": frame.index[-1],
                            "eligible": item["record"].eligible,
                            "quote_volume_usdt": item["record"].quote_volume_usdt,
                            "funding_events": len(item["funding"]),
                            "fixed": fixed,
                            "walk": walk,
                        }
                    )
                except Exception as exc:
                    errors[key] = f"{type(exc).__name__}: {exc}"
                    logging.warning("Study failed for %s: %s", key, errors[key])
            logging.info("Completed %s:%s", coin, timeframe)
    return {"results": results, "errors": errors, "folds": folds, "start": DEFAULT_START, "end": DEFAULT_END}


def _number(value, digits: int = 2) -> str:
    if value is None or not np.isfinite(value):
        return "inf" if value == float("inf") else "-"
    return f"{value:.{digits}f}"


def _config_label(config: StrategyConfig) -> str:
    return (
        f"model={config.model}, cube_entry={config.cube_entry_mode}, liquidity_entry={config.liquidity_entry_mode}, "
        f"ATR%={config.min_atr_pct:g}, body_ATR={config.min_body_atr:g}, ADX={config.min_adx:g}, "
        f"trend={config.trend_filter}, impulse_ATR={config.liquidity_impulse_atr:g}, wick={config.liquidity_use_wick}"
    )


def qualified(item: dict) -> bool:
    metrics = item["walk"]["metrics"]
    folds = item["walk"]["folds"]
    fold_count = len(folds)
    return bool(
        item.get("eligible", False)
        and metrics["round_trips"] >= 5
        and metrics["net_pnl_usdt"] > 0
        and metrics["profit_factor"] > 1
        and metrics["expectancy_usdt"] > 0
        and metrics["max_drawdown_pct"] <= 6.0
        and fold_count > 0
        and metrics.get("positive_folds", 0) == fold_count
    )


def _ranking_row(item: dict, rank: int | None = None) -> str:
    metrics = item["walk"]["metrics"]
    prefix = f"| {rank} |" if rank is not None else "|"
    return (
        f"{prefix} {item['coin']} | {item['timeframe']} | {item['variant']} | {metrics['trades']} | "
        f"{metrics['round_trips']} | {_number(metrics['win_rate_pct'])} | {_number(metrics['profit_factor'])} | "
        f"{_number(metrics['expectancy_usdt'])} | {_number(metrics['max_drawdown_pct'])} | "
        f"{_number(metrics['net_pnl_usdt'])} | {_number(metrics['costs_usdt'])} | {_number(metrics['funding_usdt'])} | "
        f"{'YES' if qualified(item) else 'no'} |"
    )


def build_report(study: dict, universe: list | None = None) -> str:
    results = study["results"]
    ranked = sorted(results, key=lambda item: item["walk"]["metrics"]["net_pnl_usdt"], reverse=True)
    approved = [item for item in ranked if qualified(item)]
    lines = [
        "# BingX Sorokafin walk-forward research report",
        "",
        "Research only. No profitability or future performance is guaranteed. No combination is approved for real-money deployment without separate validation and explicit approval.",
        "",
        "## Data and execution rules",
        "",
        f"- Fixed window: `{study['start']}` through `{study['end']}` (90 days); public BingX USDT-M data through ccxt; raw caches are outside the repository.",
        "- Raw 15m candles are filtered to closed bars. H1 and H4 are deterministic resamples of those closed 15m bars; they are not represented as native exchange H1/H4 series.",
        "- Cube Market uses next-open market entries; Cube Limit and Liquidity use validated limit orders. Maker fee is 2 bps for limit fills and taker fee is 5 bps for market/gap fills and all exits. Slippage, spread, exchange lot/price steps and signed 8h funding are included.",
        "- Funding cost for a LONG is `notional × fundingRate`; for a SHORT it is the negative of that value. Positive rates therefore cost longs and pay shorts. Funding is accrued only at event timestamps inside the holding interval.",
        "- Signals use closed bars and execute no earlier than the next bar. SL is evaluated before TP inside an OHLC bar. The first target closes 80%; the remaining 20% moves to breakeven, with optional ATR trailing disabled by default.",
        "- Walk-forward uses 3 outer folds by default. Parameters are selected only on the inner training window. Fixed holdout results are supplementary.",
        "",
        "## Universe and eligibility",
        "",
        "Eligibility uses the current public BingX ticker quote volume and a 20M USDT threshold. Available but currently ineligible coins remain in research and are marked `no` in the ranking.",
        "",
        "| Coin | BingX symbol | Quote volume M USDT | Eligible | Note |",
        "|---|---|---:|---|---|",
    ]
    if universe:
        for record in universe:
            lines.append(
                f"| {record.coin} | {record.symbol or '-'} | {_number(record.quote_volume_usdt / 1e6)} | "
                f"{'YES' if record.eligible else 'no'} | {record.error or ('1000PEPE contract mapping' if record.coin == 'PEPE' else '')} |"
            )
    lines.extend(
        [
            "",
            "## Strict OOS qualification",
            "",
            "A combination qualifies only with at least 5 OOS round trips, positive net PnL, PF > 1, positive expectancy, max DD <= 6%, and positive net PnL in every outer fold. This is a research filter, not a guarantee.",
            "",
            f"Qualified combinations: **{len(approved)}**.",
            "",
        ]
    )
    if approved:
        lines.extend(
            [
                "| Rank | Coin | TF | Model | Exits | Round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Qualified |",
                "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        for rank, item in enumerate(approved[:8], start=1):
            lines.append(_ranking_row(item, rank))
    else:
        lines.append("No combination passed the strict OOS filter; no additional live combinations are approved.")
    lines.extend(
        [
            "",
            "## Top OOS combinations (including non-qualified)",
            "",
            "| Rank | Coin | TF | Model | Exits | Round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Qualified |",
            "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for rank, item in enumerate(ranked[:8], start=1):
        lines.append(_ranking_row(item, rank))
    lines.extend(
        [
            "",
            "## Full ranking",
            "",
            "| Coin | TF | Model | Exits | Round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Qualified |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for item in ranked:
        lines.append(_ranking_row(item))
    lines.extend(["", "## Selected walk-forward parameters", ""])
    for item in ranked:
        lines.append(f"- **{item['coin']} {item['timeframe']} {item['variant']}**")
        for fold in item["walk"]["folds"]:
            metrics = fold["metrics"]
            lines.append(
                f"  - Fold {fold['fold']}: {_config_label(fold['config'])}; round trips={metrics['round_trips']}, "
                f"net PnL={_number(metrics['net_pnl_usdt'])} USDT"
            )
    lines.extend(["", "## Data quality and exclusions", ""])
    if study["errors"]:
        for key, error in sorted(study["errors"].items()):
            lines.append(f"- `{key}`: {error}")
    else:
        lines.append("- No study or data errors were recorded in this run.")
    lines.extend(
        [
            "- TON has no matching BingX USDT-M market in the inspected universe. PEPE uses the available `1000PEPE/USDT:USDT` contract and is not silently treated as the spot PEPE market.",
            "- Current ticker eligibility can differ from historical average volume; ineligible rows are retained only for research and are not live-approved.",
            "- Funding history coverage is reported per combination. Missing funding events are not fabricated; live approval requires complete funding coverage.",
            "- The live runner contains six explicitly requested demo combinations; real USDT trading additionally requires BINGX_REAL_PORTFOLIO_APPROVED=True after a separate fixed-configuration holdout.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "python -m bingx_sorokafin_bot.study run --cache-dir /tmp/bingx_sorokafin_data --output docs/BINGX_SOROKAFIN_REPORT.md",
            "pytest bingx_sorokafin_bot/tests",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(prog="bingx-sorokafin-study")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    run_parser.add_argument("--output", type=Path, default=Path("docs/BINGX_SOROKAFIN_REPORT.md"))
    run_parser.add_argument("--start", default=DEFAULT_START.isoformat())
    run_parser.add_argument("--end", default=DEFAULT_END.isoformat())
    run_parser.add_argument("--folds", type=int, default=3)
    run_parser.add_argument("--refresh", action="store_true")
    run_parser.add_argument("--min-volume", type=float, default=20_000_000)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.command == "run":
        start = pd.Timestamp(args.start).to_pydatetime()
        end = pd.Timestamp(args.end).to_pydatetime()
        client = BingxPublicClient()
        dataset, errors, universe = load_dataset(client, start, end, args.cache_dir, args.refresh, args.min_volume)
        study = run_study(dataset, args.folds)
        study["start"] = start
        study["end"] = end
        study["errors"] = {**errors, **study["errors"]}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(build_report(study, universe), encoding="utf-8")
        print(f"Report: {args.output}")
        print(f"Completed combinations: {len(study['results'])}; errors: {len(study['errors'])}; qualified: {sum(qualified(item) for item in study['results'])}")


if __name__ == "__main__":
    main()
