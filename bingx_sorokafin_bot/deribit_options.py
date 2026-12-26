from __future__ import annotations

import json
import logging
import math
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence


DERIBIT_BOOK_SUMMARY_URL = "https://www.deribit.com/api/v2/public/get_book_summary_by_currency"
DEFAULT_CACHE_TTL_SECONDS = 900
OPTION_NAME_RE = re.compile(
    r"^(?P<currency>BTC|ETH)[-_](?P<date>\d{1,2}[A-Z]{3}\d{2,4})[-_](?P<strike>\d+(?:\.\d+)?)[-_](?P<type>[CP])$",
    re.IGNORECASE,
)


class DeribitDataError(RuntimeError):
    pass


@dataclass(frozen=True)
class DeribitOptionLevels:
    currency: str
    expiration_timestamp: int
    call_wall: float
    put_wall: float
    max_pain: float
    call_oi: float
    put_oi: float
    oi_bias: str
    underlying_price: float | None = None


@dataclass(frozen=True)
class DeribitHybridSignal:
    direction: str
    entry: float
    stop: float
    target: float
    trigger: str


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _timestamp_seconds(value: Any) -> float | None:
    result = _number(value)
    if result is None:
        return None
    if result > 1e12:
        result /= 1000.0
    return result


def _now_seconds(value: Any = None) -> float:
    if value is None:
        return time.time()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.timestamp()
    result = _timestamp_seconds(value)
    if result is None:
        raise DeribitDataError("invalid current time")
    return result


def _option_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in {"c", "call", "calls"}:
        return "C"
    if text in {"p", "put", "puts"}:
        return "P"
    return ""


def _expiration_from_name(value: str) -> int | None:
    for fmt in ("%d%b%y", "%d%b%Y"):
        try:
            parsed = datetime.strptime(value.upper(), fmt).replace(hour=8, tzinfo=timezone.utc)
            return int(parsed.timestamp())
        except ValueError:
            continue
    return None


def parse_instrument_name(instrument_name: str) -> tuple[str, float, str, int | None] | None:
    match = OPTION_NAME_RE.match(instrument_name.strip())
    if match is None:
        return None
    expiration = _expiration_from_name(match.group("date"))
    strike = _number(match.group("strike"))
    option_type = _option_type(match.group("type"))
    if strike is None or strike <= 0 or not option_type or expiration is None:
        return None
    return match.group("currency").upper(), strike, option_type, expiration


def calculate_oi_bias(call_oi: float, put_oi: float) -> str:
    if call_oi <= 0 and put_oi <= 0:
        return "NO_DATA"
    if call_oi > put_oi * 1.15:
        return "CALL_OI_GT_PUT"
    if put_oi > call_oi * 1.15:
        return "PUT_OI_GT_CALL"
    return "OI_BALANCED"


def calculate_max_pain(call_oi: Mapping[float, float], put_oi: Mapping[float, float]) -> float:
    strikes = sorted(set(call_oi) | set(put_oi))
    if not strikes:
        raise DeribitDataError("no option strikes")

    def pain(strike: float) -> float:
        calls = sum(max(strike - key, 0.0) * oi for key, oi in call_oi.items())
        puts = sum(max(key - strike, 0.0) * oi for key, oi in put_oi.items())
        return calls + puts

    return min(strikes, key=lambda strike: (pain(strike), strike))


