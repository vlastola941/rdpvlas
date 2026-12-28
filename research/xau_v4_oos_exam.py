"""One-time final OOS examination for approved XAUUSD L1 configurations.

The complete file is processed causally. Trades are partitioned into IS/OOS by
signal bar; OOS quarters are assigned by exit bar. The approved leader is
US_BASE_BOTH_H16 and the reference is ALL_HV_ADX_BOTH_H24. Cost modes use the
Stage 1 zero-spread floor: gross = 0, spread = floor-only, stress = floor + 10.
SL diagnostics vary only stop distance; risk remains fixed at 2*ATR14. No OOS
parameter selection or optimization is performed. Existing registry rows are
preserved and previous OOS exam rows are replaced idempotently.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path

import xau_v4 as base
import xau_v4_stage2 as stage2

IS_LAST = datetime(2025, 9, 8, 20, 45, 0)
OOS_START = datetime(2025, 9, 8, 21, 0, 0)
EXPECTED_TOTAL_BARS = 100005
EXPECTED_IS_BARS = 70003
EXPECTED_OOS_BARS = 30002
LEADER_ID = "US_BASE_BOTH_H16"
REFERENCE_ID = "ALL_HV_ADX_BOTH_H24"
COST_MODES = ("gross", "spread", "stress")
SL_VALUES = (1.5, 2.0, 2.5)
QUARTERS = ("2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4")
EXAM_FIELDS = ("exam_type", "exam_period", "cost_mode", "sl_multiple", "risk_multiple", "Total_Net_USD")


def load_all_bars(path: str) -> list[base.Bar]:
    bars: list[base.Bar] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required = {"<DATE>", "<TIME>", "<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>", "<TICKVOL>", "<SPREAD>"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Input CSV does not contain required MT5 columns")
        for row in reader:
            dt = datetime.strptime(row["<DATE>"] + " " + row["<TIME>"], "%Y.%m.%d %H:%M:%S")
            bars.append(base.Bar(
                dt=dt,
                open=base.parse_price(row["<OPEN>"]),
                high=base.parse_price(row["<HIGH>"]),
                low=base.parse_price(row["<LOW>"]),
                close=base.parse_price(row["<CLOSE>"]),
                tickvol=float(row["<TICKVOL>"]),
                spread=float(row["<SPREAD>"]),
            ))
    if len(bars) != EXPECTED_TOTAL_BARS:
        raise ValueError(f"Expected {EXPECTED_TOTAL_BARS} bars, got {len(bars)}")
    if any(bars[i].dt <= bars[i - 1].dt for i in range(1, len(bars))):
        raise ValueError("Full-file timestamps must be strictly increasing")
    return bars


def execute_trade(
    bars: list[base.Bar],
    atr: list[float],
    t: int,
    direction: int,
    config: dict,
    cost_mode: str,
    sl_multiple: float,
    risk_multiple: float,
) -> base.Trade | None:
    max_hold = config["max_hold"]
    entry_bar = bars[t + 1]
    entry = float(entry_bar.open)
    risk = risk_multiple * atr[t]
    stop_distance = sl_multiple * atr[t]
    if not math.isfinite(risk) or risk <= 0 or not math.isfinite(stop_distance) or stop_distance <= 0:
        return None
    stop = entry - direction * stop_distance
    exit_idx = t + max_hold
    exit_price = float(bars[t + max_hold].close)
    reason = "TIME"
    for j in range(t + 1, t + max_hold + 1):
        if direction == 1 and bars[j].low <= stop:
            exit_idx = j
            exit_price = stop
            reason = "SL"
            break
        if direction == -1 and bars[j].high >= stop:
            exit_idx = j
            exit_price = stop
            reason = "SL"
            break
    gross = direction * (exit_price - entry)
    if cost_mode == "gross":
        cost = 0.0
    else:
        effective_spread = 25.0 if entry_bar.spread == 0 else entry_bar.spread
        cost = effective_spread if cost_mode == "spread" else effective_spread + 10.0
    net = gross - cost
    return base.Trade(
        scenario=config["config_id"],
        signal_idx=t,
        entry_idx=t + 1,
        exit_idx=exit_idx,
        direction=direction,
        entry=entry,
        exit=exit_price,
        gross_pt=gross,
        cost_pt=cost,
        net_pt=net,
        risk_pt=risk,
        net_r=net / risk,
        reason=reason,
    )


def run_config(
    bars: list[base.Bar],
    atr: list[float],
    ema: dict,
    sma100: list[float],
    adx: list[float],
    config: dict,
    cost_mode: str = "stress",
    sl_multiple: float = 2.0,
    risk_multiple: float = 2.0,
) -> list[base.Trade]:
    trades: list[base.Trade] = []
    max_hold = config["max_hold"]
    t = 1
    while t < len(bars) - 1:
        bar = bars[t]
        entry_bar = bars[t + 1]
        if not stage2.in_session(bar.dt, config["session"]) or not stage2.in_session(entry_bar.dt, config["session"]):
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
        if config["regime"] == "HV_ADX" and (not math.isfinite(adx[t]) or adx[t] < 20):
            t += 1
            continue
        direction = base.l1_direction(bars, t, ema)
        if direction is None or (config["directions"] == "LONG" and direction != 1):
            t += 1
            continue
        trade = execute_trade(
            bars, atr, t, direction, config, cost_mode, sl_multiple, risk_multiple,
        )
        if trade is None:
            t += 1
            continue
        trades.append(trade)
        t = max(trade.exit_idx, t + max_hold)
    return trades


def period_for_trade(bars: list[base.Bar], trade: base.Trade) -> str:
    dt = bars[trade.signal_idx].dt
    if dt <= IS_LAST:
        return "IS"
    if dt >= OOS_START:
        return "OOS"
    raise ValueError(f"Trade signal falls between IS and OOS: {dt}")


def period_trades(bars: list[base.Bar], trades: list[base.Trade], period: str) -> list[base.Trade]:
    return [trade for trade in trades if period_for_trade(bars, trade) == period]


def quarter(dt: datetime) -> str:
    return f"{dt.year}-Q{(dt.month - 1) // 3 + 1}"


def exam_row(
    exam_type: str,
    period: str,
    config: dict,
    segment: str,
    label: str,
    trades: list[base.Trade],
    cost_mode: str = "stress",
    sl_multiple: float = 2.0,
    risk_multiple: float = 2.0,
) -> dict:
    row = {
        "record_type": "oos_exam",
        "scenario": "L1",
        "segment": segment,
        "label": label,
        "config_id": config["config_id"],
        "session": config["session"],
        "regime": config["regime"],
        "directions": config["directions"],
        "max_hold": config["max_hold"],
        "eligible_N": "",
        "exam_type": exam_type,
        "exam_period": period,
        "cost_mode": cost_mode,
        "sl_multiple": sl_multiple,
        "risk_multiple": risk_multiple,
    }
    metrics = base.calculate_metrics(trades)
    if "Total_Net_Pt" in metrics:
        metrics["Total_Net_USD"] = metrics["Total_Net_Pt"] * 0.01
    row.update(metrics)
    return row


def read_existing_registry(path: str) -> tuple[list[dict], list[str]]:
    output = Path(path)
    if not output.exists():
        fields = list(stage2.DEFAULT_FIELDS) + [field for field in stage2.METADATA_FIELDS if field not in stage2.DEFAULT_FIELDS]
        return [], fields
    with output.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = [row for row in reader if row.get("record_type") != "oos_exam"]
    return rows, fields


def write_registry(path: str, existing_rows: list[dict], existing_fields: list[str], exam_rows: list[dict]) -> None:
    fields = list(existing_fields)
    for field in EXAM_FIELDS:
        if field not in fields:
            fields.append(field)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in existing_rows + exam_rows:
            writer.writerow({key: base.csv_value(row.get(key, "")) for key in fields})


def print_exam_row(label: str, row: dict) -> None:
    if row.get("N", 0) == 0:
        print(f"{label:42s} N=0")
        return
    total_usd = row["Total_Net_Pt"] * 0.01
    print(
        f"{label:42s} N={row['N']:4d} WR={row['WR_pct']:6.2f}% "
        f"MeanPt={row['Mean_Net_Pt']:9.2f} MeanR={row['Mean_Net_R']:8.4f} "
        f"TotalPt={row['Total_Net_Pt']:10.1f} USD={total_usd:9.2f} TotalR={row['Total_Net_R']:8.2f} "
        f"PFpt={row['PF_Pt']:6.3f} PFR={row['PF_R']:6.3f} "
        f"DDpt={row['MaxDD_Pt']:9.1f} DDR={row['MaxDD_R']:7.2f} Rec={row['Recovery_R']:6.2f} "
        f"tPt={row['t_Pt']:6.2f} pPt={row['p_Pt']:6.4f} tR={row['t_R']:6.2f} pR={row['p_R']:6.4f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="One-time XAUUSD L1 OOS final examination")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", default="research/hypothesis_registry_xau_v4.csv")
    args = parser.parse_args()
    bars = load_all_bars(args.input)
    is_count = sum(bar.dt <= IS_LAST for bar in bars)
    oos_count = sum(bar.dt >= OOS_START for bar in bars)
    if is_count != EXPECTED_IS_BARS or oos_count != EXPECTED_OOS_BARS or is_count + oos_count != len(bars):
        raise ValueError("IS/OOS boundary does not match the approved final exam split")
    atr, ema, sma100, _ = base.calculate_indicators(bars)
    adx = stage2.calculate_adx(bars)
    configs = {config["config_id"]: config for config in stage2.all_configs()}
    leader = configs[LEADER_ID]
    reference = configs[REFERENCE_ID]
    leader_trades = run_config(bars, atr, ema, sma100, adx, leader)
    cost_trades = {
        mode: run_config(bars, atr, ema, sma100, adx, leader, cost_mode=mode)
        for mode in COST_MODES
    }
    sl_trades = {
        sl: run_config(bars, atr, ema, sma100, adx, leader, sl_multiple=sl, risk_multiple=2.0)
        for sl in SL_VALUES
    }
    reference_trades = run_config(bars, atr, ema, sma100, adx, reference)
    is_trades = period_trades(bars, leader_trades, "IS")
    oos_trades = period_trades(bars, leader_trades, "OOS")
    if len(is_trades) + len(oos_trades) != len(leader_trades):
        raise AssertionError("IS/OOS partition does not cover the full trade ledger")
    if base.calculate_metrics(oos_trades) != base.calculate_metrics(period_trades(bars, cost_trades["stress"], "OOS")):
        raise AssertionError("Stress cost sensitivity does not match the primary OOS exam")
    if base.calculate_metrics(oos_trades) != base.calculate_metrics(period_trades(bars, sl_trades[2.0], "OOS")):
        raise AssertionError("SL 2.0 diagnostic does not match the primary OOS exam")
    exam_rows = []
    for period, subset in (("IS", is_trades), ("OOS", oos_trades), ("FULL", leader_trades)):
        exam_rows.append(exam_row("leader", period, leader, "summary", "ALL", subset))
    for label, direction in (("Long", 1), ("Short", -1)):
        subset = [trade for trade in oos_trades if trade.direction == direction]
        exam_rows.append(exam_row("leader_oos", "OOS", leader, "side", label, subset))
    low_vol = []
    high_vol = []
    unclassified = []
    for trade in oos_trades:
        average = sma100[trade.signal_idx]
        if not math.isfinite(average):
            unclassified.append(trade)
        elif atr[trade.signal_idx] < average:
            low_vol.append(trade)
        else:
            high_vol.append(trade)
    for label, subset in (("Low Vol", low_vol), ("High Vol", high_vol), ("Unclassified", unclassified)):
        if subset or label != "Unclassified":
            exam_rows.append(exam_row("leader_oos", "OOS", leader, "volatility", label, subset))
    quarter_count = 0
    for label in QUARTERS:
        subset = [trade for trade in oos_trades if quarter(bars[trade.exit_idx].dt) == label]
        quarter_count += len(subset)
        exam_rows.append(exam_row("leader_oos", "OOS", leader, "quarter", label, subset))
    if quarter_count != len(oos_trades):
        raise AssertionError("OOS quarters do not cover all OOS trades")
    for mode in COST_MODES:
        subset = period_trades(bars, cost_trades[mode], "OOS")
        exam_rows.append(exam_row("cost", "OOS", leader, "cost", mode, subset, cost_mode=mode))
    for sl in SL_VALUES:
        subset = period_trades(bars, sl_trades[sl], "OOS")
        exam_rows.append(exam_row("sl", "OOS", leader, "sl", str(sl), subset, sl_multiple=sl, risk_multiple=2.0))
    reference_oos = period_trades(bars, reference_trades, "OOS")
    exam_rows.append(exam_row("reference", "OOS", reference, "summary", "ALL", reference_oos))
    existing_rows, existing_fields = read_existing_registry(args.output)
    write_registry(args.output, existing_rows, existing_fields, exam_rows)
    print("EXAM_SPLIT", json.dumps({
        "total_bars": len(bars),
        "IS_bars": is_count,
        "OOS_bars": oos_count,
        "last_IS_bar": IS_LAST.isoformat(),
        "first_OOS_bar": OOS_START.isoformat(),
        "leader": LEADER_ID,
        "reference": REFERENCE_ID,
    }))
    print("DIRECT_EXAM")
    for row in exam_rows:
        if row["exam_type"] == "leader":
            print_exam_row(row["exam_period"], row)
    print("OOS_DECOMPOSITION")
    for row in exam_rows:
        if row["exam_type"] == "leader_oos":
            print_exam_row(f"{row['segment']}:{row['label']}", row)
    print("COST_SENSITIVITY_OOS")
    for row in exam_rows:
        if row["exam_type"] == "cost":
            print_exam_row(row["label"], row)
    print("SL_SENSITIVITY_OOS")
    for row in exam_rows:
        if row["exam_type"] == "sl":
            print_exam_row(f"SL={row['label']}", row)
    print("REFERENCE_OOS")
    for row in exam_rows:
        if row["exam_type"] == "reference":
            print_exam_row(REFERENCE_ID, row)
    print("OOS_EXAM_ROWS", len(exam_rows))
    print("REGISTRY", args.output)


if __name__ == "__main__":
    main()
