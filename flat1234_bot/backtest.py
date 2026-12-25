from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import ExecutionConfig, InstrumentSpec, RiskConfig, StrategyConfig
from .models import Signal, prepare_signals
from .risk import RiskManager, calculate_position_size, round_to_step


def _timestamp_ms(timestamp) -> int:
    value = pd.Timestamp(timestamp)
    if value.tzinfo is None:
        value = value.tz_localize("UTC")
    else:
        value = value.tz_convert("UTC")
    return int(value.timestamp() * 1000)


def _sign(direction: str) -> int:
    return 1 if direction == "LONG" else -1


def _apply_slippage(raw_price: float, direction: str, bps: float, entering: bool) -> float:
    if bps == 0:
        return raw_price
    is_buy = direction == "LONG" if entering else direction == "SHORT"
    return raw_price * (1 + bps / 10000) if is_buy else raw_price * (1 - bps / 10000)


class FundingCalendar:
    def __init__(self, frame: pd.DataFrame | None = None):
        if frame is None or frame.empty:
            self.times: list[int] = []
            self.rates: list[float] = []
            return
        ordered = frame.sort_index()
        self.times = [_timestamp_ms(timestamp) for timestamp in ordered.index]
        self.rates = [float(rate) for rate in ordered["rate"]]

    def index_after(self, timestamp) -> int:
        return bisect_right(self.times, _timestamp_ms(timestamp))

    def accrue(self, active: "ActivePosition", timestamp):
        current = _timestamp_ms(timestamp)
        while active.funding_index < len(self.times) and self.times[active.funding_index] <= current:
            rate = self.rates[active.funding_index]
            notional = active.remaining_volume * active.raw_entry_price * active.spec.contract_size
            active.funding_accrued += _sign(active.direction) * notional * rate
            active.funding_index += 1


@dataclass
class PendingOrder:
    signal: Signal
    created_index: int
    expire_index: int
    maker: bool = False


@dataclass
class ActivePosition:
    position_id: int
    signal: Signal
    direction: str
    spec: InstrumentSpec
    entry_index: int
    entry_time: pd.Timestamp
    raw_entry_price: float
    entry_price: float
    stop: float
    target: float | None
    original_volume: float
    remaining_volume: float
    entry_fee_total: float
    entry_slippage_total: float
    entry_spread_total: float
    partial_done: bool = False
    trail: float = 0.0
    funding_index: int = 0
    funding_accrued: float = 0.0
    entry_fee_bps: float = 0.0


def _empty_metrics() -> dict:
    return {
        "trades": 0,
        "round_trips": 0,
        "win_rate_pct": 0.0,
        "profit_factor": 0.0,
        "max_drawdown_pct": 0.0,
        "expectancy_usdt": 0.0,
        "expectancy_pct": 0.0,
        "net_pnl_usdt": 0.0,
        "costs_usdt": 0.0,
        "fees_usdt": 0.0,
        "funding_usdt": 0.0,
        "slippage_usdt": 0.0,
        "spread_usdt": 0.0,
    }


def summarize_trades(trades: list[dict], initial_equity: float) -> dict:
    if not trades:
        return _empty_metrics()
    grouped: dict[object, list[dict]] = {}
    for trade in trades:
        grouped.setdefault(trade["position_id"], []).append(trade)
    round_trips = []
    for items in grouped.values():
        items = sorted(items, key=lambda item: item["exit_time"])
        pnl = float(sum(item["net_pnl"] for item in items))
        entry_notional = float(items[0]["entry_notional"])
        round_trips.append(
            {
                "pnl": pnl,
                "return_pct": pnl / entry_notional * 100 if entry_notional > 0 else 0.0,
                "exit_time": items[-1]["exit_time"],
            }
        )
    round_trips.sort(key=lambda item: item["exit_time"])
    pnls = np.array([item["pnl"] for item in round_trips], dtype=float)
    returns = np.array([item["return_pct"] for item in round_trips], dtype=float)
    curve = np.concatenate([[initial_equity], initial_equity + np.cumsum(pnls)])
    peaks = np.maximum.accumulate(curve)
    drawdowns = (peaks - curve) / peaks
    gross_profit = pnls[pnls > 0].sum()
    gross_loss = -pnls[pnls < 0].sum()
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    fees = sum(trade["fees"] for trade in trades)
    funding = sum(trade["funding_cost"] for trade in trades)
    slippage = sum(trade["slippage_cost"] for trade in trades)
    spread = sum(trade["spread_cost"] for trade in trades)
    return {
        "trades": len(trades),
        "round_trips": len(round_trips),
        "win_rate_pct": float((pnls > 0).mean() * 100),
        "profit_factor": float(profit_factor),
        "max_drawdown_pct": float(drawdowns.max() * 100),
        "expectancy_usdt": float(pnls.mean()),
        "expectancy_pct": float(returns.mean()),
        "net_pnl_usdt": float(pnls.sum()),
        "costs_usdt": float(fees + slippage + spread),
        "fees_usdt": float(fees),
        "funding_usdt": float(funding),
        "slippage_usdt": float(slippage),
        "spread_usdt": float(spread),
    }


