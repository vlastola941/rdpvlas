from dataclasses import dataclass, replace
from itertools import combinations

import pandas as pd

from .config import ExecutionConfig, PairConfig
from .data import align_pair
from .research import PairModel, expected_move_pct, fit_model, model_passes
from .sectors import asset_from_symbol, sector_for_symbol


@dataclass(frozen=True)
class ScreenConfig:
    min_daily_volume_usdt: float = 10_000_000.0
    lookback: int = 720
    min_correlation: float = 0.80
    coint_p_max: float = 0.05
    entry_z: float = 2.2
    exit_z: float = 0.0
    stop_z: float = 3.8
    min_expected_move_pct: float = 0.65
    max_hold_bars: int = 56
    cooldown_minutes: int = 30
    notional_per_leg_usdt: float = 250.0
    taker_fee_bps: float = 5.0
    slippage_bps: float = 5.0
    funding_cost_bps_per_day: float = 0.0
    cost_coverage: float = 1.25
    require_funding_history: bool = True
    timeframe_minutes: int = 15

    def __post_init__(self):
        if self.min_daily_volume_usdt <= 0 or self.lookback < 30:
            raise ValueError("invalid liquidity or lookback settings")
        if self.min_correlation < 0.80 or not 0 < self.coint_p_max <= 0.05:
            raise ValueError("statistical filters cannot be weakened")
        if self.entry_z <= 0 or self.stop_z <= self.entry_z or self.max_hold_bars < 1:
            raise ValueError("invalid entry/exit settings")
        if self.cost_coverage < 1.0:
            raise ValueError("cost coverage must be at least one")
        if self.timeframe_minutes <= 0:
            raise ValueError("timeframe_minutes must be positive")

    def pair_config(self, name: str, symbol_a: str, symbol_b: str) -> PairConfig:
        return PairConfig(
            name=name,
            symbol_a=symbol_a,
            symbol_b=symbol_b,
            lookback=self.lookback,
            min_correlation=self.min_correlation,
            coint_p_max=self.coint_p_max,
            entry_z=self.entry_z,
            exit_z=self.exit_z,
            stop_z=self.stop_z,
            min_expected_move_pct=self.min_expected_move_pct,
            max_hold_bars=self.max_hold_bars,
            cooldown_minutes=self.cooldown_minutes,
            notional_per_leg_usdt=self.notional_per_leg_usdt,
        )

    def execution_config(self, funding_bps_per_day: float | None = None) -> ExecutionConfig:
        return ExecutionConfig(
            taker_fee_bps=self.taker_fee_bps,
            slippage_bps=self.slippage_bps,
            funding_cost_bps_per_day=self.funding_cost_bps_per_day if funding_bps_per_day is None else funding_bps_per_day,
        )


@dataclass
class PairCandidate:
    name: str
    symbol_a: str
    symbol_b: str
    sector: str
    config: PairConfig
    execution: ExecutionConfig
    model: PairModel | None
    passed: bool
    rejection_reason: str = ""
    score: float = 0.0
    spread_std_pct: float = 0.0
    round_trip_cost_pct: float = 0.0
    required_move_pct: float = 0.0
    mandatory: bool = False


@dataclass
class ScreenResult:
    selected: list[PairCandidate]
    validation: list[PairCandidate]
    evaluated: list[PairCandidate]


def round_trip_cost_pct(execution: ExecutionConfig, holding_days: float) -> float:
    days = max(holding_days, 1 / 1440)
    return (4 * (execution.taker_fee_bps + execution.slippage_bps) + 2 * execution.funding_cost_bps_per_day * days) / 100.0


def _close_series(frame) -> pd.Series:
    if isinstance(frame, pd.DataFrame):
        return frame["close"].astype(float)
    return frame.astype(float)


def _pair_sector(symbol_a: str, symbol_b: str) -> str:
    sector_a = sector_for_symbol(symbol_a)
    sector_b = sector_for_symbol(symbol_b)
    return sector_a if sector_a == sector_b else "Cross-sector"


