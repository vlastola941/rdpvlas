from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from .backtest import BacktestConfig, aggregate_walk_forward, walk_forward
from .filters import HybridFilterConfig, OptionLevels
from .market_data import download_ohlcv, read_ohlcv_csv, write_ohlcv_csv
from .synthetic import synthetic_frame


FILTER_FLAGS = (
    "use_clustered_ema",
    "use_ema_pullback",
    "use_parabolic_guard",
    "use_slow_scale_risk",
    "use_volume_confirmation",
    "use_utad_fakeout",
    "use_option_levels",
    "use_closing_range",
    "use_regime_filter",
)


def filters_with(base: HybridFilterConfig, **changes) -> HybridFilterConfig:
    values = {flag: False for flag in FILTER_FLAGS}
    values.update(changes)
    return replace(base, **values)


def tweak_combination_configs(base: BacktestConfig) -> dict[str, BacktestConfig]:
    output = {}
    for mask in range(8):
        selected = [name for bit, name in ((1, "anti_tilt"), (2, "closing_range"), (4, "pyramiding")) if mask & bit]
        name = "baseline" if not selected else "+".join(selected)
        output[name] = replace(
            base,
            filters=filters_with(base.filters, use_closing_range="closing_range" in selected),
            anti_tilt=replace(base.anti_tilt, enabled="anti_tilt" in selected),
            pyramiding=replace(base.pyramiding, enabled="pyramiding" in selected),
        )
    return output


def real_data_variant_configs(
    base: BacktestConfig,
    thresholds=(0.60, 0.65, 0.70),
    regime_period: int = 200,
) -> dict[str, BacktestConfig]:
    output = {}
    for regime_enabled in (False, True):
        for threshold in (None, *thresholds):
            for mask in range(4):
                selected = [name for bit, name in ((1, "anti_tilt"), (2, "pyramiding")) if mask & bit]
                if threshold is not None:
                    selected.append(f"closing_range_{threshold:.2f}")
                if regime_enabled:
                    selected.append("regime")
                name = "+".join(selected) if selected else "baseline"
                output[name] = replace(
                    base,
                    filters=filters_with(
                        base.filters,
                        use_closing_range=threshold is not None,
                        closing_range_threshold=threshold if threshold is not None else base.filters.closing_range_threshold,
                        use_regime_filter=regime_enabled,
                        regime_period=regime_period,
                    ),
                    anti_tilt=replace(base.anti_tilt, enabled="anti_tilt" in selected),
                    pyramiding=replace(base.pyramiding, enabled="pyramiding" in selected),
                )
    return output


def validation_variant_configs(base: BacktestConfig) -> dict[str, BacktestConfig]:
    configs = real_data_variant_configs(base, thresholds=(0.60,), regime_period=base.filters.regime_period)
    names = (
        "baseline",
        "regime",
        "closing_range_0.60+regime",
        "anti_tilt+closing_range_0.60+regime",
    )
    return {name: configs[name] for name in names}


def variant_configs(base: BacktestConfig) -> dict[str, BacktestConfig]:
    clean = filters_with(base.filters)
    clean_base = replace(
        base,
        anti_tilt=replace(base.anti_tilt, enabled=False),
        pyramiding=replace(base.pyramiding, enabled=False),
    )
    variants = {
        "clean_cube": replace(clean_base, models=("cube",), filters=clean),
        "clean_liquidity": replace(clean_base, models=("liquidity",), filters=clean),
        "clean_combined": replace(clean_base, models=("cube", "liquidity"), filters=clean),
    }
    individual = {
        "clustered_ema": {"use_clustered_ema": True},
        "ema_pullback": {"use_ema_pullback": True},
        "parabolic_guard": {"use_parabolic_guard": True},
        "slow_scale_risk": {"use_slow_scale_risk": True},
        "volume_confirmation": {"use_volume_confirmation": True},
        "utad_fakeout": {"use_utad_fakeout": True},
        "option_levels": {"use_option_levels": True},
    }
    for name, changes in individual.items():
        variants[name] = replace(clean_base, filters=filters_with(base.filters, **changes))
    variants["all_core"] = replace(
        clean_base,
        filters=filters_with(
            base.filters,
            use_clustered_ema=True,
            use_ema_pullback=True,
            use_parabolic_guard=True,
            use_slow_scale_risk=True,
        ),
    )
    variants["all_filters"] = replace(
        clean_base,
        filters=filters_with(
            base.filters,
            use_clustered_ema=True,
            use_ema_pullback=True,
            use_parabolic_guard=True,
            use_slow_scale_risk=True,
            use_volume_confirmation=True,
            use_utad_fakeout=True,
            use_option_levels=True,
        ),
    )
    for name, config in tweak_combination_configs(base).items():
        if name != "baseline":
            variants[name] = config
    return variants


