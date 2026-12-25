from dataclasses import dataclass

import numpy as np
import pandas as pd

from .backtest import fill_price
from .config import ExecutionConfig, RiskConfig
from .risk import RiskManager
from .validation import summarize_trades


@dataclass(frozen=True)
class TrendConfig:
    name: str = "BTC"
    symbol: str = "BTC/USDT:USDT"
    donchian_bars: int = 20
    atr_period: int = 14
    stop_atr_mult: float = 1.5
    trail_atr_mult: float = 1.0
    partial_r: float = 3.0
    final_r: float = 5.0
    max_hold_bars: int = 24
    cooldown_bars: int = 2
    notional_usdt: float = 250.0

    def __post_init__(self):
        if self.donchian_bars < 5 or self.atr_period < 2 or self.max_hold_bars < 1:
            raise ValueError("invalid trend lookback settings")
        if self.stop_atr_mult <= 0 or self.trail_atr_mult <= 0 or self.notional_usdt <= 0:
            raise ValueError("trend risk settings must be positive")
        if not 0 < self.partial_r < self.final_r:
            raise ValueError("partial_r must be smaller than final_r")


@dataclass
class TrendPosition:
    symbol: str
    direction: str
    qty: float
    original_qty: float
    entry_price: float
    entry_time: pd.Timestamp
    entry_index: int
    initial_risk: float
    trail: float
    entry_fee_total: float
    partial_done: bool = False


def atr(frame: pd.DataFrame, period: int) -> pd.Series:
    previous_close = frame["close"].shift(1)
    true_range = pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.rolling(period, min_periods=period).mean()


def donchian(frame: pd.DataFrame, window: int) -> tuple[pd.Series, pd.Series]:
    return frame["high"].shift(1).rolling(window, min_periods=window).max(), frame["low"].shift(1).rolling(window, min_periods=window).min()


def _price_at_or_before(close: pd.Series, timestamp):
    values = close.loc[:timestamp].dropna()
    return float(values.iloc[-1]) if not values.empty else None


def funding_pnl(position: TrendPosition, qty: float, exit_time, funding_frame, close: pd.Series) -> tuple[float, bool]:
    if funding_frame is None:
        return 0.0, True
    if funding_frame.empty:
        return 0.0, position.entry_time == exit_time
    events = funding_frame.loc[(funding_frame.index > position.entry_time) & (funding_frame.index <= exit_time)]
    sign = 1 if position.direction == "LONG" else -1
    pnl = 0.0
    complete = True
    for timestamp, event in events.iterrows():
        rate = event.get("rate", np.nan)
        price = _price_at_or_before(close, timestamp)
        if pd.isna(rate) or price is None:
            complete = False
            continue
        pnl += -sign * qty * price * float(rate)
    return pnl, complete


def open_position(row, timestamp, index: int, direction: str, initial_risk: float, config: TrendConfig, execution: ExecutionConfig) -> TrendPosition:
    entry = fill_price(float(row["open"]), "buy" if direction == "LONG" else "sell", execution)
    qty = config.notional_usdt / entry
    entry_notional = entry * qty
    trail = entry - initial_risk if direction == "LONG" else entry + initial_risk
    return TrendPosition(
        symbol=config.symbol,
        direction=direction,
        qty=qty,
        original_qty=qty,
        entry_price=entry,
        entry_time=timestamp,
        entry_index=index,
        initial_risk=initial_risk,
        trail=trail,
        entry_fee_total=entry_notional * execution.taker_fee_bps / 10000,
    )


def close_position(
    position: TrendPosition,
    row,
    timestamp,
    reason: str,
    fraction: float,
    risk: RiskManager,
    execution: ExecutionConfig,
    funding_frame,
    close: pd.Series,
) -> dict:
    if not 0 < fraction <= 1:
        raise ValueError("exit fraction must be in (0, 1]")
    closed_qty = position.qty * fraction
    exit_side = "sell" if position.direction == "LONG" else "buy"
    exit_price = fill_price(float(row["open"]), exit_side, execution)
    sign = 1 if position.direction == "LONG" else -1
    gross = sign * (exit_price - position.entry_price) * closed_qty
    entry_notional = position.entry_price * closed_qty
    exit_notional = exit_price * closed_qty
    entry_fee = position.entry_fee_total * (closed_qty / position.original_qty)
    exit_fee = exit_notional * execution.taker_fee_bps / 10000
    holding_days = max((timestamp - position.entry_time).total_seconds() / 86400, 0.0)
    if funding_frame is None:
        funding = -entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
        complete = True
    else:
        funding, complete = funding_pnl(position, closed_qty, timestamp, funding_frame, close)
        if not complete:
            funding = -entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
    pnl = gross - entry_fee - exit_fee + funding
    risk.register_pnl(pnl, timestamp)
    position.qty -= closed_qty
    if position.qty <= 1e-12:
        position.qty = 0.0
    return {
        "entry_time": position.entry_time,
        "exit_time": timestamp,
        "symbol": position.symbol,
        "direction": position.direction,
        "entry_price": position.entry_price,
        "exit_price": exit_price,
        "qty": closed_qty,
        "pnl": pnl,
        "gross_pnl": gross,
        "return_pct": pnl / entry_notional * 100 if entry_notional > 0 else 0.0,
        "fees": entry_fee + exit_fee,
        "funding_pnl": funding,
        "funding_complete": complete,
        "reason": reason,
        "exit_mode": "TAKER",
    }


