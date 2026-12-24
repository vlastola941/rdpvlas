import numpy as np
import pandas as pd

from .config import ExecutionConfig, RiskConfig, StrategyConfig
from .risk import Position, RiskManager
from .strategy import add_indicators, generate_signals, in_session


def entry_price(raw_price: float, side: str, config: ExecutionConfig) -> float:
    if side == "LONG":
        return raw_price * (1 + config.slippage_bps / 10000)
    return raw_price * (1 - config.slippage_bps / 10000)


def exit_price(raw_price: float, side: str, config: ExecutionConfig) -> float:
    if side == "LONG":
        return raw_price * (1 - config.slippage_bps / 10000)
    return raw_price * (1 + config.slippage_bps / 10000)


def commission(price: float, quantity: float, config: ExecutionConfig) -> float:
    return price * quantity * config.commission_bps / 10000


def open_position(signal, raw_price: float, timestamp, risk: RiskManager, strategy_config: StrategyConfig, execution_config: ExecutionConfig):
    side = signal["side"]
    atr_value = float(signal["atr"])
    if not np.isfinite(atr_value) or atr_value <= 0:
        return None
    filled_entry = entry_price(raw_price, side, execution_config)
    risk_distance = atr_value * strategy_config.atr_sl_mult
    if side == "LONG":
        stop = filled_entry - risk_distance
        target = filled_entry + risk_distance * strategy_config.target_rr if strategy_config.target_rr is not None else float("inf")
        be_trigger = filled_entry + risk_distance * strategy_config.be_trigger_r
    else:
        stop = filled_entry + risk_distance
        target = filled_entry - risk_distance * strategy_config.target_rr if strategy_config.target_rr is not None else float("-inf")
        be_trigger = filled_entry - risk_distance * strategy_config.be_trigger_r
    quantity = risk.position_size(filled_entry, stop)
    if quantity <= 0:
        return None
    return Position(
        side=side,
        entry=filled_entry,
        quantity=quantity,
        initial_sl=stop,
        sl=stop,
        tp=target,
        be_trigger=be_trigger,
        atr=atr_value,
        entry_time=timestamp,
        extreme=filled_entry,
    )


def manage_bar(position: Position, row, strategy_config: StrategyConfig | None = None):
    if position.side == "LONG":
        if row["low"] <= position.sl:
            return position.sl, "SL"
        if row["high"] >= position.tp:
            return position.tp, "TP"
        position.extreme = max(position.extreme or position.entry, row["high"])
        if not position.be_moved and row["high"] >= position.be_trigger:
            position.sl = max(position.sl, position.entry)
            position.be_moved = True
        if strategy_config is not None and strategy_config.use_trailing and position.be_moved:
            trailing_stop = position.extreme - strategy_config.trail_atr_mult * position.atr
            position.sl = max(position.sl, position.entry, trailing_stop)
    else:
        if row["high"] >= position.sl:
            return position.sl, "SL"
        if row["low"] <= position.tp:
            return position.tp, "TP"
        position.extreme = min(position.extreme or position.entry, row["low"])
        if not position.be_moved and row["low"] <= position.be_trigger:
            position.sl = min(position.sl, position.entry)
            position.be_moved = True
        if strategy_config is not None and strategy_config.use_trailing and position.be_moved:
            trailing_stop = position.extreme + strategy_config.trail_atr_mult * position.atr
            position.sl = min(position.sl, position.entry, trailing_stop)
    return None


def close_position(position: Position, raw_price: float, timestamp, reason: str, risk: RiskManager, execution_config: ExecutionConfig):
    filled_exit = exit_price(raw_price, position.side, execution_config)
    direction = 1 if position.side == "LONG" else -1
    entry_commission = commission(position.entry, position.quantity, execution_config)
    exit_commission = commission(filled_exit, position.quantity, execution_config)
    pnl = (filled_exit - position.entry) * position.quantity * direction - entry_commission - exit_commission
    risk.register_pnl(pnl, timestamp)
    initial_risk = abs(position.entry - position.initial_sl) * position.quantity
    r_multiple = pnl / initial_risk if initial_risk > 0 else 0.0
    return {
        "entry_time": position.entry_time,
        "exit_time": timestamp,
        "side": position.side,
        "entry": position.entry,
        "exit": filled_exit,
        "quantity": position.quantity,
        "pnl": pnl,
        "r_multiple": r_multiple,
        "reason": reason,
    }