def compare_variants(
    frame: pd.DataFrame,
    base_config: BacktestConfig | None = None,
    folds: int = 3,
    option_levels=None,
    variants: dict[str, BacktestConfig] | None = None,
) -> list[dict]:
    base_config = base_config or BacktestConfig()
    rows = []
    configurations = variants if variants is not None else variant_configs(base_config)
    for name, config in configurations.items():
        for result in walk_forward(frame, config, folds, option_levels):
            rows.append({"variant": name, **result})
    return rows


def summarize_comparison(rows: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["variant"], []).append(row)
    summaries = {name: aggregate_walk_forward(items) for name, items in grouped.items()}
    baseline = summaries.get("clean_combined") or summaries.get("baseline") or {"trades": 0, "profit_factor": 0.0, "max_drawdown_pct": 0.0}
    output = []
    for name, metrics in summaries.items():
        comparable = baseline.get("trades", 0) > 0 and metrics.get("trades", 0) > 0
        delta_pf = metrics["profit_factor"] - baseline["profit_factor"] if comparable else None
        delta_mdd = metrics["max_drawdown_pct"] - baseline["max_drawdown_pct"] if comparable else None
        output.append(
            {
                "variant": name,
                **metrics,
                "delta_profit_factor": delta_pf,
                "delta_max_drawdown_pct": delta_mdd,
                "improves_profit_factor": comparable and delta_pf > 0,
                "reduces_max_drawdown": comparable and delta_mdd < 0,
            }
        )
    return output


def _levels_from_mapping(symbol: str, value: dict) -> OptionLevels:
    data = dict(value)
    data.setdefault("symbol", symbol)
    for field in ("fetched_at", "expiration_timestamp"):
        if isinstance(data.get(field), str):
            try:
                data[field] = float(data[field])
            except ValueError:
                data[field] = pd.Timestamp(data[field]).timestamp()
    return OptionLevels(**data)


def _read_option_levels(path: str | None) -> dict[str, OptionLevels] | None:
    if not path:
        return None
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "levels" in payload:
        payload = payload["levels"]
    if isinstance(payload, dict):
        return {key: _levels_from_mapping(key, value) for key, value in payload.items()}
    levels = {}
    for item in payload:
        parsed = _levels_from_mapping(item["symbol"], item)
        levels[parsed.symbol] = parsed
    return levels