class BacktestEngine:
    def __init__(
        self,
        frame: pd.DataFrame,
        spec: InstrumentSpec,
        config: StrategyConfig,
        execution: ExecutionConfig | None = None,
        risk_config: RiskConfig | None = None,
        funding: FundingCalendar | None = None,
        start_index: int = 0,
        end_index: int | None = None,
        prepared: tuple[dict[int, list[Signal]], pd.DataFrame] | None = None,
    ):
        required = {"open", "high", "low", "close"}
        if frame.empty or not required.issubset(frame.columns):
            raise ValueError("OHLC frame is empty or missing columns")
        data = frame.sort_index().copy()
        for column in required:
            data[column] = pd.to_numeric(data[column], errors="coerce")
        data = data.dropna(subset=list(required))
        if data.empty or data.index.has_duplicates:
            raise ValueError("OHLC data is empty or has duplicate timestamps")
        self.frame = data
        self.spec = spec
        self.config = config
        self.execution = execution or ExecutionConfig()
        self.risk_config = risk_config or RiskConfig()
        self.risk = RiskManager(self.risk_config)
        self.funding = funding or FundingCalendar()
        if prepared is None:
            self.signals, self.indicators = prepare_signals(data, config)
        else:
            self.signals, self.indicators = prepared
        self.start_index = max(0, start_index)
        self.end_index = len(data) if end_index is None else min(len(data), end_index)
        if self.start_index >= self.end_index or self.end_index - self.start_index < 2:
            raise ValueError("insufficient backtest interval")
        self.pending: PendingOrder | None = None
        self.active: ActivePosition | None = None
        self.trades: list[dict] = []
        self.curve: list[dict] = []
        self.rejections: Counter = Counter()
        self.position_counter = 0

    def run(self) -> dict:
        for index in range(self.start_index, self.end_index):
            row = self.frame.iloc[index]
            timestamp = self.frame.index[index]
            pending_before = self.pending
            self._process_active(index, row)
            if self.active is None and self.pending is pending_before:
                self._process_pending(index, row)
            if self.active is None and self.pending is None and index + 1 < self.end_index:
                self._generate_pending(index, row)
            self._append_curve(index, row)
        if self.active is not None:
            last_index = self.end_index - 1
            last_row = self.frame.iloc[last_index]
            self._close_position(self.active, float(last_row["close"]), "END_OF_DATA", 1.0, last_index)
            if self.curve:
                self.curve[-1]["equity"] = self.risk.equity
        equity_curve = pd.DataFrame(self.curve).set_index("time") if self.curve else pd.DataFrame()
        metrics = summarize_trades(self.trades, self.risk_config.initial_equity)
        if not equity_curve.empty:
            values = equity_curve["equity"].to_numpy(dtype=float)
            peaks = np.maximum.accumulate(np.concatenate([[self.risk_config.initial_equity], values]))
            drawdowns = (peaks - np.concatenate([[self.risk_config.initial_equity], values])) / peaks
            metrics["max_drawdown_pct"] = float(drawdowns.max() * 100)
        return {
            "trades": self.trades,
            "metrics": metrics,
            "equity_curve": equity_curve,
            "rejections": dict(self.rejections),
            "start": self.frame.index[self.start_index],
            "end": self.frame.index[self.end_index - 1],
        }

    def _reject(self, reason: str):
        self.rejections[reason] += 1

    def _valid_limit(self, direction: str, limit_price: float | None, close: float) -> bool:
        if limit_price is None or limit_price <= 0:
            return False
        return limit_price < close if direction == "LONG" else limit_price > close

    def _generate_pending(self, index: int, row):
        for signal in self.signals.get(index, []):
            if signal.entry_mode == "limit" and not self._valid_limit(signal.direction, signal.limit_price, float(row["close"])):
                self._reject(f"{signal.model.upper()}_INVALID_LIMIT")
                continue
            self.pending = PendingOrder(
                signal=signal,
                created_index=index,
                expire_index=index + self.config.order_expiry_bars,
            )
            return

    def _process_pending(self, index: int, row):
        pending = self.pending
        if pending is None:
            return
        signal = pending.signal
        raw_price = None
        maker = False
        slippage_bps = self.execution.market_slippage_bps
        if signal.entry_mode == "market":
            raw_price = float(row["open"])
        elif signal.direction == "LONG" and float(row["low"]) <= signal.limit_price:
            raw_price = min(float(row["open"]), signal.limit_price)
            maker = float(row["open"]) >= signal.limit_price
            slippage_bps = self.execution.limit_slippage_bps if maker else self.execution.market_slippage_bps
        elif signal.direction == "SHORT" and float(row["high"]) >= signal.limit_price:
            raw_price = max(float(row["open"]), signal.limit_price)
            maker = float(row["open"]) <= signal.limit_price
            slippage_bps = self.execution.limit_slippage_bps if maker else self.execution.market_slippage_bps
        if raw_price is None:
            if index >= pending.expire_index:
                self.pending = None
                self._reject("ORDER_EXPIRED")
            return
        if not self.risk.can_trade(self.frame.index[index]):
            self.pending = None
            self._reject("RISK_BLOCKED")
            return
        actual_price = round_to_step(_apply_slippage(raw_price, signal.direction, slippage_bps, True), self.spec.price_step)
        self._open_position(pending, raw_price, actual_price, maker, index)
        self.pending = None

    def _open_position(self, pending: PendingOrder, raw_price: float, actual_price: float, maker: bool, index: int):
        signal = pending.signal
        stop = round_to_step(signal.stop, self.spec.price_step)
        if raw_price <= 0 or actual_price <= 0 or abs(actual_price - stop) <= 0:
            self._reject("INVALID_ENTRY_OR_STOP")
            return
        if signal.target_price is not None:
            target = round_to_step(signal.target_price, self.spec.price_step)
        else:
            target = round_to_step(actual_price + _sign(signal.direction) * signal.target_offset, self.spec.price_step)
        if signal.direction == "LONG" and not stop < actual_price < target:
            self._reject("INVALID_POSITION_LEVELS")
            return
        if signal.direction == "SHORT" and not target < actual_price < stop:
            self._reject("INVALID_POSITION_LEVELS")
            return
        if signal.min_reward_risk > 0:
            reward = _sign(signal.direction) * (target - actual_price)
            risk = abs(actual_price - stop)
            if risk <= 0 or reward <= 0 or reward / risk < signal.min_reward_risk:
                self._reject("MIN_REWARD_RISK_BLOCKED")
                return
        quantity = calculate_position_size(
            self.risk.equity,
            actual_price,
            stop,
            self.spec,
            self.execution,
            self.risk_config.risk_percent,
        )
        if quantity is None:
            self._reject("VOLUME_RISK_BLOCKED")
            return
        entry_fee_bps = self.execution.maker_fee_bps if maker else self.execution.taker_fee_bps
        entry_notional = raw_price * quantity * self.spec.contract_size
        self.position_counter += 1
        self.active = ActivePosition(
            position_id=self.position_counter,
            signal=signal,
            direction=signal.direction,
            spec=self.spec,
            entry_index=index,
            entry_time=self.frame.index[index],
            raw_entry_price=raw_price,
            entry_price=actual_price,
            stop=stop,
            target=target,
            original_volume=quantity,
            remaining_volume=quantity,
            entry_fee_total=entry_notional * entry_fee_bps / 10000,
            entry_slippage_total=abs(actual_price - raw_price) * quantity * self.spec.contract_size,
            entry_spread_total=entry_notional * self.execution.spread_bps / 10000,
            trail=actual_price,
            funding_index=self.funding.index_after(self.frame.index[index]),
            entry_fee_bps=entry_fee_bps,
        )

    def _stop_hit(self, active: ActivePosition, row) -> bool:
        if active.direction == "LONG":
            return float(row["low"]) <= active.stop
        return float(row["high"]) >= active.stop

    def _target_hit(self, active: ActivePosition, row) -> bool:
        if active.target is None:
            return False
        if active.direction == "LONG":
            return float(row["high"]) >= active.target
        return float(row["low"]) <= active.target

    def _process_active(self, index: int, row):
        active = self.active
        if active is None:
            return
        self.funding.accrue(active, self.frame.index[index])
        if not active.partial_done:
            if self._stop_hit(active, row):
                self._close_position(active, active.stop, "SL", 1.0, index)
            elif self._target_hit(active, row):
                self._close_position(active, active.target, "TP1", self.config.partial_fraction, index)
                if self.active is not None:
                    self.active.partial_done = True
                    self.active.stop = self.active.entry_price
                    self.active.trail = self.active.entry_price
                    self.active.target = None
            return
        if self._stop_hit(active, row):
            self._close_position(active, active.stop, "BREAKEVEN_SL", 1.0, index)
            return
        if self.config.trail_atr_mult <= 0:
            return
        atr = float(self.indicators.iloc[index]["atr"])
        if not np.isfinite(atr) or atr <= 0:
            return
        if active.direction == "LONG":
            candidate = max(active.entry_price, float(row["close"]) - atr * self.config.trail_atr_mult)
            if candidate <= active.trail:
                return
        else:
            candidate = min(active.entry_price, float(row["close"]) + atr * self.config.trail_atr_mult)
            if candidate >= active.trail:
                return
        active.trail = candidate
        active.stop = candidate

    def _close_position(self, active: ActivePosition, raw_exit: float, reason: str, fraction: float, index: int):
        if active.remaining_volume <= 0:
            return
        self.funding.accrue(active, self.frame.index[index])
        before_volume = active.remaining_volume
        closed_volume = before_volume * fraction
        if closed_volume <= 0:
            return
        entry_fraction = closed_volume / active.original_volume
        funding_share = active.funding_accrued * (closed_volume / before_volume)
        active.funding_accrued -= funding_share
        actual_exit = round_to_step(_apply_slippage(raw_exit, active.direction, self.execution.exit_slippage_bps, False), self.spec.price_step)
        sign = _sign(active.direction)
        gross = sign * (raw_exit - active.raw_entry_price) * closed_volume * self.spec.contract_size
        exit_notional = raw_exit * closed_volume * self.spec.contract_size
        exit_fee = exit_notional * self.execution.taker_fee_bps / 10000
        exit_slippage = abs(actual_exit - raw_exit) * closed_volume * self.spec.contract_size
        exit_spread = exit_notional * self.execution.spread_bps / 10000
        entry_fee = active.entry_fee_total * entry_fraction
        entry_slippage = active.entry_slippage_total * entry_fraction
        entry_spread = active.entry_spread_total * entry_fraction
        net = gross - entry_fee - exit_fee - entry_slippage - exit_slippage - entry_spread - exit_spread - funding_share
        entry_notional = active.raw_entry_price * active.original_volume * self.spec.contract_size
        self.trades.append(
            {
                "position_id": active.position_id,
                "model": active.signal.model,
                "direction": active.direction,
                "entry_time": active.entry_time,
                "exit_time": self.frame.index[index],
                "raw_entry_price": active.raw_entry_price,
                "entry_price": active.entry_price,
                "raw_exit_price": raw_exit,
                "exit_price": actual_exit,
                "quantity": closed_volume,
                "entry_notional": entry_notional,
                "gross_pnl": gross,
                "fees": entry_fee + exit_fee,
                "entry_fee_bps": active.entry_fee_bps,
                "exit_fee_bps": self.execution.taker_fee_bps,
                "funding_cost": funding_share,
                "slippage_cost": entry_slippage + exit_slippage,
                "spread_cost": entry_spread + exit_spread,
                "net_pnl": net,
                "reason": reason,
                "partial": fraction < 1,
            }
        )
        self.risk.register_pnl(net, self.frame.index[index])
        active.remaining_volume -= closed_volume
        if active.remaining_volume <= 1e-12:
            self.active = None
        else:
            active.remaining_volume = round(active.remaining_volume, 12)

    def _append_curve(self, index: int, row):
        unrealized = 0.0
        if self.active is not None:
            active = self.active
            unrealized = (
                _sign(active.direction) * (float(row["close"]) - active.entry_price) * active.remaining_volume * self.spec.contract_size
                - active.funding_accrued
            )
        self.curve.append({"time": self.frame.index[index], "equity": self.risk.equity + unrealized})


