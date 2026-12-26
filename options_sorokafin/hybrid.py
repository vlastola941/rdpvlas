from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence


CSV_FIELDS = [
    "updated",
    "symbol",
    "cme_code",
    "call_wall",
    "put_wall",
    "max_pain",
    "call_oi",
    "put_oi",
    "bias",
    "source",
]
ALLOWED_BIASES = {"CALL_OI_GT_PUT", "PUT_OI_GT_CALL", "OI_BALANCED"}
ALLOWED_SOURCE_PREFIXES = ("CME_PUBLIC", "CME_LIVE", "YAHOO_ETF")


class DataValidationError(ValueError):
    pass


@dataclass(frozen=True)
class OptionMap:
    symbol: str
    updated: datetime
    call_wall: float
    put_wall: float
    max_pain: float | None
    call_oi: int
    put_oi: int
    bias: str
    source: str


@dataclass(frozen=True)
class Bar:
    open: float
    high: float
    low: float
    close: float
    tick_volume: float = 1.0
    atr: float | None = None


@dataclass(frozen=True)
class Signal:
    direction: int
    entry: float
    stop: float
    target: float
    trigger: str
    atr: float


@dataclass(frozen=True)
class TradeResult:
    direction: int
    entry: float
    stop: float
    target: float
    exit_price: float
    r_multiple: float
    trigger: str


def canonical_symbol(symbol: str) -> str:
    value = symbol.upper()
    if "EURUSD" in value:
        return "EURUSD"
    if "GBPUSD" in value:
        return "GBPUSD"
    if "USDCAD" in value:
        return "USDCAD"
    if "XAUUSD" in value or "GOLD" in value or "GC" in value:
        return "XAUUSD"
    return value


def finite_float(text: str, field: str) -> float:
    if text is None or not text.strip():
        raise DataValidationError(f"missing {field}")
    try:
        value = float(text)
    except (TypeError, ValueError) as exc:
        raise DataValidationError(f"invalid {field}") from exc
    if not math.isfinite(value):
        raise DataValidationError(f"non-finite {field}")
    return value


def nonnegative_int(text: str, field: str) -> int:
    if text is None or not text.isdigit():
        raise DataValidationError(f"invalid {field}")
    return int(text)


def parse_timestamp(text: str) -> datetime:
    if text is None or len(text) != 19:
        raise DataValidationError("invalid updated timestamp")
    try:
        value = datetime.strptime(text, "%Y.%m.%d %H:%M:%S")
    except (TypeError, ValueError) as exc:
        raise DataValidationError("invalid updated timestamp") from exc
    return value.replace(tzinfo=timezone.utc)


def source_allowed(source: str) -> bool:
    if "ERROR" in source or "NO_DATA" in source:
        return False
    return any(source.startswith(prefix) for prefix in ALLOWED_SOURCE_PREFIXES)


def parse_option_map(
    text: str,
    symbol: str,
    now: datetime,
    max_data_age_minutes: int = 90,
    server_utc_offset_hours: int = 0,
) -> OptionMap:
    if max_data_age_minutes < 1:
        raise DataValidationError("max_data_age_minutes must be positive")
    if server_utc_offset_hours < -12 or server_utc_offset_hours > 14:
        raise DataValidationError("invalid server UTC offset")
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_utc = (now - timedelta(hours=server_utc_offset_hours)).astimezone(timezone.utc)
    try:
        rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    except csv.Error as exc:
        raise DataValidationError("invalid CSV") from exc
    if not rows:
        raise DataValidationError("empty CSV")
    if any(field not in rows[0] for field in CSV_FIELDS) or None in rows[0]:
        raise DataValidationError("CSV schema must contain exactly 10 fields")
    target = canonical_symbol(symbol)
    matches = [row for row in rows if canonical_symbol(row.get("symbol", "")) == target]
    if len(matches) != 1:
        raise DataValidationError("expected exactly one row for symbol")
    row = matches[0]
    if None in row or any(field not in row for field in CSV_FIELDS):
        raise DataValidationError("invalid CSV row")
    source = row["source"]
    bias = row["bias"]
    if not source_allowed(source) or bias not in ALLOWED_BIASES or bias == "NO_DATA":
        raise DataValidationError("rejected source or bias")
    call_wall = finite_float(row["call_wall"], "call_wall")
    put_wall = finite_float(row["put_wall"], "put_wall")
    max_pain = None if not row["max_pain"].strip() else finite_float(row["max_pain"], "max_pain")
    call_oi = nonnegative_int(row["call_oi"], "call_oi")
    put_oi = nonnegative_int(row["put_oi"], "put_oi")
    if call_wall <= 0 or put_wall <= 0 or (max_pain is not None and max_pain <= 0):
        raise DataValidationError("invalid option levels")
    if call_oi == 0 and put_oi == 0:
        raise DataValidationError("empty open interest")
    updated = parse_timestamp(row["updated"])
    age_seconds = (now_utc - updated).total_seconds()
    if age_seconds > max_data_age_minutes * 60 or updated > now_utc + timedelta(seconds=300):
        raise DataValidationError("stale or future option map")
    return OptionMap(
        symbol=target,
        updated=updated,
        call_wall=call_wall,
        put_wall=put_wall,
        max_pain=max_pain,
        call_oi=call_oi,
        put_oi=put_oi,
        bias=bias,
        source=source,
    )