def parse_book_summaries(data: Mapping[str, Any], currency: str, now: Any = None) -> DeribitOptionLevels:
    currency = currency.upper()
    if currency not in {"BTC", "ETH"}:
        raise DeribitDataError("Deribit currency must be BTC or ETH")
    if not isinstance(data, Mapping) or data.get("error"):
        raise DeribitDataError("Deribit returned an error response")
    result = data.get("result")
    if not isinstance(result, list):
        raise DeribitDataError("Deribit response has no result list")
    current = _now_seconds(now)
    expirations: dict[int, list[Mapping[str, Any]]] = {}
    underlying_price: float | None = None
    for item in result:
        if not isinstance(item, Mapping):
            continue
        if item.get("kind") not in {None, "option"}:
            continue
        name = str(item.get("instrument_name") or "")
        parsed_name = parse_instrument_name(name)
        base_currency = str(item.get("base_currency") or (parsed_name[0] if parsed_name else "")).upper()
        if base_currency != currency:
            continue
        expiration = _timestamp_seconds(item.get("expiration_timestamp"))
        strike = _number(item.get("strike"))
        option_type = _option_type(item.get("option_type") or item.get("type"))
        if parsed_name is not None:
            if strike is None:
                strike = parsed_name[1]
            if not option_type:
                option_type = parsed_name[2]
            if expiration is None:
                expiration = float(parsed_name[3])
        if expiration is None or expiration <= current or strike is None or strike <= 0 or option_type not in {"C", "P"}:
            continue
        open_interest = _number(item.get("open_interest"))
        if open_interest is None or open_interest <= 0:
            continue
        price = _number(item.get("underlying_price") or item.get("index_price"))
        if underlying_price is None and price is not None and price > 0:
            underlying_price = price
        expirations.setdefault(int(expiration), []).append(item)
    if not expirations:
        raise DeribitDataError("no active Deribit option contracts")
    selected_expiration = min(expirations)
    call_oi: dict[float, float] = {}
    put_oi: dict[float, float] = {}
    for item in expirations[selected_expiration]:
        name = str(item.get("instrument_name") or "")
        parsed_name = parse_instrument_name(name)
        strike = _number(item.get("strike"))
        option_type = _option_type(item.get("option_type") or item.get("type"))
        if parsed_name is not None:
            strike = strike if strike is not None else parsed_name[1]
            option_type = option_type or parsed_name[2]
        open_interest = _number(item.get("open_interest"))
        if strike is None or strike <= 0 or open_interest is None or open_interest <= 0 or option_type not in {"C", "P"}:
            continue
        target = call_oi if option_type == "C" else put_oi
        target[strike] = target.get(strike, 0.0) + open_interest
    if not call_oi or not put_oi:
        raise DeribitDataError("incomplete Deribit call/put open interest")
    call_wall = max(call_oi, key=lambda strike: (call_oi[strike], -strike))
    put_wall = max(put_oi, key=lambda strike: (put_oi[strike], -strike))
    total_call = sum(call_oi.values())
    total_put = sum(put_oi.values())
    return DeribitOptionLevels(
        currency=currency,
        expiration_timestamp=selected_expiration,
        call_wall=call_wall,
        put_wall=put_wall,
        max_pain=calculate_max_pain(call_oi, put_oi),
        call_oi=total_call,
        put_oi=total_put,
        oi_bias=calculate_oi_bias(total_call, total_put),
        underlying_price=underlying_price,
    )


class DeribitOptionsFetcher:
    def __init__(
        self,
        cache_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
        timeout: float = 10.0,
        fetcher: Callable[[str, float], Mapping[str, Any]] | None = None,
        clock: Callable[[], float] = time.time,
    ):
        if cache_ttl_seconds < 1 or timeout <= 0:
            raise ValueError("invalid Deribit cache or timeout")
        self.cache_ttl_seconds = cache_ttl_seconds
        self.timeout = timeout
        self.fetcher = fetcher or self._fetch_json
        self.clock = clock
        self._cache: dict[str, tuple[float, DeribitOptionLevels]] = {}

    @staticmethod
    def _fetch_json(url: str, timeout: float) -> Mapping[str, Any]:
        request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "bingx-sorokafin-research/1.0"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if status >= 400:
                raise DeribitDataError(f"Deribit HTTP {status}")
            return json.loads(response.read().decode("utf-8"))

    def get_levels(self, currency: str, now: Any = None, force_refresh: bool = False) -> DeribitOptionLevels | None:
        currency = currency.upper()
        if currency not in {"BTC", "ETH"}:
            raise ValueError("Deribit currency must be BTC or ETH")
        current = _now_seconds(now if now is not None else self.clock())
        cached = self._cache.get(currency)
        if not force_refresh and cached is not None and current - cached[0] < self.cache_ttl_seconds and cached[1].expiration_timestamp > current:
            return cached[1]
        url = f"{DERIBIT_BOOK_SUMMARY_URL}?currency={currency}&kind=option"
        try:
            levels = parse_book_summaries(self.fetcher(url, self.timeout), currency, current)
        except Exception as exc:
            logging.warning("Deribit %s unavailable (%s); option levels withheld", currency, type(exc).__name__)
            return None
        self._cache[currency] = (current, levels)
        return levels


def _color(bar: Mapping[str, Any]) -> int:
    close = float(bar["close"])
    open_ = float(bar["open"])
    if close > open_:
        return 1
    if close < open_:
        return -1
    return 0


def _body_range(bar: Mapping[str, Any]) -> tuple[float, float]:
    return min(float(bar["open"]), float(bar["close"])), max(float(bar["open"]), float(bar["close"]))


