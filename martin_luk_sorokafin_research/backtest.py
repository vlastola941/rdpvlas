from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from .filters import HybridFilterConfig, apply_hybrid_filters
from .indicators import ensure_indicators, prepare_frame
from .models import ModelConfig, Signal, generate_base_signals
from .pyramiding import PyramidingConfig, pyramid_add_quantity, pyramid_trigger_reached, weighted_entry
from .risk import AntiTiltConfig, SlowScaleConfig, RiskTracker, calculate_position_size


@dataclass(frozen=True)
class BacktestConfig:
    models: tuple[str, ...] = ("cube", "liquidity")
    filters: HybridFilterConfig = field(default_factory=HybridFilterConfig)
    initial_equity: float = 10000.0
    base_risk_pct: float = 1.0
    reduced_risk_pct: float = 0.5
    risk_win_streak: int = 3
    risk_equity_growth_pct: float = 5.0
    partial_ratio: float = 0.60
    use_breakeven: bool = True
    trail_atr: float = 1.5
    contract_size: float = 1.0
    volume_step: float = 0.001
    min_volume: float = 0.001
    max_volume: float = 100.0
    fee_bps: float = 0.0
    slippage_bps: float = 0.0
    max_drawdown_pct: float = 20.0
    max_daily_loss_pct: float = 5.0
    symbol: str = ""
    anti_tilt: AntiTiltConfig = field(default_factory=AntiTiltConfig)
    pyramiding: PyramidingConfig = field(default_factory=PyramidingConfig)
    spread_bps: float = 0.0

    def __post_init__(self):
        if not self.models or any(model not in {"cube", "liquidity"} for model in self.models):
            raise ValueError("invalid backtest models")
        if self.initial_equity <= 0 or self.base_risk_pct <= 0 or self.reduced_risk_pct <= 0 or self.reduced_risk_pct > self.base_risk_pct:
            raise ValueError("invalid backtest risk")
        if self.risk_win_streak < 1 or self.risk_equity_growth_pct < 0:
            raise ValueError("invalid slow-scale thresholds")
        if not 0 < self.partial_ratio < 1 or self.trail_atr < 0:
            raise ValueError("invalid exit configuration")
        if min(self.contract_size, self.volume_step, self.min_volume) <= 0 or self.max_volume < self.min_volume:
            raise ValueError("invalid instrument configuration")
        if min(self.fee_bps, self.slippage_bps, self.spread_bps) < 0 or self.max_drawdown_pct <= 0 or self.max_daily_loss_pct <= 0:
            raise ValueError("costs cannot be negative and risk limits must be positive")


@dataclass
class ActiveTrade:
    position_id: int
    model: str
    direction: str
    entry: float
    stop: float
    target: float | None
    quantity: float
    remaining: float
    entry_index: int
    risk_pct: float
    partial_done: bool = False
    pnl_accum: float = 0.0
    costs: float = 0.0
    target_offset: float = 0.0
    initial_entry: float = 0.0
    initial_stop: float = 0.0
    initial_quantity: float = 0.0
    pyramid_count: int = 0
    entry_costs: float = 0.0
    entry_slippage_costs: float = 0.0
    slippage_cost: float = 0.0
    entry_notional: float = 0.0


def _sign(direction: str) -> int:
    return 1 if direction == "LONG" else -1


def _index_timestamp(value) -> float:
    return float(pd.Timestamp(value).timestamp())


