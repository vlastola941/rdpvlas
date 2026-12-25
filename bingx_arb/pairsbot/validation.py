from datetime import timedelta

import numpy as np
import pandas as pd

from .backtest import Basket, fill_price, open_basket
from .config import ExecutionConfig, PairConfig, RiskConfig
from .research import PairModel, expected_move_pct, fit_model, model_passes
from .risk import RiskManager


def align_ohlcv_pair(frame_a: pd.DataFrame, frame_b: pd.DataFrame) -> pd.DataFrame:
    left = frame_a.copy()
    right = frame_b.copy()
    required = {"open", "high", "low", "close"}
    if not required.issubset(left.columns) or not required.issubset(right.columns):
        raise ValueError("OHLCV frames must contain open/high/low/close")
    left = left[["open", "high", "low", "close"]].add_prefix("A_")
    right = right[["open", "high", "low", "close"]].add_prefix("B_")
    frame = pd.concat([left, right], axis=1, join="inner").dropna().sort_index()
    if frame.empty:
        raise ValueError("aligned OHLCV pair is empty")
    frame["A"] = frame["A_close"]
    frame["B"] = frame["B_close"]
    return frame


def prepare_funding_frame(funding_a: pd.DataFrame | None, funding_b: pd.DataFrame | None) -> pd.DataFrame:
    frames = []
    for frame, name in ((funding_a, "A_rate"), (funding_b, "B_rate")):
        if frame is None or frame.empty:
            continue
        values = frame["rate"].rename(name) if isinstance(frame, pd.DataFrame) else frame.rename(name)
        frames.append(values)
    if not frames:
        return pd.DataFrame(columns=["A_rate", "B_rate"])
    return pd.concat(frames, axis=1, join="outer").sort_index()


def _price_at_or_before(close_frame: pd.DataFrame, column: str, timestamp):
    values = close_frame.loc[:timestamp, column].dropna()
    if values.empty:
        return None
    return float(values.iloc[-1])


def calculate_funding_pnl(basket: Basket, exit_time, funding_frame: pd.DataFrame, close_frame: pd.DataFrame) -> tuple[float, bool]:
    if funding_frame.empty:
        return 0.0, basket.entry_time == exit_time
    events = funding_frame.loc[(funding_frame.index > basket.entry_time) & (funding_frame.index <= exit_time)]
    sign_a = -1 if basket.direction == "SHORT_A_LONG_B" else 1
    pnl = 0.0
    complete = True
    for timestamp, event in events.iterrows():
        rate_a = event.get("A_rate", np.nan)
        rate_b = event.get("B_rate", np.nan)
        price_a = _price_at_or_before(close_frame, "A_close", timestamp)
        price_b = _price_at_or_before(close_frame, "B_close", timestamp)
        if pd.isna(rate_a) or pd.isna(rate_b) or price_a is None or price_b is None:
            complete = False
            continue
        notional_a = basket.qty_a * price_a
        notional_b = basket.qty_b * price_b
        pnl += sign_a * (notional_b * float(rate_b) - notional_a * float(rate_a))
    return pnl, complete


def close_strict(
    basket: Basket,
    row,
    timestamp,
    reason: str,
    risk: RiskManager,
    execution: ExecutionConfig,
    funding_frame: pd.DataFrame | None,
    close_frame: pd.DataFrame,
) -> dict:
    if basket.direction == "SHORT_A_LONG_B":
        exit_a = fill_price(float(row["A_open"]), "buy", execution)
        exit_b = fill_price(float(row["B_open"]), "sell", execution)
        sign_a = -1
    else:
        exit_a = fill_price(float(row["A_open"]), "sell", execution)
        exit_b = fill_price(float(row["B_open"]), "buy", execution)
        sign_a = 1
    sign_b = -sign_a
    gross_pnl = sign_a * (exit_a - basket.entry_a) * basket.qty_a + sign_b * (exit_b - basket.entry_b) * basket.qty_b
    entry_notional = basket.entry_a * basket.qty_a + basket.entry_b * basket.qty_b
    exit_notional = exit_a * basket.qty_a + exit_b * basket.qty_b
    fees = (entry_notional + exit_notional) * execution.taker_fee_bps / 10000
    holding_days = max((timestamp - basket.entry_time).total_seconds() / 86400, 0.0)
    funding_complete = True
    if funding_frame is None:
        funding_pnl = -entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
    else:
        funding_pnl, funding_complete = calculate_funding_pnl(basket, timestamp, funding_frame, close_frame)
        if not funding_complete:
            funding_pnl = -entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
    pnl = gross_pnl - fees + funding_pnl
    risk.register_pnl(pnl, timestamp)
    return {
        "entry_time": basket.entry_time,
        "exit_time": timestamp,
        "direction": basket.direction,
        "entry_z": basket.entry_z,
        "entry_a": basket.entry_a,
        "entry_b": basket.entry_b,
        "qty_a": basket.qty_a,
        "qty_b": basket.qty_b,
        "pnl": pnl,
        "gross_pnl": gross_pnl,
        "return_pct": pnl / entry_notional * 100 if entry_notional > 0 else 0.0,
        "fees": fees,
        "funding_pnl": funding_pnl,
        "funding_complete": funding_complete,
        "reason": reason,
    }


