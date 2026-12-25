from dataclasses import dataclass

import pandas as pd

from .backtest import Basket, fill_price
from .config import PairConfig
from .research import PairModel
from .risk import RiskManager
from .validation import calculate_funding_pnl


@dataclass(frozen=True)
class LimitExecutionConfig:
    maker_fee_bps: float = 2.0
    taker_fee_bps: float = 5.0
    slippage_bps: float = 5.0
    funding_cost_bps_per_day: float = 0.0
    limit_offset_bps: float = 1.0

    def __post_init__(self):
        if min(self.maker_fee_bps, self.taker_fee_bps, self.slippage_bps, self.funding_cost_bps_per_day, self.limit_offset_bps) < 0:
            raise ValueError("execution costs cannot be negative")
        if self.maker_fee_bps > self.taker_fee_bps:
            raise ValueError("maker fee cannot exceed taker fee")


def _entry_sides(direction: str) -> tuple[str, str]:
    return ("sell", "buy") if direction == "SHORT_A_LONG_B" else ("buy", "sell")


def _exit_sides(direction: str) -> tuple[str, str]:
    side_a, side_b = _entry_sides(direction)
    return ("buy" if side_a == "sell" else "sell", "buy" if side_b == "sell" else "sell")


def limit_quote(row, prefix: str, side: str, config: LimitExecutionConfig, reference_price: float) -> dict:
    open_price = float(row[f"{prefix}_open"])
    reference = float(reference_price)
    offset = config.limit_offset_bps / 10000
    if side == "buy":
        limit = reference * (1 - offset)
        filled = float(row[f"{prefix}_low"]) <= limit
        fill = min(open_price, limit) if filled else None
    else:
        limit = reference * (1 + offset)
        filled = float(row[f"{prefix}_high"]) >= limit
        fill = max(open_price, limit) if filled else None
    return {"side": side, "limit": limit, "filled": filled, "fill": fill}


def limit_pair(row, direction: str, config: LimitExecutionConfig, entering: bool, reference_row=None) -> dict:
    if reference_row is None:
        raise ValueError("reference_row must be the signal-bar row")
    sides = _entry_sides(direction) if entering else _exit_sides(direction)
    quote_a = limit_quote(row, "A", sides[0], config, reference_row[f"A_close"])
    quote_b = limit_quote(row, "B", sides[1], config, reference_row[f"B_close"])
    return {"A": quote_a, "B": quote_b, "both_filled": quote_a["filled"] and quote_b["filled"]}


def open_limit_basket(
    row,
    timestamp,
    index: int,
    z_score: float,
    direction: str,
    model: PairModel,
    config: PairConfig,
    execution: LimitExecutionConfig,
    reference_row=None,
):
    quotes = limit_pair(row, direction, execution, entering=True, reference_row=reference_row)
    if not quotes["both_filled"] or model.beta <= 0:
        return None, quotes
    price_a = quotes["A"]["fill"]
    price_b = quotes["B"]["fill"]
    qty_a = config.notional_per_leg_usdt / price_a
    qty_b = model.beta * config.notional_per_leg_usdt / price_b
    basket = Basket(direction, qty_a, qty_b, price_a, price_b, timestamp, index, z_score)
    basket.entry_fee_a_bps = execution.maker_fee_bps
    basket.entry_fee_b_bps = execution.maker_fee_bps
    basket.entry_mode = "MAKER"
    return basket, quotes


def _leg_hedge_fail(
    row,
    timestamp: pd.Timestamp,
    direction: str,
    prefix: str,
    quote: dict,
    qty: float,
    entry_fee_bps: float,
    execution: LimitExecutionConfig,
) -> dict:
    entry_side = quote["side"]
    exit_side = "buy" if entry_side == "sell" else "sell"
    sign = -1 if entry_side == "sell" else 1
    entry = float(quote["fill"])
    exit_price = fill_price(float(row[f"{prefix}_close"]), exit_side, execution)
    gross = sign * (exit_price - entry) * qty
    entry_notional = entry * qty
    exit_notional = exit_price * qty
    fees = entry_notional * entry_fee_bps / 10000 + exit_notional * execution.taker_fee_bps / 10000
    return {"pnl": gross - fees, "gross_pnl": gross, "fees": fees, "entry": entry, "exit": exit_price, "qty": qty}