def summarize_trades(trades: list[dict], initial_equity: float, equity_curve: pd.DataFrame | None = None) -> dict:
    if not trades:
        return {
            "trades": 0,
            "round_trips": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "max_drawdown_pct": 0.0,
            "expectancy_usdt": 0.0,
            "sharpe": 0.0,
            "net_pnl_usdt": 0.0,
            "costs_usdt": 0.0,
            "slippage_usdt": 0.0,
            "total_costs_usdt": 0.0,
        }
    pnls = np.array([trade["net_pnl"] for trade in trades], dtype=float)
    if equity_curve is None or equity_curve.empty:
        values = np.concatenate([[initial_equity], initial_equity + np.cumsum(pnls)])
    else:
        values = np.concatenate([[initial_equity], equity_curve["equity"].to_numpy(dtype=float)])
    peaks = np.maximum.accumulate(values)
    drawdowns = np.divide(peaks - values, peaks, out=np.zeros_like(values), where=peaks > 0)
    gross_profit = float(pnls[pnls > 0].sum())
    gross_loss = float(-pnls[pnls < 0].sum())
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    returns = np.array([trade["return_pct"] for trade in trades], dtype=float)
    volatility = float(returns.std(ddof=1)) if len(returns) > 1 else 0.0
    sharpe = float(returns.mean() / volatility * np.sqrt(len(returns))) if volatility > 0 else 0.0
    return {
        "trades": len(trades),
        "round_trips": len(trades),
        "win_rate_pct": float((pnls > 0).mean() * 100),
        "profit_factor": float(profit_factor),
        "max_drawdown_pct": float(drawdowns.max() * 100),
        "expectancy_usdt": float(pnls.mean()),
        "sharpe": sharpe,
        "net_pnl_usdt": float(pnls.sum()),
        "costs_usdt": float(sum(trade.get("costs", 0.0) for trade in trades)),
        "slippage_usdt": float(sum(trade.get("slippage_cost", 0.0) for trade in trades)),
        "total_costs_usdt": float(
            sum(trade.get("costs", 0.0) + trade.get("slippage_cost", 0.0) for trade in trades)
        ),
    }