def parse_option_map_file(
    path: str | Path,
    symbol: str,
    now: datetime,
    max_data_age_minutes: int = 90,
    server_utc_offset_hours: int = 0,
) -> OptionMap:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise DataValidationError("option map file is unavailable") from exc
    return parse_option_map(text, symbol, now, max_data_age_minutes, server_utc_offset_hours)


def determine_poi(price: float, atr: float, option: OptionMap, wall_zone_atr: float = 0.75) -> int:
    if price <= 0 or atr <= 0 or wall_zone_atr <= 0:
        return 0
    zone = atr * wall_zone_atr
    short_zone = price >= option.call_wall - zone
    long_zone = price <= option.put_wall + zone
    if short_zone == long_zone:
        return 0
    return -1 if short_zone else 1


def reward_to_stop(entry: float, stop: float, target: float, direction: int) -> float:
    risk = abs(entry - stop)
    if risk <= 0 or direction not in {-1, 1}:
        return 0.0
    return direction * (target - entry) / risk


def valid_levels(entry: float, stop: float, target: float, direction: int) -> bool:
    if min(entry, stop, target) <= 0:
        return False
    if direction > 0:
        return stop < entry < target
    if direction < 0:
        return target < entry < stop
    return False


def choose_target(
    entry: float,
    stop: float,
    direction: int,
    option: OptionMap,
    atr: float,
    target_r: float = 1.75,
    min_reward_to_stop: float = 1.5,
    max_pain_buffer_atr: float = 0.15,
) -> float | None:
    risk = abs(entry - stop)
    if risk <= 0 or atr <= 0 or direction not in {-1, 1}:
        return None
    buffer = max_pain_buffer_atr * atr
    natural: float | None = None
    if option.max_pain is not None:
        if direction < 0 and option.max_pain < entry:
            natural = option.max_pain + buffer
        elif direction > 0 and option.max_pain > entry:
            natural = option.max_pain - buffer
    if natural is None:
        opposite = option.put_wall if direction < 0 else option.call_wall
        if direction < 0 and opposite < entry:
            natural = opposite + buffer
        elif direction > 0 and opposite > entry:
            natural = opposite - buffer
    if natural is not None:
        if reward_to_stop(entry, stop, natural, direction) < min_reward_to_stop:
            return None
        target = natural
    else:
        target = entry + direction * target_r * risk
    return target if valid_levels(entry, stop, target, direction) else None


def oi_bias_allowed(direction: int, bias: str, required: bool = False) -> bool:
    if not required:
        return True
    if direction < 0:
        return bias == "CALL_OI_GT_PUT"
    return bias == "PUT_OI_GT_CALL"


def candle_color(bar: Bar) -> int:
    if bar.close > bar.open:
        return 1
    if bar.close < bar.open:
        return -1
    return 0


def body_low(bar: Bar) -> float:
    return min(bar.open, bar.close)


def body_high(bar: Bar) -> float:
    return max(bar.open, bar.close)


def bearish_engulfing(current: Bar, previous: Bar) -> bool:
    return (
        candle_color(previous) > 0
        and candle_color(current) < 0
        and body_high(current) >= body_high(previous)
        and body_low(current) <= body_low(previous)
    )