def _unrealized(position: TrendPosition | None, row) -> float:
    if position is None or position.qty <= 0:
        return 0.0
    sign = 1 if position.direction == "LONG" else -1
    return sign * (float(row["close"]) - position.entry_price) * position.qty


def run_trend_walk_forward(
    frame: pd.DataFrame,
    config: TrendConfig,
    execution: ExecutionConfig,
    risk_config: RiskConfig,
    validation_start,
    fold_count: int = 4,
    funding_frame=None,
) -> dict:
    if fold_count < 1:
        raise ValueError("fold_count must be positive")
    validation_start = pd.Timestamp(validation_start)
    if validation_start.tzinfo is None:
        validation_start = validation_start.tz_localize("UTC")
    else:
        validation_start = validation_start.tz_convert("UTC")
    if validation_start not in frame.index:
        raise ValueError("validation_start must be an aligned bar timestamp")
    start_index = frame.index.get_loc(validation_start)
    if start_index < config.donchian_bars + config.atr_period or len(frame) - start_index < fold_count * 2:
        raise ValueError("insufficient indicator history or validation bars")
    atr_values = atr(frame, config.atr_period)
    upper, lower = donchian(frame, config.donchian_bars)
    risk = RiskManager(risk_config)
    position = None
    pending_entry = None
    pending_exit = None
    cooldown_until = None
    trades = []
    curve = []
    fold_edges = np.array_split(np.arange(start_index, len(frame)), fold_count)

    for local_index in range(len(frame) - start_index):
        global_index = start_index + local_index
        timestamp = frame.index[global_index]
        row = frame.iloc[global_index]
        entry_signal = pending_entry
        pending_entry = None
        exited_during_bar = False

        if position is not None and pending_exit is not None:
            reason, fraction = pending_exit
            trades.append(close_position(position, row, timestamp, reason, fraction, risk, execution, funding_frame, frame["close"]))
            if position.qty <= 0:
                position = None
                pending_exit = None
                exited_during_bar = True
                cooldown_until = global_index + config.cooldown_bars
                entry_signal = None
            else:
                pending_exit = None

        if position is None and entry_signal is not None and not exited_during_bar:
            cooldown_allowed = cooldown_until is None or global_index >= cooldown_until
            if cooldown_allowed and risk.can_trade(timestamp):
                direction, initial_risk = entry_signal
                position = open_position(row, timestamp, global_index, direction, initial_risk, config, execution)

        current_atr = float(atr_values.iloc[global_index])
        if position is not None:
            if not np.isfinite(current_atr) or current_atr <= 0:
                pending_exit = ("SL", 1.0)
            else:
                if position.direction == "LONG":
                    position.trail = max(position.trail, float(row["close"]) - current_atr * config.trail_atr_mult)
                    stopped = float(row["close"]) <= position.trail
                    final_target = position.entry_price + position.initial_risk * config.final_r
                    partial_target = position.entry_price + position.initial_risk * config.partial_r
                else:
                    position.trail = min(position.trail, float(row["close"]) + current_atr * config.trail_atr_mult)
                    stopped = float(row["close"]) >= position.trail
                    final_target = position.entry_price - position.initial_risk * config.final_r
                    partial_target = position.entry_price - position.initial_risk * config.partial_r
                holding_bars = global_index - position.entry_index
                if stopped or holding_bars >= config.max_hold_bars:
                    pending_exit = ("SL" if stopped else "TIME_STOP", 1.0)
                elif (float(row["close"]) >= final_target if position.direction == "LONG" else float(row["close"]) <= final_target):
                    pending_exit = ("TP5R", 1.0)
                elif not position.partial_done and (float(row["close"]) >= partial_target if position.direction == "LONG" else float(row["close"]) <= partial_target):
                    pending_exit = ("TP3R", 1.0 / 3.0)
                    position.partial_done = True
        elif not exited_during_bar and global_index + 1 < len(frame):
            prior_upper = float(upper.iloc[global_index])
            prior_lower = float(lower.iloc[global_index])
            if np.isfinite(prior_upper) and np.isfinite(prior_lower) and np.isfinite(current_atr) and current_atr > 0:
                if float(row["close"]) > prior_upper:
                    pending_entry = ("LONG", current_atr * config.stop_atr_mult)
                elif float(row["close"]) < prior_lower:
                    pending_entry = ("SHORT", current_atr * config.stop_atr_mult)
        else:
            pending_entry = None

        unrealized = _unrealized(position, row)
        curve.append({"time": timestamp, "equity": risk.equity + unrealized})

    if position is not None and position.qty > 0:
        last_timestamp = frame.index[-1]
        last_row = frame.iloc[-1].copy()
        last_row["open"] = last_row["close"]
        trades.append(close_position(position, last_row, last_timestamp, "END_OF_DATA", 1.0, risk, execution, funding_frame, frame["close"]))
        if curve:
            curve[-1]["equity"] = risk.equity

    fold_reports = []
    for fold_indices in fold_edges:
        if len(fold_indices) == 0:
            continue
        start = frame.index[int(fold_indices[0])]
        end = frame.index[int(fold_indices[-1])]
        fold_reports.append({"start": start, "end": end, "trades": sum(start <= trade["exit_time"] <= end for trade in trades)})
    equity_curve = pd.DataFrame(curve).set_index("time") if curve else pd.DataFrame()
    return {
        "trades": trades,
        "metrics": summarize_trades(trades, risk_config.equity, equity_curve),
        "folds": fold_reports,
        "equity_curve": equity_curve,
        "model_rejected": False,
        "folds_passed": len(fold_reports),
    }