def screen_pair(
    frame_a,
    frame_b,
    symbol_a: str,
    symbol_b: str,
    config: ScreenConfig,
    name: str | None = None,
    funding_bps_per_day: float | None = None,
    mandatory: bool = False,
) -> PairCandidate:
    pair_name = name or f"{asset_from_symbol(symbol_a)}_{asset_from_symbol(symbol_b)}"
    pair_config = config.pair_config(pair_name, symbol_a, symbol_b)
    execution = config.execution_config(funding_bps_per_day)
    holding_days = config.max_hold_bars * config.timeframe_minutes / 1440
    cost_pct = round_trip_cost_pct(execution, holding_days)
    required_move = max(config.min_expected_move_pct, cost_pct * config.cost_coverage)
    base = PairCandidate(
        name=pair_name,
        symbol_a=symbol_a,
        symbol_b=symbol_b,
        sector=_pair_sector(symbol_a, symbol_b),
        config=pair_config,
        execution=execution,
        model=None,
        passed=False,
        rejection_reason="",
        round_trip_cost_pct=cost_pct,
        required_move_pct=required_move,
        mandatory=mandatory,
    )
    if funding_bps_per_day is None and config.require_funding_history:
        base.rejection_reason = "funding history unavailable"
        return base
    try:
        frame = align_pair(_close_series(frame_a), _close_series(frame_b))
        if len(frame) < config.lookback:
            base.rejection_reason = "insufficient aligned history"
            return base
        model = fit_model(frame.iloc[-config.lookback :], pair_config)
        base.model = model
        base.spread_std_pct = model.spread_std * 100
        if not model_passes(model, pair_config):
            base.rejection_reason = "correlation/cointegration filter"
            return base
        expected_at_entry = expected_move_pct(config.entry_z, model, pair_config)
        if model.spread_std * 100 < cost_pct * config.cost_coverage or expected_at_entry < required_move:
            base.rejection_reason = "spread volatility does not cover round-trip costs"
            return base
        base.passed = True
        base.config = replace(base.config, min_expected_move_pct=required_move)
        base.score = expected_at_entry * max(model.correlation, 0.0) / max(required_move, 0.001)
        return base
    except Exception as exc:
        base.rejection_reason = f"{type(exc).__name__}: {exc}"
        return base


def _diverse_selection(candidates: list[PairCandidate], limit: int) -> list[PairCandidate]:
    ordered = sorted(candidates, key=lambda candidate: candidate.score, reverse=True)
    selected = []
    deferred = []
    sector_counts = {}
    for candidate in ordered:
        if sector_counts.get(candidate.sector, 0) >= 2 and len(selected) < limit:
            deferred.append(candidate)
            continue
        selected.append(candidate)
        sector_counts[candidate.sector] = sector_counts.get(candidate.sector, 0) + 1
        if len(selected) >= limit:
            break
    if len(selected) < limit:
        selected.extend(deferred[: limit - len(selected)])
    return selected[:limit]


def screen_universe(
    frames: dict,
    coins: list,
    config: ScreenConfig,
    max_candidates: int = 20,
    mandatory_pairs=(),
    funding_provider=None,
) -> ScreenResult:
    eligible = [
        coin
        for coin in coins
        if coin.quote_volume_usdt >= config.min_daily_volume_usdt and coin.symbol in frames and not frames[coin.symbol].empty
    ]
    evaluated = []
    for coin_a, coin_b in combinations(sorted(eligible, key=lambda coin: coin.symbol), 2):
        evaluated.append(
            screen_pair(
                frames[coin_a.symbol],
                frames[coin_b.symbol],
                coin_a.symbol,
                coin_b.symbol,
                config,
                funding_bps_per_day=funding_provider(coin_a.symbol, coin_b.symbol) if funding_provider else None,
            )
        )
    passed = [candidate for candidate in evaluated if candidate.passed]
    selected = _diverse_selection(passed, max_candidates)
    validation = list(selected)
    selected_names = {candidate.name for candidate in selected}
    for name, symbol_a, symbol_b in mandatory_pairs:
        if name in selected_names:
            continue
        candidate = screen_pair(
            frames.get(symbol_a, pd.DataFrame()),
            frames.get(symbol_b, pd.DataFrame()),
            symbol_a,
            symbol_b,
            config,
            name=name,
            funding_bps_per_day=funding_provider(symbol_a, symbol_b) if funding_provider else None,
            mandatory=True,
        )
        candidate.mandatory = True
        evaluated.append(candidate)
        validation.append(candidate)
    return ScreenResult(selected=selected, validation=validation, evaluated=evaluated)
