"""IS-only Stage 2 structural grid for XAUUSD L1.

The grid is fixed ex ante: two sessions, three volatility/trend regimes, two
direction sets and MaxHold 16/24. All indicators and ADX use shift(1), entries
use Open[t+1], SL is 2*ATR, and Stress Net cost is the Stage 1 zero-spread floor
plus 10 points. Configurations with N < 400 remain in the registry with
eligible_N=no; they are not silently discarded. Existing Stage 1 and session
rows are preserved when the Stage 2 rows are rewritten. OOS rows are never
loaded for indicators, signals, or metrics.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path

import xau_v4 as base

EXPECTED_IS_BARS = 70003
EXPECTED_LAST_IS = datetime(2025, 9, 8, 20, 45, 0)
EXPECTED_FIRST_OOS = datetime(2025, 9, 8, 21, 0, 0)
SESSIONS = ("ALL", "US")
REGIMES = ("BASE", "HV", "HV_ADX")
DIRECTIONS = ("BOTH", "LONG")
MAX_HOLDS = (16, 24)
MIN_N = 400
METADATA_FIELDS = ("config_id", "session", "regime", "directions", "max_hold", "eligible_N")
DEFAULT_FIELDS = [
    "record_type", "scenario", "segment", "label", "N", "ATR_N",
    "WR_pct", "WR_NonNegative_pct", "Mean_Net_Pt", "Mean_Net_R",
    "Total_Net_Pt", "Total_Net_R", "PF_Pt", "PF_R", "MaxDD_Pt", "MaxDD_R",
    "Recovery_R", "t_Pt", "t_R", "p_Pt", "p_R", "Mean_ATR_Pt",
    "Mean_Spread_Pt", "Mean_ATR_USD", "Mean_Spread_USD",
]


def calculate_adx(bars: list[base.Bar]) -> list[float]:
    n = len(bars)
    tr = [0.0] * n
    plus_dm = [0.0] * n
    minus_dm = [0.0] * n
    for i, bar in enumerate(bars):
        if i == 0:
            tr[i] = float(bar.high - bar.low)
            continue
        previous = bars[i - 1]
        up_move = float(bar.high - previous.high)
        down_move = float(previous.low - bar.low)
        plus_dm[i] = up_move if up_move > down_move and up_move > 0 else 0.0
        minus_dm[i] = down_move if down_move > up_move and down_move > 0 else 0.0
        tr[i] = float(max(
            bar.high - bar.low,
            abs(bar.high - previous.close),
            abs(bar.low - previous.close),
        ))
    smooth_tr = [math.nan] * n
    smooth_plus = [math.nan] * n
    smooth_minus = [math.nan] * n
    if n >= 14:
        smooth_tr[13] = sum(tr[:14]) / 14.0
        smooth_plus[13] = sum(plus_dm[:14]) / 14.0
        smooth_minus[13] = sum(minus_dm[:14]) / 14.0
        for i in range(14, n):
            smooth_tr[i] = (smooth_tr[i - 1] * 13.0 + tr[i]) / 14.0
            smooth_plus[i] = (smooth_plus[i - 1] * 13.0 + plus_dm[i]) / 14.0
            smooth_minus[i] = (smooth_minus[i - 1] * 13.0 + minus_dm[i]) / 14.0
    dx = [math.nan] * n
    for i in range(13, n):
        if smooth_tr[i] > 0 and math.isfinite(smooth_tr[i]):
            plus_di = 100.0 * smooth_plus[i] / smooth_tr[i]
            minus_di = 100.0 * smooth_minus[i] / smooth_tr[i]
            denominator = plus_di + minus_di
            dx[i] = abs(plus_di - minus_di) / denominator * 100.0 if denominator > 0 else 0.0
    raw_adx = [math.nan] * n
    if n >= 27:
        raw_adx[26] = sum(dx[13:27]) / 14.0
        for i in range(27, n):
            raw_adx[i] = (raw_adx[i - 1] * 13.0 + dx[i]) / 14.0
    return base.shift_series(raw_adx)


def in_session(dt: datetime, session: str) -> bool:
    minute = dt.hour * 60 + dt.minute
    if session == "US":
        return 15 * 60 <= minute <= 20 * 60 + 59
    return 8 * 60 <= minute <= 20 * 60 + 59


def config_id(session: str, regime: str, directions: str, max_hold: int) -> str:
    return f"{session}_{regime}_{directions}_H{max_hold}"


def all_configs() -> list[dict]:
    configs = []
    for session in SESSIONS:
        for regime in REGIMES:
            for directions in DIRECTIONS:
                for max_hold in MAX_HOLDS:
                    configs.append({
                        "config_id": config_id(session, regime, directions, max_hold),
                        "session": session,
                        "regime": regime,
                        "directions": directions,
                        "max_hold": max_hold,
                    })
    return configs


def backtest_l1(
    bars: list[base.Bar],
    atr: list[float],
    ema: dict,
    sma100: list[float],
    adx: list[float],
    config: dict,
) -> list[base.Trade]:
    trades: list[base.Trade] = []
    max_hold = config["max_hold"]
    t = 1
    while t < len(bars) - 1:
        bar = bars[t]
        entry_bar = bars[t + 1]
        if not in_session(bar.dt, config["session"]) or not in_session(entry_bar.dt, config["session"]):
            t += 1
            continue
        if not math.isfinite(atr[t]) or atr[t] <= 0:
            t += 1
            continue
        if not base.holding_window_is_contiguous(bars, t, max_hold):
            t += 1
            continue
        if config["regime"] in ("HV", "HV_ADX"):
            if not math.isfinite(sma100[t]) or atr[t] < sma100[t]:
                t += 1
                continue
        if config["regime"] == "HV_ADX":
            if not math.isfinite(adx[t]) or adx[t] < 20:
                t += 1
                continue
        direction = base.l1_direction(bars, t, ema)
        if direction is None or (config["directions"] == "LONG" and direction != 1):
            t += 1
            continue
        trade = base.execute_trade(
            bars, atr, t, direction, "L1", target=None, max_hold=max_hold,
        )
        if trade is None:
            t += 1
            continue
        trades.append(trade)
        t = max(trade.exit_idx, t + max_hold)
    return trades


def year_label(dt: datetime) -> str:
    return "2025-IS" if dt.year == 2025 else str(dt.year)


def make_stage2_rows(bars: list[base.Bar], results: dict, configs: list[dict]) -> list[dict]:
    rows = []
    for config in configs:
        identifier = config["config_id"]
        trades = results[identifier]
        summary = base.calculate_metrics(trades)
        metadata = dict(config)
        metadata["eligible_N"] = "yes" if summary.get("N", 0) >= MIN_N else "no"
        row = {
            "record_type": "stage2",
            "scenario": "L1",
            "segment": "summary",
            "label": identifier,
            **metadata,
            **summary,
        }
        rows.append(row)
        for label in ("2022", "2023", "2024", "2025-IS"):
            subset = [trade for trade in trades if year_label(bars[trade.signal_idx].dt) == label]
            rows.append({
                "record_type": "stage2",
                "scenario": "L1",
                "segment": "year",
                "label": label,
                **metadata,
                **base.calculate_metrics(subset),
            })
    return rows


def read_existing_registry(path: str) -> tuple[list[dict], list[str]]:
    output = Path(path)
    if not output.exists():
        return [], list(DEFAULT_FIELDS)
    with output.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or DEFAULT_FIELDS)
        rows = [row for row in reader if row.get("record_type") != "stage2"]
    return rows, fields


def write_registry(path: str, existing_rows: list[dict], stage2_rows: list[dict]) -> None:
    _, existing_fields = read_existing_registry(path)
    fields = list(existing_fields)
    for field in METADATA_FIELDS:
        if field not in fields:
            fields.append(field)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in existing_rows + stage2_rows:
            writer.writerow({key: base.csv_value(row.get(key, "")) for key in fields})


def print_summary(row: dict) -> None:
    if row.get("N", 0) == 0:
        print(f"{row['config_id']:28s} N=0 eligible={row['eligible_N']}")
        return
    print(
        f"{row['config_id']:28s} N={row['N']:4d} eligible={row['eligible_N']:3s} "
        f"WR={row['WR_pct']:6.2f}% MeanPt={row['Mean_Net_Pt']:9.2f} "
        f"MeanR={row['Mean_Net_R']:8.4f} TotalPt={row['Total_Net_Pt']:10.1f} "
        f"TotalR={row['Total_Net_R']:8.2f} PFpt={row['PF_Pt']:6.3f} "
        f"PFR={row['PF_R']:6.3f} DDR={row['MaxDD_R']:7.2f} "
        f"Rec={row['Recovery_R']:6.2f} tPt={row['t_Pt']:6.2f} tR={row['t_R']:6.2f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="IS-only XAUUSD L1 Stage 2 structural grid")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", default="research/hypothesis_registry_xau_v4.csv")
    args = parser.parse_args()
    audit = base.audit_file(args.input)
    bars, last_is, first_oos = base.load_is_bars(args.input, EXPECTED_IS_BARS)
    if last_is != EXPECTED_LAST_IS or first_oos != EXPECTED_FIRST_OOS:
        raise ValueError("IS cutoff does not match the approved Stage 2 boundary")
    atr, ema, sma100, _ = base.calculate_indicators(bars)
    adx = calculate_adx(bars)
    configs = all_configs()
    results = {
        config["config_id"]: backtest_l1(bars, atr, ema, sma100, adx, config)
        for config in configs
    }
    stage2_rows = make_stage2_rows(bars, results, configs)
    existing_rows, _ = read_existing_registry(args.output)
    write_registry(args.output, existing_rows, stage2_rows)
    print("SPLIT", json.dumps({
        "IS_bars": len(bars),
        "last_IS_bar": last_is.isoformat(),
        "first_OOS_bar_metadata_only": first_oos.isoformat(),
        "total_file_bars": audit["bars"],
        "OOS_bars_metadata_only": audit["bars"] - len(bars),
    }))
    print("CONFIGURATIONS", len(configs))
    for config in configs:
        identifier = config["config_id"]
        summary = next(row for row in stage2_rows if row["segment"] == "summary" and row["config_id"] == identifier)
        print_summary(summary)
    print("STAGE2_ROWS", len(stage2_rows))
    print("REGISTRY", args.output)


if __name__ == "__main__":
    main()