def _engulfing(current: Mapping[str, Any], previous: Mapping[str, Any], direction: str) -> bool:
    previous_low, previous_high = _body_range(previous)
    current_low, current_high = _body_range(current)
    if direction == "SHORT":
        return _color(previous) > 0 and _color(current) < 0 and current_high >= previous_high and current_low <= previous_low
    return _color(previous) < 0 and _color(current) > 0 and current_low <= previous_low and current_high >= previous_high


def liquidity_sweep_at_wall(bars: Sequence[Mapping[str, Any]], wall: float, direction: str, atr: float, fractal_bars: int = 5, impulse_min_atr: float = 1.0) -> bool:
    if len(bars) < fractal_bars + 2 or atr <= 0 or fractal_bars < 1 or impulse_min_atr <= 0 or direction not in {"LONG", "SHORT"}:
        return False
    impulse = bars[-2]
    confirmation = bars[-1]
    if float(impulse["high"]) - float(impulse["low"]) < impulse_min_atr * atr:
        return False
    previous = bars[-(fractal_bars + 2) : -2]
    if direction == "SHORT":
        return (
            _color(impulse) > 0
            and float(impulse["high"]) > wall
            and float(impulse["high"]) > max(float(bar["high"]) for bar in previous)
            and float(confirmation["close"]) < wall
        )
    return (
        _color(impulse) < 0
        and float(impulse["low"]) < wall
        and float(impulse["low"]) < min(float(bar["low"]) for bar in previous)
        and float(confirmation["close"]) > wall
    )


def cube_break_at_wall(bars: Sequence[Mapping[str, Any]], wall: float, direction: str) -> bool:
    if len(bars) < 3 or direction not in {"LONG", "SHORT"}:
        return False
    impulse = bars[-2]
    previous = bars[-3]
    confirmation = bars[-1]
    if direction == "SHORT":
        return (
            _engulfing(impulse, previous, direction)
            and float(impulse["high"]) >= wall
            and _color(confirmation) < 0
            and float(confirmation["low"]) < float(impulse["low"])
            and float(confirmation["close"]) < float(impulse["low"])
        )
    return (
        _engulfing(impulse, previous, direction)
        and float(impulse["low"]) <= wall
        and _color(confirmation) > 0
        and float(confirmation["high"]) > float(impulse["high"])
        and float(confirmation["close"]) > float(impulse["high"])
    )


def calculate_hybrid_signal(
    bars: Sequence[Mapping[str, Any]],
    levels: DeribitOptionLevels,
    atr: float,
    min_reward_r: float = 1.5,
    stop_buffer_atr: float = 0.5,
    fractal_bars: int = 5,
    impulse_min_atr: float = 1.0,
) -> DeribitHybridSignal | None:
    if len(bars) < 3 or levels is None or atr <= 0 or min_reward_r <= 0 or stop_buffer_atr < 0 or levels.call_wall <= 0 or levels.put_wall <= 0 or levels.max_pain <= 0:
        return None
    candidates: list[DeribitHybridSignal] = []
    confirmation = bars[-1]
    impulse = bars[-2]
    entry = float(confirmation["close"])
    for direction, wall in (("SHORT", levels.call_wall), ("LONG", levels.put_wall)):
        trigger = ""
        if liquidity_sweep_at_wall(bars, wall, direction, atr, fractal_bars, impulse_min_atr):
            trigger = "LIQUIDITY_SWEEP"
        elif cube_break_at_wall(bars, wall, direction):
            trigger = "CUBE_BREAK"
        if not trigger:
            continue
        stop = float(impulse["high"]) + stop_buffer_atr * atr if direction == "SHORT" else float(impulse["low"]) - stop_buffer_atr * atr
        risk = abs(entry - stop)
        if risk <= 0:
            continue
        if direction == "SHORT" and levels.max_pain >= entry:
            continue
        if direction == "LONG" and levels.max_pain <= entry:
            continue
        reward_r = (entry - levels.max_pain) / risk if direction == "SHORT" else (levels.max_pain - entry) / risk
        if reward_r < min_reward_r:
            continue
        candidates.append(DeribitHybridSignal(direction, entry, stop, levels.max_pain, trigger))
    if len(candidates) != 1:
        return None
    return candidates[0]


def deribit_filter_allowed(levels: DeribitOptionLevels | None, direction: str, price: float, atr: float, wall_atr: float = 0.5) -> bool:
    if levels is None or atr <= 0 or wall_atr < 0 or price <= 0 or levels.call_wall <= 0 or levels.put_wall <= 0 or direction not in {"LONG", "SHORT"}:
        return False
    if direction == "LONG":
        return levels.call_wall - price >= wall_atr * atr
    return price - levels.put_wall >= wall_atr * atr
