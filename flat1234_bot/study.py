import argparse
from dataclasses import replace
from pathlib import Path
import logging

import numpy as np
import pandas as pd

from .backtest import FundingCalendar, walk_forward_backtest
from .config import ExecutionConfig, InstrumentSpec, RiskConfig, StrategyConfig
from .data import (
    DEFAULT_CACHE_DIR,
    DEFAULT_END,
    DEFAULT_START,
    STUDY_TIMEFRAMES,
    BingxPublicClient,
    resample_closed,
)


VARIANTS = ("flat_1234", "full_combined")


def _base_config(variant: str) -> StrategyConfig:
    if variant == "flat_1234":
        return StrategyConfig(model="flat_1234", flat_entry_mode="market")
    if variant == "full_combined":
        return StrategyConfig(
            model="full_combined",
            cube_entry_mode="market",
            liquidity_entry_mode="limit",
            flat_entry_mode="market",
        )
    raise ValueError(f"unknown variant: {variant}")


def _candidates(variant: str) -> list[StrategyConfig]:
    base = _base_config(variant)
    candidates = []
    for entry_mode in ("market", "limit"):
        for range_atr, min_bars in ((2.5, 10), (3.0, 12), (3.5, 15)):
            for max_wait in (1, 3):
                candidates.append(
                    replace(
                        base,
                        flat_entry_mode=entry_mode,
                        flat_range_atr_max=range_atr,
                        flat_min_bars=min_bars,
                        flat_max_wait_bars=max_wait,
                        flat_stop_buffer_atr=0.25,
                        flat_min_rr=2.0,
                        partial_fraction=0.8,
                    )
                )
    return candidates


def load_dataset(
    client: BingxPublicClient,
    start=DEFAULT_START,
    end=DEFAULT_END,
    cache_dir: str | Path = DEFAULT_CACHE_DIR,
    refresh: bool = False,
    min_daily_volume_usdt: float = 0,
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
            frames = {timeframe: resample_closed(raw, timeframe, end) for timeframe in STUDY_TIMEFRAMES}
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
        for timeframe in STUDY_TIMEFRAMES:
            frame = item["frames"].get(timeframe)
            if frame is None or len(frame) < 100:
                errors[f"{coin}:{timeframe}"] = f"insufficient complete bars: {0 if frame is None else len(frame)}"
                continue
            calendar = FundingCalendar(item["funding"])
            for variant in VARIANTS:
                key = f"{coin}:{timeframe}:{variant}"
                try:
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
                            "quote_volume_usdt": item["record"].quote_volume_usdt,
                            "funding_events": len(item["funding"]),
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
        f"model={config.model}, flat_entry={config.flat_entry_mode}, range_ATR={config.flat_range_atr_max:g}, "
        f"flat_bars={config.flat_min_bars}, wait={config.flat_max_wait_bars}, RR={config.flat_min_rr:g}, "
        f"cube_entry={config.cube_entry_mode}, liquidity_entry={config.liquidity_entry_mode}"
    )


def qualified(item: dict) -> bool:
    metrics = item["walk"]["metrics"]
    folds = item["walk"]["folds"]
    return bool(
        metrics["round_trips"] >= 5
        and len(folds) == 3
        and all(fold["metrics"]["net_pnl_usdt"] > 0 for fold in folds)
        and metrics["profit_factor"] > 1.2
        and metrics["max_drawdown_pct"] <= 6.0
    )


def _ranking_row(item: dict, rank: int | None = None) -> str:
    metrics = item["walk"]["metrics"]
    prefix = f"| {rank} |" if rank is not None else "|"
    positive_folds = sum(fold["metrics"]["net_pnl_usdt"] > 0 for fold in item["walk"]["folds"])
    return (
        f"{prefix} {item['coin']} | {item['timeframe']} | {item['variant']} | {metrics['round_trips']} | "
        f"{_number(metrics['win_rate_pct'])} | {_number(metrics['profit_factor'])} | "
        f"{_number(metrics['expectancy_usdt'])} | {_number(metrics['max_drawdown_pct'])} | "
        f"{_number(metrics['net_pnl_usdt'])} | {_number(metrics['costs_usdt'])} | {_number(metrics['funding_usdt'])} | "
        f"{positive_folds}/{len(item['walk']['folds'])} | {'YES' if qualified(item) else 'no'} |"
    )


