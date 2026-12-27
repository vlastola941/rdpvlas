from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from .backtest import BacktestConfig, aggregate_walk_forward, walk_forward
from .filters import HybridFilterConfig, OptionLevels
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


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(prog="martin-luk-sorokafin-compare")
    parser.add_argument("--input", help="CSV with timestamp/open/high/low/close and optional volume")
    parser.add_argument("--output", required=True, help="JSON or CSV output path")
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--symbol", default="")
    parser.add_argument("--option-levels", help="JSON list or symbol-keyed object of OptionLevels")
    parser.add_argument("--synthetic-smoke", action="store_true", help="use deterministic synthetic OHLC, not market data")
    parser.add_argument("--periods", type=int, default=600)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tweaks-only", action="store_true", help="run only the eight anti-tilt/closing-range/pyramiding combinations")
    args = parser.parse_args(argv)
    if args.synthetic_smoke:
        frame = synthetic_frame(args.periods, args.seed)
    else:
        if not args.input:
            parser.error("--input is required unless --synthetic-smoke is used")
        frame = pd.read_csv(args.input)
        time_column = next((column for column in ("timestamp", "time", "date", "datetime") if column in frame.columns), None)
        if time_column is None:
            raise ValueError("input CSV needs a timestamp/time/date/datetime column")
        frame[time_column] = pd.to_datetime(frame[time_column], utc=True)
        frame = frame.set_index(time_column).sort_index()
    config = BacktestConfig(symbol=args.symbol, filters=HybridFilterConfig(symbol=args.symbol))
    levels = _read_option_levels(args.option_levels)
    variants = tweak_combination_configs(config) if args.tweaks_only else None
    rows = compare_variants(frame, config, args.folds, levels, variants=variants)
    summary = summarize_comparison(rows)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".csv":
        pd.DataFrame(summary).to_csv(output, index=False)
    else:
        output.write_text(json.dumps({"summary": summary, "folds": rows}, indent=2, default=str), encoding="utf-8")
    return summary


if __name__ == "__main__":
    main()
