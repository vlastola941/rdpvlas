from dataclasses import dataclass, field, replace
from collections import Counter
import math

import numpy as np
import pandas as pd

from .models import (
    CrossConfig,
    CrossSignal,
    CubeConfig,
    CubeSignal,
    CubeSetup,
    LiquidityConfig,
    LiquiditySignal,
    LiquiditySetup,
    atr_at,
    detect_cross,
    detect_engulfing,
    detect_liquidity_impulse,
    update_cube_setup,
    update_liquidity_setup,
)


@dataclass(frozen=True)
class InstrumentSpec:
    name: str
    tick_size: float
    tick_value: float
    spread_ticks: float = 1.0
    commission_bps: float = 0.0
    slippage_bps: float = 0.0
    min_volume: float = 0.01
    volume_step: float = 0.01
    max_volume: float = 100.0
    max_spread_ticks: float = 100.0

    def __post_init__(self):
        if self.tick_size <= 0 or self.tick_value <= 0 or self.min_volume <= 0 or self.volume_step <= 0 or self.max_volume < self.min_volume:
            raise ValueError("invalid instrument specification")
        if min(self.spread_ticks, self.commission_bps, self.slippage_bps, self.max_spread_ticks) < 0:
            raise ValueError("costs cannot be negative")


@dataclass(frozen=True)
class RiskConfig:
    initial_equity: float = 10000.0
    risk_percent: float = 1.0
    max_daily_loss_pct: float = 2.0
    max_drawdown_pct: float = 5.0

    def __post_init__(self):
        if self.initial_equity <= 0 or self.risk_percent <= 0 or self.max_daily_loss_pct <= 0 or self.max_drawdown_pct <= 0:
            raise ValueError("invalid risk configuration")


@dataclass(frozen=True)
class BacktestConfig:
    cross: CrossConfig = field(default_factory=CrossConfig)
    cube: CubeConfig = field(default_factory=CubeConfig)
    liquidity: LiquidityConfig = field(default_factory=LiquidityConfig)
    models: tuple[str, ...] = ("cross", "cube", "liquidity")
    atr_period: int = 14
    cross_max_wait_bars: int = 4
    cube_order_expiry_bars: int = 3
    liquidity_order_expiry_bars: int = 3

    def __post_init__(self):
        if not self.models or any(model not in {"cross", "cube", "liquidity"} for model in self.models):
            raise ValueError("invalid model selection")
        if self.atr_period < 1 or self.cross_max_wait_bars < 1 or self.cube_order_expiry_bars < 1 or self.liquidity_order_expiry_bars < 1:
            raise ValueError("invalid backtest lookback settings")


@dataclass
class PendingOrder:
    model: str
    direction: str
    signal_index: int
    expire_index: int
    limit_price: float | None = None
    cross: CrossSignal | None = None
    cube: CubeSignal | None = None
    liquidity: LiquiditySignal | None = None
    reversal: bool = False
    reversal_used: bool = False
    risk_distance: float | None = None
    take_profit_r: float | None = None
    stop_r: float | None = None


@dataclass
class ActivePosition:
    position_id: int
    model: str
    direction: str
    entry_price: float
    raw_entry_price: float
    stop: float
    target: float | None
    volume: float
    remaining_volume: float
    entry_index: int
    entry_time: pd.Timestamp
    source: CrossSignal | CubeSignal | LiquiditySignal | None
    atr: float
    partial_done: bool = False
    trail: float = 0.0
    reversal_used: bool = False
    breakout_level: float = 0.0


class RiskState:
    def __init__(self, config: RiskConfig):
        self.config = config
        self.equity = config.initial_equity
        self.peak_equity = config.initial_equity
        self.day_start_equity = config.initial_equity
        self.current_day = None

    def roll_day(self, timestamp):
        day = pd.Timestamp(timestamp).date()
        if self.current_day != day:
            self.current_day = day
            self.day_start_equity = self.equity

    def register_pnl(self, pnl: float, timestamp):
        self.roll_day(timestamp)
        self.equity += pnl
        self.peak_equity = max(self.peak_equity, self.equity)

    def can_enter(self, timestamp, spread_ticks: float, spec: InstrumentSpec) -> bool:
        self.roll_day(timestamp)
        if spread_ticks > spec.max_spread_ticks or self.equity <= 0:
            return False
        daily_loss = self.day_start_equity - self.equity
        drawdown = self.peak_equity - self.equity
        return daily_loss < self.day_start_equity * self.config.max_daily_loss_pct / 100 and drawdown < self.peak_equity * self.config.max_drawdown_pct / 100


