import argparse
import csv
import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from .config import ExecutionConfig, InstrumentSpec, RiskConfig, StrategyConfig
from .data import precision_step
from .models import prepare_signals
from .risk import RiskManager, calculate_position_size, round_to_step


HOME = Path.home()
DEFAULT_PORTFOLIO: list["LiveCombination"] = []


@dataclass(frozen=True)
class LiveCombination:
    coin: str
    symbol: str
    timeframe: str
    strategy: StrategyConfig
    net_pnl_usdt: float
    profit_factor: float
    round_trips: int
    positive_folds: int
    fold_count: int
    max_drawdown_pct: float
    oos_approved: bool = True

    def __post_init__(self):
        if not self.oos_approved:
            raise ValueError("live combinations require explicit OOS approval")
        if self.round_trips < 5 or self.net_pnl_usdt <= 0 or self.profit_factor <= 1 or self.max_drawdown_pct > 6:
            raise ValueError("combination does not meet the strict OOS filter")
        if self.fold_count < 1 or self.positive_folds != self.fold_count:
            raise ValueError("combination must be positive in every outer fold")
        if self.timeframe not in {"M15", "H1", "H4"}:
            raise ValueError("invalid live timeframe")


@dataclass
class LiveSettings:
    api_key: str = ""
    secret_key: str = ""
    use_sandbox: bool = True
    allow_live_trading: bool = False
    leverage: int = 5
    poll_seconds: int = 30
    order_expiry_minutes: int = 180
    risk_config: RiskConfig = field(default_factory=RiskConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    state_file: Path = HOME / ".bingx_sorokafin_state.json"
    log_file: Path = HOME / ".bingx_sorokafin_trades.csv"
    enable_telegram: bool = False
    telegram_token: str = ""
    telegram_chat_id: str = ""


@dataclass
class LivePosition:
    position_id: str
    combination: dict
    symbol: str
    direction: str
    entry_price: float
    stop: float
    target: float | None
    volume: float
    remaining_volume: float
    entry_time: str
    partial_done: bool = False
    stage: str = "ACTIVE"


@dataclass
class LivePending:
    pending_id: str
    combination: dict
    symbol: str
    direction: str
    order_id: str
    entry_price: float
    stop: float
    target_offset: float
    quantity: float
    created_time: str
    stage: str = "PENDING"
    target_price: float | None = None
    min_reward_risk: float = 0.0


def env_flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_live_settings(require_credentials: bool = True) -> LiveSettings:
    from dotenv import load_dotenv

    env_file = Path(os.getenv("BINGX_ENV_FILE", str(HOME / ".env")))
    load_dotenv(env_file)
    api_key = os.getenv("BINGX_API_KEY", "").strip()
    secret_key = os.getenv("BINGX_SECRET_KEY", "").strip()
    if require_credentials and (not api_key or not secret_key):
        raise RuntimeError(f"BINGX_API_KEY and BINGX_SECRET_KEY must be set in {env_file}")
    use_sandbox = env_flag("USE_SANDBOX", True)
    allow_live = env_flag("ALLOW_LIVE_TRADING", False)
    if not use_sandbox and not allow_live:
        raise RuntimeError("Real trading requires ALLOW_LIVE_TRADING=True")
    risk_config = RiskConfig(
        initial_equity=float(os.getenv("BINGX_INITIAL_EQUITY", "10000")),
        risk_percent=float(os.getenv("BINGX_RISK_PERCENT", "1.0")),
        max_positions=int(os.getenv("BINGX_MAX_POSITIONS", "3")),
        max_daily_loss_pct=float(os.getenv("BINGX_MAX_DAILY_LOSS_PCT", "2.5")),
        max_drawdown_pct=float(os.getenv("BINGX_MAX_DRAWDOWN_PCT", "6.0")),
    )
    if not 0.75 <= risk_config.risk_percent <= 1.0:
        raise RuntimeError("BINGX_RISK_PERCENT must be between 0.75 and 1.0 for live trading")
    if risk_config.max_positions > 3 or risk_config.max_daily_loss_pct > 2.5 or risk_config.max_drawdown_pct > 6.0:
        raise RuntimeError("Live risk limits cannot exceed 3 positions, 2.5% daily loss or 6% drawdown")
    order_expiry_minutes = int(os.getenv("BINGX_ORDER_EXPIRY_MINUTES", "180"))
    if order_expiry_minutes < 1:
        raise RuntimeError("BINGX_ORDER_EXPIRY_MINUTES must be positive")
    return LiveSettings(
        api_key=api_key,
        secret_key=secret_key,
        use_sandbox=use_sandbox,
        allow_live_trading=allow_live,
        leverage=int(os.getenv("BINGX_LEVERAGE", "5")),
        poll_seconds=int(os.getenv("BINGX_POLL_SECONDS", "30")),
        order_expiry_minutes=order_expiry_minutes,
        risk_config=risk_config,
        state_file=Path(os.getenv("BINGX_STATE_FILE", str(HOME / ".bingx_sorokafin_state.json"))),
        log_file=Path(os.getenv("BINGX_LOG_FILE", str(HOME / ".bingx_sorokafin_trades.csv"))),
        enable_telegram=env_flag("ENABLE_TELEGRAM", False),
        telegram_token=os.getenv("TG_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TG_CHAT_ID", "").strip(),
    )


def create_bingx_exchange(settings: LiveSettings):
    import ccxt

    exchange = ccxt.bingx(
        {
            "apiKey": settings.api_key,
            "secret": settings.secret_key,
            "enableRateLimit": True,
            "timeout": 30000,
            "options": {"defaultType": "swap", "adjustForTimeDifference": True},
        }
    )
    exchange.set_sandbox_mode(settings.use_sandbox)
    exchange.load_markets()
    return exchange


def normalize(symbol: str) -> str:
    return symbol if symbol.endswith(":USDT") else symbol + ":USDT"


def detect_hedge_mode(exchange) -> bool:
    configured = os.getenv("HEDGE_MODE")
    if configured is not None:
        return configured.strip().lower() == "true"
    try:
        mode_info = exchange.fetch_position_mode()
        mode = str(
            mode_info.get("positionSide")
            or mode_info.get("mode")
            or mode_info.get("positionMode")
            or (mode_info.get("info") or {}).get("positionMode")
            or ""
        ).lower()
        if mode in {"hedge", "hedged", "dual", "true"}:
            return True
        if mode in {"one_way", "oneway", "one-way", "false", "both"}:
            return False
    except Exception:
        pass
    try:
        positions = exchange.fetch_positions()
        return any(
            position.get("positionSide") in {"LONG", "SHORT"}
            and abs(float(position.get("contracts") or 0)) > 1e-12
            for position in positions
        )
    except Exception:
        return False


def get_position(exchange, symbol: str, direction: str = ""):
    normalized = normalize(symbol)
    positions = exchange.fetch_positions([normalized])
    for position in positions:
        contracts = abs(float(position.get("contracts") or 0))
        if contracts <= 1e-12:
            continue
        side = position.get("positionSide") or position.get("side") or ""
        if direction == "LONG" and side == "SHORT":
            continue
        if direction == "SHORT" and side == "LONG":
            continue
        return side, contracts, position
    return "", 0.0, {}


def wait_for_order(exchange, order: dict, symbol: str, timeout: float = 10.0) -> dict:
    order_id = order.get("id")
    info = order
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            info = exchange.fetch_order(order_id, symbol)
        except Exception:
            pass
        if str(info.get("status") or "").lower() in {"closed", "canceled", "expired", "rejected"}:
            break
        time.sleep(0.2)
    if str(info.get("status") or "").lower() not in {"closed", "canceled", "expired", "rejected"}:
        try:
            exchange.cancel_order(order_id, symbol)
            info = exchange.fetch_order(order_id, symbol)
        except Exception:
            pass
    return info


def create_protected_order(
    exchange,
    symbol: str,
    order_type: str,
    side: str,
    amount: float,
    price: float | None,
    stop_loss: float,
    take_profit: float,
    hedge_mode: bool,
    direction: str,
    reduce_only: bool = False,
) -> dict:
    method = getattr(exchange, "create_order_with_take_profit_and_stop_loss", None)
    if method is None:
        raise RuntimeError("Exchange does not support atomic SL/TP; entry blocked")
    normalized = normalize(symbol)
    params = {}
    if hedge_mode:
        params["positionSide"] = direction
    if reduce_only:
        params["reduceOnly"] = True
    return method(
        normalized,
        order_type,
        side,
        amount,
        price,
        takeProfit=take_profit,
        stopLoss=stop_loss,
        params=params,
    )


def close_market(exchange, symbol: str, direction: str, amount: float, hedge_mode: bool) -> dict:
    side = "sell" if direction == "LONG" else "buy"
    params = {"reduceOnly": True}
    if hedge_mode:
        params["positionSide"] = direction
    normalized = normalize(symbol)
    quantity = exchange.amount_to_precision(normalized, amount)
    order = exchange.create_order(normalized, "market", side, quantity, params=params)
    return wait_for_order(exchange, order, normalized)


def flatten_symbol(exchange, symbol: str, direction: str, hedge_mode: bool) -> bool:
    side, contracts, _ = get_position(exchange, symbol, direction)
    if contracts <= 0:
        return True
    try:
        close_market(exchange, symbol, direction, contracts, hedge_mode)
    except Exception:
        logging.exception("Could not flatten %s", symbol)
        return False
    return get_position(exchange, symbol, direction)[1] <= 1e-12


def append_csv_log(path: Path, row: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["time_utc", "symbol", "model", "action", "direction", "quantity", "entry_price", "exit_price", "pnl_usdt", "state"]
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        if not exists:
            writer.writeheader()
        writer.writerow({key: row.get(key, "") for key in fields})


def notify(settings: LiveSettings, title: str, text: str):
    if not settings.enable_telegram or not settings.telegram_token or not settings.telegram_chat_id:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{settings.telegram_token}/sendMessage",
            data={"chat_id": settings.telegram_chat_id, "text": f"{title}\n{text}"},
            timeout=10,
        )
    except Exception as exc:
        logging.error("Telegram notification failed: %s", type(exc).__name__)


class BingxSorokafinLiveBot:
    def __init__(self, exchange, configurations: list[LiveCombination], settings: LiveSettings, hedge_mode: bool = False):
        if not settings.use_sandbox and not settings.allow_live_trading:
            raise RuntimeError("Real trading is disabled")
        if not 0.75 <= settings.risk_config.risk_percent <= 1.0 or settings.risk_config.max_positions > 3 or settings.risk_config.max_daily_loss_pct > 2.5 or settings.risk_config.max_drawdown_pct > 6.0:
            raise ValueError("Live risk settings exceed mandatory limits")
        self.exchange = exchange
        self.configurations = list(configurations)
        self.settings = settings
        self.hedge_mode = hedge_mode
        self.entries_enabled = bool(self.configurations)
        self.state_valid = True
        self.cooldowns: dict[str, float] = {}
        self.positions: dict[str, LivePosition] = {}
        self.pending: dict[str, LivePending] = {}
        self._load_state()
        self.balance = self._fetch_balance() if self.configurations else 0.0
        self.risk = RiskManager(settings.risk_config, self.balance if self.balance > 0 else settings.risk_config.initial_equity)
        self.balance_valid = self.balance > 0
        self._configure_leverage()

    def _configure_leverage(self):
        if not hasattr(self.exchange, "set_leverage"):
            return
        for combination in self.configurations:
            try:
                params = {} if self.hedge_mode else {"side": "BOTH"}
                self.exchange.set_leverage(self.settings.leverage, normalize(combination.symbol), params=params)
            except Exception:
                self.state_valid = False
                logging.exception("Leverage setup failed for %s; entries blocked", combination.symbol)

    def _fetch_balance(self) -> float:
        currency = "VST" if self.settings.use_sandbox else "USDT"
        try:
            balance = self.exchange.fetch_balance()
            return float(balance.get("total", {}).get(currency, 0) or 0)
        except Exception:
            return 0.0

    def get_balance(self) -> float:
        self.balance = self._fetch_balance()
        self.balance_valid = self.balance > 0
        if hasattr(self, "risk") and self.balance_valid:
            self.risk.sync_equity(self.balance, pd.Timestamp.now(tz="UTC"))
        return self.balance

    def _load_state(self):
        path = self.settings.state_file
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.positions = {key: LivePosition(**value) for key, value in data.get("positions", {}).items()}
            self.pending = {key: LivePending(**value) for key, value in data.get("pending", {}).items()}
            self.cooldowns = data.get("cooldowns", {})
        except Exception:
            self.state_valid = False
            logging.error("Live state is corrupted; entries blocked")

    def _save_state(self):
        path = self.settings.state_file
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                {
                    "positions": {key: asdict(value) for key, value in self.positions.items()},
                    "pending": {key: asdict(value) for key, value in self.pending.items()},
                    "cooldowns": self.cooldowns,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        temporary.replace(path)

    def _combination_from_dict(self, value: dict) -> LiveCombination:
        data = dict(value)
        data["strategy"] = StrategyConfig(**data["strategy"])
        return LiveCombination(**data)

    def _combination_for_pending(self, pending: LivePending) -> LiveCombination:
        return self._combination_from_dict(pending.combination)

    def _combination_for_position(self, position: LivePosition) -> LiveCombination:
        return self._combination_from_dict(position.combination)

    def _can_enter(self) -> bool:
        return bool(
            self.entries_enabled
            and self.state_valid
            and self.balance_valid
            and len(self.positions) + len(self.pending) < self.settings.risk_config.max_positions
        )

    def _fetch_closed_frame(self, combination: LiveCombination) -> pd.DataFrame:
        interval = {"M15": "15m", "H1": "1h", "H4": "4h"}[combination.timeframe]
        rows = self.exchange.fetch_ohlcv(normalize(combination.symbol), interval, limit=300)
        frame = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True)
        frame = frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
        minutes = {"M15": 15, "H1": 60, "H4": 240}[combination.timeframe]
        now = pd.Timestamp.now(tz="UTC")
        return frame[frame.index + pd.Timedelta(minutes=minutes) <= now]

    def _spec(self, symbol: str) -> InstrumentSpec:
        market = self.exchange.market(normalize(symbol))
        precision = market.get("precision") or {}
        limits = (market.get("limits") or {}).get("amount") or {}
        amount_precision = precision.get("amount")
        price_precision = precision.get("price")
        quantity_step = precision_step(amount_precision, 0.001)
        price_step = precision_step(price_precision, 0.01)
        return InstrumentSpec(
            symbol=normalize(symbol),
            contract_size=float(market.get("contractSize") or 1.0),
            min_quantity=float(limits.get("min") or 0.001),
            quantity_step=quantity_step,
            price_step=price_step,
            max_quantity=float(limits.get("max") or 1000000.0),
        )

    def enter(self, combination: LiveCombination, signal_index: int, frame: pd.DataFrame):
        signals = prepare_signals(frame, combination.strategy)[0]
        candidates = signals.get(signal_index, [])
        if not candidates or not self._can_enter() or not self.risk.can_trade(frame.index[signal_index]):
            return False
        signal = candidates[0]
        row = frame.iloc[signal_index]
        estimated_entry = signal.limit_price if signal.entry_mode == "limit" else float(row["close"])
        if estimated_entry is None:
            return False
        if signal.entry_mode == "limit":
            current = self.exchange.fetch_ticker(normalize(combination.symbol))
            if signal.direction == "LONG" and estimated_entry >= float(current["ask"]):
                return False
            if signal.direction == "SHORT" and estimated_entry <= float(current["bid"]):
                return False
        spec = self._spec(combination.symbol)
        estimated_entry = round_to_step(estimated_entry, spec.price_step)
        stop = round_to_step(signal.stop, spec.price_step)
        quantity = calculate_position_size(
            self.balance,
            estimated_entry,
            stop,
            spec,
            self.settings.execution,
            self.settings.risk_config.risk_percent,
        )
        if quantity is None:
            return False
        if signal.target_price is not None:
            target = round_to_step(signal.target_price, spec.price_step)
        else:
            target = round_to_step(estimated_entry + (1 if signal.direction == "LONG" else -1) * signal.target_offset, spec.price_step)
        if signal.direction == "LONG" and not stop < estimated_entry < target:
            return False
        if signal.direction == "SHORT" and not target < estimated_entry < stop:
            return False
        if signal.min_reward_risk > 0:
            reward = (1 if signal.direction == "LONG" else -1) * (target - estimated_entry)
            risk = abs(estimated_entry - stop)
            if risk <= 0 or reward <= 0 or reward / risk < signal.min_reward_risk:
                return False
        side = "buy" if signal.direction == "LONG" else "sell"
        order_type = "limit" if signal.entry_mode == "limit" else "market"
        pending_id = f"{combination.coin}:{combination.timeframe}:{signal_index}:{time.time_ns()}"
        try:
            order = create_protected_order(
                self.exchange,
                combination.symbol,
                order_type,
                side,
                quantity,
                estimated_entry if order_type == "limit" else None,
                stop,
                target,
                self.hedge_mode,
                signal.direction,
            )
        except Exception:
            logging.exception("Protected entry failed for %s", combination.symbol)
            return False
        if order_type == "limit":
            self.pending[pending_id] = LivePending(
                pending_id=pending_id,
                combination=asdict(combination),
                symbol=normalize(combination.symbol),
                direction=signal.direction,
                order_id=str(order.get("id")),
                entry_price=estimated_entry,
                stop=stop,
                target_offset=signal.target_offset,
                quantity=quantity,
                created_time=datetime.now(timezone.utc).isoformat(),
                target_price=signal.target_price,
                min_reward_risk=signal.min_reward_risk,
            )
            self._save_state()
            return True
        info = wait_for_order(self.exchange, order, normalize(combination.symbol))
        if str(info.get("status") or "").lower() != "closed":
            return False
        return self._activate_order(
            combination, signal.direction, stop, signal.target_offset, quantity, info, signal.target_price, signal.min_reward_risk
        )

    def _activate_order(
        self,
        combination: LiveCombination,
        direction: str,
        stop: float,
        target_offset: float,
        quantity: float,
        order: dict,
        target_price: float | None = None,
        min_reward_risk: float = 0.0,
    ) -> bool:
        _, contracts, position = get_position(self.exchange, combination.symbol, direction)
        if contracts <= 0:
            self.state_valid = False
            logging.error("Filled order has no reconcilable position for %s", combination.symbol)
            return False
        entry = float(position.get("entryPrice") or position.get("average") or order.get("average") or order.get("price") or 0)
        if entry <= 0:
            entry = float(order.get("average") or order.get("price") or 0)
        spec = self._spec(combination.symbol)
        entry = round_to_step(entry, spec.price_step)
        stop = round_to_step(stop, spec.price_step)
        if target_price is not None:
            target = round_to_step(target_price, spec.price_step)
        else:
            target = round_to_step(entry + (1 if direction == "LONG" else -1) * target_offset, spec.price_step)
        if direction == "LONG" and not stop < entry < target:
            flatten_symbol(self.exchange, combination.symbol, direction, self.hedge_mode)
            self.state_valid = False
            return False
        if direction == "SHORT" and not target < entry < stop:
            flatten_symbol(self.exchange, combination.symbol, direction, self.hedge_mode)
            self.state_valid = False
            return False
        if min_reward_risk > 0:
            reward = (1 if direction == "LONG" else -1) * (target - entry)
            risk = abs(entry - stop)
            if risk <= 0 or reward <= 0 or reward / risk < min_reward_risk:
                flatten_symbol(self.exchange, combination.symbol, direction, self.hedge_mode)
                self.state_valid = False
                return False
        position_id = f"{combination.coin}:{combination.timeframe}:{time.time_ns()}"
        self.positions[position_id] = LivePosition(
            position_id=position_id,
            combination=asdict(combination),
            symbol=normalize(combination.symbol),
            direction=direction,
            entry_price=entry,
            stop=stop,
            target=target,
            volume=contracts,
            remaining_volume=contracts,
            entry_time=datetime.now(timezone.utc).isoformat(),
        )
        self._save_state()
        append_csv_log(
            self.settings.log_file,
            {
                "time_utc": datetime.now(timezone.utc).isoformat(),
                "symbol": combination.symbol,
                "model": combination.strategy.model,
                "action": "OPEN",
                "direction": direction,
                "quantity": contracts,
                "entry_price": entry,
                "state": "ACTIVE",
            },
        )
        return True

    def _reconcile_pending(self):
        for pending_id, pending in list(self.pending.items()):
            try:
                order = self.exchange.fetch_order(pending.order_id, pending.symbol)
            except Exception:
                continue
            status = str(order.get("status") or "").lower()
            created = pd.Timestamp(pending.created_time)
            expired = pd.Timestamp.now(tz="UTC") - created > pd.Timedelta(minutes=self.settings.order_expiry_minutes)
            if status != "closed" and expired:
                try:
                    self.exchange.cancel_order(pending.order_id, pending.symbol)
                except Exception:
                    self.state_valid = False
                    logging.exception("Could not expire %s; pending state retained", pending.order_id)
                    continue
                del self.pending[pending_id]
                self._save_state()
                continue
            if status in {"canceled", "expired", "rejected"}:
                del self.pending[pending_id]
                self._save_state()
                continue
            if status != "closed":
                continue
            combination = self._combination_for_pending(pending)
            if self._activate_order(
                combination,
                pending.direction,
                pending.stop,
                pending.target_offset,
                pending.quantity,
                order,
                pending.target_price,
                pending.min_reward_risk,
            ):
                del self.pending[pending_id]
                self._save_state()
            else:
                pending.stage = "EMERGENCY"
                self.state_valid = False
                self._save_state()

    def _register_close_pnl(self, position: LivePosition, exit_price: float, closed_quantity: float):
        if closed_quantity <= 0 or position.volume <= 0:
            return
        spec = self._spec(position.symbol)
        sign = 1 if position.direction == "LONG" else -1
        gross = sign * (exit_price - position.entry_price) * closed_quantity * spec.contract_size
        entry_notional = position.entry_price * closed_quantity * spec.contract_size
        exit_notional = exit_price * closed_quantity * spec.contract_size
        fees = (entry_notional + exit_notional) * self.settings.execution.taker_fee_bps / 10000
        spread = (entry_notional + exit_notional) * self.settings.execution.spread_bps / 10000
        slippage = exit_notional * self.settings.execution.exit_slippage_bps / 10000
        net = gross - fees - spread - slippage
        self.risk.register_pnl(net, pd.Timestamp.now(tz="UTC"))

    def _close_or_partial(self, position: LivePosition, reason: str):
        if reason == "TP1" and not position.partial_done and position.remaining_volume >= 2 * self._spec(position.symbol).min_quantity:
            partial = position.remaining_volume * 0.8
            try:
                info = close_market(self.exchange, position.symbol, position.direction, partial, self.hedge_mode)
            except Exception:
                logging.exception("Partial close failed for %s", position.symbol)
                return
            exit_price = float(info.get("average") or info.get("price") or position.entry_price)
            self._register_close_pnl(position, exit_price, partial)
            remaining_side, remaining, _ = get_position(self.exchange, position.symbol, position.direction)
            if remaining <= 0:
                residual = max(position.remaining_volume - partial, 0.0)
                self._register_close_pnl(position, exit_price, residual)
                del self.positions[position.position_id]
            else:
                position.partial_done = True
                position.remaining_volume = remaining
                position.stop = position.entry_price
                position.target = None
                position.stage = "BREAKEVEN"
            self._save_state()
            append_csv_log(
                self.settings.log_file,
                {
                    "time_utc": datetime.now(timezone.utc).isoformat(),
                    "symbol": position.symbol,
                    "model": position.combination["strategy"]["model"],
                    "action": "PARTIAL_80",
                    "direction": position.direction,
                    "quantity": partial,
                    "entry_price": position.entry_price,
                    "state": position.stage,
                },
            )
            return
        try:
            ticker = self.exchange.fetch_ticker(position.symbol)
            exit_price = float(ticker["bid"] if position.direction == "LONG" else ticker["ask"])
        except Exception:
            exit_price = position.entry_price
        closed_quantity = position.remaining_volume
        if flatten_symbol(self.exchange, position.symbol, position.direction, self.hedge_mode):
            self._register_close_pnl(position, exit_price, closed_quantity)
            del self.positions[position.position_id]
            self._save_state()
            append_csv_log(
                self.settings.log_file,
                {
                    "time_utc": datetime.now(timezone.utc).isoformat(),
                    "symbol": position.symbol,
                    "model": position.combination["strategy"]["model"],
                    "action": reason,
                    "direction": position.direction,
                    "quantity": position.remaining_volume,
                    "entry_price": position.entry_price,
                    "state": "CLOSED",
                },
            )

    def _manage_positions(self):
        for position_id, position in list(self.positions.items()):
            _, contracts, _ = get_position(self.exchange, position.symbol, position.direction)
            if contracts <= 0:
                try:
                    ticker = self.exchange.fetch_ticker(position.symbol)
                    exit_price = float(ticker["bid"] if position.direction == "LONG" else ticker["ask"])
                except Exception:
                    exit_price = position.entry_price
                self._register_close_pnl(position, exit_price, position.remaining_volume)
                del self.positions[position_id]
                self._save_state()
                continue
            position.remaining_volume = contracts
            ticker = self.exchange.fetch_ticker(position.symbol)
            close_price = float(ticker["bid"] if position.direction == "LONG" else ticker["ask"])
            if not position.partial_done:
                stopped = close_price <= position.stop if position.direction == "LONG" else close_price >= position.stop
                targeted = position.target is not None and (close_price >= position.target if position.direction == "LONG" else close_price <= position.target)
                if stopped:
                    self._close_or_partial(position, "SL")
                elif targeted:
                    self._close_or_partial(position, "TP1")
            else:
                stopped = close_price <= position.stop if position.direction == "LONG" else close_price >= position.stop
                if stopped:
                    self._close_or_partial(position, "BREAKEVEN_SL")
        self._save_state()

    def reconcile_on_start(self):
        self._reconcile_pending()
        self._manage_positions()

    def flatten_all(self):
        for pending_id, pending in list(self.pending.items()):
            try:
                self.exchange.cancel_order(pending.order_id, pending.symbol)
            except Exception:
                self.state_valid = False
                logging.exception("Could not cancel %s; pending state retained", pending.order_id)
                continue
            del self.pending[pending_id]
        for position_id, position in list(self.positions.items()):
            if flatten_symbol(self.exchange, position.symbol, position.direction, self.hedge_mode):
                del self.positions[position_id]
            else:
                self.state_valid = False
                logging.error("Emergency flatten failed for %s; state retained", position.symbol)
        self._save_state()

    def scan_entries(self):
        if not self._can_enter() or not self.risk.can_trade(pd.Timestamp.now(tz="UTC")):
            return
        for combination in self.configurations:
            if not self._can_enter():
                return
            try:
                frame = self._fetch_closed_frame(combination)
                if len(frame) < max(60, combination.strategy.slow_ema + 2):
                    continue
                signals = prepare_signals(frame, combination.strategy)[0]
                latest_index = len(frame) - 1
                if latest_index not in signals:
                    continue
                if self.enter(combination, latest_index, frame):
                    self.cooldowns[combination.coin] = time.time()
            except Exception:
                logging.exception("Live scan failed for %s", combination.coin)

    def run_once(self):
        if not self.entries_enabled or not self.state_valid:
            logging.error("Live entries blocked: empty portfolio or invalid state")
            return
        self.get_balance()
        self._reconcile_pending()
        self._manage_positions()
        if not self.risk.can_trade(pd.Timestamp.now(tz="UTC")):
            self.flatten_all()
            return
        self.scan_entries()

    def run_forever(self):
        while True:
            try:
                self.run_once()
            except Exception:
                logging.exception("Live iteration failed")
            time.sleep(self.settings.poll_seconds)


def main():
    parser = argparse.ArgumentParser(prog="bingx-sorokafin-live")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not DEFAULT_PORTFOLIO:
        print("No OOS-approved combinations; live entries are blocked.")
        return
    settings = load_live_settings()
    exchange = create_bingx_exchange(settings)
    bot = BingxSorokafinLiveBot(exchange, DEFAULT_PORTFOLIO, settings, detect_hedge_mode(exchange))
    bot.reconcile_on_start()
    if args.once:
        bot.run_once()
    else:
        bot.run_forever()


if __name__ == "__main__":
    main()
