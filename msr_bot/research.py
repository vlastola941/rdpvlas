from __future__ import annotations

import argparse
import bisect
import json
import math
import pickle
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .config import RESEARCH_RISK_BY_PAIR
from .live import MSNRBot

START = pd.Timestamp("2026-09-26T00:00:00Z")
END = pd.Timestamp("2026-12-25T00:00:00Z")
COIN_SYMBOLS = {coin: f"{coin}/USDT:USDT" for coin in ("BTC", "ETH", "SOL", "BNB", "ADA", "DOGE", "LINK", "HYPE", "AVAX")}
PARAMETER_SETS = {
    "base": {"max_entry_drift_atr": 1.3, "volume_mult": 1.15},
    "strict": {"max_entry_drift_atr": 1.0, "volume_mult": 1.30},
}
MAKER_FEE_BPS = 2.0
TAKER_FEE_BPS = 5.0
SLIPPAGE_BPS = 3.0
SPREAD_BPS = 1.0
INITIAL_EQUITY = 10_000.0
MAX_NOTIONAL_USDT = 100_000.0
SIGNAL_VERSION = 3


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str
    contract_size: float = 1.0
    min_quantity: float = 0.001
    quantity_step: float = 0.001
    price_step: float = 0.01


@dataclass
class MarketData:
    symbol: str
    m15: pd.DataFrame
    h1: pd.DataFrame
    h4: pd.DataFrame
    funding: pd.DataFrame
    spec: InstrumentSpec


@dataclass
class OpenPosition:
    position_id: int
    signal: dict
    side: str
    entry: float
    stop: float
    target: float
    quantity: float
    original_quantity: float
    remaining_quantity: float
    entry_index: int
    entry_time: pd.Timestamp
    risk0: float
    entry_unit_cost: float
    partial_done: bool = False
    be_done: bool = False
    funding_accrued: float = 0.0
    funding_index: int = 0
    entry_fee_unit: float = 0.0
    entry_slippage_unit: float = 0.0
    entry_spread_unit: float = 0.0


@dataclass
class PendingOrder:
    signal: dict
    quantity: float
    created_index: int
    entry_mode: str
    entry_price: float


def safe_symbol(symbol: str) -> str:
    return symbol.replace("/", "_").replace(":", "_")