def _sign(direction: str) -> int:
    return 1 if direction in {"BUY", "LONG"} else -1


def _price_value(price: float, volume: float, spec: InstrumentSpec) -> float:
    return price / spec.tick_size * spec.tick_value * volume


def _apply_slippage(raw_price: float, direction: str, spec: InstrumentSpec, entering: bool) -> float:
    if spec.slippage_bps == 0:
        return raw_price
    is_buy = direction == "BUY" if entering else direction == "SELL"
    if is_buy:
        return raw_price * (1 + spec.slippage_bps / 10000)
    return raw_price * (1 - spec.slippage_bps / 10000)


def _spread_for_bar(row, spec: InstrumentSpec) -> float:
    if "spread_ticks" in row and pd.notna(row["spread_ticks"]):
        return float(row["spread_ticks"])
    return spec.spread_ticks


def summarize_trades(trades: list[dict], initial_equity: float, equity_curve: pd.DataFrame | None = None) -> dict:
    if not trades:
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
            "spread_usdt": 0.0,
            "commission_usdt": 0.0,
            "slippage_usdt": 0.0,
        }
    pnls = np.array([trade["net_pnl"] for trade in trades], dtype=float)
    returns = np.array([trade["return_pct"] for trade in trades], dtype=float)
    if equity_curve is None or equity_curve.empty:
        values = np.concatenate([[initial_equity], initial_equity + np.cumsum(pnls)])
    else:
        values = np.concatenate([[initial_equity], equity_curve["equity"].to_numpy(dtype=float)])
    peaks = np.maximum.accumulate(values)
    drawdowns = (peaks - values) / peaks
    gross_profit = pnls[pnls > 0].sum()
    gross_loss = -pnls[pnls < 0].sum()
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    return {
        "trades": len(trades),
        "round_trips": len({trade["position_id"] for trade in trades}),
        "win_rate_pct": float((pnls > 0).mean() * 100),
        "profit_factor": float(profit_factor),
        "max_drawdown_pct": float(drawdowns.max() * 100),
        "expectancy_usdt": float(pnls.mean()),
        "expectancy_pct": float(returns.mean()),
        "net_pnl_usdt": float(pnls.sum()),
        "costs_usdt": float(sum(trade["spread_cost"] + trade["commission"] + trade["slippage_cost"] for trade in trades)),
        "spread_usdt": float(sum(trade["spread_cost"] for trade in trades)),
        "commission_usdt": float(sum(trade["commission"] for trade in trades)),
        "slippage_usdt": float(sum(trade["slippage_cost"] for trade in trades)),
    }