def run_backtest(
    frame: pd.DataFrame,
    spec: InstrumentSpec,
    config: StrategyConfig | None = None,
    execution: ExecutionConfig | None = None,
    risk_config: RiskConfig | None = None,
    funding: pd.DataFrame | FundingCalendar | None = None,
    start_index: int = 0,
    end_index: int | None = None,
    prepared: tuple[dict[int, list[Signal]], pd.DataFrame] | None = None,
) -> dict:
    calendar = funding if isinstance(funding, FundingCalendar) else FundingCalendar(funding)
    return BacktestEngine(frame, spec, config or StrategyConfig(), execution, risk_config, calendar, start_index, end_index, prepared).run()


def walk_forward_backtest(
    frame: pd.DataFrame,
    spec: InstrumentSpec,
    candidates: list[StrategyConfig],
    execution: ExecutionConfig | None = None,
    risk_config: RiskConfig | None = None,
    funding: pd.DataFrame | FundingCalendar | None = None,
    fold_count: int = 3,
    min_selection_trades: int = 2,
) -> dict:
    if not candidates:
        raise ValueError("at least one strategy candidate is required")
    if fold_count < 1 or len(frame) < 100:
        raise ValueError("insufficient walk-forward data")
    risk_config = risk_config or RiskConfig()
    calendar = funding if isinstance(funding, FundingCalendar) else FundingCalendar(funding)
    prepared_cache = {}

    def run_candidate(candidate, start_index, end_index):
        if candidate not in prepared_cache:
            prepared_cache[candidate] = prepare_signals(frame, candidate)
        return run_backtest(
            frame,
            spec,
            candidate,
            execution,
            risk_config,
            calendar,
            start_index,
            end_index,
            prepared_cache[candidate],
        )

    outer_start = max(60, len(frame) // 2)
    if outer_start >= len(frame) - fold_count * 2:
        raise ValueError("insufficient validation interval")
    fold_indices = np.array_split(np.arange(outer_start, len(frame)), fold_count)
    all_trades = []
    fold_reports = []
    for fold_number, indices in enumerate(fold_indices, start=1):
        if len(indices) == 0:
            continue
        fold_start = int(indices[0])
        fold_end = int(indices[-1]) + 1
        inner_start = max(0, int(fold_start * 0.70))
        best_config = None
        best_score = None
        for candidate in candidates:
            inner = run_candidate(candidate, inner_start, fold_start)
            metrics = inner["metrics"]
            if metrics["round_trips"] < min_selection_trades:
                score = (-float("inf"), -float("inf"))
            else:
                score = (metrics["net_pnl_usdt"], metrics["profit_factor"])
            if best_score is None or score > best_score:
                best_score = score
                best_config = candidate
        outer = run_candidate(best_config, fold_start, fold_end)
        for trade in outer["trades"]:
            trade["fold"] = fold_number
            trade["position_id"] = f"{fold_number}:{trade['position_id']}"
        all_trades.extend(outer["trades"])
        fold_reports.append(
            {
                "fold": fold_number,
                "start": outer["start"],
                "end": outer["end"],
                "config": best_config,
                "metrics": outer["metrics"],
            }
        )
    metrics = summarize_trades(all_trades, risk_config.initial_equity)
    if fold_reports:
        metrics["max_drawdown_pct"] = max(report["metrics"]["max_drawdown_pct"] for report in fold_reports)
        metrics["positive_folds"] = sum(report["metrics"]["net_pnl_usdt"] > 0 for report in fold_reports)
        metrics["fold_count"] = len(fold_reports)
    return {"trades": all_trades, "metrics": metrics, "folds": fold_reports}
