"""IS-only XAUUSD M15 technical audit and L1/L2/L3 hypothesis screen.

The uploaded XAUUSD file has two decimal places. One file-native point is thus
0.01 USD; Stress Net cost is ((25 if entry spread == 0 else entry spread) + 10)
points. All signal indicators are shifted by one bar: ATR, EMA20/50/80/200,
SMA100 of ATR and daily VWAP at signal t use information through t-1 only. VWAP resets at 01:00,
uses typical price (H+L+C)/3 weighted by TICKVOL, and excludes 23:00-00:59.
L2 uses Close[t] deviation from shifted VWAP and a bullish/bearish reversal
body or an EMA20 break. L3 requires a complete contiguous 01:00-07:45 Asian
session. Signal and entry bars must be in the scenario window. Holding windows
with a non-900-second gap are skipped. Each scenario is independent, R is the
initial 2*ATR stop, and WR_pct uses strictly positive net PnL. The first pass
performs only full-file structural audit; the second pass loads IS bars only.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

PRICE_SCALE = 100
MAX_HOLD = 16
SL_ATR = 2.0
IS_FRACTION = 0.70
SCENARIOS = ("L1", "L2", "L3")
SCENARIO_NAMES = {
    "L1": "EMA_Undercut_Pullback",
    "L2": "Parabolic_VWAP_Exhaustion",
    "L3": "Asian_Range_Fakeout",
}


@dataclass(frozen=True)
class Bar:
    dt: datetime
    open: int
    high: int
    low: int
    close: int
    tickvol: float
    spread: float


@dataclass(frozen=True)
class Trade:
    scenario: str
    signal_idx: int
    entry_idx: int
    exit_idx: int
    direction: int
    entry: float
    exit: float
    gross_pt: float
    cost_pt: float
    net_pt: float
    risk_pt: float
    net_r: float
    reason: str


def parse_price(value: str) -> int:
    scaled = Decimal(value) * PRICE_SCALE
    if scaled != scaled.to_integral_value():
        raise ValueError(f"XAUUSD price has more than two decimals: {value}")
    return int(scaled)


def audit_file(path: str) -> dict:
    count = 0
    duplicates = 0
    non_increasing = 0
    ohlc_errors = 0
    negative_tickvol = 0
    negative_spread = 0
    non_900_deltas = 0
    seen = set()
    previous = None
    first = None
    last = None
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required = {"<DATE>", "<TIME>", "<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>", "<TICKVOL>", "<SPREAD>"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Input CSV does not contain required MT5 columns")
        for row in reader:
            dt = datetime.strptime(row["<DATE>"] + " " + row["<TIME>"], "%Y.%m.%d %H:%M:%S")
            if first is None:
                first = dt
            last = dt
            count += 1
            if dt in seen:
                duplicates += 1
            seen.add(dt)
            if previous is not None:
                if dt <= previous:
                    non_increasing += 1
                if (dt - previous).total_seconds() != 900:
                    non_900_deltas += 1
            previous = dt
            open_price, high, low, close = (float(row[key]) for key in ("<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>"))
            if high < low or high < max(open_price, close) or low > min(open_price, close):
                ohlc_errors += 1
            if float(row["<TICKVOL>"]) < 0:
                negative_tickvol += 1
            if float(row["<SPREAD>"]) < 0:
                negative_spread += 1
    if count == 0:
        raise ValueError("Input file is empty")
    return {
        "bars": count,
        "start": first.isoformat(),
        "end": last.isoformat(),
        "duplicate_timestamps": duplicates,
        "non_increasing_timestamps": non_increasing,
        "ohlc_errors": ohlc_errors,
        "negative_tickvol": negative_tickvol,
        "negative_spread": negative_spread,
        "non_900_deltas": non_900_deltas,
    }


def load_is_bars(path: str, is_count: int) -> tuple[list[Bar], datetime, datetime]:
    bars: list[Bar] = []
    last_is = None
    first_oos = None
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for index, row in enumerate(reader):
            dt = datetime.strptime(row["<DATE>"] + " " + row["<TIME>"], "%Y.%m.%d %H:%M:%S")
            if index == is_count:
                first_oos = dt
                break
            if index > is_count:
                raise AssertionError("IS loader passed the cutoff")
            tickvol = float(row["<TICKVOL>"])
            if tickvol < 0:
                raise ValueError("TICKVOL cannot be negative")
            bars.append(Bar(
                dt=dt,
                open=parse_price(row["<OPEN>"]),
                high=parse_price(row["<HIGH>"]),
                low=parse_price(row["<LOW>"]),
                close=parse_price(row["<CLOSE>"]),
                tickvol=tickvol,
                spread=float(row["<SPREAD>"]),
            ))
            last_is = dt
    if len(bars) != is_count or last_is is None or first_oos is None:
        raise ValueError("Could not establish the exact IS/OOS split")
    if any(bars[i].dt <= bars[i - 1].dt for i in range(1, len(bars))):
        raise ValueError("IS timestamps must be strictly increasing")
    return bars, last_is, first_oos


def true_range_and_atr(bars: list[Bar]) -> list[float]:
    n = len(bars)
    tr = [0.0] * n
    for i, bar in enumerate(bars):
        if i == 0:
            tr[i] = float(bar.high - bar.low)
            continue
        previous = bars[i - 1]
        tr[i] = float(max(
            bar.high - bar.low,
            abs(bar.high - previous.close),
            abs(bar.low - previous.close),
        ))
    atr = [math.nan] * n
    if n >= 14:
        atr[13] = sum(tr[:14]) / 14.0
        for i in range(14, n):
            atr[i] = (atr[i - 1] * 13.0 + tr[i]) / 14.0
    return atr


def ema_values(bars: list[Bar], period: int) -> list[float]:
    n = len(bars)
    values = [0.0] * n
    if n == 0:
        return values
    alpha = 2.0 / (period + 1.0)
    values[0] = float(bars[0].close)
    for i in range(1, n):
        values[i] = alpha * bars[i].close + (1.0 - alpha) * values[i - 1]
    for i in range(min(period - 1, n)):
        values[i] = math.nan
    return values


def sma100_atr(atr: list[float]) -> list[float]:
    n = len(atr)
    result = [math.nan] * n
    if n >= 113:
        window = sum(atr[13:113])
        result[112] = window / 100.0
        for i in range(113, n):
            window += atr[i] - atr[i - 100]
            result[i] = window / 100.0
    return result


def shift_series(values: list[float]) -> list[float]:
    return [math.nan] + values[:-1] if values else []


def in_vwap_window(dt: datetime) -> bool:
    minute = dt.hour * 60 + dt.minute
    return 60 <= minute <= 22 * 60 + 45


def daily_vwap(bars: list[Bar]) -> list[float]:
    values = [math.nan] * len(bars)
    current_date = None
    cumulative_volume = 0.0
    cumulative_price_volume = 0.0
    for i, bar in enumerate(bars):
        if bar.dt.date() != current_date:
            current_date = bar.dt.date()
            cumulative_volume = 0.0
            cumulative_price_volume = 0.0
        if not in_vwap_window(bar.dt):
            continue
        typical_price = (bar.high + bar.low + bar.close) / 3.0
        cumulative_volume += bar.tickvol
        cumulative_price_volume += typical_price * bar.tickvol
        if cumulative_volume > 0:
            values[i] = cumulative_price_volume / cumulative_volume
    return values


def calculate_indicators(bars: list[Bar]) -> tuple[list[float], dict, list[float], list[float]]:
    raw_atr = true_range_and_atr(bars)
    atr = shift_series(raw_atr)
    ema = {period: shift_series(ema_values(bars, period)) for period in (20, 50, 80, 200)}
    sma100 = shift_series(sma100_atr(raw_atr))
    vwap = shift_series(daily_vwap(bars))
    return atr, ema, sma100, vwap


def build_asian_ranges(bars: list[Bar]) -> dict:
    grouped: dict = {}
    for bar in bars:
        minute = bar.dt.hour * 60 + bar.dt.minute
        if 60 <= minute <= 7 * 60 + 45:
            grouped.setdefault(bar.dt.date(), []).append(bar)
    ranges = {}
    for date, day_bars in grouped.items():
        if len(day_bars) != 28:
            continue
        if any((day_bars[i + 1].dt - day_bars[i].dt).total_seconds() != 900 for i in range(27)):
            continue
        ranges[date] = (min(bar.low for bar in day_bars), max(bar.high for bar in day_bars))
    return ranges


def in_active_window(dt: datetime, scenario: str) -> bool:
    minute = dt.hour * 60 + dt.minute
    if scenario == "L3":
        return 8 * 60 <= minute <= 14 * 60 + 59
    return 8 * 60 <= minute <= 20 * 60 + 59


def holding_window_is_contiguous(bars: list[Bar], t: int, max_hold: int = MAX_HOLD) -> bool:
    end = t + max_hold
    if end >= len(bars):
        return False
    return all(
        (bars[i + 1].dt - bars[i].dt).total_seconds() == 900
        for i in range(t, end)
    )


def l1_direction(bars: list[Bar], t: int, ema: dict) -> int | None:
    ema20 = ema[20][t]
    ema80 = ema[80][t]
    ema200 = ema[200][t]
    if not all(math.isfinite(value) for value in (ema20, ema80, ema200)):
        return None
    bar = bars[t]
    if ema80 > ema200 and bar.low < ema20 and bar.close > ema20:
        return 1
    if ema80 < ema200 and bar.high > ema20 and bar.close < ema20:
        return -1
    return None


def l2_direction(bars: list[Bar], t: int, atr: list[float], vwap: list[float], ema20: list[float]) -> int | None:
    atr_value = atr[t]
    vwap_value = vwap[t]
    ema_value = ema20[t]
    if not all(math.isfinite(value) for value in (atr_value, vwap_value, ema_value)) or atr_value <= 0:
        return None
    bar = bars[t]
    body = abs(bar.close - bar.open)
    if bar.close < vwap_value - 2.5 * atr_value and bar.close > bar.open:
        if body >= 0.75 * atr_value or bar.close > ema_value:
            return 1
    if bar.close > vwap_value + 2.5 * atr_value and bar.close < bar.open:
        if body >= 0.75 * atr_value or bar.close < ema_value:
            return -1
    return None


def l3_direction(bars: list[Bar], t: int, asian_range: tuple | None) -> int | None:
    if t < 1 or asian_range is None:
        return None
    asia_low, asia_high = asian_range
    bar = bars[t]
    previous = bars[t - 1]
    if not asia_low < bar.close < asia_high:
        return None
    long_break = previous.low < asia_low or bar.low < asia_low
    short_break = previous.high > asia_high or bar.high > asia_high
    if long_break == short_break:
        return None
    return 1 if long_break else -1


def execute_trade(
    bars: list[Bar],
    atr: list[float],
    t: int,
    direction: int,
    scenario: str,
    target: float | None = None,
    max_hold: int = MAX_HOLD,
) -> Trade | None:
    entry_bar = bars[t + 1]
    entry = float(entry_bar.open)
    risk = SL_ATR * atr[t]
    if not math.isfinite(risk) or risk <= 0:
        return None
    stop = entry - direction * risk
    if target is not None and direction * (target - entry) <= 0:
        return None
    exit_idx = t + max_hold
    exit_price = float(bars[t + max_hold].close)
    reason = "TIME"
    for j in range(t + 1, t + max_hold + 1):
        if direction == 1:
            if bars[j].low <= stop:
                exit_idx = j
                exit_price = stop
                reason = "SL"
                break
            if target is not None and bars[j].high >= target:
                exit_idx = j
                exit_price = target
                reason = "TP"
                break
        else:
            if bars[j].high >= stop:
                exit_idx = j
                exit_price = stop
                reason = "SL"
                break
            if target is not None and bars[j].low <= target:
                exit_idx = j
                exit_price = target
                reason = "TP"
                break
    gross = direction * (exit_price - entry)
    effective_spread = 25.0 if entry_bar.spread == 0 else entry_bar.spread
    cost = effective_spread + 10.0
    net = gross - cost
    return Trade(
        scenario=scenario,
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


def backtest(
    scenario: str,
    bars: list[Bar],
    atr: list[float],
    ema: dict,
    sma100: list[float],
    vwap: list[float],
    asian_ranges: dict,
) -> list[Trade]:
    trades: list[Trade] = []
    t = 1
    while t < len(bars) - 1:
        bar = bars[t]
        entry_bar = bars[t + 1]
        if not in_active_window(bar.dt, scenario) or not in_active_window(entry_bar.dt, scenario):
            t += 1
            continue
        if not math.isfinite(atr[t]) or atr[t] <= 0 or not holding_window_is_contiguous(bars, t):
            t += 1
            continue
        target = None
        if scenario == "L1":
            direction = l1_direction(bars, t, ema)
        elif scenario == "L2":
            direction = l2_direction(bars, t, atr, vwap, ema[20])
            target = vwap[t] if direction is not None else None
        else:
            direction = l3_direction(bars, t, asian_ranges.get(bar.dt.date()))
        if direction is None:
            t += 1
            continue
        trade = execute_trade(bars, atr, t, direction, scenario, target)
        if trade is None:
            t += 1
            continue
        trades.append(trade)
        t = max(trade.exit_idx, t + MAX_HOLD)
    return trades


def max_drawdown(values: list[float]) -> float:
    equity = 0.0
    peak = 0.0
    maximum = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        maximum = max(maximum, peak - equity)
    return maximum


def profit_factor(values: list[float]) -> float:
    losses = -sum(value for value in values if value < 0)
    if losses == 0:
        return math.inf
    return sum(value for value in values if value > 0) / losses


def t_statistic(values: list[float]) -> float:
    if len(values) < 2:
        return math.nan
    deviation = statistics.stdev(values)
    if deviation == 0:
        return math.nan
    return statistics.mean(values) / (deviation / math.sqrt(len(values)))


def beta_continued_fraction(a: float, b: float, x: float) -> float:
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1.0e-300:
        d = 1.0e-300
    d = 1.0 / d
    h = d
    for m in range(1, 301):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1.0e-300:
            d = 1.0e-300
        c = 1.0 + aa / c
        if abs(c) < 1.0e-300:
            c = 1.0e-300
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1.0e-300:
            d = 1.0e-300
        c = 1.0 + aa / c
        if abs(c) < 1.0e-300:
            c = 1.0e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3.0e-14:
            break
    return h


def regularized_beta(a: float, b: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return front * beta_continued_fraction(a, b, x) / a
    return 1.0 - front * beta_continued_fraction(b, a, 1.0 - x) / b


def student_t_p_value(t_stat: float, degrees_freedom: int) -> float:
    if not math.isfinite(t_stat) or degrees_freedom <= 0:
        return math.nan
    if t_stat == 0:
        return 1.0
    x = degrees_freedom / (degrees_freedom + t_stat * t_stat)
    return regularized_beta(degrees_freedom / 2.0, 0.5, x)


def calculate_metrics(trades: list[Trade]) -> dict:
    n = len(trades)
    if n == 0:
        return {"N": 0}
    pt = [trade.net_pt for trade in trades]
    rr = [trade.net_r for trade in trades]
    total_pt = sum(pt)
    total_r = sum(rr)
    dd_pt = max_drawdown(pt)
    dd_r = max_drawdown(rr)
    t_pt = t_statistic(pt)
    t_r = t_statistic(rr)
    recovery = total_r / dd_r if dd_r > 0 else (math.inf if total_r > 0 else math.nan)
    return {
        "N": n,
        "WR_pct": 100.0 * sum(value > 0 for value in pt) / n,
        "WR_NonNegative_pct": 100.0 * sum(value >= 0 for value in pt) / n,
        "Mean_Net_Pt": statistics.mean(pt),
        "Mean_Net_R": statistics.mean(rr),
        "Total_Net_Pt": total_pt,
        "Total_Net_R": total_r,
        "PF_Pt": profit_factor(pt),
        "PF_R": profit_factor(rr),
        "MaxDD_Pt": dd_pt,
        "MaxDD_R": dd_r,
        "Recovery_R": recovery,
        "t_Pt": t_pt,
        "t_R": t_r,
        "p_Pt": student_t_p_value(t_pt, n - 1),
        "p_R": student_t_p_value(t_r, n - 1),
    }


def build_session_map(bars: list[Bar], atr: list[float]) -> list[dict]:
    rows = []
    for hour in range(24):
        hour_bars = [bar for bar in bars if bar.dt.hour == hour]
        atr_values = [atr[i] for i, bar in enumerate(bars) if bar.dt.hour == hour and math.isfinite(atr[i])]
        spreads = [bar.spread for bar in hour_bars]
        rows.append({
            "record_type": "session",
            "scenario": "G0",
            "segment": "hour",
            "label": f"{hour:02d}",
            "N": len(hour_bars),
            "ATR_N": len(atr_values),
            "Mean_ATR_Pt": statistics.mean(atr_values) if atr_values else math.nan,
            "Mean_Spread_Pt": statistics.mean(spreads) if spreads else math.nan,
            "Mean_ATR_USD": statistics.mean(atr_values) / PRICE_SCALE if atr_values else math.nan,
            "Mean_Spread_USD": statistics.mean(spreads) / PRICE_SCALE if spreads else math.nan,
        })
    return rows


def registry_rows(bars: list[Bar], atr: list[float], sma100: list[float], results: dict) -> list[dict]:
    rows = []
    for scenario in SCENARIOS:
        trades = results[scenario]
        groups = [("summary", "ALL", trades)]
        for label, direction in (("Long", 1), ("Short", -1)):
            groups.append(("side", label, [trade for trade in trades if trade.direction == direction]))
        low_vol = []
        high_vol = []
        unclassified = []
        for trade in trades:
            value = atr[trade.signal_idx]
            average = sma100[trade.signal_idx]
            if not math.isfinite(average):
                unclassified.append(trade)
            elif value < average:
                low_vol.append(trade)
            else:
                high_vol.append(trade)
        groups.extend((("volatility", "Low Vol", low_vol), ("volatility", "High Vol", high_vol)))
        if unclassified:
            groups.append(("volatility", "Unclassified", unclassified))
        labels = sorted({str(bars[trade.signal_idx].dt.year) for trade in trades})
        for label in labels:
            groups.append(("year", label, [trade for trade in trades if str(bars[trade.signal_idx].dt.year) == label]))
        for segment, label, subset in groups:
            row = {"record_type": "strategy", "scenario": scenario, "segment": segment, "label": label}
            row.update(calculate_metrics(subset))
            rows.append(row)
    return rows


def csv_value(value):
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        return repr(value)
    return value


def write_registry(path: str, rows: list[dict]) -> None:
    fieldnames = [
        "record_type", "scenario", "segment", "label", "N", "ATR_N",
        "WR_pct", "WR_NonNegative_pct", "Mean_Net_Pt", "Mean_Net_R",
        "Total_Net_Pt", "Total_Net_R", "PF_Pt", "PF_R", "MaxDD_Pt", "MaxDD_R",
        "Recovery_R", "t_Pt", "t_R", "p_Pt", "p_R", "Mean_ATR_Pt",
        "Mean_Spread_Pt", "Mean_ATR_USD", "Mean_Spread_USD",
    ]
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_value(row.get(key, "")) for key in fieldnames})


def print_metric_row(label: str, values: dict) -> None:
    if values.get("N", 0) == 0:
        print(f"{label:28s} N=0")
        return
    print(
        f"{label:28s} N={values['N']:4d} WR={values['WR_pct']:6.2f}% "
        f"MeanPt={values['Mean_Net_Pt']:9.2f} MeanR={values['Mean_Net_R']:8.4f} "
        f"TotalPt={values['Total_Net_Pt']:10.1f} TotalR={values['Total_Net_R']:8.2f} "
        f"PFpt={values['PF_Pt']:6.3f} PFR={values['PF_R']:6.3f} "
        f"DD_R={values['MaxDD_R']:6.2f} Rec={values['Recovery_R']:6.2f} "
        f"tPt={values['t_Pt']:6.2f} tR={values['t_R']:6.2f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="IS-only XAUUSD M15 v4 research")
    parser.add_argument("--input", required=True, help="XAUUSD M15 CSV")
    parser.add_argument("--output", default="research/hypothesis_registry_xau_v4.csv")
    args = parser.parse_args()
    audit = audit_file(args.input)
    is_count = int(audit["bars"] * IS_FRACTION)
    bars, last_is, first_oos = load_is_bars(args.input, is_count)
    atr, ema, sma100, vwap = calculate_indicators(bars)
    asian_ranges = build_asian_ranges(bars)
    results = {
        scenario: backtest(scenario, bars, atr, ema, sma100, vwap, asian_ranges)
        for scenario in SCENARIOS
    }
    session_rows = build_session_map(bars, atr)
    rows = session_rows + registry_rows(bars, atr, sma100, results)
    write_registry(args.output, rows)
    split = {
        "total_bars": audit["bars"],
        "IS_bars": is_count,
        "OOS_bars": audit["bars"] - is_count,
        "last_IS_bar": last_is.isoformat(),
        "first_OOS_bar_metadata_only": first_oos.isoformat(),
        "file_start": audit["start"],
        "file_end": audit["end"],
        "structural_audit": {key: value for key, value in audit.items() if key not in ("bars", "start", "end")},
    }
    print("SPLIT_AND_AUDIT", json.dumps(split, ensure_ascii=False))
    print("ASIAN_RANGE_DAYS", len(asian_ranges))
    print("SESSION_MAP_IS_ONLY")
    for row in session_rows:
        print(
            f"{row['label']} N={row['N']:5d} ATR_N={row['ATR_N']:5d} "
            f"ATR_pt={row['Mean_ATR_Pt']:.4f} Spread_pt={row['Mean_Spread_Pt']:.4f} "
            f"ATR_USD={row['Mean_ATR_USD']:.4f} Spread_USD={row['Mean_Spread_USD']:.4f}"
        )
    for scenario in SCENARIOS:
        print("SCENARIO", scenario, SCENARIO_NAMES[scenario])
        for row in rows:
            if row["record_type"] == "strategy" and row["scenario"] == scenario:
                print_metric_row(f"{row['segment']}:{row['label']}", row)
    print("REGISTRY", args.output)


if __name__ == "__main__":
    main()