class BacktestEngine:
    def __init__(self, frame: pd.DataFrame, spec: InstrumentSpec, config: BacktestConfig, risk_config: RiskConfig, start_index: int = 0, end_index: int | None = None):
        required = {"open", "high", "low", "close"}
        if not required.issubset(frame.columns) or frame.empty:
            raise ValueError("OHLC frame is empty or missing columns")
        self.frame = frame.sort_index().copy()
        if self.frame.index.has_duplicates:
            raise ValueError("OHLC timestamps must be unique")
        self.spec = spec
        self.config = config
        self.risk_config = risk_config
        self.risk = RiskState(risk_config)
        self.start_index = max(0, start_index)
        self.end_index = len(self.frame) if end_index is None else min(len(self.frame), end_index)
        if self.start_index >= self.end_index or self.end_index - self.start_index < 2:
            raise ValueError("insufficient backtest interval")
        self.pending: PendingOrder | None = None
        self.active: ActivePosition | None = None
        self.cube_setups: dict[str, CubeSetup] = {}
        self.liquidity_setups: dict[str, LiquiditySetup] = {}
        self.trades: list[dict] = []
        self.curve: list[dict] = []
        self.rejections: Counter = Counter()
        self.position_counter = 0

    def run(self) -> dict:
        warmup = 0
        if "cube" in self.config.models:
            warmup = max(warmup, self.config.cube.max_wait_bars + 3)
        if "liquidity" in self.config.models:
            warmup = max(warmup, self.config.liquidity.max_wait_bars + 3)
        processing_start = max(0, self.start_index - warmup)
        for index in range(processing_start, self.end_index):
            row = self.frame.iloc[index]
            timestamp = self.frame.index[index]
            if index < self.start_index:
                self._update_cube_setups(index)
                self._update_liquidity_setups(index)
                continue
            self.risk.roll_day(timestamp)
            pending_before = self.pending
            self._process_active(index, row)
            if self.active is None and self.pending is pending_before:
                self._process_pending(index, row)
            if self.active is None and self.pending is None and index + 1 < self.end_index:
                self._generate_signals(index, row)
            self._append_curve(index, row)
        if self.active is not None:
            last_index = self.end_index - 1
            last_row = self.frame.iloc[last_index]
            self._close_active(float(last_row["close"]), "END_OF_DATA", 1.0, last_index, last_row)
            if self.curve:
                self.curve[-1]["equity"] = self.risk.equity
        equity_curve = pd.DataFrame(self.curve).set_index("time") if self.curve else pd.DataFrame()
        return {
            "trades": self.trades,
            "metrics": summarize_trades(self.trades, self.risk_config.initial_equity, equity_curve),
            "equity_curve": equity_curve,
            "rejections": dict(self.rejections),
            "start": self.frame.index[self.start_index],
            "end": self.frame.index[self.end_index - 1],
        }

    def _reject(self, reason: str):
        self.rejections[reason] += 1

    def _update_cube_setups(self, index: int) -> list[CubeSignal]:
        if "cube" not in self.config.models:
            return []
        signals = []
        for direction in ("LONG", "SHORT"):
            setup = self.cube_setups.get(direction)
            if setup is not None:
                signal = update_cube_setup(setup, self.frame, index, self.config.cube, self.config.atr_period)
                if signal is not None:
                    signals.append(signal)
                    del self.cube_setups[direction]
                elif index - setup.engulfing_index > self.config.cube.max_wait_bars:
                    del self.cube_setups[direction]
            if direction not in self.cube_setups:
                new_setup = detect_engulfing(self.frame, index, self.config.cube, self.config.atr_period)
                if new_setup is not None and new_setup.direction == direction:
                    self.cube_setups[direction] = new_setup
        return signals

    def _update_liquidity_setups(self, index: int) -> list[LiquiditySignal]:
        if "liquidity" not in self.config.models:
            return []
        signals = []
        for direction in ("LONG", "SHORT"):
            setup = self.liquidity_setups.get(direction)
            if setup is not None:
                signal = update_liquidity_setup(setup, self.frame, index, self.config.liquidity, self.config.atr_period)
                if signal is not None:
                    signals.append(signal)
                    del self.liquidity_setups[direction]
                elif index - setup.impulse_index > self.config.liquidity.max_wait_bars:
                    del self.liquidity_setups[direction]
            if direction not in self.liquidity_setups:
                new_setup = detect_liquidity_impulse(self.frame, index, self.config.liquidity, self.config.atr_period)
                if new_setup is not None and new_setup.direction == direction:
                    self.liquidity_setups[direction] = new_setup
        return signals

    def _generate_signals(self, index: int, row):
        cube_signals = self._update_cube_setups(index)
        liquidity_signals = self._update_liquidity_setups(index)
        if "cross" in self.config.models:
            signal = detect_cross(self.frame, index, self.config.cross, self.config.atr_period)
            if signal is not None:
                if not self._valid_limit(signal.direction, signal.entry, row):
                    self._reject("CROSS_INVALID_LIMIT")
                else:
                    self.pending = PendingOrder(
                        model="cross",
                        direction=signal.direction,
                        signal_index=index,
                        expire_index=index + self.config.cross_max_wait_bars,
                        limit_price=signal.entry,
                        cross=signal,
                    )
                    return
        if "cube" in self.config.models and cube_signals:
            signal = cube_signals[0]
            direction = "BUY" if signal.direction == "LONG" else "SELL"
            if signal.entry_mode == "limit" and not self._valid_limit(direction, signal.limit_price, row):
                self._reject("CUBE_INVALID_LIMIT")
                return
            self.pending = PendingOrder(
                model="cube",
                direction=direction,
                signal_index=index,
                expire_index=index + self.config.cube_order_expiry_bars if signal.entry_mode == "limit" else index + 1,
                limit_price=signal.limit_price,
                cube=signal,
            )
        if self.pending is None and "liquidity" in self.config.models and liquidity_signals:
            signal = liquidity_signals[0]
            if not self._valid_limit(signal.direction, signal.limit_price, row):
                self._reject("LIQUIDITY_INVALID_LIMIT")
                return
            self.pending = PendingOrder(
                model="liquidity",
                direction=signal.direction,
                signal_index=index,
                expire_index=index + self.config.liquidity_order_expiry_bars,
                limit_price=signal.limit_price,
                liquidity=signal,
            )

    def _valid_limit(self, direction: str, limit_price: float | None, row) -> bool:
        if limit_price is None or limit_price <= 0:
            return False
        if direction == "BUY":
            return limit_price < float(row["close"])
        return limit_price > float(row["close"])

    def _process_pending(self, index: int, row):
        pending = self.pending
        if pending is None:
            return
        raw_price = None
        if pending.limit_price is None:
            raw_price = float(row["open"])
        elif pending.direction == "BUY" and float(row["low"]) <= pending.limit_price:
            raw_price = min(float(row["open"]), pending.limit_price)
        elif pending.direction == "SELL" and float(row["high"]) >= pending.limit_price:
            raw_price = max(float(row["open"]), pending.limit_price)
        if raw_price is None:
            if index >= pending.expire_index:
                self.pending = None
                self._reject("ORDER_EXPIRED")
            return
        spread = _spread_for_bar(row, self.spec)
        if not self.risk.can_enter(self.frame.index[index], spread, self.spec):
            self.pending = None
            self._reject("RISK_BLOCKED")
            return
        actual_price = raw_price if pending.limit_price is not None else _apply_slippage(raw_price, pending.direction, self.spec, True)
        self._open_position(pending, raw_price, actual_price, index, row)
        self.pending = None

    def _open_position(self, pending: PendingOrder, raw_price: float, actual_price: float, index: int, row):
        if pending.reversal:
            risk_distance = pending.risk_distance
            if not risk_distance or risk_distance <= 0:
                self._reject("INVALID_REVERSAL_RISK")
                return
            stop = actual_price - _sign(pending.direction) * risk_distance * (pending.stop_r or 1.0)
            target = actual_price + _sign(pending.direction) * risk_distance * (pending.take_profit_r or 1.0)
            model = "cross_reversal"
            source = pending.cross
        elif pending.cross is not None:
            signal = pending.cross
            stop = signal.stop
            risk_distance = abs(actual_price - stop)
            if risk_distance <= 0:
                self._reject("INVALID_CROSS_RISK")
                return
            target = actual_price + _sign(pending.direction) * self.config.cross.take_profit_r * risk_distance
            model = "cross"
            source = signal
        elif pending.cube is not None:
            signal = pending.cube
            stop = signal.stop
            if abs(actual_price - stop) <= 0:
                self._reject("INVALID_CUBE_RISK")
                return
            target = actual_price + _sign(pending.direction) * signal.target_offset
            model = "cube"
            source = signal
        elif pending.liquidity is not None:
            signal = pending.liquidity
            stop = signal.stop
            if abs(actual_price - stop) <= 0:
                self._reject("INVALID_LIQUIDITY_RISK")
                return
            target = actual_price + _sign(pending.direction) * signal.target_offset
            model = "liquidity"
            source = signal
        else:
            self._reject("UNKNOWN_ORDER")
            return
        if not self._valid_position_prices(pending.direction, actual_price, stop, target):
            self._reject("INVALID_POSITION_LEVELS")
            return
        volume = self._calculate_volume(actual_price, stop, row, index)
        if volume is None:
            self._reject("VOLUME_RISK_BLOCKED")
            return
        self.position_counter += 1
        atr = atr_at(self.frame, index, self.config.atr_period)
        self.active = ActivePosition(
            position_id=self.position_counter,
            model=model,
            direction=pending.direction,
            entry_price=actual_price,
            raw_entry_price=raw_price,
            stop=stop,
            target=target,
            volume=volume,
            remaining_volume=volume,
            entry_index=index,
            entry_time=self.frame.index[index],
            source=source,
            atr=atr,
            trail=actual_price,
            reversal_used=pending.reversal or pending.reversal_used,
            breakout_level=pending.cross.breakout_level if pending.cross is not None else 0.0,
        )

    def _valid_position_prices(self, direction: str, entry: float, stop: float, target: float) -> bool:
        if direction == "BUY":
            return stop < entry < target
        return target < entry < stop

    def _calculate_volume(self, entry: float, stop: float, row, index: int) -> float | None:
        spread = _spread_for_bar(row, self.spec)
        if not self.risk.can_enter(self.frame.index[index], spread, self.spec):
            return None
        stop_distance = abs(entry - stop) / self.spec.tick_size
        if stop_distance <= 0:
            return None
        entry_value = _price_value(entry, 1.0, self.spec)
        risk_per_lot = (
            stop_distance * self.spec.tick_value
            + self.spec.spread_ticks * self.spec.tick_value
            + 2 * (self.spec.commission_bps + self.spec.slippage_bps) / 10000 * entry_value
        )
        if risk_per_lot <= 0:
            return None
        risk_money = self.risk.equity * self.risk_config.risk_percent / 100
        raw_volume = risk_money / risk_per_lot
        volume = math.floor((raw_volume + 1e-12) / self.spec.volume_step) * self.spec.volume_step
        volume = min(self.spec.max_volume, volume)
        if volume < self.spec.min_volume:
            return None
        return round(volume, 8)

    def _process_active(self, index: int, row):
        active = self.active
        if active is None:
            return
        if active.model == "cross_reversal":
            reason = self._exit_reason(active, row, "TP")
            if reason is not None:
                raw_exit = active.stop if reason == "SL" else active.target
                self._close_active(raw_exit, reason, 1.0, index, row)
            return
        if active.partial_done:
            self._process_remaining_position(active, index, row)
            return
        reason = self._exit_reason(active, row, "TP1")
        if reason == "SL":
            reversal_context = None
            if active.model == "cross" and self.config.cross.reversal and not active.reversal_used:
                reversal_context = (
                    active.source,
                    active.direction,
                    abs(active.entry_price - active.stop),
                )
            self._close_active(active.stop, "SL", 1.0, index, row)
            if reversal_context is not None:
                source, original_direction, risk_distance = reversal_context
                self._create_cross_reversal(source, original_direction, risk_distance, index)
            return
        if reason == "TP1":
            if active.model == "cross":
                fraction = self.config.cross.partial_fraction
            elif active.model == "cube":
                fraction = self.config.cube.partial_fraction
            else:
                fraction = self.config.liquidity.partial_fraction
            self._close_active(active.target, "TP1", fraction, index, row)
            if self.active is not None:
                self.active.partial_done = True
                self.active.stop = self.active.entry_price
                self.active.trail = self.active.entry_price
                self.active.target = None

    def _create_cross_reversal(self, source, original_direction: str, risk_distance: float, index: int):
        if not isinstance(source, CrossSignal) or risk_distance <= 0 or source.breakout_level <= 0:
            self._reject("INVALID_REVERSAL_RISK")
            return
        direction = "SELL" if original_direction == "BUY" else "BUY"
        limit_price = source.breakout_level
        if not self._valid_limit(direction, limit_price, self.frame.iloc[index]):
            self._reject("REVERSAL_INVALID_LIMIT")
            return
        self.pending = PendingOrder(
            model="cross_reversal",
            direction=direction,
            signal_index=index,
            expire_index=index + self.config.cross_max_wait_bars,
            limit_price=limit_price,
            reversal=True,
            reversal_used=True,
            risk_distance=risk_distance,
            take_profit_r=self.config.cross.reversal_target_r,
            stop_r=self.config.cross.reversal_stop_r,
            cross=source,
        )

    def _process_remaining_position(self, active: ActivePosition, index: int, row):
        if self._exit_reason(active, row, "TP") == "SL":
            self._close_active(active.stop, "BREAKEVEN_SL", 1.0, index, row)
            return
        if active.model == "cross":
            return
        trail_mult = self.config.cube.trail_atr_mult if active.model == "cube" else self.config.liquidity.trail_atr_mult
        if trail_mult <= 0:
            return
        atr = atr_at(self.frame, index, self.config.atr_period)
        if atr <= 0:
            return
        if active.direction == "BUY":
            active.trail = max(active.entry_price, float(row["close"]) - atr * trail_mult)
        else:
            active.trail = min(active.entry_price, float(row["close"]) + atr * trail_mult)
        active.stop = active.trail

    def _exit_reason(self, active: ActivePosition, row, target_reason: str) -> str | None:
        if active.direction == "BUY":
            if float(row["low"]) <= active.stop:
                return "SL"
            if active.target is not None and float(row["high"]) >= active.target:
                return target_reason
        else:
            if float(row["high"]) >= active.stop:
                return "SL"
            if active.target is not None and float(row["low"]) <= active.target:
                return target_reason
        return None

    def _close_active(self, raw_exit: float, reason: str, fraction: float, index: int, row):
        active = self.active
        if active is None:
            return
        closed_volume = active.remaining_volume * fraction
        if closed_volume <= 0:
            return
        actual_exit = _apply_slippage(raw_exit, active.direction, self.spec, False)
        sign = _sign(active.direction)
        gross = sign * (raw_exit - active.raw_entry_price) * closed_volume / self.spec.tick_size * self.spec.tick_value
        entry_slippage = abs(active.entry_price - active.raw_entry_price) / self.spec.tick_size * self.spec.tick_value * closed_volume
        exit_slippage = abs(actual_exit - raw_exit) / self.spec.tick_size * self.spec.tick_value * closed_volume
        spread_cost = self.spec.spread_ticks * self.spec.tick_value * closed_volume
        commission = (
            _price_value(active.raw_entry_price, closed_volume, self.spec)
            + _price_value(raw_exit, closed_volume, self.spec)
        ) * self.spec.commission_bps / 10000
        net = gross - spread_cost - commission - entry_slippage - exit_slippage
        entry_value = _price_value(active.raw_entry_price, closed_volume, self.spec)
        self.risk.register_pnl(net, self.frame.index[index])
        self.trades.append(
            {
                "position_id": active.position_id,
                "model": active.model,
                "direction": active.direction,
                "entry_time": active.entry_time,
                "exit_time": self.frame.index[index],
                "entry_price": active.entry_price,
                "exit_price": actual_exit,
                "raw_entry_price": active.raw_entry_price,
                "raw_exit_price": raw_exit,
                "volume": closed_volume,
                "gross_pnl": gross,
                "spread_cost": spread_cost,
                "commission": commission,
                "slippage_cost": entry_slippage + exit_slippage,
                "net_pnl": net,
                "return_pct": net / entry_value * 100 if entry_value > 0 else 0.0,
                "reason": reason,
                "partial": fraction < 1,
            }
        )
        active.remaining_volume -= closed_volume
        if active.remaining_volume <= 1e-10:
            self.active = None
        else:
            active.remaining_volume = round(active.remaining_volume, 8)

    def _append_curve(self, index: int, row):
        unrealized = 0.0
        if self.active is not None:
            unrealized = _sign(self.active.direction) * (float(row["close"]) - self.active.entry_price) * self.active.remaining_volume / self.spec.tick_size * self.spec.tick_value
        self.curve.append({"time": self.frame.index[index], "equity": self.risk.equity + unrealized})