def bullish_engulfing(current: Bar, previous: Bar) -> bool:
    return (
        candle_color(previous) < 0
        and candle_color(current) > 0
        and body_low(current) <= body_low(previous)
        and body_high(current) >= body_high(previous)
    )


def liquidity_sweep(
    bars: Sequence[Bar],
    wall: float,
    direction: int,
    atr: float,
    fractal_bars: int = 5,
    impulse_min_atr: float = 1.0,
) -> bool:
    if len(bars) < fractal_bars + 3 or atr <= 0 or fractal_bars < 1:
        return False
    impulse = bars[2]
    confirmation = bars[1]
    if impulse.high - impulse.low < impulse_min_atr * atr:
        return False
    if direction < 0:
        if candle_color(impulse) <= 0 or impulse.high <= wall or confirmation.close >= wall:
            return False
        fractal_high = max(bar.high for bar in bars[3 : 3 + fractal_bars])
        return impulse.high > fractal_high
    if direction > 0:
        if candle_color(impulse) >= 0 or impulse.low >= wall or confirmation.close <= wall:
            return False
        fractal_low = min(bar.low for bar in bars[3 : 3 + fractal_bars])
        return impulse.low < fractal_low
    return False


def cube_break(bars: Sequence[Bar], wall: float, direction: int) -> bool:
    if len(bars) < 4:
        return False
    impulse = bars[2]
    confirmation = bars[1]
    previous = bars[3]
    if direction < 0:
        return (
            bearish_engulfing(impulse, previous)
            and impulse.high >= wall
            and candle_color(confirmation) < 0
            and confirmation.low < impulse.low
            and confirmation.close < impulse.low
        )
    if direction > 0:
        return (
            bullish_engulfing(impulse, previous)
            and impulse.low <= wall
            and candle_color(confirmation) > 0
            and confirmation.high > impulse.high
            and confirmation.close > impulse.high
        )
    return False


def gamma_squeeze(
    bars: Sequence[Bar],
    wall: float,
    direction: int,
    atr: float,
    range_atr: float = 2.0,
    volume_ratio: float = 2.0,
    lookback: int = 20,
) -> bool:
    if len(bars) < 4 or atr <= 0 or range_atr <= 0:
        return False
    impulse = bars[2]
    broken = impulse.high > wall if direction < 0 else impulse.low < wall
    if not broken or impulse.high - impulse.low <= range_atr * atr:
        return False
    if volume_ratio <= 0:
        return True
    previous = bars[3 : 3 + lookback]
    if len(previous) < lookback or sum(bar.tick_volume for bar in previous) <= 0:
        return True
    average_volume = sum(bar.tick_volume for bar in previous) / lookback
    return impulse.tick_volume > average_volume * volume_ratio


def evaluate_signal(
    bars: Sequence[Bar],
    option: OptionMap,
    price: float,
    atr: float,
    entry_price: float | None = None,
    require_oi_bias: bool = False,
    wall_zone_atr: float = 0.75,
    min_reward_to_stop: float = 1.5,
    target_r: float = 1.75,
    stop_buffer_atr: float = 0.5,
    max_pain_buffer_atr: float = 0.15,
    enable_liquidity: bool = True,
    enable_cube: bool = True,
    fractal_bars: int = 5,
    impulse_min_atr: float = 1.0,
    gamma_range_atr: float = 2.0,
    gamma_volume_ratio: float = 2.0,
    gamma_lookback: int = 20,
) -> Signal | None:
    direction = determine_poi(price, atr, option, wall_zone_atr)
    if direction == 0 or not oi_bias_allowed(direction, option.bias, require_oi_bias):
        return None
    wall = option.call_wall if direction < 0 else option.put_wall
    if gamma_squeeze(bars, wall, direction, atr, gamma_range_atr, gamma_volume_ratio, gamma_lookback):
        return None
    trigger = ""
    if enable_liquidity and liquidity_sweep(bars, wall, direction, atr, fractal_bars, impulse_min_atr):
        trigger = "LIQUIDITY_SWEEP"
    elif enable_cube and cube_break(bars, wall, direction):
        trigger = "CUBE_BREAK"
    if not trigger:
        return None
    entry = price if entry_price is None else entry_price
    impulse = bars[2]
    stop = impulse.low - stop_buffer_atr * atr if direction > 0 else impulse.high + stop_buffer_atr * atr
    target = choose_target(
        entry,
        stop,
        direction,
        option,
        atr,
        target_r=target_r,
        min_reward_to_stop=min_reward_to_stop,
        max_pain_buffer_atr=max_pain_buffer_atr,
    )
    if target is None:
        return None
    return Signal(direction, entry, stop, target, trigger, atr)