def _exit_reason(direction: str, z_score: float, holding_bars: int, config: PairConfig) -> str | None:
    if direction == "SHORT_A_LONG_B":
        if z_score <= config.exit_z:
            return "TP"
        if z_score >= config.stop_z:
            return "SL"
    else:
        if z_score >= -config.exit_z:
            return "TP"
        if z_score <= -config.stop_z:
            return "SL"
    if holding_bars >= config.max_hold_bars:
        return "TIME_STOP"
    return None


def _entry_direction(z_score: float, model: PairModel, config: PairConfig) -> str | None:
    if expected_move_pct(z_score, model, config) < config.min_expected_move_pct:
        return None
    if z_score >= config.entry_z:
        return "SHORT_A_LONG_B"
    if z_score <= -config.entry_z:
        return "LONG_A_SHORT_B"
    return None


def _zscore(row, model: PairModel) -> float:
    spread = np.log(float(row["A_close"])) - (model.alpha + model.beta * np.log(float(row["B_close"])))
    return float((spread - model.spread_mean) / model.spread_std)


def _unrealized_pnl(basket: Basket, row) -> float:
    sign_a = -1 if basket.direction == "SHORT_A_LONG_B" else 1
    sign_b = -sign_a
    return sign_a * (float(row["A_close"]) - basket.entry_a) * basket.qty_a + sign_b * (float(row["B_close"]) - basket.entry_b) * basket.qty_b


def summarize_trades(trades: list[dict], initial_equity: float, equity_curve: pd.DataFrame | None = None) -> dict:
    if not trades:
        return {
            "trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "max_drawdown_pct": 0.0,
            "expectancy_usdt": 0.0,
            "expectancy_pct": 0.0,
            "net_pnl_usdt": 0.0,
            "fees_usdt": 0.0,
            "funding_pnl_usdt": 0.0,
            "funding_complete": True,
        }
    pnls = np.array([trade["pnl"] for trade in trades], dtype=float)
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
        "win_rate_pct": float((pnls > 0).mean() * 100),
        "profit_factor": float(profit_factor),
        "max_drawdown_pct": float(drawdowns.max() * 100),
        "expectancy_usdt": float(pnls.mean()),
        "expectancy_pct": float(returns.mean()),
        "net_pnl_usdt": float(pnls.sum()),
        "fees_usdt": float(sum(trade["fees"] for trade in trades)),
        "funding_pnl_usdt": float(sum(trade["funding_pnl"] for trade in trades)),
        "funding_complete": bool(all(trade.get("funding_complete", False) for trade in trades)),
    }


def _fold_models(frame: pd.DataFrame, close_frame: pd.DataFrame, config: PairConfig, start_index: int, fold_count: int) -> list[dict]:
    indices = np.array_split(np.arange(start_index, len(frame)), fold_count)
    folds = []
    for fold_indices in indices:
        if len(fold_indices) == 0:
            continue
        fold_start = int(fold_indices[0])
        fold_end = int(fold_indices[-1]) + 1
        train = close_frame.iloc[:fold_start]
        try:
            model = fit_model(train.iloc[-config.lookback :], config)
            passed = model_passes(model, config)
            pvalue = model.coint_pvalue
            error = ""
        except Exception as exc:
            model = None
            passed = False
            pvalue = float("nan")
            error = type(exc).__name__
        folds.append(
            {
                "start_index": fold_start,
                "end_index": fold_end,
                "start": frame.index[fold_start],
                "end": frame.index[fold_end - 1],
                "model": model,
                "model_passed": passed,
                "coint_pvalue": pvalue,
                "error": error,
            }
        )
    return folds