def run_backtest(
    frame: pd.DataFrame,
    spec: InstrumentSpec,
    config: BacktestConfig | None = None,
    risk_config: RiskConfig | None = None,
    start_index: int = 0,
    end_index: int | None = None,
) -> dict:
    return BacktestEngine(frame, spec, config or BacktestConfig(), risk_config or RiskConfig(), start_index, end_index).run()


def walk_forward_backtest(
    frame: pd.DataFrame,
    spec: InstrumentSpec,
    candidates: list[BacktestConfig],
    risk_config: RiskConfig | None = None,
    fold_count: int = 4,
    min_selection_trades: int = 2,
) -> dict:
    if not candidates:
        raise ValueError("at least one parameter candidate is required")
    if fold_count < 1 or len(frame) < 100:
        raise ValueError("insufficient walk-forward data")
    risk_config = risk_config or RiskConfig()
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
            inner = run_backtest(frame, spec, candidate, risk_config, inner_start, fold_start)
            metrics = inner["metrics"]
            if metrics["trades"] < min_selection_trades:
                score = (-float("inf"), -float("inf"))
            else:
                score = (metrics["net_pnl_usdt"], metrics["profit_factor"])
            if best_score is None or score > best_score:
                best_score = score
                best_config = candidate
        outer = run_backtest(frame, spec, best_config, risk_config, fold_start, fold_end)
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
    return {"trades": all_trades, "metrics": metrics, "folds": fold_reports}
