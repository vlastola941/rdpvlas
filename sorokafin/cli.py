import argparse
from dataclasses import replace
from pathlib import Path
import logging

import numpy as np
import pandas as pd

from .backtest import BacktestConfig, RiskConfig, run_backtest, walk_forward_backtest
from .data import DATA_SOURCES, RESEARCH_SPECS, TIMEFRAME_MINUTES, fetch_yahoo_ohlcv, load_ohlcv_csv, source_description
from .models import CrossConfig, CubeConfig, LiquidityConfig


VARIANTS = ("cross", "cube_market", "cube_limit", "liquidity", "combined")


def _config_for_variant(variant: str) -> BacktestConfig:
    if variant == "cross":
        return BacktestConfig(models=("cross",), cross=CrossConfig())
    if variant == "cube_market":
        return BacktestConfig(models=("cube",), cube=CubeConfig(entry_mode="market"))
    if variant == "cube_limit":
        return BacktestConfig(models=("cube",), cube=CubeConfig(entry_mode="limit"))
    if variant == "liquidity":
        return BacktestConfig(models=("liquidity",), liquidity=LiquidityConfig())
    if variant == "combined":
        return BacktestConfig(models=("cross", "cube", "liquidity"), cube=CubeConfig(entry_mode="market"))
    raise ValueError(f"unknown variant: {variant}")


def _candidates(variant: str) -> list[BacktestConfig]:
    base = _config_for_variant(variant)
    if variant == "cross":
        return [
            replace(base, cross=replace(base.cross, min_body_atr=min_atr, reversal=reversal))
            for min_atr in (0.0, 1.0)
            for reversal in (False, True)
        ]
    if variant in {"cube_market", "cube_limit"}:
        mode = "market" if variant == "cube_market" else "limit"
        return [
            replace(base, cube=replace(base.cube, entry_mode=mode, min_body_atr=min_atr))
            for min_atr in (0.0, 1.0)
        ]
    if variant == "liquidity":
        return [
            replace(
                base,
                liquidity=replace(base.liquidity, impulse_atr_mult=impulse_atr, use_wick=use_wick),
            )
            for impulse_atr in (1.5, 2.0)
            for use_wick in (False, True)
        ]
    return [
        replace(
            base,
            cross=replace(base.cross, min_body_atr=cross_atr),
            cube=replace(base.cube, min_body_atr=cube_atr, entry_mode=mode),
            liquidity=replace(base.liquidity, impulse_atr_mult=liquidity_atr),
        )
        for cross_atr in (0.0, 1.0)
        for cube_atr in (0.0, 1.0)
        for liquidity_atr in (1.5, 2.0)
        for mode in ("market", "limit")
    ]


def _load_frame(instrument: str, timeframe: str, data_dir: Path, period: str, refresh: bool) -> pd.DataFrame:
    direct = data_dir / f"{instrument}_{timeframe}.csv"
    if direct.exists() and not refresh:
        return load_ohlcv_csv(direct, timeframe)
    return fetch_yahoo_ohlcv(DATA_SOURCES[instrument]["yahoo"], timeframe, period, data_dir, refresh)


def _number(value, digits: int = 2) -> str:
    if value is None or not np.isfinite(value):
        return "inf" if value == float("inf") else "-"
    return f"{value:.{digits}f}"


def _metric_row(label: str, metrics: dict) -> str:
    return (
        f"| {label} | {metrics['trades']} | {metrics['round_trips']} | {_number(metrics['win_rate_pct'])} | "
        f"{_number(metrics['profit_factor'])} | {_number(metrics['max_drawdown_pct'])} | "
        f"{_number(metrics['net_pnl_usdt'])} | {_number(metrics['costs_usdt'])} | "
        f"{_number(metrics['expectancy_usdt'])} | {_number(metrics['expectancy_pct'])} |"
    )


def _config_label(config: BacktestConfig) -> str:
    return (
        f"cross ATR={config.cross.min_body_atr:g}, boundary={config.cross.entry_boundary}, reversal={config.cross.reversal}; "
        f"cube ATR={config.cube.min_body_atr:g}, entry={config.cube.entry_mode}, reward={config.cube.reward_multiple:g}; "
        f"liquidity impulse ATR={config.liquidity.impulse_atr_mult:g}, wick={config.liquidity.use_wick}"
    )