def build_report(study: dict, universe: list | None = None) -> str:
    results = study["results"]
    ranked = sorted(results, key=lambda item: item["walk"]["metrics"]["net_pnl_usdt"], reverse=True)
    approved = [item for item in ranked if qualified(item)]
    lines = [
        "# Flat 1-2-3-4 walk-forward OOS report",
        "",
        "Research only. No profitability or future performance is guaranteed. No result is approved for real-money deployment without separate fixed-configuration validation and explicit approval.",
        "",
        "## Data and execution rules",
        "",
        f"- Fixed window: `{study['start']}` through `{study['end']}` (90 days); public BingX USDT-M data through ccxt; raw caches are outside the repository.",
        "- The requested 16 contracts are included: BTC, ETH, SOL, XRP, BNB, DOGE, SUI, AVAX, LINK, ADA, NEAR, APT, ARB, OP, WIF and 1000PEPE. Current ticker volume is informational and is not an additional qualification filter.",
        "- Raw 15m candles are filtered to closed bars. H1 and H4 are deterministic resamples of those closed 15m bars; they are not native exchange H1/H4 series.",
        "- Maker fee is 2 bps for limit fills and Taker fee is 5 bps for market/gap entries and all exits. Slippage, spread, exchange lot/price steps and signed 8h funding are included.",
        "- Funding cost for a LONG is `notional × fundingRate`; for a SHORT it is the negative of that value. Funding is accrued only at event timestamps inside the holding interval.",
        "- Signals use closed bars and execute no earlier than the next bar. SL is evaluated before TP inside an OHLC bar. The first target closes 80%; the remaining 20% moves to breakeven.",
        "- Walk-forward uses 3 outer folds. Parameters are selected only on the inner training window; outer-fold results are OOS.",
        "",
        "## Flat 1-2-3-4 formalization",
        "",
        "- Points 1–2: the trailing `flat_min_bars` closed candles must have two touches of each boundary and a high/low range no wider than `flat_range_atr_max` ATR. Candidate grids use 10, 12 or 15 bars and 2.5, 3.0 or 3.5 ATR.",
        "- Point 3: a candle must exceed the prior resistance or support. A return close inside the original range is required on the breakout candle or within the next 1–3 bars; otherwise the setup expires.",
        "- Entry: market at the next bar after the return close, or a limit order at the broken boundary. The stop is beyond the breakout-candle extreme plus 0.25 ATR.",
        "- Point 4: the absolute target is the opposite flat boundary. Both signal-time and actual-fill checks require R:R >= 2.0; invalid or too-close targets are skipped.",
        "",
        "## Universe",
        "",
        "| Coin | BingX symbol | Quote volume M USDT | Note |",
        "|---|---|---:|---|",
    ]
    if universe:
        for record in universe:
            note = "1000PEPE contract mapping" if record.coin == "PEPE" else (record.error or "")
            lines.append(
                f"| {record.coin} | {record.symbol or '-'} | {_number(record.quote_volume_usdt / 1e6)} | {note} |"
            )
    lines.extend(
        [
            "",
            "## Strict OOS qualification",
            "",
            "Qualification requires at least 5 OOS round trips, positive net PnL in every one of the 3 outer folds, total PF > 1.2 and max drawdown <= 6%. Max DD is the maximum outer-fold mark-to-market drawdown.",
            "",
            f"Qualified combinations: **{len(approved)}**.",
            "",
        ]
    )
    if approved:
        lines.extend(
            [
                "| Rank | Coin | TF | Variant | OOS round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Positive folds | Qualified |",
                "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        for rank, item in enumerate(approved, start=1):
            lines.append(_ranking_row(item, rank))
    else:
        lines.append("No combination passed the strict OOS filter; the live portfolio must remain empty.")
    lines.extend(
        [
            "",
            "## Full ranking",
            "",
            "| Coin | TF | Variant | OOS round trips | Win rate % | PF | Expectancy USDT | Max DD % | Net PnL USDT | Costs USDT | Funding USDT | Positive folds | Qualified |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for item in ranked:
        lines.append(_ranking_row(item))
    lines.extend(["", "## Selected walk-forward parameters for qualified combinations", ""])
    if not approved:
        lines.append("No qualified combinations.")
    for item in approved:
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
            "- PEPE uses the available `1000PEPE/USDT:USDT` contract and is not silently treated as spot PEPE.",
            "- Funding history coverage is reported per combination. Missing funding events are not fabricated.",
            "- `DEFAULT_PORTFOLIO` in `live.py` is intentionally not populated from this report. A separate fixed-configuration holdout and explicit approval are required before any live use.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "python -m flat1234_bot.study run --cache-dir /tmp/bingx_sorokafin_data --output docs/FLAT_1234_REPORT.md --folds 3",
            "pytest flat1234_bot/tests",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(prog="flat1234-study")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    run_parser.add_argument("--output", type=Path, default=Path("docs/FLAT_1234_REPORT.md"))
    run_parser.add_argument("--start", default=DEFAULT_START.isoformat())
    run_parser.add_argument("--end", default=DEFAULT_END.isoformat())
    run_parser.add_argument("--folds", type=int, default=3)
    run_parser.add_argument("--refresh", action="store_true")
    run_parser.add_argument("--min-volume", type=float, default=0)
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
