"""IS-only EURUSD M15 Volume Profile v3 research.

Prices are integer points. Profiles use an absolute 5-point bin grid, allocate
candle tick volume proportionally to bin overlap, and define POC as the bin
midpoint rounded down to a whole point. Value area starts at POC and repeatedly
adds the adjacent bin with larger volume (ties go lower) until at least 70% of
daily volume is included. The previous available trading day supplies the
profile. The rejection distance to POC is signed in the trade direction so the
target is ahead; ambiguous two-sided rejection bars are skipped. ATR uses the
first 14 TR values at index 13; ADX uses the same Wilder
initialization and starts at index 26; EMA20 is recursive from the first close;
SMA100 is the trailing mean of ATR14. Each scenario is independent, R is the
initial 2*ATR stop, and WR_pct uses strictly positive net PnL. Signal and entry
bars must be inside 08:00-18:59; holding windows with a non-900-second gap are
skipped. The input reader stops at the IS cutoff and never processes Holdout.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

CUTOFF = datetime(2025, 7, 1, 0, 0, 0)
EXPECTED_IS_BARS = 62999
PRICE_SCALE = 100000
BIN_SIZE_PT = 5
MAX_HOLD = 12
SL_ATR = 2.0
SCENARIOS = ("VA_Rejection", "VA_Breakout")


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
class Profile:
    source_date: str
    target_date: str
    bar_count: int
    day_low: int
    day_high: int
    bin_origin: int
    bin_volumes: tuple[float, ...]
    poc_bin: int
    poc: float
    val: float
    vah: float
    total_volume: float
    allocated_volume: float
    value_volume: float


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
    return int(round(float(value) * PRICE_SCALE))


def load_is_bars(path: str) -> list[Bar]:
    bars: list[Bar] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required = {"<DATE>", "<TIME>", "<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>", "<TICKVOL>", "<SPREAD>"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Input CSV does not contain the required MT5 columns")
        for row in reader:
            dt = datetime.strptime(row["<DATE>"] + " " + row["<TIME>"], "%Y.%m.%d %H:%M:%S")
            if dt >= CUTOFF:
                break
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
    if len(bars) != EXPECTED_IS_BARS:
        raise ValueError(f"Expected {EXPECTED_IS_BARS} IS bars, got {len(bars)}; input file or cutoff is wrong")
    if any(bars[i].dt <= bars[i - 1].dt for i in range(1, len(bars))):
        raise ValueError("IS timestamps must be strictly increasing")
    return bars


def calculate_indicators(bars: list[Bar]) -> tuple[list[float], list[float], list[float], list[float]]:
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
    atr = [math.nan] * n
    smooth_tr = [math.nan] * n
    smooth_plus = [math.nan] * n
    smooth_minus = [math.nan] * n
    if n >= 14:
        atr[13] = sum(tr[:14]) / 14.0
        smooth_tr[13] = atr[13]
        smooth_plus[13] = sum(plus_dm[:14]) / 14.0
        smooth_minus[13] = sum(minus_dm[:14]) / 14.0
        for i in range(14, n):
            atr[i] = (atr[i - 1] * 13.0 + tr[i]) / 14.0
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
    adx = [math.nan] * n
    if n >= 27:
        adx[26] = sum(dx[13:27]) / 14.0
        for i in range(27, n):
            adx[i] = (adx[i - 1] * 13.0 + dx[i]) / 14.0
    ema = [0.0] * n
    alpha = 2.0 / 21.0
    ema[0] = float(bars[0].close)
    for i in range(1, n):
        ema[i] = alpha * bars[i].close + (1.0 - alpha) * ema[i - 1]
    sma100 = [math.nan] * n
    if n >= 113:
        window = sum(atr[13:113])
        sma100[112] = window / 100.0
        for i in range(113, n):
            window += atr[i] - atr[i - 100]
            sma100[i] = window / 100.0
    return atr, adx, ema, sma100


def in_profile_window(dt: datetime) -> bool:
    minute = dt.hour * 60 + dt.minute
    return 60 <= minute <= 22 * 60 + 45


def in_trading_window(dt: datetime) -> bool:
    minute = dt.hour * 60 + dt.minute
    return 8 * 60 <= minute <= 18 * 60 + 59


def build_profile(bars: list[Bar], source_date, target_date: str) -> Profile | None:
    day_bars = [bar for bar in bars if bar.dt.date() == source_date and in_profile_window(bar.dt)]
    if not day_bars:
        return None
    total_volume = sum(bar.tickvol for bar in day_bars)
    if total_volume <= 0:
        return None
    day_low = min(bar.low for bar in day_bars)
    day_high = max(bar.high for bar in day_bars)
    origin = (day_low // BIN_SIZE_PT) * BIN_SIZE_PT
    bin_count = (day_high - origin) // BIN_SIZE_PT + 1
    volumes = [0.0] * bin_count
    for bar in day_bars:
        if bar.high == bar.low:
            index = (bar.low - origin) // BIN_SIZE_PT
            if 0 <= index < bin_count:
                volumes[index] += bar.tickvol
            continue
        first = (bar.low - origin) // BIN_SIZE_PT
        last = (bar.high - origin) // BIN_SIZE_PT
        for index in range(first, last + 1):
            lower = origin + index * BIN_SIZE_PT
            upper = lower + BIN_SIZE_PT
            overlap = min(bar.high, upper) - max(bar.low, lower)
            if overlap > 0:
                volumes[index] += bar.tickvol * overlap / float(bar.high - bar.low)
    allocated_volume = sum(volumes)
    if not math.isclose(allocated_volume, total_volume, rel_tol=1.0e-9, abs_tol=1.0e-6):
        raise AssertionError("Volume allocation did not conserve tick volume")
    poc_bin = 0
    for index in range(1, bin_count):
        if volumes[index] > volumes[poc_bin]:
            poc_bin = index
    left = poc_bin
    right = poc_bin
    value_volume = volumes[poc_bin]
    target_volume = 0.70 * total_volume
    while value_volume < target_volume:
        left_volume = volumes[left - 1] if left > 0 else -1.0
        right_volume = volumes[right + 1] if right + 1 < bin_count else -1.0
        if left_volume < 0 and right_volume < 0:
            break
        if left_volume >= right_volume:
            left -= 1
            value_volume += volumes[left]
        else:
            right += 1
            value_volume += volumes[right]
    poc = float(origin + poc_bin * BIN_SIZE_PT + BIN_SIZE_PT // 2)
    val = float(origin + left * BIN_SIZE_PT)
    vah = float(origin + (right + 1) * BIN_SIZE_PT)
    return Profile(
        source_date=source_date.isoformat(),
        target_date=target_date,
        bar_count=len(day_bars),
        day_low=day_low,
        day_high=day_high,
        bin_origin=origin,
        bin_volumes=tuple(volumes),
        poc_bin=poc_bin,
        poc=poc,
        val=val,
        vah=vah,
        total_volume=total_volume,
        allocated_volume=allocated_volume,
        value_volume=value_volume,
    )


def build_profiles(bars: list[Bar]) -> tuple[dict, dict, list]:
    grouped: dict = {}
    for bar in bars:
        if in_profile_window(bar.dt):
            grouped.setdefault(bar.dt.date(), []).append(bar)
    raw_profiles = {}
    for source_date, day_bars in grouped.items():
        profile = build_profile(day_bars, source_date, "")
        if profile is not None:
            raw_profiles[source_date] = profile
    dates = sorted(raw_profiles)
    profiles = {}
    prior_profiles = {}
    for i, source_date in enumerate(dates):
        target_date = dates[i + 1].isoformat() if i + 1 < len(dates) else ""
        profiles[source_date] = replace(raw_profiles[source_date], target_date=target_date)
        if i > 0:
            prior_profiles[source_date] = replace(raw_profiles[dates[i - 1]], target_date=source_date.isoformat())
    return profiles, prior_profiles, dates


def holding_window_is_contiguous(bars: list[Bar], t: int) -> bool:
    end = t + MAX_HOLD
    if end >= len(bars):
        return False
    return all(
        (bars[i + 1].dt - bars[i].dt).total_seconds() == 900
        for i in range(t, end)
    )


def rejection_direction(bars: list[Bar], t: int, profile: Profile) -> int | None:
    if t < 1:
        return None
    bar = bars[t]
    previous = bars[t - 1]
    if not profile.val < bar.close < profile.vah:
        return None
    long_break = previous.low < profile.val or bar.low < profile.val
    short_break = previous.high > profile.vah or bar.high > profile.vah
    if long_break == short_break:
        return None
    return 1 if long_break else -1


def breakout_direction(bars: list[Bar], t: int, profile: Profile, adx: float, ema: float) -> int | None:
    if t < 1 or not math.isfinite(adx) or adx < 20:
        return None
    bar = bars[t]
    previous = bars[t - 1]
    if bar.close > profile.vah and previous.close <= profile.vah and bar.close > ema:
        return 1
    if bar.close < profile.val and previous.close >= profile.val and bar.close < ema:
        return -1
    return None


def execute_trade(
    bars: list[Bar],
    atr: list[float],
    t: int,
    direction: int,
    scenario: str,
    profile: Profile,
) -> Trade | None:
    entry_bar = bars[t + 1]
    entry = float(entry_bar.open)
    risk = SL_ATR * atr[t]
    if not math.isfinite(risk) or risk <= 0:
        return None
    stop = entry - direction * risk
    target = profile.poc if scenario == "VA_Rejection" else None
    if target is not None and direction * (target - entry) < 0.75 * atr[t]:
        return None
    exit_idx = t + MAX_HOLD
    exit_price = float(bars[t + MAX_HOLD].close)
    reason = "TIME"
    for j in range(t + 1, t + MAX_HOLD + 1):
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
    cost = max(entry_bar.spread, 3.0) + 2.0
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
    adx: list[float],
    ema: list[float],
    prior_profiles: dict,
) -> list[Trade]:
    trades: list[Trade] = []
    t = 1
    while t < len(bars) - 1:
        bar = bars[t]
        entry_bar = bars[t + 1]
        if not in_trading_window(bar.dt) or not in_trading_window(entry_bar.dt):
            t += 1
            continue
        profile = prior_profiles.get(bar.dt.date())
        if profile is None or not math.isfinite(atr[t]) or atr[t] <= 0 or not math.isfinite(adx[t]):
            t += 1
            continue
        if not holding_window_is_contiguous(bars, t):
            t += 1
            continue
        if scenario == "VA_Rejection":
            if adx[t] >= 22:
                t += 1
                continue
            direction = rejection_direction(bars, t, profile)
        else:
            direction = breakout_direction(bars, t, profile, adx[t], ema[t])
        if direction is None:
            t += 1
            continue
        trade = execute_trade(bars, atr, t, direction, scenario, profile)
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


def year_label(dt: datetime) -> str:
    if dt.year == 2025 and dt.month <= 6:
        return "2025-H1"
    return str(dt.year)


def registry_rows(bars: list[Bar], atr: list[float], sma100: list[float], results: dict) -> list[dict]:
    rows = []
    for scenario in SCENARIOS:
        trades = results[scenario]
        groups = [("summary", "ALL", trades)]
        for label, direction in (("Long", 1), ("Short", -1)):
            groups.append(("side", label, [trade for trade in trades if trade.direction == direction]))
        groups.append(("volatility", "Low Vol", [
            trade for trade in trades if math.isfinite(sma100[trade.signal_idx]) and atr[trade.signal_idx] < sma100[trade.signal_idx]
        ]))
        groups.append(("volatility", "High Vol", [
            trade for trade in trades if math.isfinite(sma100[trade.signal_idx]) and atr[trade.signal_idx] >= sma100[trade.signal_idx]
        ]))
        labels = sorted({year_label(bars[trade.signal_idx].dt) for trade in trades})
        for label in labels:
            groups.append(("year", label, [trade for trade in trades if year_label(bars[trade.signal_idx].dt) == label]))
        for segment, label, subset in groups:
            row = {"scenario": scenario, "segment": segment, "label": label}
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
        "scenario", "segment", "label", "N", "WR_pct", "WR_NonNegative_pct",
        "Mean_Net_Pt", "Mean_Net_R", "Total_Net_Pt", "Total_Net_R",
        "PF_Pt", "PF_R", "MaxDD_Pt", "MaxDD_R", "Recovery_R",
        "t_Pt", "t_R", "p_Pt", "p_R",
    ]
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_value(row.get(key, "")) for key in fieldnames})


def control_examples(profiles: dict, dates: list) -> list[dict]:
    eligible = list(range(len(dates) - 1))
    if len(eligible) < 3:
        raise ValueError("Not enough IS profile days for control examples")
    selected = sorted(random.Random(20250701).sample(eligible, 3))
    examples = []
    for index in selected:
        source_date = dates[index]
        profile = profiles[source_date]
        examples.append({
            "source_day": profile.source_date,
            "used_for_day": profile.target_date,
            "bars": profile.bar_count,
            "day_low": profile.day_low / PRICE_SCALE,
            "day_high": profile.day_high / PRICE_SCALE,
            "bin_origin": profile.bin_origin / PRICE_SCALE,
            "bin_count": len(profile.bin_volumes),
            "total_tickvol": profile.total_volume,
            "allocated_tickvol": profile.allocated_volume,
            "poc_bin": profile.poc_bin,
            "poc": profile.poc / PRICE_SCALE,
            "val": profile.val / PRICE_SCALE,
            "vah": profile.vah / PRICE_SCALE,
            "poc_bin_volume": profile.bin_volumes[profile.poc_bin],
            "value_volume": profile.value_volume,
            "value_volume_pct": 100.0 * profile.value_volume / profile.total_volume,
        })
    return examples


def print_metric_row(label: str, values: dict) -> None:
    if values.get("N", 0) == 0:
        print(f"{label:20s} N=0")
        return
    print(
        f"{label:20s} N={values['N']:4d} WR={values['WR_pct']:6.2f}% "
        f"MeanPt={values['Mean_Net_Pt']:9.2f} MeanR={values['Mean_Net_R']:8.4f} "
        f"TotalPt={values['Total_Net_Pt']:10.1f} TotalR={values['Total_Net_R']:8.2f} "
        f"PFpt={values['PF_Pt']:6.3f} PFR={values['PF_R']:6.3f} "
        f"DD_R={values['MaxDD_R']:6.2f} Rec={values['Recovery_R']:6.2f} "
        f"tPt={values['t_Pt']:6.2f} tR={values['t_R']:6.2f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="IS-only structural Volume Profile v3 research")
    parser.add_argument("--input", required=True, help="MT5 M15 CSV; reading stops at the IS cutoff")
    parser.add_argument("--output", default="research/hypothesis_registry_v3.csv")
    args = parser.parse_args()
    bars = load_is_bars(args.input)
    atr, adx, ema, sma100 = calculate_indicators(bars)
    profiles, prior_profiles, dates = build_profiles(bars)
    results = {
        scenario: backtest(scenario, bars, atr, adx, ema, prior_profiles)
        for scenario in SCENARIOS
    }
    rows = registry_rows(bars, atr, sma100, results)
    write_registry(args.output, rows)
    print("IS_BARS", len(bars))
    print("PROFILE_DAYS", len(profiles))
    print("CONTROL_EXAMPLES", json.dumps(control_examples(profiles, dates), ensure_ascii=False))
    for scenario in SCENARIOS:
        print("SCENARIO", scenario)
        scenario_rows = [row for row in rows if row["scenario"] == scenario]
        for row in scenario_rows:
            print_metric_row(f"{row['segment']}:{row['label']}", row)
    print("REGISTRY", args.output)


if __name__ == "__main__":
    main()
