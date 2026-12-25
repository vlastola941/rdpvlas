from datetime import timedelta

import numpy as np
import pandas as pd

from .config import PairConfig, RiskConfig
from .kalman import initialize_kalman
from .limit_execution import LimitExecutionConfig, close_limit_basket, hedge_fail_trade, open_limit_basket
from .research import fit_model, model_passes
from .risk import RiskManager
from .validation import _entry_direction, _exit_reason, _unrealized_pnl, summarize_trades


def _fold_models(frame: pd.DataFrame, close_frame: pd.DataFrame, config: PairConfig, start_index: int, fold_count: int) -> list[dict]:
    indices = np.array_split(np.arange(start_index, len(frame)), fold_count)
    folds = []
    for fold_indices in indices:
        if len(fold_indices) == 0:
            continue
        fold_start = int(fold_indices[0])
        fold_end = int(fold_indices[-1]) + 1
        train = close_frame.iloc[:fold_start]
        model = None
        pvalue = float("nan")
        error = ""
        try:
            static = fit_model(train.iloc[-config.lookback :], config)
            pvalue = static.coint_pvalue
            if not model_passes(static, config):
                raise ValueError("training cointegration filter rejected")
            model = initialize_kalman(train.iloc[-config.lookback :], config)
            passed = True
        except Exception as exc:
            passed = False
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


def run_kalman_walk_forward(
    frame: pd.DataFrame,
    config: PairConfig,
    execution: LimitExecutionConfig,
    risk_config: RiskConfig,
    validation_start,
    fold_count: int = 4,
    funding_frame=None,
) -> dict:
    if config.coint_p_max > 0.05 or config.min_correlation < 0.80 or config.entry_z < 2.1:
        raise ValueError("Kalman validation requires strict statistical and entry filters")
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
            exit_reason, reference_row = pending_exit
            trades.append(close_limit_basket(basket, row, timestamp, exit_reason, risk, execution, funding_frame, close_frame, reference_row=reference_row))
            basket = None
            basket_model = None
            pending_exit = None
            exited_during_bar = True
            cooldown_until = timestamp + timedelta(minutes=config.cooldown_minutes)
            entry_signal = None

        if basket is None and entry_signal is not None and not exited_during_bar:
            direction, entry_z, signal_model, reference_row = entry_signal
            cooldown_allowed = cooldown_until is None or timestamp >= cooldown_until
            if cooldown_allowed and risk.can_trade(timestamp) and signal_model.beta > 0:
                basket, quotes = open_limit_basket(
                    row,
                    timestamp,
                    global_index,
                    entry_z,
                    direction,
                    signal_model,
                    config,
                    execution,
                    reference_row=reference_row,
                )
                if basket is not None:
                    basket_model = signal_model
                else:
                    failed = hedge_fail_trade(row, timestamp, entry_z, direction, quotes, signal_model, config, execution, risk)
                    if failed is not None:
                        trades.append(failed)
                    cooldown_until = timestamp + timedelta(minutes=config.cooldown_minutes)
                    exited_during_bar = True
                    entry_signal = None

        models_to_update = []
        if current_model is not None:
            models_to_update.append(current_model)
        if basket_model is not None and all(basket_model is not model for model in models_to_update):
            models_to_update.append(basket_model)
        for model in models_to_update:
            model.update_row(row)

        if basket is not None:
            z_score = basket_model.zscore(row)
            reason = _exit_reason(basket.direction, z_score, global_index - basket.entry_index, config)
            if reason is not None:
                pending_exit = (reason, row)
        elif not exited_during_bar and current_model is not None and global_index + 1 < len(frame):
            z_score = current_model.zscore(row)
            direction = _entry_direction(z_score, current_model, config)
            if direction is not None:
                pending_entry = (direction, z_score, current_model, row)
        else:
            pending_entry = None

        unrealized = _unrealized_pnl(basket, row) if basket is not None else 0.0
        curve.append({"time": timestamp, "equity": risk.equity + unrealized})

    if basket is not None:
        last_timestamp = frame.index[-1]
        last_row = frame.iloc[-1].copy()
        last_row["A_open"] = last_row["A_close"]
        last_row["B_open"] = last_row["B_close"]
        trades.append(close_limit_basket(basket, last_row, last_timestamp, "END_OF_DATA", risk, execution, funding_frame, close_frame, force_taker=True))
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