class BacktestEngine:
    def __init__(
        self,
        frame: pd.DataFrame,
        config: BacktestConfig,
        start_index: int = 0,
        end_index: int | None = None,
        option_levels=None,
    ):
        self.frame = ensure_indicators(prepare_frame(frame), config.filters.atr_period)
        self.config = config
        self.end_index = len(self.frame) if end_index is None else min(len(self.frame), end_index)
        self.start_index = max(0, start_index)
        if self.start_index >= self.end_index or self.end_index - self.start_index < 2:
            raise ValueError("insufficient backtest interval")
        self.work = self.frame.iloc[: self.end_index].copy()
        self.model_config = ModelConfig(atr_period=config.filters.atr_period, symbol=config.symbol)
        self.signals = generate_base_signals(self.work, config.models, self.model_config)
        self.tracker = RiskTracker(
            SlowScaleConfig(
                base_risk_pct=config.base_risk_pct,
                reduced_risk_pct=config.reduced_risk_pct,
                win_streak=config.risk_win_streak,
                equity_growth_pct=config.risk_equity_growth_pct,
            ),
            config.initial_equity,
            config.anti_tilt,
        )
        self.equity = config.initial_equity
        self.peak_equity = config.initial_equity
        self.day_start_equity = config.initial_equity
        self.current_day = None
        self.active: ActiveTrade | None = None
        self.pyramid_pending: int | None = None
        self.position_counter = 0
        self.trades: list[dict] = []
        self.pyramid_events: list[dict] = []
        self.curve: list[dict] = []
        self.rejections: Counter = Counter()
        self.option_levels = option_levels
        self.approved: dict[int, Signal] = {}
        self._approve_signals()

    def _approve_signals(self):
        for signal in self.signals:
            execution_index = signal.signal_index + 1
            if execution_index < self.start_index or execution_index >= self.end_index:
                continue
            if execution_index in self.approved:
                self.rejections["DUPLICATE_SIGNAL"] += 1
                continue
            decision = apply_hybrid_filters(
                self.work,
                signal,
                self.config.filters,
                self.option_levels,
                now=_index_timestamp(self.work.index[signal.signal_index]),
                stop=signal.stop,
            )
            if not decision.allowed:
                self.rejections.update(decision.reasons or ("FILTER",))
                continue
            self.approved[execution_index] = signal

    def _roll_day(self, timestamp):
        day = pd.Timestamp(timestamp).date()
        if self.current_day != day:
            self.current_day = day
            self.day_start_equity = self.equity

    def _risk_allowed(self, timestamp) -> bool:
        self._roll_day(timestamp)
        if self.equity <= 0 or self.day_start_equity <= 0 or self.peak_equity <= 0:
            return False
        daily_loss = (self.day_start_equity - self.equity) / self.day_start_equity * 100
        drawdown = (self.peak_equity - self.equity) / self.peak_equity * 100
        return daily_loss < self.config.max_daily_loss_pct and drawdown < self.config.max_drawdown_pct

    def _entry_price(self, raw_price: float, direction: str) -> float:
        if not self.config.slippage_bps:
            return raw_price
        return raw_price * (1 + _sign(direction) * self.config.slippage_bps / 10000)

    def _exit_price(self, raw_price: float, direction: str) -> float:
        if not self.config.slippage_bps:
            return raw_price
        return raw_price * (1 - _sign(direction) * self.config.slippage_bps / 10000)

    def _register_exit(self, trade: ActiveTrade, exit_price: float, quantity: float):
        raw_exit = float(exit_price)
        actual_exit = self._exit_price(raw_exit, trade.direction)
        open_quantity = trade.remaining
        fraction = min(1.0, max(0.0, quantity / open_quantity)) if open_quantity > 0 else 0.0
        allocated_entry_costs = trade.entry_costs * fraction
        allocated_entry_slippage = trade.entry_slippage_costs * fraction
        trade.entry_costs -= allocated_entry_costs
        trade.entry_slippage_costs -= allocated_entry_slippage
        exit_notional = actual_exit * quantity * self.config.contract_size
        exit_costs = exit_notional * (self.config.fee_bps + self.config.spread_bps) / 10000
        gross = _sign(trade.direction) * (actual_exit - trade.entry) * quantity * self.config.contract_size
        pnl = gross - allocated_entry_costs - exit_costs
        slippage = allocated_entry_slippage + abs(actual_exit - raw_exit) * quantity * self.config.contract_size
        self.equity += pnl
        self.tracker.sync_equity(self.equity)
        self.peak_equity = max(self.peak_equity, self.equity)
        trade.pnl_accum += pnl
        trade.costs += allocated_entry_costs + exit_costs
        trade.slippage_cost += slippage
        trade.remaining = max(0.0, trade.remaining - quantity)
        if trade.remaining > 1e-12:
            return False
        trade.remaining = 0.0
        trade.entry_costs = 0.0
        trade.entry_slippage_costs = 0.0
        self.tracker.register_round_trip(trade.pnl_accum)
        denominator = trade.entry_notional or trade.entry * trade.quantity * self.config.contract_size
        self.trades.append(
            {
                "position_id": trade.position_id,
                "model": trade.model,
                "direction": trade.direction,
                "entry_price": trade.entry,
                "exit_price": actual_exit,
                "raw_exit_price": raw_exit,
                "net_pnl": trade.pnl_accum,
                "return_pct": trade.pnl_accum / denominator * 100 if denominator > 0 else 0.0,
                "risk_pct": trade.risk_pct,
                "costs": trade.costs,
                "slippage_cost": trade.slippage_cost,
                "total_costs": trade.costs + trade.slippage_cost,
                "quantity": trade.quantity,
                "entry_notional": trade.entry_notional,
                "initial_entry": trade.initial_entry or trade.entry,
                "average_entry": trade.entry,
                "pyramid_count": trade.pyramid_count,
            }
        )
        self.active = None
        return True

    def _close_full(self, trade: ActiveTrade, exit_price: float):
        self._register_exit(trade, exit_price, trade.remaining)

    def _partial(self, trade: ActiveTrade, target: float):
        quantity = trade.remaining * self.config.partial_ratio
        quantity = math.floor((quantity + 1e-12) / self.config.volume_step) * self.config.volume_step
        if quantity < self.config.min_volume or trade.remaining - quantity < self.config.min_volume:
            quantity = trade.remaining
        self._register_exit(trade, target, quantity)
        if self.active is None:
            return
        trade.partial_done = True
        trade.target = None
        if self.config.use_breakeven:
            trade.stop = trade.entry
        trade.remaining = max(0.0, trade.remaining)

    def _stop_exit(self, trade: ActiveTrade, row) -> float:
        if trade.direction == "LONG":
            return min(float(row["open"]), trade.stop)
        return max(float(row["open"]), trade.stop)

    def _manage_active(self, index: int) -> bool:
        trade = self.active
        if trade is None:
            return False
        row = self.work.iloc[index]
        if not trade.partial_done and trade.target is not None:
            if trade.direction == "LONG":
                stopped = float(row["low"]) <= trade.stop
                targeted = float(row["high"]) >= trade.target
            else:
                stopped = float(row["high"]) >= trade.stop
                targeted = float(row["low"]) <= trade.target
            if stopped:
                self._close_full(trade, self._stop_exit(trade, row))
                return True
            if targeted:
                self._partial(trade, trade.target)
                if self.active is None:
                    return True
        if trade.partial_done and self.config.trail_atr > 0 and index > 0:
            atr_value = float(self.work.iloc[index - 1]["atr"])
            if atr_value > 0:
                if trade.direction == "LONG":
                    candidate = max(trade.entry, float(row["close"]) - self.config.trail_atr * atr_value)
                    trade.stop = max(trade.stop, candidate)
                else:
                    candidate = min(trade.entry, float(row["close"]) + self.config.trail_atr * atr_value)
                    trade.stop = min(trade.stop, candidate)
        if trade.direction == "LONG":
            stopped = float(row["low"]) <= trade.stop
        else:
            stopped = float(row["high"]) >= trade.stop
        if stopped:
            self._close_full(trade, self._stop_exit(trade, row))
            return True
        return False

    def _open_signal(self, index: int):
        signal = self.approved.get(index)
        if signal is None or self.active is not None:
            return
        row = self.work.iloc[index]
        raw_entry = float(row["open"])
        entry = self._entry_price(raw_entry, signal.direction)
        stop = signal.stop
        target = entry + _sign(signal.direction) * signal.target_offset
        if entry <= 0 or stop <= 0 or target <= 0:
            self.rejections["INVALID_LEVELS"] += 1
            return
        if signal.direction == "LONG" and not stop < entry < target:
            self.rejections["INVALID_LEVELS"] += 1
            return
        if signal.direction == "SHORT" and not target < entry < stop:
            self.rejections["INVALID_LEVELS"] += 1
            return
        if self.config.filters.use_option_levels:
            decision = apply_hybrid_filters(
                self.work,
                signal,
                self.config.filters,
                self.option_levels,
                now=_index_timestamp(self.work.index[signal.signal_index]),
                entry=entry,
                stop=stop,
            )
            if not decision.allowed:
                self.rejections.update(decision.reasons or ("FILTER",))
                return
        if not self._risk_allowed(self.work.index[index]):
            self.rejections["RISK_BLOCKED"] += 1
            return
        risk_pct = self.tracker.risk_percent(use_slow_scale=self.config.filters.use_slow_scale_risk)
        quantity = calculate_position_size(
            self.equity,
            entry,
            stop,
            risk_pct,
            self.config.contract_size,
            self.config.volume_step,
            self.config.min_volume,
            self.config.max_volume,
            self.config.fee_bps,
            self.config.slippage_bps,
            self.config.spread_bps,
        )
        if quantity <= 0:
            self.rejections["INVALID_VOLUME"] += 1
            return
        entry_notional = entry * quantity * self.config.contract_size
        entry_costs = entry_notional * (self.config.fee_bps + self.config.spread_bps) / 10000
        entry_slippage_costs = abs(entry - raw_entry) * quantity * self.config.contract_size
        self.position_counter += 1
        self.active = ActiveTrade(
            position_id=self.position_counter,
            model=signal.model,
            direction=signal.direction,
            entry=entry,
            stop=stop,
            target=target,
            quantity=quantity,
            remaining=quantity,
            entry_index=index,
            risk_pct=risk_pct,
            target_offset=signal.target_offset,
            initial_entry=entry,
            initial_stop=stop,
            initial_quantity=quantity,
            entry_costs=entry_costs,
            entry_slippage_costs=entry_slippage_costs,
            entry_notional=entry_notional,
        )

    def _evaluate_pyramid(self, index: int):
        trade = self.active
        config = self.config.pyramiding
        if trade is None or not config.enabled or trade.partial_done or trade.pyramid_count >= config.max_additions or self.pyramid_pending is not None:
            return
        if index <= trade.entry_index or index <= 0:
            return
        row = self.work.iloc[index]
        atr_value = float(self.work.iloc[index - 1]["atr"])
        extreme = float(row["high"] if trade.direction == "LONG" else row["low"])
        reference_entry = trade.initial_entry or trade.entry
        reference_stop = trade.initial_stop or trade.stop
        if pyramid_trigger_reached(trade.direction, reference_entry, reference_stop, extreme, atr_value, config) and index + 1 < self.end_index:
            self.pyramid_pending = index + 1

    def _execute_pyramid(self, index: int):
        trade = self.active
        config = self.config.pyramiding
        if trade is None or not config.enabled or trade.partial_done or trade.pyramid_count >= config.max_additions:
            return
        row = self.work.iloc[index]
        raw_add_price = float(row["open"])
        add_price = self._entry_price(raw_add_price, trade.direction)
        atr_value = float(self.work.iloc[index - 1]["atr"]) if index > 0 else 0.0
        reference_entry = trade.initial_entry or trade.entry
        reference_stop = trade.initial_stop or trade.stop
        if not pyramid_trigger_reached(trade.direction, reference_entry, reference_stop, add_price, atr_value, config):
            self.rejections["PYRAMID_TRIGGER_LOST"] += 1
            return
        if not self._risk_allowed(self.work.index[index]):
            self.rejections["PYRAMID_RISK_BLOCKED"] += 1
            return
        quantity = pyramid_add_quantity(trade.initial_quantity, config, self.config.volume_step)
        quantity = min(quantity, self.config.max_volume - trade.remaining)
        if quantity < self.config.min_volume:
            self.rejections["PYRAMID_INVALID_VOLUME"] += 1
            return
        risk_pct = self.tracker.risk_percent(use_slow_scale=self.config.filters.use_slow_scale_risk)
        risk_quantity = calculate_position_size(
            self.equity,
            add_price,
            trade.initial_stop,
            risk_pct,
            self.config.contract_size,
            self.config.volume_step,
            self.config.min_volume,
            self.config.max_volume,
            self.config.fee_bps,
            self.config.slippage_bps,
            self.config.spread_bps,
        )
        quantity = min(quantity, risk_quantity)
        if quantity < self.config.min_volume or trade.remaining + quantity > self.config.max_volume + 1e-12:
            self.rejections["PYRAMID_RISK_BLOCKED"] += 1
            return
        add_notional = add_price * quantity * self.config.contract_size
        trade.entry_costs += add_notional * (self.config.fee_bps + self.config.spread_bps) / 10000
        trade.entry_slippage_costs += abs(add_price - raw_add_price) * quantity * self.config.contract_size
        trade.entry_notional += add_notional
        average = weighted_entry(trade.entry, trade.remaining, add_price, quantity)
        entry_before = trade.entry
        total = trade.remaining + quantity
        trade.entry = average
        trade.quantity = total
        trade.remaining = total
        trade.stop = average
        trade.target = average + _sign(trade.direction) * trade.target_offset
        trade.pyramid_count += 1
        self.pyramid_events.append(
            {
                "position_id": trade.position_id,
                "execution_index": index,
                "trigger_index": index - 1,
                "entry_before": entry_before,
                "add_price": add_price,
                "entry_after": average,
                "stop_after": trade.stop,
                "added_quantity": quantity,
                "total_quantity": total,
            }
        )

    def _append_curve(self, index: int):
        self.curve.append({"time": self.work.index[index], "equity": self.equity})

    def run(self) -> dict:
        for index in range(self.start_index, self.end_index):
            if self.active is not None and self.pyramid_pending == index:
                self._execute_pyramid(index)
                self.pyramid_pending = None
            closed = self._manage_active(index) if self.active is not None else False
            if self.active is None:
                self.pyramid_pending = None
            if not closed and self.active is None:
                self._open_signal(index)
            if self.active is not None and self.active.entry_index < index:
                self._evaluate_pyramid(index)
            self._append_curve(index)
        if self.active is not None:
            last_index = self.end_index - 1
            self._close_full(self.active, float(self.work.iloc[last_index]["close"]))
            if self.curve:
                self.curve[-1]["equity"] = self.equity
        equity_curve = pd.DataFrame(self.curve).set_index("time") if self.curve else pd.DataFrame()
        return {
            "trades": self.trades,
            "pyramid_events": self.pyramid_events,
            "metrics": summarize_trades(self.trades, self.config.initial_equity, equity_curve),
            "equity_curve": equity_curve,
            "rejections": dict(self.rejections),
            "start": self.work.index[self.start_index],
            "end": self.work.index[self.end_index - 1],
        }