def run_study(data_dir: Path, instruments: list[str], timeframes: list[str], period: str = "60d", refresh: bool = False, folds: int = 3) -> dict:
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    risk = RiskConfig()
    results = []
    errors = {}
    for instrument in instruments:
        for timeframe in timeframes:
            key = f"{instrument}:{timeframe}"
            try:
                frame = _load_frame(instrument, timeframe, data_dir, period, refresh)
            except Exception as exc:
                errors[key] = f"{type(exc).__name__}: {exc}"
                logging.warning("Data failed for %s: %s", key, errors[key])
                continue
            if len(frame) < 100:
                errors[key] = f"insufficient complete bars: {len(frame)}"
                continue
            spec = RESEARCH_SPECS[instrument]
            holdout_start = len(frame) // 2
            for variant in VARIANTS:
                base = _config_for_variant(variant)
                fixed = run_backtest(frame, spec, base, risk, holdout_start, len(frame))
                walk = walk_forward_backtest(frame, spec, _candidates(variant), risk, fold_count=folds)
                results.append(
                    {
                        "instrument": instrument,
                        "timeframe": timeframe,
                        "variant": variant,
                        "bars": len(frame),
                        "data_start": frame.index[0],
                        "data_end": frame.index[-1],
                        "spec": spec,
                        "fixed": fixed,
                        "walk": walk,
                    }
                )
            logging.info("Completed %s", key)
    return {"results": results, "errors": errors, "data_dir": data_dir, "period": period, "folds": folds}


