from dataclasses import dataclass
from datetime import timedelta

import numpy as np
import pandas as pd

from .config import ExecutionConfig, PairConfig, RiskConfig
from .research import PairModel, add_zscore, expected_move_pct, model_passes
from .risk import RiskManager


@dataclass
class Basket:
    direction: str
    qty_a: float
    qty_b: float
    entry_a: float
    entry_b: float
    entry_time: pd.Timestamp
    entry_index: int
    entry_z: float


def fill_price(raw_price: float, side: str, config: ExecutionConfig) -> float:
    if side == "buy":
        return raw_price * (1 + config.slippage_bps / 10000)
    return raw_price * (1 - config.slippage_bps / 10000)


def open_basket(direction: str, row, timestamp, index: int, z_score: float, model: PairModel, config: PairConfig, execution: ExecutionConfig):
    if direction == "SHORT_A_LONG_B":
        entry_a = fill_price(row["A"], "sell", execution)
        entry_b = fill_price(row["B"], "buy", execution)
    else:
        entry_a = fill_price(row["A"], "buy", execution)
        entry_b = fill_price(row["B"], "sell", execution)
    if entry_a <= 0 or entry_b <= 0 or model.beta <= 0:
        return None
    qty_a = config.notional_per_leg_usdt / entry_a
    qty_b = model.beta * config.notional_per_leg_usdt / entry_b
    return Basket(
        direction=direction,
        qty_a=qty_a,
        qty_b=qty_b,
        entry_a=entry_a,
        entry_b=entry_b,
        entry_time=timestamp,
        entry_index=index,
        entry_z=z_score,
    )


def close_basket(basket: Basket, row, timestamp, reason: str, risk: RiskManager, execution: ExecutionConfig) -> dict:
    if basket.direction == "SHORT_A_LONG_B":
        exit_a = fill_price(row["A"], "buy", execution)
        exit_b = fill_price(row["B"], "sell", execution)
        sign_a = -1
    else:
        exit_a = fill_price(row["A"], "sell", execution)
        exit_b = fill_price(row["B"], "buy", execution)
        sign_a = 1
    sign_b = -sign_a
    pnl = sign_a * (exit_a - basket.entry_a) * basket.qty_a + sign_b * (exit_b - basket.entry_b) * basket.qty_b
    entry_notional = basket.entry_a * basket.qty_a + basket.entry_b * basket.qty_b
    exit_notional = exit_a * basket.qty_a + exit_b * basket.qty_b
    fees = (entry_notional + exit_notional) * execution.taker_fee_bps / 10000
    holding_days = max((timestamp - basket.entry_time).total_seconds() / 86400, 0.0)
    funding = entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
    pnl -= fees + funding
    risk.register_pnl(pnl, timestamp)
    return {
        "entry_time": basket.entry_time,
        "exit_time": timestamp,
        "direction": basket.direction,
        "entry_z": basket.entry_z,
        "pnl": pnl,
        "return_pct": pnl / entry_notional * 100 if entry_notional > 0 else 0.0,
        "fees": fees,
        "funding": funding,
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
            "expectancy_pct": 0.0,
            "final_equity": initial_equity,
        }
    pnls = np.array([trade["pnl"] for trade in trades], dtype=float)
    returns = np.array([trade["return_pct"] for trade in trades], dtype=float)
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
        "expectancy_pct": returns.mean(),
        "final_equity": curve[-1],
    }


def run_backtest(
    frame: pd.DataFrame,
    model: PairModel,
    config: PairConfig,
    execution: ExecutionConfig | None = None,
    risk_config: RiskConfig | None = None,
) -> dict:
    execution = execution or ExecutionConfig()
    risk_config = risk_config or RiskConfig()
    data = add_zscore(frame, model)
    risk = RiskManager(risk_config)
    if not model_passes(model, config):
        return {
            "trades": [],
            "metrics": calculate_metrics([], risk_config.equity),
            "equity_curve": pd.DataFrame(),
            "model_rejected": True,
        }

    basket = None
    pending_entry = None
    pending_exit_reason = None
    cooldown_until = None
    trades = []
    curve = []

    for index in range(len(data)):
        timestamp = data.index[index]
        row = data.iloc[index]
        exited_during_bar = False

        if basket is not None and pending_exit_reason is not None:
            trades.append(close_basket(basket, row, timestamp, pending_exit_reason, risk, execution))
            basket = None
            pending_exit_reason = None
            exited_during_bar = True
            cooldown_until = timestamp + timedelta(minutes=config.cooldown_minutes)

        if basket is None and pending_entry is not None and not exited_during_bar:
            signal = pending_entry
            pending_entry = None
            cooldown_allowed = cooldown_until is None or timestamp >= cooldown_until
            if cooldown_allowed and risk.can_trade(timestamp):
                basket = open_basket(
                    signal["direction"],
                    row,
                    timestamp,
                    index,
                    signal["z"],
                    model,
                    config,
                    execution,
                )

        if basket is not None:
            z_score = row["z"]
            holding_bars = index - basket.entry_index
            if basket.direction == "SHORT_A_LONG_B":
                if z_score <= config.exit_z:
                    pending_exit_reason = "TP"
                elif z_score >= config.stop_z:
                    pending_exit_reason = "SL"
                elif holding_bars >= config.max_hold_bars:
                    pending_exit_reason = "TIME_STOP"
            else:
                if z_score >= -config.exit_z:
                    pending_exit_reason = "TP"
                elif z_score <= -config.stop_z:
                    pending_exit_reason = "SL"
                elif holding_bars >= config.max_hold_bars:
                    pending_exit_reason = "TIME_STOP"

        if basket is None and not exited_during_bar and index + 1 < len(data):
            z_score = row["z"]
            expected_move = expected_move_pct(z_score, model, config)
            if z_score >= config.entry_z and expected_move >= config.min_expected_move_pct:
                pending_entry = {"direction": "SHORT_A_LONG_B", "z": z_score}
            elif z_score <= -config.entry_z and expected_move >= config.min_expected_move_pct:
                pending_entry = {"direction": "LONG_A_SHORT_B", "z": z_score}
            else:
                pending_entry = None
        else:
            pending_entry = None
        curve.append({"time": timestamp, "equity": risk.equity})

    if basket is not None:
        last_row = data.iloc[-1]
        trades.append(close_basket(basket, last_row, data.index[-1], "END_OF_DATA", risk, execution))
        curve[-1]["equity"] = risk.equity

    return {
        "trades": trades,
        "metrics": calculate_metrics(trades, risk_config.equity),
        "equity_curve": pd.DataFrame(curve).set_index("time"),
        "model_rejected": False,
    }