def _read_input_metadata(path: str) -> dict:
    sidecar = Path(path).with_suffix(".meta.json")
    if not sidecar.exists():
        return {}
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(prog="martin-luk-sorokafin-compare")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--input", help="CSV with timestamp/open/high/low/close and optional volume")
    source.add_argument("--ticker", help="Yahoo Finance ticker, for example QQQ or TQQQ")
    source.add_argument("--synthetic-smoke", action="store_true", help="use deterministic synthetic OHLC, not market data")
    parser.add_argument("--output", required=True, help="JSON or CSV output path")
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--symbol", default="")
    parser.add_argument("--option-levels", help="JSON list or symbol-keyed object of OptionLevels")
    parser.add_argument("--periods", type=int, default=600)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tweaks-only", action="store_true", help="run only the eight anti-tilt/closing-range/pyramiding combinations")
    parser.add_argument("--start", default="2015-01-01", help="real-data start date, inclusive")
    parser.add_argument("--end", default=None, help="real-data end date, exclusive; defaults to now")
    parser.add_argument("--interval", default="1d", help="Yahoo interval, for example 1d, 1h or 1wk")
    parser.add_argument("--raw-prices", action="store_true", help="do not adjust downloaded OHLC by Yahoo adjclose")
    parser.add_argument("--cache", help="optional CSV path for the downloaded real OHLCV data")
    parser.add_argument("--fee-bps", type=float, default=None, help="commission per execution in basis points")
    parser.add_argument("--slippage-bps", type=float, default=None, help="adverse slippage per execution in basis points")
    parser.add_argument("--spread-bps", type=float, default=None, help="spread cost per execution in basis points")
    parser.add_argument("--real-study", action="store_true", help="run the Closing Range grid with and without the regime filter")
    parser.add_argument("--validation-study", action="store_true", help="run the four forex validation variants")
    parser.add_argument("--closing-range-thresholds", type=float, nargs="+", default=None, help="Closing Range grid; implies --real-study")
    parser.add_argument("--regime-filter", action="store_true", help="with --real-study, show only regime-enabled variants")
    parser.add_argument("--regime-period", type=int, default=200, help="SMA lookback in bars for the regime filter")
    args = parser.parse_args(argv)
    input_metadata = {}
    if args.regime_filter and not (args.real_study or args.closing_range_thresholds):
        parser.error("--regime-filter requires --real-study or --closing-range-thresholds")
    if args.validation_study and (args.real_study or args.closing_range_thresholds or args.regime_filter):
        parser.error("--validation-study cannot be combined with --real-study, a threshold grid or --regime-filter")
    if args.synthetic_smoke:
        frame = synthetic_frame(args.periods, args.seed)
        source_name = "synthetic"
    elif args.ticker:
        try:
            frame = download_ohlcv(
                args.ticker,
                interval=args.interval,
                start=args.start,
                end=args.end,
                adjusted=not args.raw_prices,
            )
        except (RuntimeError, ValueError) as exc:
            parser.error(str(exc))
        if args.cache:
            write_ohlcv_csv(frame, args.cache)
        source_name = "yahoo_finance_query2"
    else:
        if not args.input:
            parser.error("--input, --ticker or --synthetic-smoke is required")
        frame = read_ohlcv_csv(args.input)
        input_metadata = _read_input_metadata(args.input)
        source_name = "csv"
    real_cost_defaults = args.ticker is not None or args.real_study or args.validation_study or args.closing_range_thresholds is not None
    fee_bps = args.fee_bps if args.fee_bps is not None else (1.0 if real_cost_defaults else 0.0)
    slippage_bps = args.slippage_bps if args.slippage_bps is not None else (2.0 if real_cost_defaults else 0.0)
    spread_bps = args.spread_bps if args.spread_bps is not None else (1.0 if real_cost_defaults else 0.0)
    symbol = args.symbol or (args.ticker or "")
    config = BacktestConfig(
        symbol=symbol,
        fee_bps=fee_bps,
        slippage_bps=slippage_bps,
        spread_bps=spread_bps,
        filters=HybridFilterConfig(symbol=symbol, regime_period=args.regime_period),
    )
    levels = _read_option_levels(args.option_levels)
    if args.validation_study:
        variants = validation_variant_configs(config)
    elif args.real_study or args.closing_range_thresholds is not None:
        thresholds = args.closing_range_thresholds or (0.60, 0.65, 0.70)
        variants = real_data_variant_configs(config, thresholds=thresholds, regime_period=args.regime_period)
        if args.regime_filter:
            variants = {name: variant for name, variant in variants.items() if variant.filters.use_regime_filter}
    else:
        variants = tweak_combination_configs(config) if args.tweaks_only else None
    rows = compare_variants(frame, config, args.folds, levels, variants=variants)
    summary = summarize_comparison(rows)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".csv":
        pd.DataFrame(summary).to_csv(output, index=False)
    else:
        metadata = {
            "source": source_name,
            "dataset_source": input_metadata.get("source", ""),
            "source_url": input_metadata.get("url", ""),
            "dataset_sha256": input_metadata.get("sha256", ""),
            "ticker": args.ticker or input_metadata.get("ticker", ""),
            "interval": args.interval if args.ticker else input_metadata.get("interval", ""),
            "start": str(frame.index.min()),
            "end": str(frame.index.max()),
            "bars": len(frame),
            "adjusted": bool(args.ticker and not args.raw_prices) if args.ticker else bool(input_metadata.get("adjusted", False)),
            "fee_bps": fee_bps,
            "slippage_bps": slippage_bps,
            "spread_bps": spread_bps,
            "regime_period": args.regime_period,
            "closing_range_thresholds": args.closing_range_thresholds
            or ([0.60, 0.65, 0.70] if args.real_study else ([0.60] if args.validation_study else [])),
        }
        output.write_text(json.dumps({"metadata": metadata, "summary": summary, "folds": rows}, indent=2, default=str), encoding="utf-8")
    return summary


if __name__ == "__main__":
    main()