def build_report(study: dict) -> str:
    lines = [
        "# Sorokafin Models MT5 research report",
        "",
        "Research only. No profitability or future performance is guaranteed. Public proxy data are not a substitute for certified MT5 tick data. No model is approved for live deployment; positive OOS rows can be small-sample or proxy artifacts.",
        "",
        "## Data and formal rules",
        "",
        f"- Download period: `{study['period']}`; walk-forward folds: {study['folds']}; raw caches: `{study['data_dir']}` (outside the repository).",
        "- XAUUSD research uses GC=F COMEX gold futures as a proxy, not spot XAUUSD. USTEC research uses NQ=F CME Nasdaq-100 futures as a proxy, not the MT5 USTEC CFD. EURUSD and GBPUSD use Yahoo FX spot series.",
        "- H1 uses Yahoo hourly bars. H4 is transparently derived by resampling closed H1 bars into UTC-aligned four-hour bars when native H4 data is unavailable; it is not represented as direct exchange H4 data.",
        "- Cross: three consecutive non-doji candles of one color; the fourth opposite candle's body covers their combined body range. Entry is the third body boundary (third close by default); SL is beyond the fourth extreme. The initial target is 3.75R: 80% exits there and the remaining 20% moves to breakeven. Optional reversal places one opposite limit order at the fourth-candle breakout level after the initial SL, with a 2.5R target and 1R stop; an invalid limit is not converted to a market order.",
        "- Cube: bearish engulfing arms a LONG reverse-breakout setup; bullish engulfing arms a SHORT setup. Confirmation requires a closed breakout beyond the engulfing extreme. Cube 1 is the confirmation close minus the lowest low (LONG) or highest high minus confirmation close (SHORT). The stop is behind the breakout candle extreme. Cube 2 is entry plus/minus Cube 1 × reward multiple (1.75 by default). 80% exits at Cube 2 and the remaining 20% moves to breakeven; ATR trailing is optional and off by default.",
        "- Liquidity: an impulse candle must have range greater than 1.5 ATR and update the prior N-bar fractal. A reverse close beyond the impulse extreme confirms the setup. The limit order uses the impulse body by default (wick optional), SL is beyond the impulse extreme, and TP equals the full impulse-wave height. 80% exits at TP and the remaining 20% moves to breakeven.",
        "- Signals use closed bars only. Market entries fill at the next open. Limit entries are valid only when placed on the correct side of the signal close. Existing positions are managed starting on the bar after entry; if SL and TP are both touched in one OHLC bar, SL is assumed first.",
        "- Walk-forward selection uses an inner 70/30 split of each outer training window. Outer validation never selects parameters. Fixed holdout rows are supplementary, not a substitute for walk-forward results.",
        "",
        "## Results",
        "",
        "Metrics are net of spread, commission and slippage. `Trades` counts lot exits; `Round trips` groups partial exits by position. Max DD for walk-forward is the maximum fold DD. Expectancy is shown in USDT per lot exit and as a percentage of entry value.",
        "",
        "## Walk-forward OOS ranking",
        "",
        "Ranked by net PnL only; this is not evidence of a robust edge, especially with few trades or proxy data.",
        "",
        "| Rank | Instrument | TF | Variant | Trades | PF | Max DD % | Net PnL USDT |",
        "|---:|---|---|---|---:|---:|---:|---:|",
    ]
    ranked = sorted(
        [item for item in study["results"] if item["walk"]["metrics"]["trades"] > 0],
        key=lambda item: item["walk"]["metrics"]["net_pnl_usdt"],
        reverse=True,
    )[:10]
    for rank, item in enumerate(ranked, start=1):
        metrics = item["walk"]["metrics"]
        lines.append(
            f"| {rank} | {item['instrument']} | {item['timeframe']} | {item['variant']} | {metrics['trades']} | "
            f"{_number(metrics['profit_factor'])} | {_number(metrics['max_drawdown_pct'])} | {_number(metrics['net_pnl_usdt'])} |"
        )
    lines.extend(["", "## Detailed results", ""])
    for instrument in DATA_SOURCES:
        lines.extend([f"### {instrument}", "", f"Data: {source_description(instrument)}.", ""])
        instrument_results = [item for item in study["results"] if item["instrument"] == instrument]
        if not instrument_results:
            lines.extend(["No complete data available.", ""])
            continue
        for timeframe in sorted({item["timeframe"] for item in instrument_results}):
            timeframe_results = [entry for entry in instrument_results if entry["timeframe"] == timeframe]
            first = timeframe_results[0]
            lines.extend(
                [
                    f"#### {timeframe}",
                    "",
                    f"Bars: {first['bars']}; data range: {first['data_start']} through {first['data_end']}.",
                    "",
                    "| Variant / evaluation | Trades | Round trips | Win rate % | PF | Max DD % | Net PnL USDT | Costs USDT | Expectancy USDT | Expectancy % |",
                    "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
                ]
            )
            for item in timeframe_results:
                lines.append(_metric_row(f"{item['variant']} fixed holdout", item["fixed"]["metrics"]))
                lines.append(_metric_row(f"{item['variant']} walk-forward OOS", item["walk"]["metrics"]))
            lines.append("")
            lines.extend(["Selected walk-forward parameters (inner train only):", ""])
            for item in timeframe_results:
                lines.append(f"- **{item['variant']}**")
                for fold in item["walk"]["folds"]:
                    lines.append(f"  - Fold {fold['fold']}: {_config_label(fold['config'])}; OOS trades={fold['metrics']['trades']}, net PnL={_number(fold['metrics']['net_pnl_usdt'])} USDT")
                lines.append("")
    lines.extend(["## Data quality and limitations", ""])
    if study["errors"]:
        for key, error in sorted(study["errors"].items()):
            lines.append(f"- `{key}`: {error}")
    else:
        lines.append("- All requested instrument/timeframe data preparations completed; proxy limitations above still apply.")
    lines.extend(
        [
            "- Yahoo OHLC bars are normalized to M15/H1/H4 and the current incomplete bar is removed. H4 rows are derived from closed H1 rows by the downloader. No tick-level path, queue, slippage distribution, swap or rollover is available.",
            "- Instrument tick values and spreads are explicit research assumptions in `data.py`; recalibrate them to the exact MT5 broker specification before using the EA.",
            "- The MQL5 source is supplied for MetaEditor review. A MetaEditor compiler is not available in this sandbox, so local compilation is required; no 0-error/0-warning claim is made here.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "python -m sorokafin.cli run --data-dir /tmp/sorokafin_data --output docs/SOROKAFIN_MT5_REPORT.md --timeframes H1 H4",
            "pytest sorokafin/tests",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(prog="sorokafin")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--data-dir", type=Path, default=Path("/tmp/sorokafin_data"))
    run_parser.add_argument("--output", type=Path, default=Path("docs/SOROKAFIN_MT5_REPORT.md"))
    run_parser.add_argument("--period", default="60d")
    run_parser.add_argument("--folds", type=int, default=3)
    run_parser.add_argument("--refresh", action="store_true")
    run_parser.add_argument("--instruments", nargs="+", choices=list(DATA_SOURCES), default=list(DATA_SOURCES))
    run_parser.add_argument("--timeframes", nargs="+", choices=list(TIMEFRAME_MINUTES), default=["H1", "H4"])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if args.command == "run":
        study = run_study(args.data_dir, args.instruments, args.timeframes, args.period, args.refresh, args.folds)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(build_report(study), encoding="utf-8")
        print(f"Report: {args.output}")
        print(f"Completed studies: {len(study['results'])}; data errors: {len(study['errors'])}")


if __name__ == "__main__":
    main()