def hedge_fail_trade(
    row,
    timestamp,
    z_score: float,
    direction: str,
    quotes: dict,
    model: PairModel,
    config: PairConfig,
    execution: LimitExecutionConfig,
    risk: RiskManager,
) -> dict | None:
    legs = []
    quantities = {"A": 0.0, "B": 0.0}
    for prefix in ("A", "B"):
        quote = quotes[prefix]
        if not quote["filled"]:
            continue
        if prefix == "A":
            qty = config.notional_per_leg_usdt / quote["fill"]
        else:
            qty = model.beta * config.notional_per_leg_usdt / quote["fill"]
        quantities[prefix] = qty
        legs.append(_leg_hedge_fail(row, timestamp, direction, prefix, quote, qty, execution.maker_fee_bps, execution))
    if not legs:
        return None
    pnl = sum(leg["pnl"] for leg in legs)
    gross = sum(leg["gross_pnl"] for leg in legs)
    fees = sum(leg["fees"] for leg in legs)
    entry_notional = sum(leg["entry"] * leg["qty"] for leg in legs)
    risk.register_pnl(pnl, timestamp)
    return {
        "entry_time": timestamp,
        "exit_time": timestamp,
        "direction": direction,
        "entry_z": z_score,
        "entry_a": quotes["A"]["fill"] if quotes["A"]["filled"] else 0.0,
        "entry_b": quotes["B"]["fill"] if quotes["B"]["filled"] else 0.0,
        "qty_a": quantities["A"],
        "qty_b": quantities["B"],
        "pnl": pnl,
        "gross_pnl": gross,
        "return_pct": pnl / entry_notional * 100 if entry_notional > 0 else 0.0,
        "fees": fees,
        "funding_pnl": 0.0,
        "funding_complete": True,
        "reason": "HEDGE_FAIL",
        "exit_mode": "TAKER",
    }


def close_limit_basket(
    basket: Basket,
    row,
    timestamp,
    reason: str,
    risk: RiskManager,
    execution: LimitExecutionConfig,
    funding_frame,
    close_frame: pd.DataFrame,
    force_taker: bool = False,
    reference_row=None,
) -> dict:
    quotes = None if force_taker else limit_pair(row, basket.direction, execution, entering=False, reference_row=reference_row)
    if quotes is not None and quotes["both_filled"]:
        exit_a = quotes["A"]["fill"]
        exit_b = quotes["B"]["fill"]
        exit_fee_bps = execution.maker_fee_bps
        exit_mode = "MAKER"
    else:
        side_a, side_b = _exit_sides(basket.direction)
        exit_a = fill_price(float(row["A_close"]), side_a, execution)
        exit_b = fill_price(float(row["B_close"]), side_b, execution)
        exit_fee_bps = execution.taker_fee_bps
        exit_mode = "TAKER_FALLBACK"
    sign_a = -1 if basket.direction == "SHORT_A_LONG_B" else 1
    sign_b = -sign_a
    gross_pnl = sign_a * (exit_a - basket.entry_a) * basket.qty_a + sign_b * (exit_b - basket.entry_b) * basket.qty_b
    entry_notional = basket.entry_a * basket.qty_a + basket.entry_b * basket.qty_b
    exit_notional = exit_a * basket.qty_a + exit_b * basket.qty_b
    entry_fees = (
        basket.entry_a * basket.qty_a * getattr(basket, "entry_fee_a_bps", execution.maker_fee_bps)
        + basket.entry_b * basket.qty_b * getattr(basket, "entry_fee_b_bps", execution.maker_fee_bps)
    ) / 10000
    exit_fees = exit_notional * exit_fee_bps / 10000
    holding_days = max((timestamp - basket.entry_time).total_seconds() / 86400, 0.0)
    funding_complete = True
    if funding_frame is None:
        funding_pnl = -entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
    else:
        funding_pnl, funding_complete = calculate_funding_pnl(basket, timestamp, funding_frame, close_frame)
        if not funding_complete:
            funding_pnl = -entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
    pnl = gross_pnl - entry_fees - exit_fees + funding_pnl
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
        "fees": entry_fees + exit_fees,
        "funding_pnl": funding_pnl,
        "funding_complete": funding_complete,
        "reason": reason,
        "exit_mode": exit_mode,
    }