def calculate_metrics(trades: list[dict], initial_equity: float) -> dict:
    if not trades:
        return {
            "trades": 0,
            "total_return_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "profit_factor": 0.0,
            "win_rate_pct": 0.0,
            "expectancy_r": 0.0,
            "final_equity": initial_equity,
        }
    pnls = np.array([trade["pnl"] for trade in trades], dtype=float)
    r_values = np.array([trade["r_multiple"] for trade in trades], dtype=float)
    curve = np.concatenate([[initial_equity], initial_equity + np.cumsum(pnls)])
    peaks = np.maximum.accumulate(curve)
    drawdowns = (peaks - curve) / peaks
    gross_profit = pnls[pnls > 0].sum()
    gross_loss = -pnls[pnls < 0].sum()
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")
    return {
        "trades": len(trades),
        "total_return_pct": (curve[-1] / initial_equity - 1) * 100,
        "max_drawdown_pct": drawdowns.max() * 100,
        "profit_factor": profit_factor,
        "win_rate_pct": (pnls > 0).mean() * 100,
        "expectancy_r": r_values.mean(),
        "final_equity": curve[-1],
    }


def run_backtest(
    frame: pd.DataFrame,
    strategy_config: StrategyConfig | None = None,
    risk_config: RiskConfig | None = None,
    execution_config: ExecutionConfig | None = None,
    signals: pd.DataFrame | None = None,
    entry_not_before=None,
) -> dict:
    strategy_config = strategy_config or StrategyConfig()
    risk_config = risk_config or RiskConfig()
    execution_config = execution_config or ExecutionConfig()
    data = frame.copy().sort_index()
    if data.empty:
        raise ValueError("OHLCV data is empty")
    indicator_frame = add_indicators(data, strategy_config)
    signal_frame = generate_signals(data, strategy_config) if signals is None else signals.copy().sort_index()
    risk = RiskManager(risk_config)
    position = None
    pending_signal = None
    exit_pending = False
    trades = []
    curve = []
    last_exit_index = -2

    for index in range(len(data)):
        timestamp = data.index[index]
        row = data.iloc[index]
        exited_during_bar = False

        if position is not None and exit_pending:
            trades.append(close_position(position, row["open"], timestamp, "EMA exit", risk, execution_config))
            position = None
            exit_pending = False
            exited_during_bar = True
            last_exit_index = index

        if position is None and pending_signal is not None and not exited_during_bar:
            signal = pending_signal
            pending_signal = None
            if index <= last_exit_index + 1:
                signal = None
            entry_allowed = entry_not_before is None or timestamp >= entry_not_before
            if signal is not None and entry_allowed and in_session(timestamp, strategy_config) and risk.can_trade(timestamp):
                position = open_position(signal, row["open"], timestamp, risk, strategy_config, execution_config)

        if position is not None:
            managed_exit = manage_bar(position, row, strategy_config)
            if managed_exit is not None:
                raw_exit, reason = managed_exit
                trades.append(close_position(position, raw_exit, timestamp, reason, risk, execution_config))
                position = None
                exited_during_bar = True
                last_exit_index = index

        if position is not None and strategy_config.use_ema_exit:
            fast_ema = indicator_frame.iloc[index]["fast_ema"]
            if not pd.isna(fast_ema):
                if position.side == "LONG" and row["close"] < fast_ema:
                    exit_pending = True
                elif position.side == "SHORT" and row["close"] > fast_ema:
                    exit_pending = True

        if position is None and not exited_during_bar and index + 1 < len(data):
            signal_row = signal_frame.iloc[index]
            if signal_row["side"] in ("LONG", "SHORT"):
                pending_signal = {
                    "side": signal_row["side"],
                    "atr": signal_row["atr"],
                    "reason": signal_row.get("reason", ""),
                }
        else:
            pending_signal = None
        curve.append({"time": timestamp, "equity": risk.equity})

    if position is not None:
        last_row = data.iloc[-1]
        trades.append(close_position(position, last_row["close"], data.index[-1], "End of data", risk, execution_config))
        curve[-1]["equity"] = risk.equity

    return {
        "trades": trades,
        "metrics": calculate_metrics(trades, risk_config.equity),
        "equity_curve": pd.DataFrame(curve).set_index("time"),
        "final_equity": risk.equity,
    }