def compute_atr(bars: Sequence[Bar], index: int, period: int = 14) -> float | None:
    if period < 1 or index < period:
        return None
    start = index - period + 1
    ranges = []
    for current in range(start, index + 1):
        bar = bars[current]
        previous_close = bars[current - 1].close
        ranges.append(max(bar.high - bar.low, abs(bar.high - previous_close), abs(bar.low - previous_close)))
    value = sum(ranges) / period
    return value if value > 0 and math.isfinite(value) else None


def simulate_trade(bars: Sequence[Bar], entry_index: int, signal: Signal) -> TradeResult:
    risk = abs(signal.entry - signal.stop)
    exit_price = bars[-1].close
    for bar in bars[entry_index:]:
        if signal.direction > 0:
            stopped = bar.low <= signal.stop
            targeted = bar.high >= signal.target
        else:
            stopped = bar.high >= signal.stop
            targeted = bar.low <= signal.target
        if stopped:
            exit_price = signal.stop
            break
        if targeted:
            exit_price = signal.target
            break
    r_multiple = signal.direction * (exit_price - signal.entry) / risk if risk > 0 else 0.0
    return TradeResult(
        signal.direction,
        signal.entry,
        signal.stop,
        signal.target,
        exit_price,
        r_multiple,
        signal.trigger,
    )


def metrics(results: Sequence[TradeResult]) -> dict[str, float | int]:
    if not results:
        return {"signals": 0, "wins": 0, "win_rate": 0.0, "profit_factor": 0.0, "average_r": 0.0, "max_drawdown_r": 0.0}
    wins = [result.r_multiple for result in results if result.r_multiple > 0]
    losses = [-result.r_multiple for result in results if result.r_multiple < 0]
    gross_win = sum(wins)
    gross_loss = sum(losses)
    profit_factor = gross_win / gross_loss if gross_loss > 0 else (math.inf if gross_win > 0 else 0.0)
    equity = 0.0
    peak = 0.0
    max_drawdown = 0.0
    for result in results:
        equity += result.r_multiple
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    return {
        "signals": len(results),
        "wins": len(wins),
        "win_rate": len(wins) / len(results),
        "profit_factor": profit_factor,
        "average_r": sum(result.r_multiple for result in results) / len(results),
        "max_drawdown_r": max_drawdown,
    }


def backtest_rule(
    bars: Sequence[Bar],
    option: OptionMap,
    trigger: str = "both",
    atr_period: int = 14,
    **signal_kwargs: Any,
) -> dict[str, float | int]:
    if trigger not in {"both", "LIQUIDITY_SWEEP", "CUBE_BREAK"}:
        raise ValueError("unknown trigger")
    if len(bars) < atr_period + 3:
        return metrics([])
    results: list[TradeResult] = []
    for index in range(atr_period, len(bars) - 1):
        atr = bars[index].atr or compute_atr(bars, index, atr_period)
        if atr is None:
            continue
        next_bar = bars[index + 1]
        placeholder = Bar(next_bar.open, next_bar.open, next_bar.open, next_bar.open, 0.0)
        history = [placeholder] + list(reversed(bars[: index + 1]))
        signal = evaluate_signal(
            history,
            option,
            price=next_bar.open,
            entry_price=next_bar.open,
            atr=atr,
            enable_liquidity=trigger in {"both", "LIQUIDITY_SWEEP"},
            enable_cube=trigger in {"both", "CUBE_BREAK"},
            **signal_kwargs,
        )
        if signal is not None:
            results.append(simulate_trade(bars, index + 1, signal))
    return metrics(results)


def compare_triggers(bars: Sequence[Bar], option: OptionMap, **signal_kwargs: Any) -> dict[str, dict[str, float | int]]:
    return {trigger: backtest_rule(bars, option, trigger=trigger, **signal_kwargs) for trigger in ("LIQUIDITY_SWEEP", "CUBE_BREAK", "both")}