def run_backtest(
    frame: pd.DataFrame,
    config: BacktestConfig | None = None,
    start_index: int = 0,
    end_index: int | None = None,
    option_levels=None,
) -> dict:
    return BacktestEngine(frame, config or BacktestConfig(), start_index, end_index, option_levels).run()


def walk_forward(
    frame: pd.DataFrame,
    config: BacktestConfig | None = None,
    folds: int = 3,
    option_levels=None,
) -> list[dict]:
    config = config or BacktestConfig()
    data = prepare_frame(frame)
    if folds < 1 or len(data) < folds * 2:
        raise ValueError("invalid walk-forward fold count")
    boundaries = [round(index * len(data) / folds) for index in range(folds + 1)]
    results = []
    for fold in range(folds):
        start, end = boundaries[fold], boundaries[fold + 1]
        if end - start < 2:
            continue
        result = run_backtest(data, config, start, end, option_levels)
        results.append(
            {
                "fold": fold + 1,
                "start": str(result["start"]),
                "end": str(result["end"]),
                "metrics": result["metrics"],
                "trades": result["trades"],
                "pyramid_events": result["pyramid_events"],
                "rejections": result["rejections"],
            }
        )
    return results


def aggregate_walk_forward(results: list[dict]) -> dict:
    if not results:
        return {
            "folds": 0,
            "trades": 0,
            "profit_factor": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe": 0.0,
            "positive_folds": 0,
            "negative_folds": 0,
            "fold_net_pnl_usdt": [],
        }
    metrics = [result["metrics"] for result in results]
    trades = [trade for result in results for trade in result["trades"]]
    pooled = summarize_trades(trades, 10000.0) if trades else {"profit_factor": 0.0, "max_drawdown_pct": 0.0}
    return {
        "folds": len(results),
        "trades": sum(item["trades"] for item in metrics),
        "net_pnl_usdt": sum(item["net_pnl_usdt"] for item in metrics),
        "profit_factor": float(np.mean([item["profit_factor"] for item in metrics])),
        "pooled_profit_factor": pooled["profit_factor"],
        "max_drawdown_pct": max(item["max_drawdown_pct"] for item in metrics),
        "win_rate_pct": float(np.mean([item["win_rate_pct"] for item in metrics])),
        "expectancy_usdt": float(np.mean([item["expectancy_usdt"] for item in metrics])),
        "sharpe": float(np.mean([item.get("sharpe", 0.0) for item in metrics])),
        "positive_folds": sum(item["net_pnl_usdt"] > 0 for item in metrics),
        "negative_folds": sum(item["net_pnl_usdt"] < 0 for item in metrics),
        "fold_net_pnl_usdt": [item["net_pnl_usdt"] for item in metrics],
        "total_costs_usdt": sum(item.get("total_costs_usdt", item.get("costs_usdt", 0.0)) for item in metrics),
    }