def run_walk_forward(
    frame: pd.DataFrame,
    config: PairConfig,
    execution: ExecutionConfig,
    risk_config: RiskConfig,
    validation_start,
    fold_count: int = 4,
    funding_frame: pd.DataFrame | None = None,
) -> dict:
    if config.coint_p_max > 0.05 or config.min_correlation < 0.80:
        raise ValueError("walk-forward validation requires strict statistical filters")
    validation_start = pd.Timestamp(validation_start)
    if validation_start.tzinfo is None:
        validation_start = validation_start.tz_localize("UTC")
    else:
        validation_start = validation_start.tz_convert("UTC")
    if validation_start not in frame.index:
        raise ValueError("validation_start must be an aligned bar timestamp")
    start_index = frame.index.get_loc(validation_start)
    if start_index < config.lookback or len(frame) - start_index < fold_count * 2:
        raise ValueError("insufficient train or validation bars")
    close_frame = pd.DataFrame(
        {
            "A": frame["A_close"],
            "B": frame["B_close"],
            "A_close": frame["A_close"],
            "B_close": frame["B_close"],
        },
        index=frame.index,
    )
    folds = _fold_models(frame, close_frame, config, start_index, fold_count)
    risk = RiskManager(risk_config)
    basket = None
    basket_model = None
    pending_entry = None
    pending_exit = None
    cooldown_until = None
    trades = []
    curve = []
    fold_position = 0

    for local_index in range(len(frame) - start_index):
        global_index = start_index + local_index
        timestamp = frame.index[global_index]
        row = frame.iloc[global_index]
        while fold_position + 1 < len(folds) and global_index >= folds[fold_position]["end_index"]:
            fold_position += 1
        current_fold = folds[fold_position]
        current_model = current_fold["model"] if current_fold["model_passed"] else None
        entry_signal = pending_entry
        pending_entry = None
        exited_during_bar = False

        if basket is not None and pending_exit is not None:
            trades.append(close_strict(basket, row, timestamp, pending_exit, risk, execution, funding_frame, close_frame))
            basket = None
            basket_model = None
            pending_exit = None
            exited_during_bar = True
            cooldown_until = timestamp + timedelta(minutes=config.cooldown_minutes)
            entry_signal = None

        if basket is None and entry_signal is not None and not exited_during_bar:
            direction, entry_z, signal_model = entry_signal
            cooldown_allowed = cooldown_until is None or timestamp >= cooldown_until
            if cooldown_allowed and risk.can_trade(timestamp):
                execution_row = row.copy()
                execution_row["A"] = row["A_open"]
                execution_row["B"] = row["B_open"]
                basket = open_basket(direction, execution_row, timestamp, global_index, entry_z, signal_model, config, execution)
                basket_model = signal_model

        if basket is not None:
            z_score = _zscore(row, basket_model)
            reason = _exit_reason(basket.direction, z_score, global_index - basket.entry_index, config)
            if reason is not None:
                pending_exit = reason
        elif not exited_during_bar and current_model is not None and global_index + 1 < len(frame):
            z_score = _zscore(row, current_model)
            direction = _entry_direction(z_score, current_model, config)
            if direction is not None:
                pending_entry = (direction, z_score, current_model)
        else:
            pending_entry = None

        unrealized = _unrealized_pnl(basket, row) if basket is not None else 0.0
        curve.append({"time": timestamp, "equity": risk.equity + unrealized})

    if basket is not None:
        last_timestamp = frame.index[-1]
        last_row = frame.iloc[-1].copy()
        last_row["A_open"] = last_row["A_close"]
        last_row["B_open"] = last_row["B_close"]
        trades.append(close_strict(basket, last_row, last_timestamp, "END_OF_DATA", risk, execution, funding_frame, close_frame))
        if curve:
            curve[-1]["equity"] = risk.equity

    fold_reports = []
    for fold in folds:
        fold_trades = [trade for trade in trades if fold["start"] <= trade["exit_time"] <= fold["end"]]
        fold_reports.append(
            {
                "start": fold["start"],
                "end": fold["end"],
                "model_passed": fold["model_passed"],
                "coint_pvalue": fold["coint_pvalue"],
                "trades": len(fold_trades),
                "error": fold["error"],
            }
        )
    equity_curve = pd.DataFrame(curve).set_index("time") if curve else pd.DataFrame()
    return {
        "trades": trades,
        "metrics": summarize_trades(trades, risk_config.equity, equity_curve),
        "folds": fold_reports,
        "equity_curve": equity_curve,
        "model_rejected": all(not fold["model_passed"] for fold in folds),
        "folds_passed": sum(bool(fold["model_passed"]) for fold in folds),
    }