def read_csv_frame(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    frame = pd.read_csv(path)
    if frame.empty:
        return frame
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
    for column in ("open", "high", "low", "close", "volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame.dropna(subset=["open", "high", "low", "close"])


def resample_closed(frame: pd.DataFrame, minutes: int) -> pd.DataFrame:
    if minutes == 15:
        return frame.copy()
    if frame.empty:
        return frame.copy()
    groups = frame.index.floor(f"{minutes}min")
    counts = frame.groupby(groups).size()
    result = frame.groupby(groups).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    return result[counts == minutes // 15]


def default_spec(symbol: str) -> InstrumentSpec:
    return InstrumentSpec(symbol=symbol)


def load_specs(cache_dir: Path) -> dict[str, InstrumentSpec]:
    path = cache_dir / "specs.json"
    if not path.exists():
        return {symbol: default_spec(symbol) for symbol in COIN_SYMBOLS.values()}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {
        symbol: InstrumentSpec(
            symbol=symbol,
            contract_size=float(item.get("contract_size", 1.0)),
            min_quantity=float(item.get("min_quantity", 0.001)),
            quantity_step=float(item.get("quantity_step", 0.001)),
            price_step=float(item.get("price_step", 0.01)),
        )
        for symbol, item in raw.items()
    }


def load_market_data(symbol: str, cache_dir: str | Path) -> MarketData:
    root = Path(cache_dir)
    m15 = read_csv_frame(root / f"{safe_symbol(symbol)}_15m.csv")
    m15 = m15[(m15.index >= START) & (m15.index + pd.Timedelta(minutes=15) <= END)].sort_index()
    funding_path = root / f"{safe_symbol(symbol)}_funding.csv"
    if funding_path.exists():
        funding = pd.read_csv(funding_path)
        funding["timestamp"] = pd.to_datetime(funding["timestamp"], utc=True)
        funding = funding.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
        funding["rate"] = pd.to_numeric(funding["rate"], errors="coerce")
        funding = funding[["rate"]].dropna()
        funding = funding[(funding.index >= START) & (funding.index <= END)].sort_index()
    else:
        funding = pd.DataFrame(columns=["rate"], index=pd.DatetimeIndex([], tz="UTC"))
    specs = load_specs(root)
    return MarketData(
        symbol=symbol,
        m15=m15,
        h1=resample_closed(m15, 60),
        h4=resample_closed(m15, 240),
        funding=funding,
        spec=specs.get(symbol, default_spec(symbol)),
    )


class ClosedFrameProvider:
    def __init__(self, data: MarketData):
        self.frames = {"15m": data.m15, "1h": data.h1, "4h": data.h4}
        self.deltas = {"15m": pd.Timedelta(minutes=15), "1h": pd.Timedelta(hours=1), "4h": pd.Timedelta(hours=4)}
        self.ends = {key: (value.index + self.deltas[key]).tolist() for key, value in self.frames.items()}

    def at(self, interval: str, when: pd.Timestamp, limit: int) -> pd.DataFrame:
        position = bisect.bisect_right(self.ends[interval], when)
        frame = self.frames[interval]
        return frame.iloc[max(0, position - limit):position].copy()


def calculate_adx(frame: pd.DataFrame, period: int = 14) -> float | None:
    if len(frame) < period + 2:
        return None
    high = frame["high"].to_numpy(dtype=float)
    low = frame["low"].to_numpy(dtype=float)
    close = frame["close"].to_numpy(dtype=float)
    n = len(close)
    true_range = np.zeros(n)
    plus_dm = np.zeros(n)
    minus_dm = np.zeros(n)
    for i in range(1, n):
        true_range[i] = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
        up = high[i] - high[i - 1]
        down = low[i - 1] - low[i]
        plus_dm[i] = up if up > down and up > 0 else 0.0
        minus_dm[i] = down if down > up and down > 0 else 0.0
    tr_sum = np.zeros(n)
    plus_sum = np.zeros(n)
    minus_sum = np.zeros(n)
    tr_sum[period] = true_range[1:period + 1].sum()
    plus_sum[period] = plus_dm[1:period + 1].sum()
    minus_sum[period] = minus_dm[1:period + 1].sum()
    for i in range(period + 1, n):
        tr_sum[i] = tr_sum[i - 1] - tr_sum[i - 1] / period + true_range[i]
        plus_sum[i] = plus_sum[i - 1] - plus_sum[i - 1] / period + plus_dm[i]
        minus_sum[i] = minus_sum[i - 1] - minus_sum[i - 1] / period + minus_dm[i]
    dx = []
    for i in range(period, n):
        pdi = plus_sum[i] / tr_sum[i] * 100 if tr_sum[i] > 0 else 0.0
        mdi = minus_sum[i] / tr_sum[i] * 100 if tr_sum[i] > 0 else 0.0
        dx.append(abs(pdi - mdi) / (pdi + mdi) * 100 if pdi + mdi > 0 else 0.0)
    if not dx:
        return None
    value = dx[0]
    for item in dx[1:]:
        value = (value * (period - 1) + item) / period
    return float(value)


def funding_rate_at(data: MarketData, when: pd.Timestamp) -> float:
    if data.funding.empty:
        return 0.0
    position = bisect.bisect_right(data.funding.index.tolist(), when) - 1
    return float(data.funding["rate"].iloc[position]) if position >= 0 else 0.0


def funding_allows(rate: float, side: str) -> bool:
    if side == "BUY" and rate > 0.0005:
        return False
    if side == "SELL" and rate < -0.0005:
        return False
    return True


def generate_signals(data: MarketData, params: dict, cache_dir: str | Path | None = None, refresh: bool = False):
    cache_path = None
    if cache_dir is not None:
        variant = "-".join(f"{key}-{value}" for key, value in sorted(params.items()))
        cache_path = Path(cache_dir) / f"{safe_symbol(data.symbol)}_signals_v{SIGNAL_VERSION}_{variant}.pkl"
        if cache_path.exists() and not refresh:
            with cache_path.open("rb") as handle:
                return pickle.load(handle)
    bot = MSNRBot(exchange=object(), binance_exchange=object(), initialize=False)
    bot._closed_bars_only = True
    bot.symbols = [data.symbol]
    for key, value in params.items():
        setattr(bot, key, value)
    provider = ClosedFrameProvider(data)
    current: dict[str, pd.DataFrame] = {}
    current_time = [START]
    bot.get_data = lambda symbol, interval, limit=220: current[interval].tail(limit).copy()
    bot._get_adx_h4 = lambda symbol: (calculate_adx(current["4h"]), "BingX closed H4")
    bot._check_funding = lambda symbol, side: funding_allows(funding_rate_at(data, current_time[0]), side)
    signals = []
    current_day = None
    next_allowed = START
    for index, timestamp in enumerate(data.m15.index):
        day = timestamp.date()
        if day != current_day:
            current_day = day
            bot.traded_zones_today = set()
            bot.checked_trades = {}
            bot.sl_streak = 0
        when = timestamp + pd.Timedelta(minutes=15)
        if when < next_allowed:
            continue
        current_time[0] = when
        current = {interval: provider.at(interval, when, limit) for interval, limit in (("15m", 220), ("1h", 120), ("4h", 220))}
        signal = bot._msnr_signal(data.symbol)
        if signal:
            signal = dict(signal)
            signal["decision_index"] = index
            signal["decision_time"] = when
            signal["entry_mode"] = "market" if signal.get("mode") == "market" else "limit"
            signals.append(signal)
            next_allowed = when + pd.Timedelta(minutes=30)
    result = (signals, dict(bot.reject_stats))
    if cache_path is not None:
        with cache_path.open("wb") as handle:
            pickle.dump(result, handle)
    return result


def apply_slippage(raw_price: float, side: str, entering: bool, bps: float = SLIPPAGE_BPS) -> float:
    is_buy = side == "BUY" if entering else side == "SELL"
    return raw_price * (1 + bps / 10000) if is_buy else raw_price * (1 - bps / 10000)


def round_down(value: float, step: float) -> float:
    return math.floor((value + 1e-12) / step) * step


def round_nearest(value: float, step: float) -> float:
    return round(value / step) * step


def summarize_records(records: list[dict], curve: list[tuple[pd.Timestamp, float]], initial_equity: float = INITIAL_EQUITY) -> dict:
    grouped: dict[int, list[dict]] = {}
    for record in records:
        grouped.setdefault(record["position_id"], []).append(record)
    round_trips = []
    for items in grouped.values():
        pnl = sum(item["pnl"] for item in items)
        round_trips.append({"pnl": pnl, "exit_time": max(item["exit_time"] for item in items)})
    round_trips.sort(key=lambda item: item["exit_time"])
    pnls = np.array([item["pnl"] for item in round_trips], dtype=float)
    gross_profit = float(pnls[pnls > 0].sum())
    gross_loss = float(-pnls[pnls < 0].sum())
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    values = np.array([initial_equity] + [value for _, value in curve], dtype=float)
    peaks = np.maximum.accumulate(values)
    drawdowns = (peaks - values) / peaks if len(peaks) else np.array([])
    return {
        "trades": len(records),
        "round_trips": len(round_trips),
        "win_rate_pct": float((pnls > 0).mean() * 100) if len(pnls) else 0.0,
        "profit_factor": float(profit_factor),
        "max_drawdown_pct": float(drawdowns.max() * 100) if len(drawdowns) else 0.0,
        "net_pnl_usdt": float(pnls.sum()),
        "fees_usdt": float(sum(item["fees"] for item in records)),
        "slippage_usdt": float(sum(item["slippage"] for item in records)),
        "spread_usdt": float(sum(item["spread"] for item in records)),
        "funding_usdt": float(sum(item["funding_cost"] for item in records)),
        "costs_usdt": float(sum(item["fees"] + item["slippage"] + item["spread"] + item["funding_cost"] for item in records)),
    }


class CoinBacktest:
    def __init__(self, data: MarketData, signals: list[dict], params: dict, start: int, end: int):
        self.data = data
        prior_times = [signal["decision_time"] for signal in signals if int(signal["decision_index"]) < start]
        self.signals = {int(signal["decision_index"]): signal for signal in signals if start <= int(signal["decision_index"]) < end - 1}
        self.params = params
        self.start = start
        self.end = end
        self.equity = INITIAL_EQUITY
        self.active: OpenPosition | None = None
        self.pending: PendingOrder | None = None
        self.records: list[dict] = []
        self.curve: list[tuple[pd.Timestamp, float]] = []
        self.position_counter = 0
        self.used_zones: set[str] = set()
        self.last_signal_time = max(prior_times) if prior_times else None
        self.sl_streak = 0
        self.current_day = data.m15.index[start].date()
        self.day_start_equity = self.equity

    def _new_day(self, timestamp: pd.Timestamp):
        day = timestamp.date()
        if day == self.current_day:
            return
        self.current_day = day
        self.used_zones = set()
        self.sl_streak = 0
        self.day_start_equity = self.equity

    def _funding_times(self) -> list[pd.Timestamp]:
        return self.data.funding.index.tolist()

    def _accrue_funding(self, timestamp: pd.Timestamp):
        position = self.active
        if position is None or self.data.funding.empty:
            return
        times = self._funding_times()
        while position.funding_index < len(times) and times[position.funding_index] <= timestamp:
            event_time = times[position.funding_index]
            if event_time > position.entry_time:
                rate = float(self.data.funding["rate"].iloc[position.funding_index])
                notional = position.remaining_quantity * position.entry * self.data.spec.contract_size
                sign = 1 if position.side == "BUY" else -1
                position.funding_accrued += sign * notional * rate
            position.funding_index += 1

    def _quantity(self, signal: dict) -> float | None:
        entry = float(signal["price"])
        stop = float(signal["sl_price"])
        if entry <= 0 or stop <= 0 or entry == stop:
            return None
        risk_pct = RESEARCH_RISK_BY_PAIR.get(signal["symbol"].split(":")[0], 0.25)
        risk_usdt = self.equity * risk_pct / 100.0
        distance = abs(entry - stop) / entry
        notional = min(risk_usdt / distance, MAX_NOTIONAL_USDT)
        spec = self.data.spec
        quantity = round_down(notional / entry, spec.quantity_step)
        return quantity if quantity >= spec.min_quantity else None

    def _open_active(self, pending: PendingOrder, raw_entry: float, index: int, fee_bps: float):
        signal = pending.signal
        side = signal["side"]
        spec = self.data.spec
        raw_entry = round_nearest(raw_entry, spec.price_step)
        stop = round_nearest(float(signal["sl_price"]), spec.price_step)
        target = round_nearest(float(signal["tp_price"]), spec.price_step)
        if side == "BUY" and not stop < raw_entry < target:
            return
        if side == "SELL" and not target < raw_entry < stop:
            return
        quantity = pending.quantity
        quantity = round_down(quantity, spec.quantity_step)
        if quantity < spec.min_quantity:
            return
        self.position_counter += 1
        risk0 = abs(raw_entry - stop)
        if risk0 <= 0:
            return
        position = OpenPosition(
            position_id=self.position_counter,
            signal=signal,
            side=side,
            entry=raw_entry,
            stop=stop,
            target=target,
            quantity=quantity,
            original_quantity=quantity,
            remaining_quantity=quantity,
            entry_index=index,
            entry_time=self.data.m15.index[index],
            risk0=risk0,
            entry_unit_cost=0.0,
            funding_index=bisect.bisect_right(self._funding_times(), self.data.m15.index[index]),
        )
        fee_unit, slippage_unit, spread_unit = self._entry_cost_components(position, fee_bps)
        position.entry_fee_unit = fee_unit
        position.entry_slippage_unit = slippage_unit
        position.entry_spread_unit = spread_unit
        position.entry_unit_cost = fee_unit + slippage_unit + spread_unit
        self.active = position
        self.used_zones.add(str(signal.get("zkey", "")))

    def _entry_cost_components(self, position: OpenPosition, fee_bps: float) -> tuple[float, float, float]:
        spec = self.data.spec
        notional = position.entry * position.quantity * spec.contract_size
        adjusted = apply_slippage(position.entry, position.side, entering=True)
        fee = notional * fee_bps / 10000
        slippage = abs(adjusted - position.entry) * position.quantity * spec.contract_size
        spread = notional * SPREAD_BPS / 10000
        quantity = position.quantity
        return fee / quantity, slippage / quantity, spread / quantity

    def _exit_cost(self, raw_exit: float, quantity: float, side: str) -> tuple[float, float]:
        spec = self.data.spec
        adjusted = apply_slippage(raw_exit, side, entering=False)
        notional = raw_exit * quantity * spec.contract_size
        fee = notional * TAKER_FEE_BPS / 10000
        slippage = abs(adjusted - raw_exit) * quantity * spec.contract_size
        spread = notional * SPREAD_BPS / 10000
        return fee + slippage + spread, adjusted

    def _close(self, raw_exit: float, quantity: float, reason: str, index: int):
        position = self.active
        if position is None or quantity <= 0:
            return
        closed = min(quantity, position.remaining_quantity)
        if closed <= 0:
            return
        before = position.remaining_quantity
        sign = 1 if position.side == "BUY" else -1
        spec = self.data.spec
        raw_exit = round_nearest(raw_exit, spec.price_step)
        gross = sign * (raw_exit - position.entry) * closed * spec.contract_size
        adjusted_exit = apply_slippage(raw_exit, position.side, entering=False)
        exit_notional = raw_exit * closed * spec.contract_size
        exit_fee = exit_notional * TAKER_FEE_BPS / 10000
        exit_slippage = abs(adjusted_exit - raw_exit) * closed * spec.contract_size
        exit_spread = exit_notional * SPREAD_BPS / 10000
        exit_cost = exit_fee + exit_slippage + exit_spread
        funding_share = position.funding_accrued * (closed / before) if before > 0 else 0.0
        position.funding_accrued -= funding_share
        entry_cost = position.entry_unit_cost * closed
        pnl = gross - entry_cost - exit_cost - funding_share
        self.equity += pnl
        fees = exit_fee + position.entry_fee_unit * closed
        self.records.append({
            "position_id": position.position_id,
            "symbol": position.signal["symbol"],
            "side": position.side,
            "entry_time": position.entry_time,
            "exit_time": self.data.m15.index[index],
            "entry": position.entry,
            "exit": raw_exit,
            "adjusted_exit": adjusted_exit,
            "quantity": closed,
            "reason": reason,
            "pnl": pnl,
            "gross_pnl": gross,
            "fees": fees,
            "slippage": exit_slippage + position.entry_slippage_unit * closed,
            "spread": exit_spread + position.entry_spread_unit * closed,
            "funding_cost": funding_share,
            "result_r": sign * (raw_exit - position.entry) / position.risk0 if position.risk0 > 0 else 0.0,
        })
        position.remaining_quantity -= closed
        if position.remaining_quantity <= 1e-12:
            self.active = None
            if reason.startswith("SL") or reason == "BE_SL":
                self.sl_streak += 1
            elif reason in {"TP", "TP2"}:
                self.sl_streak = 0

    def _update_trail(self, index: int):
        position = self.active
        if position is None or not position.partial_done or index <= self.start:
            return
        previous = self.data.m15.iloc[index - 1]
        atr_frame = self.data.m15.iloc[max(0, index - 15):index]
        if len(atr_frame) < 15:
            return
        previous_close = float(previous["close"])
        pc = atr_frame["close"].shift(1)
        tr = pd.concat([atr_frame["high"] - atr_frame["low"], (atr_frame["high"] - pc).abs(), (atr_frame["low"] - pc).abs()], axis=1).max(axis=1)
        atr = float(tr.rolling(14).mean().iloc[-1])
        if not np.isfinite(atr) or atr <= 0:
            return
        entry = position.entry
        if position.side == "BUY":
            candidate = max(position.stop, previous_close - atr, entry * (1 + self.params.get("be_offset_pct", 0.0007)))
            if candidate > position.stop and candidate < previous_close:
                position.stop = round_nearest(candidate, self.data.spec.price_step)
        else:
            candidate = min(position.stop, previous_close + atr, entry * (1 - self.params.get("be_offset_pct", 0.0007)))
            if candidate < position.stop and candidate > previous_close:
                position.stop = round_nearest(candidate, self.data.spec.price_step)

    def _process_active(self, index: int):
        position = self.active
        if position is None:
            return
        self._update_trail(index)
        row = self.data.m15.iloc[index]
        low = float(row["low"])
        high = float(row["high"])
        close = float(row["close"])
        side = position.side
        sign = 1 if side == "BUY" else -1
        entry = position.entry
        stop = position.stop
        target = position.target
        risk = position.risk0
        if not position.partial_done:
            tp1 = round_nearest(entry + sign * 1.5 * risk, self.data.spec.price_step)
            if side == "BUY":
                stop_hit = low <= stop
                tp1_hit = high >= tp1
                target_hit = high >= target
            else:
                stop_hit = high >= stop
                tp1_hit = low <= tp1
                target_hit = low <= target
            if stop_hit:
                self._close(stop, position.remaining_quantity, "SL", index)
                return
            if tp1_hit:
                partial_quantity = round_down(position.original_quantity * 0.5, self.data.spec.quantity_step)
                if partial_quantity <= 0 or position.original_quantity - partial_quantity < self.data.spec.min_quantity:
                    self._close(tp1, position.remaining_quantity, "TP", index)
                    return
                self._close(tp1, partial_quantity, "TP1", index)
                if self.active is None:
                    return
                position = self.active
                position.partial_done = True
                position.be_done = True
                position.stop = round_nearest(entry * (1 + sign * self.params.get("be_offset_pct", 0.0007)), self.data.spec.price_step)
                if (side == "BUY" and low <= position.stop) or (side == "SELL" and high >= position.stop):
                    self._close(position.stop, position.remaining_quantity, "BE_SL", index)
                    return
                if (side == "BUY" and high >= target) or (side == "SELL" and low <= target):
                    self._close(target, position.remaining_quantity, "TP2", index)
                return
            if target_hit:
                self._close(target, position.remaining_quantity, "TP", index)
                return
        else:
            if (side == "BUY" and low <= stop) or (side == "SELL" and high >= stop):
                self._close(stop, position.remaining_quantity, "BE_SL" if position.be_done else "SL", index)
                return
            if (side == "BUY" and high >= target) or (side == "SELL" and low <= target):
                self._close(target, position.remaining_quantity, "TP2", index)
                return
        if timestamp := self.data.m15.index[index]:
            if timestamp - position.entry_time >= pd.Timedelta(hours=24):
                unrealized_r = sign * (close - entry) / risk if risk > 0 else 0.0
                if unrealized_r < 0:
                    self._close(close, position.remaining_quantity, "TIME_STOP", index)

    def _process_pending(self, index: int):
        pending = self.pending
        if pending is None or index <= pending.created_index:
            return
        row = self.data.m15.iloc[index]
        side = pending.signal["side"]
        if pending.entry_mode == "market":
            raw_entry = float(row["open"])
        else:
            if side == "BUY" and float(row["low"]) > pending.entry_price:
                if index - pending.created_index >= 16:
                    self.pending = None
                return
            if side == "SELL" and float(row["high"]) < pending.entry_price:
                if index - pending.created_index >= 16:
                    self.pending = None
                return
            raw_entry = pending.entry_price
        self.pending = None
        self._open_active(pending, raw_entry, index, TAKER_FEE_BPS if pending.entry_mode == "market" else MAKER_FEE_BPS)

    def _maybe_signal(self, index: int):
        signal = self.signals.get(index)
        if signal is None or self.active is not None or self.pending is not None:
            return
        timestamp = self.data.m15.index[index]
        if self.last_signal_time is not None and timestamp - self.last_signal_time < pd.Timedelta(minutes=30):
            return
        if str(signal.get("zkey", "")) in self.used_zones:
            return
        if self.sl_streak >= 3 or self.day_start_equity <= 0 or (self.day_start_equity - self.equity) / self.day_start_equity >= 0.03:
            return
        quantity = self._quantity(signal)
        if quantity is None:
            return
        self.pending = PendingOrder(
            signal=signal,
            quantity=quantity,
            created_index=index,
            entry_mode=signal.get("entry_mode", "limit"),
            entry_price=float(signal["price"]),
        )
        self.last_signal_time = timestamp

    def run(self) -> dict:
        for index in range(self.start, self.end):
            timestamp = self.data.m15.index[index]
            self._new_day(timestamp)
            self._accrue_funding(timestamp)
            self._process_active(index)
            if self.active is None:
                self._process_pending(index)
            if self.active is None and self.pending is None:
                self._maybe_signal(index)
            self.curve.append((timestamp, self.equity))
        if self.active is not None:
            last = self.end - 1
            self._close(float(self.data.m15.iloc[last]["close"]), self.active.remaining_quantity, "END_OF_DATA", last)
        if self.curve:
            self.curve[-1] = (self.curve[-1][0], self.equity)
        self.pending = None
        return {
            "metrics": summarize_records(self.records, self.curve),
            "records": self.records,
            "curve": self.curve,
            "sl_streak": self.sl_streak,
        }


def run_backtest(data: MarketData, signals: list[dict], params: dict, start: int, end: int) -> dict:
    return CoinBacktest(data, signals, params, start, end).run()


CLUSTERS = {
    "BTC": "majors",
    "ETH": "majors",
    "SOL": "alts",
    "BNB": "alts",
    "LINK": "alts",
    "ADA": "alts",
    "DOGE": "memes",
    "HYPE": "alts",
    "AVAX": "alts",
}


class PortfolioBacktest:
    def __init__(self, datas: dict[str, MarketData], signals: dict[str, list[dict]], params: dict, start: int, end: int):
        self.datas = datas
        self.coins = [coin for coin in COIN_SYMBOLS if coin in datas]
        self.engines = {
            coin: CoinBacktest(datas[coin], signals[coin], params, start, end)
            for coin in self.coins
        }
        self.start = start
        self.end = end
        self.equity = INITIAL_EQUITY
        self.day_start_equity = self.equity
        self.current_day = datas[self.coins[0]].m15.index[start].date()
        self.sl_streak = 0
        self.records: list[dict] = []
        self.curve: list[tuple[pd.Timestamp, float]] = []
        self.seen_counts = {coin: 0 for coin in self.coins}
        self.position_ids: dict[tuple[str, int], int] = {}
        self.next_position_id = 1

    def _collect_records(self):
        for coin in self.coins:
            engine = self.engines[coin]
            new_records = engine.records[self.seen_counts[coin]:]
            self.seen_counts[coin] = len(engine.records)
            for record in new_records:
                key = (coin, int(record["position_id"]))
                if key not in self.position_ids:
                    self.position_ids[key] = self.next_position_id
                    self.next_position_id += 1
                item = dict(record)
                item["position_id"] = self.position_ids[key]
                self.records.append(item)
                self.equity += item["pnl"]
                reason = item["reason"]
                if reason.startswith("SL") or reason == "BE_SL":
                    self.sl_streak += 1
                elif reason in {"TP", "TP2"}:
                    self.sl_streak = 0

    def _sync_engines(self):
        for engine in self.engines.values():
            engine.equity = self.equity
            engine.day_start_equity = self.day_start_equity
            engine.sl_streak = self.sl_streak

    def _cluster_count(self, coin: str, side: str) -> int:
        cluster = CLUSTERS.get(coin, coin)
        count = 0
        for other, engine in self.engines.items():
            if CLUSTERS.get(other, other) != cluster:
                continue
            if engine.active is not None and engine.active.signal["side"] == side:
                count += 1
            if engine.pending is not None and engine.pending.signal["side"] == side:
                count += 1
        return count

    def _allowed(self, coin: str, side: str) -> bool:
        owned = sum(1 for engine in self.engines.values() if engine.active is not None or engine.pending is not None)
        if owned >= 2 or self._cluster_count(coin, side) >= 1:
            return False
        if self.sl_streak >= 3 or self.day_start_equity <= 0:
            return False
        return (self.day_start_equity - self.equity) / self.day_start_equity < 0.03

    def run(self) -> dict:
        reference = self.datas[self.coins[0]].m15
        for index in range(self.start, self.end):
            timestamp = reference.index[index]
            for coin in self.coins:
                engine = self.engines[coin]
                engine._accrue_funding(timestamp)
                engine._process_active(index)
                if engine.active is None:
                    engine._process_pending(index)
            self._collect_records()
            if timestamp.date() != self.current_day:
                self.current_day = timestamp.date()
                self.day_start_equity = self.equity
                self.sl_streak = 0
                for engine in self.engines.values():
                    engine._new_day(timestamp)
            self._sync_engines()
            for coin in self.coins:
                engine = self.engines[coin]
                signal = engine.signals.get(index)
                if signal is not None and self._allowed(coin, signal["side"]):
                    engine._maybe_signal(index)
            self.curve.append((timestamp, self.equity))
        last = self.end - 1
        for coin in self.coins:
            engine = self.engines[coin]
            if engine.active is not None:
                engine._close(float(engine.data.m15.iloc[last]["close"]), engine.active.remaining_quantity, "END_OF_DATA", last)
            engine.pending = None
        self._collect_records()
        if self.curve:
            self.curve[-1] = (self.curve[-1][0], self.equity)
        return {"metrics": summarize_records(self.records, self.curve), "records": self.records, "curve": self.curve}


def metrics_from_records(records: list[dict]) -> dict:
    ordered = sorted(records, key=lambda record: record["exit_time"])
    curve = []
    equity = INITIAL_EQUITY
    for record in ordered:
        equity += record["pnl"]
        curve.append((record["exit_time"], equity))
    return summarize_records(ordered, curve)


def make_folds(total_bars: int) -> list[dict]:
    initial_train = min(40 * 96, total_bars // 2)
    remaining = total_bars - initial_train
    fold_size = remaining // 3
    folds = []
    cursor = initial_train
    for number in range(3):
        oos_end = cursor + fold_size if number < 2 else total_bars
        folds.append({"fold": number + 1, "train_start": 0, "train_end": cursor, "oos_start": cursor, "oos_end": oos_end})
        cursor = oos_end
    return folds


def select_parameter(train_results: dict[str, dict]) -> str:
    eligible = []
    for name, result in train_results.items():
        metrics = result["metrics"]
        if metrics["round_trips"] >= 3 and metrics["net_pnl_usdt"] > 0 and metrics["profit_factor"] > 1.0:
            eligible.append((metrics["net_pnl_usdt"], metrics["profit_factor"], name))
    if not eligible:
        return "base"
    return max(eligible)[2]


def namespace_records(records: list[dict], fold: int) -> list[dict]:
    namespaced = []
    for record in records:
        item = dict(record)
        item["position_id"] = fold * 100000 + int(record["position_id"])
        namespaced.append(item)
    return namespaced


def run_coin_study(coin: str, cache_dir: str | Path, refresh: bool = False) -> dict:
    symbol = COIN_SYMBOLS[coin]
    data = load_market_data(symbol, cache_dir)
    signals = {}
    rejects = {}
    for name, params in PARAMETER_SETS.items():
        signals[name], rejects[name] = generate_signals(data, params, cache_dir, refresh=refresh)
    folds = make_folds(len(data.m15))
    fold_results = []
    oos_records = []
    for fold in folds:
        train_results = {
            name: run_backtest(data, signals[name], params, 0, fold["train_end"])
            for name, params in PARAMETER_SETS.items()
        }
        selected = select_parameter(train_results)
        oos = run_backtest(data, signals[selected], PARAMETER_SETS[selected], fold["oos_start"], fold["oos_end"])
        oos_records.extend(namespace_records(oos["records"], fold["fold"]))
        fold_results.append({
            **fold,
            "oos_start_time": str(data.m15.index[fold["oos_start"]]),
            "oos_end_time": str(data.m15.index[fold["oos_end"] - 1] + pd.Timedelta(minutes=15)),
            "selected": selected,
            "train": {name: result["metrics"] for name, result in train_results.items()},
            "oos": oos["metrics"],
        })
    oos_records.sort(key=lambda record: record["exit_time"])
    curve = []
    equity = INITIAL_EQUITY
    for record in oos_records:
        equity += record["pnl"]
        curve.append((record["exit_time"], equity))
    metrics = summarize_records(oos_records, curve)
    positive_folds = all(item["oos"]["net_pnl_usdt"] > 0 for item in fold_results)
    qualified = bool(
        metrics["round_trips"] >= 5
        and metrics["net_pnl_usdt"] > 0
        and metrics["profit_factor"] > 1.2
        and metrics["max_drawdown_pct"] <= 6.0
        and positive_folds
    )
    loss_reasons: dict[str, float] = {}
    for record in oos_records:
        if record["pnl"] < 0:
            reason = record["reason"]
            loss_reasons[reason] = loss_reasons.get(reason, 0.0) - record["pnl"]
    return {
        "coin": coin,
        "symbol": symbol,
        "folds": fold_results,
        "oos": metrics,
        "qualified": qualified,
        "reject_stats": rejects,
        "loss_reasons": loss_reasons,
        "bars": len(data.m15),
        "funding_events": len(data.funding),
    }


def prepare_coin_study(coin: str, cache_dir: str | Path, refresh: bool = False):
    data = load_market_data(COIN_SYMBOLS[coin], cache_dir)
    signals = {}
    rejects = {}
    for name, params in PARAMETER_SETS.items():
        signals[name], rejects[name] = generate_signals(data, params, cache_dir, refresh=refresh)
    return coin, data, signals, rejects


def run_portfolio_study(cache_dir: str | Path, jobs: int = 1, refresh: bool = False) -> list[dict]:
    if jobs <= 1:
        prepared = [prepare_coin_study(coin, cache_dir, refresh) for coin in COIN_SYMBOLS]
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=jobs) as executor:
            futures = [executor.submit(prepare_coin_study, coin, cache_dir, refresh) for coin in COIN_SYMBOLS]
            prepared = [future.result() for future in futures]
    datas = {coin: data for coin, data, _, _ in prepared}
    signal_sets = {
        name: {coin: signals[name] for coin, _, signals, _ in prepared}
        for name in PARAMETER_SETS
    }
    rejects = {coin: reject for coin, _, _, reject in prepared}
    total_bars = len(next(iter(datas.values())).m15)
    folds = make_folds(total_bars)
    coin_folds = {coin: [] for coin in COIN_SYMBOLS}
    coin_oos_records = {coin: [] for coin in COIN_SYMBOLS}
    for fold in folds:
        train_results = {
            name: PortfolioBacktest(datas, signal_sets[name], params, 0, fold["train_end"]).run()
            for name, params in PARAMETER_SETS.items()
        }
        selected = select_parameter(train_results)
        oos = PortfolioBacktest(datas, signal_sets[selected], PARAMETER_SETS[selected], fold["oos_start"], fold["oos_end"]).run()
        for coin in COIN_SYMBOLS:
            symbol = COIN_SYMBOLS[coin]
            train_metrics = {
                name: metrics_from_records([record for record in result["records"] if record["symbol"] == symbol])
                for name, result in train_results.items()
            }
            oos_coin_records = [record for record in oos["records"] if record["symbol"] == symbol]
            coin_folds[coin].append({
                **fold,
                "oos_start_time": str(datas[coin].m15.index[fold["oos_start"]]),
                "oos_end_time": str(datas[coin].m15.index[fold["oos_end"] - 1] + pd.Timedelta(minutes=15)),
                "selected": selected,
                "train": train_metrics,
                "oos": metrics_from_records(oos_coin_records),
            })
            coin_oos_records[coin].extend(namespace_records(oos_coin_records, fold["fold"]))
    results = []
    for coin in COIN_SYMBOLS:
        records = sorted(coin_oos_records[coin], key=lambda record: record["exit_time"])
        metrics = metrics_from_records(records)
        positive_folds = all(fold["oos"]["net_pnl_usdt"] > 0 for fold in coin_folds[coin])
        qualified = bool(
            metrics["round_trips"] >= 5
            and metrics["net_pnl_usdt"] > 0
            and metrics["profit_factor"] > 1.2
            and metrics["max_drawdown_pct"] <= 6.0
            and positive_folds
        )
        loss_reasons: dict[str, float] = {}
        for record in records:
            if record["pnl"] < 0:
                reason = record["reason"]
                loss_reasons[reason] = loss_reasons.get(reason, 0.0) - record["pnl"]
        results.append({
            "coin": coin,
            "symbol": COIN_SYMBOLS[coin],
            "folds": coin_folds[coin],
            "oos": metrics,
            "qualified": qualified,
            "reject_stats": rejects[coin],
            "loss_reasons": loss_reasons,
            "bars": len(datas[coin].m15),
            "funding_events": len(datas[coin].funding),
        })
    return results


def run_study(cache_dir: str | Path, jobs: int = 1, refresh: bool = False) -> list[dict]:
    if jobs <= 1:
        return [run_coin_study(coin, cache_dir, refresh) for coin in COIN_SYMBOLS]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=jobs) as executor:
        futures = [executor.submit(run_coin_study, coin, cache_dir, refresh) for coin in COIN_SYMBOLS]
        return [future.result() for future in futures]


def _fmt(value: float, digits: int = 2) -> str:
    if math.isinf(value):
        return "inf"
    return f"{value:.{digits}f}"


def write_report(results: list[dict], output: str | Path):
    lines = [
        "# MSNR strategy audit and walk-forward OOS",
        "",
        "## Data and execution",
        "",
        f"- Public BingX USDT-M M15 bars: {START.date()} through {END.date()} UTC (90 days); H1/H4 are closed-bar resamples.",
        "- Initial expanding train/warmup: 40 days; three disjoint OOS folds of approximately 16.7 days each.",
        "- Costs: Maker 2 bps, Taker 5 bps, slippage 3 bps per entry/exit, spread assumption 1 bps per entry/exit.",
        "- Signed 8h funding is accrued on remaining notional; positive rate is a cost for longs and revenue for shorts.",
        "- Execution is next-bar; limit fills require a touch; market fills at next open; SL-first is assumed when stop and target are both touched.",
        "- Joint portfolio simulation enforces two owned open/pending positions and one same-side position per cluster; coin rows are slices of that joint OOS run.",
        "- Spread is an explicit research assumption, not order-book measurement. No real orders or credentials were used.",
        "",
        "## Strict OOS filter",
        "",
        "At least 5 OOS round trips, positive aggregate Net PnL, PF > 1.2, Max DD <= 6%, and positive Net PnL in every OOS fold.",
        "",
        "## Coin results",
        "",
        "| Coin | Bars | Funding events | OOS round trips | Win rate % | PF | Max DD % | Net PnL USDT | Qualified |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for result in results:
        metrics = result["oos"]
        lines.append(
            f"| {result['coin']} | {result['bars']} | {result['funding_events']} | {metrics['round_trips']} | {_fmt(metrics['win_rate_pct'])} | {_fmt(metrics['profit_factor'])} | "
            f"{_fmt(metrics['max_drawdown_pct'])} | {_fmt(metrics['net_pnl_usdt'])} | {'YES' if result['qualified'] else 'NO'} |"
        )
    qualified = [result["coin"] for result in results if result["qualified"]]
    lines.extend(["", f"**OOS-qualified universe:** {', '.join(qualified) if qualified else 'NONE — live entries must be blocked'}", ""])
    lines.extend(["Live action: `DEFAULT_RISK_BY_PAIR` and `self.symbols` are filtered to this list; an empty list blocks all entries.", ""])
    lines.extend(["## Fold detail", ""])
    for result in results:
        lines.extend([f"### {result['coin']}", "", "| Fold | OOS start | OOS end | Selected | Train Net PnL | OOS Net PnL | OOS PF | OOS Max DD % |", "|---:|---|---|---|---:|---:|---:|---:|"])
        for fold in result["folds"]:
            train = fold["train"][fold["selected"]]
            oos = fold["oos"]
            lines.append(
                f"| {fold['fold']} | {fold['oos_start_time']} | {fold['oos_end_time']} | {fold['selected']} | "
                f"{_fmt(train['net_pnl_usdt'])} | {_fmt(oos['net_pnl_usdt'])} | {_fmt(oos['profit_factor'])} | {_fmt(oos['max_drawdown_pct'])} |"
            )
        lines.append("")
    lines.extend(["## Loss and rejection diagnostics", ""])
    for result in results:
        lines.append(f"- **{result['coin']}**")
        if not result["oos"]["round_trips"]:
            lines.append("  - No OOS round trips; strict sample-size filter failed.")
        else:
            lines.append(f"  - OOS costs: fees {_fmt(result['oos']['fees_usdt'])}, slippage {_fmt(result['oos']['slippage_usdt'])}, spread {_fmt(result['oos']['spread_usdt'])}, funding {_fmt(result['oos']['funding_usdt'])} USDT.")
            if result["loss_reasons"]:
                losses = sorted(result["loss_reasons"].items(), key=lambda item: item[1], reverse=True)
                lines.append("  - Losses by exit reason: " + ", ".join(f"{key}={_fmt(value)} USDT" for key, value in losses))
        base_rejects = result["reject_stats"].get("base", {})
        top = sorted(base_rejects.items(), key=lambda item: item[1], reverse=True)[:5]
        lines.append("  - Top signal rejections: " + ", ".join(f"{key}={value}" for key, value in top))
    lines.extend(["", "Research qualification is not approval for real-money deployment; no profitability is guaranteed.", ""])
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", default="/tmp/msnr_data")
    parser.add_argument("--output", default="docs/MSNR_AUDIT_REPORT.md")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    results = run_portfolio_study(args.cache_dir, jobs=args.jobs, refresh=args.refresh)
    write_report(results, args.output)
    print(json.dumps({"qualified": [item["coin"] for item in results if item["qualified"]], "output": args.output}, ensure_ascii=False))


if __name__ == "__main__":
    main()
