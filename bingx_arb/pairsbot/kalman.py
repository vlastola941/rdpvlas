from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import PairConfig
from .research import fit_model, model_passes


@dataclass
class KalmanHedge:
    alpha: float
    beta: float
    spread_mean: float
    spread_std: float
    coint_pvalue: float
    correlation: float
    covariance: np.ndarray
    process_noise: float = 1e-6
    observation_noise: float = 1e-4

    def update(self, log_a: float, log_b: float):
        observation = np.array([1.0, log_b], dtype=float)
        state = np.array([self.alpha, self.beta], dtype=float)
        predicted = float(observation @ state)
        innovation_covariance = float(observation @ self.covariance @ observation + self.observation_noise)
        if innovation_covariance <= 0:
            raise ValueError("invalid Kalman innovation covariance")
        gain = self.covariance @ observation / innovation_covariance
        state = state + gain * (log_a - predicted)
        identity = np.eye(2)
        self.covariance = (identity - np.outer(gain, observation)) @ self.covariance
        self.covariance = (self.covariance + self.covariance.T) / 2
        self.covariance += np.eye(2) * self.process_noise
        self.alpha = float(state[0])
        self.beta = float(state[1])

    def update_row(self, row):
        self.update(np.log(float(row["A_close"])), np.log(float(row["B_close"])))

    def zscore(self, row) -> float:
        if self.spread_std <= 0:
            raise ValueError("spread standard deviation must be positive")
        spread = np.log(float(row["A_close"])) - (self.alpha + self.beta * np.log(float(row["B_close"])))
        return float((spread - self.spread_mean) / self.spread_std)


def initialize_kalman(frame: pd.DataFrame, config: PairConfig, process_noise: float = 1e-6, observation_noise: float = 1e-4) -> KalmanHedge:
    static = fit_model(frame, config)
    if not model_passes(static, config):
        raise ValueError("training cointegration filter rejected")
    model = KalmanHedge(
        alpha=static.alpha,
        beta=static.beta,
        spread_mean=static.spread_mean,
        spread_std=static.spread_std,
        coint_pvalue=static.coint_pvalue,
        correlation=static.correlation,
        covariance=np.diag([0.01, 0.01]),
        process_noise=process_noise,
        observation_noise=observation_noise,
    )
    log_a = np.log(frame["A"].astype(float))
    log_b = np.log(frame["B"].astype(float))
    for a_value, b_value in zip(log_a, log_b):
        model.update(float(a_value), float(b_value))
    return model
