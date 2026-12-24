from dataclasses import dataclass

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

from .config import PairConfig


@dataclass(frozen=True)
class PairModel:
    alpha: float
    beta: float
    spread_mean: float
    spread_std: float
    correlation: float
    coint_pvalue: float


def fit_model(frame: pd.DataFrame, config: PairConfig) -> PairModel:
    if len(frame) < config.lookback:
        raise ValueError(f"need at least {config.lookback} aligned bars")
    log_a = np.log(frame["A"].astype(float))
    log_b = np.log(frame["B"].astype(float))
    beta, alpha = np.polyfit(log_b, log_a, 1)
    spread = log_a - (alpha + beta * log_b)
    spread_std = float(spread.std(ddof=1))
    correlation = float(frame["A"].pct_change().corr(frame["B"].pct_change()))
    coint_pvalue = float(coint(log_a, log_b, trend="c")[1])
    values = [alpha, beta, spread_std, correlation, coint_pvalue]
    if not all(np.isfinite(value) for value in values) or spread_std <= 0:
        raise ValueError("could not estimate a stable pair model")
    return PairModel(
        alpha=float(alpha),
        beta=float(beta),
        spread_mean=float(spread.mean()),
        spread_std=spread_std,
        correlation=correlation,
        coint_pvalue=coint_pvalue,
    )


def add_zscore(frame: pd.DataFrame, model: PairModel) -> pd.DataFrame:
    data = frame.copy().sort_index()
    log_a = np.log(data["A"].astype(float))
    log_b = np.log(data["B"].astype(float))
    data["spread"] = log_a - (model.alpha + model.beta * log_b)
    data["z"] = (data["spread"] - model.spread_mean) / model.spread_std
    return data


def model_passes(model: PairModel, config: PairConfig) -> bool:
    return (
        model.beta > 0
        and model.correlation >= config.min_correlation
        and model.coint_pvalue <= config.coint_p_max
        and model.spread_std > 0
    )


def expected_move_pct(z_score: float, model: PairModel, config: PairConfig) -> float:
    distance = max(abs(z_score) - abs(config.exit_z), 0.0)
    return distance * model.spread_std * 100
