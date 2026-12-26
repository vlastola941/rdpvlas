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

from .config import (
    DERIBIT_DEFAULT_CACHE_TTL_SECONDS,
    DERIBIT_DEFAULT_MIN_REWARD_R,
    DERIBIT_DEFAULT_WALL_ATR,
    ExecutionConfig,
    InstrumentSpec,
    RiskConfig,
    StrategyConfig,
)
from .data import precision_step
from .deribit_options import DeribitOptionsFetcher, calculate_hybrid_signal, deribit_filter_allowed
from .models import Signal, prepare_signals
from .risk import RiskManager, calculate_position_size, round_to_step


HOME = Path.home()
CSV_FIELDS = [
    "time_utc",
    "symbol",
    "timeframe",
    "model",
    "action",
    "direction",
    "quantity",
    "entry_price",
    "exit_price",
    "sl",
    "tp",
    "pnl_usdt",
    "balance",
    "state",
]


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
    research_only: bool = False

    def __post_init__(self):
        if self.timeframe not in {"M15", "H1", "H4"}:
            raise ValueError("invalid live timeframe")
        if self.research_only:
            if self.oos_approved or self.coin not in {"BTC", "ETH"} or self.timeframe != "H1":
                raise ValueError("invalid research-only Deribit combination")
            return
        if not self.oos_approved:
            raise ValueError("live combinations require explicit OOS approval")
        if self.round_trips < 5 or self.net_pnl_usdt <= 0 or self.profit_factor <= 1 or self.max_drawdown_pct > 6:
            raise ValueError("combination does not meet the strict OOS filter")
        if self.fold_count < 1 or self.positive_folds != self.fold_count:
            raise ValueError("combination must be positive in every outer fold")


DEFAULT_PORTFOLIO: list[LiveCombination] = [
    LiveCombination(
        coin="LINK",
        symbol="LINK/USDT:USDT",
        timeframe="H1",
        strategy=StrategyConfig(
            model="combined",
            cube_entry_mode="market",
            liquidity_entry_mode="limit",
            min_body_atr=1.0,
            liquidity_impulse_atr=1.5,
            liquidity_use_wick=False,
        ),
        net_pnl_usdt=1354.48,
        profit_factor=99.0,
        round_trips=5,
        positive_folds=3,
        fold_count=3,
        max_drawdown_pct=1.42,
    ),
    LiveCombination(
        coin="ETH",
        symbol="ETH/USDT:USDT",
        timeframe="M15",
        strategy=StrategyConfig(model="cube", cube_entry_mode="market", min_body_atr=1.0),
        net_pnl_usdt=975.08,
        profit_factor=1.93,
        round_trips=21,
        positive_folds=3,
        fold_count=3,
        max_drawdown_pct=5.03,
    ),
    LiveCombination(
        coin="BTC",
        symbol="BTC/USDT:USDT",
        timeframe="H1",
        strategy=StrategyConfig(
            model="combined",
            cube_entry_mode="market",
            liquidity_entry_mode="limit",
            min_body_atr=0.0,
            liquidity_impulse_atr=1.5,
            liquidity_use_wick=False,
        ),
        net_pnl_usdt=724.17,
        profit_factor=2.87,
        round_trips=9,
        positive_folds=3,
        fold_count=3,
        max_drawdown_pct=5.02,
    ),
    LiveCombination(
        coin="XRP",
        symbol="XRP/USDT:USDT",
        timeframe="H1",
        strategy=StrategyConfig(model="cube", cube_entry_mode="market", min_body_atr=0.0),
        net_pnl_usdt=619.27,
        profit_factor=4.10,
        round_trips=6,
        positive_folds=3,
        fold_count=3,
        max_drawdown_pct=2.88,
    ),
    LiveCombination(
        coin="LINK",
        symbol="LINK/USDT:USDT",
        timeframe="H4",
        strategy=StrategyConfig(
            model="combined",
            cube_entry_mode="market",
            liquidity_entry_mode="limit",
            min_body_atr=0.0,
            liquidity_impulse_atr=1.5,
            liquidity_use_wick=False,
        ),
        net_pnl_usdt=439.15,
        profit_factor=5.27,
        round_trips=5,
        positive_folds=3,
        fold_count=3,
        max_drawdown_pct=2.69,
    ),
    LiveCombination(
        coin="NEAR",
        symbol="NEAR/USDT:USDT",
        timeframe="H1",
        strategy=StrategyConfig(
            model="combined",
            cube_entry_mode="market",
            liquidity_entry_mode="limit",
            min_body_atr=0.0,
            liquidity_impulse_atr=2.0,
            liquidity_use_wick=False,
        ),
        net_pnl_usdt=349.93,
        profit_factor=1.72,
        round_trips=10,
        positive_folds=3,
        fold_count=3,
        max_drawdown_pct=2.57,
    ),
]


def _deribit_hybrid_combination(coin: str) -> LiveCombination:
    return LiveCombination(
        coin=coin,
        symbol=f"{coin}/USDT:USDT",
        timeframe="H1",
        strategy=StrategyConfig(model="combined", cube_entry_mode="market", liquidity_entry_mode="market"),
        net_pnl_usdt=0.0,
        profit_factor=0.0,
        round_trips=0,
        positive_folds=0,
        fold_count=0,
        max_drawdown_pct=0.0,
        oos_approved=False,
        research_only=True,
    )


def deribit_hybrid_combinations() -> list[LiveCombination]:
    return [_deribit_hybrid_combination("BTC"), _deribit_hybrid_combination("ETH")]


def portfolio_for_settings(settings) -> list[LiveCombination]:
    configurations = list(DEFAULT_PORTFOLIO)
    if settings.enable_deribit_hybrid:
        if not settings.use_sandbox:
            raise RuntimeError("Deribit hybrid combinations are demo/VST research only")
        configurations.extend(deribit_hybrid_combinations())
    return configurations


@dataclass
class LiveSettings:
    api_key: str = ""
    secret_key: str = ""
    use_sandbox: bool = True
    allow_live_trading: bool = False
    real_portfolio_approved: bool = False
    leverage: int = 5
    poll_seconds: int = 30
    order_expiry_minutes: int = 180
    risk_config: RiskConfig = field(default_factory=RiskConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    state_file: Path = HOME / ".bingx_sorokafin_state.json"
    log_file: Path = HOME / "Desktop" / "bingx_sorokafin_trades.csv"
    enable_telegram: bool = False
    telegram_token: str = ""
    telegram_chat_id: str = ""
    trail_atr_mult: float = 1.0
    trail_activation_atr: float = 1.5
    use_deribit_filter: bool = True
    enable_deribit_hybrid: bool = True
    deribit_cache_seconds: int = DERIBIT_DEFAULT_CACHE_TTL_SECONDS
    deribit_wall_atr: float = DERIBIT_DEFAULT_WALL_ATR
    deribit_min_reward_r: float = DERIBIT_DEFAULT_MIN_REWARD_R
    deribit_timeout: float = 10.0

    def __post_init__(self):
        if self.deribit_cache_seconds < 1 or self.deribit_timeout <= 0:
            raise ValueError("invalid Deribit cache or timeout")
        if self.deribit_wall_atr < 0 or self.deribit_min_reward_r <= 0:
            raise ValueError("invalid Deribit filter parameters")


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
    entry_order_id: str = ""
    registered_pnl_usdt: float | None = None
    last_trail_update: str = ""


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
    real_portfolio_approved = env_flag("BINGX_REAL_PORTFOLIO_APPROVED", False)
    if not use_sandbox and not allow_live:
        raise RuntimeError("Real trading requires ALLOW_LIVE_TRADING=True")
    if not use_sandbox and not real_portfolio_approved:
        raise RuntimeError("Real trading requires BINGX_REAL_PORTFOLIO_APPROVED=True after a fixed-configuration holdout")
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
    trail_atr_mult = float(os.getenv("BINGX_TRAIL_ATR_MULT", "1.0"))
    trail_activation_atr = float(os.getenv("BINGX_TRAIL_ACTIVATION_ATR", "1.5"))
    if trail_atr_mult < 0 or trail_activation_atr < 0:
        raise RuntimeError("ATR trailing settings cannot be negative")
    use_deribit_filter = env_flag("BINGX_USE_DERIBIT_FILTER", True)
    enable_deribit_hybrid = env_flag("BINGX_ENABLE_DERIBIT_HYBRID", use_sandbox)
    deribit_cache_seconds = int(os.getenv("BINGX_DERIBIT_CACHE_SECONDS", str(DERIBIT_DEFAULT_CACHE_TTL_SECONDS)))
    deribit_wall_atr = float(os.getenv("BINGX_DERIBIT_WALL_ATR", str(DERIBIT_DEFAULT_WALL_ATR)))
    deribit_min_reward_r = float(os.getenv("BINGX_DERIBIT_MIN_REWARD_R", str(DERIBIT_DEFAULT_MIN_REWARD_R)))
    deribit_timeout = float(os.getenv("BINGX_DERIBIT_TIMEOUT", "10"))
    if deribit_cache_seconds < 1 or deribit_timeout <= 0 or deribit_wall_atr < 0 or deribit_min_reward_r <= 0:
        raise RuntimeError("Invalid Deribit cache, timeout, wall ATR or reward settings")
    if not use_sandbox and enable_deribit_hybrid:
        raise RuntimeError("Deribit hybrid combinations are demo/VST research only")
    return LiveSettings(
        api_key=api_key,
        secret_key=secret_key,
        use_sandbox=use_sandbox,
        allow_live_trading=allow_live,
        real_portfolio_approved=real_portfolio_approved,
        leverage=int(os.getenv("BINGX_LEVERAGE", "5")),
        poll_seconds=int(os.getenv("BINGX_POLL_SECONDS", "30")),
        order_expiry_minutes=order_expiry_minutes,
        risk_config=risk_config,
        state_file=Path(os.getenv("BINGX_STATE_FILE", str(HOME / ".bingx_sorokafin_state.json"))),
        log_file=Path(os.getenv("BINGX_LOG_FILE", str(HOME / "Desktop" / "bingx_sorokafin_trades.csv"))),
        enable_telegram=env_flag("ENABLE_TELEGRAM", False),
        telegram_token=os.getenv("TG_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TG_CHAT_ID", "").strip(),
        trail_atr_mult=trail_atr_mult,
        trail_activation_atr=trail_activation_atr,
        use_deribit_filter=use_deribit_filter,
        enable_deribit_hybrid=enable_deribit_hybrid,
        deribit_cache_seconds=deribit_cache_seconds,
        deribit_wall_atr=deribit_wall_atr,
        deribit_min_reward_r=deribit_min_reward_r,
        deribit_timeout=deribit_timeout,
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


def _order_params(hedge_mode: bool, direction: str, reduce_only: bool = False) -> dict:
    if hedge_mode:
        return {"positionSide": direction}
    return {"reduceOnly": True} if reduce_only else {}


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
    normalized = normalize(symbol)
    params = _order_params(hedge_mode, direction, reduce_only)
    method = getattr(exchange, "create_order_with_take_profit_and_stop_loss", None)
    if method is not None:
        try:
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
        except NotImplementedError:
            logging.warning("Atomic SL/TP is unavailable; using BingX STOP_MARKET/TAKE_PROFIT_MARKET fallback")
        except Exception:
            logging.exception("Atomic protected entry failed; entry blocked to avoid duplicate orders")
            raise
    fallback_params = dict(params)
    fallback_params["STOP_MARKET"] = {
        "stopLossPrice": stop_loss,
        "price": stop_loss,
        "workingType": "MARK_PRICE",
    }
    fallback_params["TAKE_PROFIT_MARKET"] = {
        "takeProfitPrice": take_profit,
        "price": take_profit,
        "workingType": "MARK_PRICE",
    }
    fallback_method = getattr(exchange, "create_order", None)
    if fallback_method is None:
        raise RuntimeError("Exchange does not support protected entries; entry blocked")
    return fallback_method(normalized, order_type, side, amount, price, params=fallback_params)


def close_market(exchange, symbol: str, direction: str, amount: float, hedge_mode: bool) -> dict:
    side = "sell" if direction == "LONG" else "buy"
    params = _order_params(hedge_mode, direction, reduce_only=True)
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
    write_header = not path.exists() or path.stat().st_size == 0
    if not write_header:
        with path.open("r", encoding="utf-8") as handle:
            header = handle.readline().rstrip("\r\n")
        if header != ";".join(CSV_FIELDS):
            legacy = path.with_name(path.name + ".legacy")
            counter = 1
            while legacy.exists():
                legacy = path.with_name(path.name + f".legacy.{counter}")
                counter += 1
            path.replace(legacy)
            write_header = True
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, delimiter=";")
        if write_header:
            writer.writeheader()
        writer.writerow({key: row.get(key, "") for key in CSV_FIELDS})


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
    def __init__(self, exchange, configurations: list[LiveCombination], settings: LiveSettings, hedge_mode: bool = False, deribit_fetcher=None):
        if not settings.use_sandbox and (not settings.allow_live_trading or not settings.real_portfolio_approved):
            raise RuntimeError("Real trading requires explicit trading and fixed-holdout portfolio approval")
        if not settings.use_sandbox and any(combination.research_only for combination in configurations):
            raise RuntimeError("Research-only Deribit combinations cannot be used in real trading")
        if not 0.75 <= settings.risk_config.risk_percent <= 1.0 or settings.risk_config.max_positions > 3 or settings.risk_config.max_daily_loss_pct > 2.5 or settings.risk_config.max_drawdown_pct > 6.0:
            raise ValueError("Live risk settings exceed mandatory limits")
        self.exchange = exchange
        self.configurations = list(configurations)
        self.settings = settings
        self.hedge_mode = hedge_mode
        self.deribit = deribit_fetcher or DeribitOptionsFetcher(
            cache_ttl_seconds=settings.deribit_cache_seconds,
            timeout=settings.deribit_timeout,
        )
        self.entries_enabled = bool(self.configurations)
        self.state_valid = True
        self.cooldowns: dict[str, float] = {}
        self.positions: dict[str, LivePosition] = {}
        self.pending: dict[str, LivePending] = {}
        self.reconciled_trade_ids: set[str] = set()
        self._load_state()
        self.balance = self._fetch_balance() if self.configurations else 0.0
        self.risk = RiskManager(settings.risk_config, self.balance if self.balance > 0 else settings.risk_config.initial_equity)
        self.balance_valid = self.balance > 0
        self._configure_leverage()

    def _configure_leverage(self):
        if not hasattr(self.exchange, "set_leverage"):
            return
        seen = set()
        for combination in self.configurations:
            symbol = normalize(combination.symbol)
            if symbol in seen:
                continue
            seen.add(symbol)
            try:
                if self.hedge_mode:
                    self.exchange.set_leverage(self.settings.leverage, symbol, params={"side": "LONG"})
                    self.exchange.set_leverage(self.settings.leverage, symbol, params={"side": "SHORT"})
                else:
                    self.exchange.set_leverage(self.settings.leverage, symbol, params={"side": "BOTH"})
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
            self.reconciled_trade_ids = set(data.get("reconciled_trade_ids", []))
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
                    "reconciled_trade_ids": sorted(self.reconciled_trade_ids),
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

    def _log_position(self, position: LivePosition, action: str, quantity: float, exit_price="", pnl="", state: str = ""):
        combination = position.combination
        append_csv_log(
            self.settings.log_file,
            {
                "time_utc": datetime.now(timezone.utc).isoformat(),
                "symbol": position.symbol,
                "timeframe": combination.get("timeframe", ""),
                "model": (combination.get("strategy") or {}).get("model", ""),
                "action": action,
                "direction": position.direction,
                "quantity": quantity,
                "entry_price": position.entry_price,
                "exit_price": exit_price,
                "sl": position.stop,
                "tp": position.target if position.target is not None else "",
                "pnl_usdt": pnl,
                "balance": self.balance,
                "state": state,
            },
        )

    def _fetch_atr(self, combination: LiveCombination, period: int = 14) -> float:
        try:
            interval = {"M15": "15m", "H1": "1h", "H4": "4h"}[combination.timeframe]
            rows = self.exchange.fetch_ohlcv(normalize(combination.symbol), interval, limit=period + 2)
            if len(rows) < period + 1:
                return 0.0
            frame = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True)
            frame = frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
            minutes = {"M15": 15, "H1": 60, "H4": 240}[combination.timeframe]
            now = pd.Timestamp.now(tz="UTC")
            frame = frame[frame.index + pd.Timedelta(minutes=minutes) <= now]
            if len(frame) < period + 1:
                return 0.0
            previous_close = frame["close"].shift(1)
            true_range = pd.concat(
                [
                    frame["high"] - frame["low"],
                    (frame["high"] - previous_close).abs(),
                    (frame["low"] - previous_close).abs(),
                ],
                axis=1,
            ).max(axis=1)
            return float(true_range.tail(period).mean())
        except Exception:
            return 0.0

    def _update_trailing_stop(self, position: LivePosition, combination: LiveCombination) -> bool:
        if not position.partial_done or self.settings.trail_atr_mult <= 0:
            return False
        atr = self._fetch_atr(combination)
        if atr <= 0:
            return False
        try:
            ticker = self.exchange.fetch_ticker(position.symbol)
            current_price = float(ticker["bid"] if position.direction == "LONG" else ticker["ask"])
        except Exception:
            return False
        if self.settings.trail_activation_atr * atr > 0:
            profit_distance = current_price - position.entry_price if position.direction == "LONG" else position.entry_price - current_price
            if profit_distance < self.settings.trail_activation_atr * atr:
                return False
        spec = self._spec(position.symbol)
        if position.direction == "LONG":
            candidate = round_to_step(max(position.entry_price, current_price - self.settings.trail_atr_mult * atr), spec.price_step)
            if candidate <= position.stop or candidate >= current_price:
                return False
        else:
            candidate = round_to_step(min(position.entry_price, current_price + self.settings.trail_atr_mult * atr), spec.price_step)
            if candidate >= position.stop or candidate <= current_price:
                return False
        position.stop = candidate
        position.last_trail_update = datetime.now(timezone.utc).isoformat()
        return True

    def _deribit_levels(self, coin: str):
        if coin not in {"BTC", "ETH"}:
            return None
        try:
            return self.deribit.get_levels(coin)
        except Exception as exc:
            logging.warning("Deribit %s request failed (%s); levels withheld", coin, type(exc).__name__)
            return None

    def _deribit_filter_allows(self, combination: LiveCombination, direction: str, price: float, atr: float) -> bool:
        if combination.coin not in {"BTC", "ETH"} or not self.settings.use_deribit_filter:
            return True
        levels = self._deribit_levels(combination.coin)
        if levels is None:
            logging.warning("Deribit filter has no fresh levels for %s; entry blocked", combination.coin)
            return False
        return deribit_filter_allowed(levels, direction, price, atr, self.settings.deribit_wall_atr)

    def _resolve_atr(self, combination: LiveCombination, value) -> float:
        try:
            atr = float(value)
            if pd.notna(atr) and atr > 0:
                return atr
        except (TypeError, ValueError):
            pass
        return self._fetch_atr(combination)

    def enter(self, combination: LiveCombination, signal_index: int, frame: pd.DataFrame):
        signals, indicators = prepare_signals(frame, combination.strategy)
        candidates = signals.get(signal_index, [])
        if not candidates or not self._can_enter() or not self.risk.can_trade(frame.index[signal_index]):
            return False
        signal = candidates[0]
        atr = self._resolve_atr(combination, indicators.iloc[signal_index]["atr"])
        return self._enter_signal(combination, signal, frame, signal_index, atr)

    def _enter_signal(
        self,
        combination: LiveCombination,
        signal: Signal,
        frame: pd.DataFrame,
        signal_index: int,
        atr: float,
        entry_override: float | None = None,
        target_override: float | None = None,
        apply_deribit_filter: bool = True,
    ) -> bool:
        row = frame.iloc[signal_index]
        estimated_entry = entry_override if entry_override is not None else (signal.limit_price if signal.entry_mode == "limit" else float(row["close"]))
        if estimated_entry is None:
            return False
        filter_price = estimated_entry
        if signal.entry_mode == "limit":
            current = self.exchange.fetch_ticker(normalize(combination.symbol))
            if signal.direction == "LONG" and estimated_entry >= float(current["ask"]):
                return False
            if signal.direction == "SHORT" and estimated_entry <= float(current["bid"]):
                return False
            filter_price = float(current["ask"] if signal.direction == "LONG" else current["bid"])
        elif apply_deribit_filter and combination.coin in {"BTC", "ETH"}:
            try:
                current = self.exchange.fetch_ticker(normalize(combination.symbol))
                filter_price = float(current["ask"] if signal.direction == "LONG" else current["bid"])
            except Exception:
                return False
        if apply_deribit_filter and not self._deribit_filter_allows(combination, signal.direction, filter_price, atr):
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
        target = round_to_step(
            target_override if target_override is not None else estimated_entry + (1 if signal.direction == "LONG" else -1) * signal.target_offset,
            spec.price_step,
        )
        if signal.direction == "LONG" and not stop < estimated_entry < target:
            return False
        if signal.direction == "SHORT" and not target < estimated_entry < stop:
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
                target_offset=signal.target_offset if target_override is None else abs(target - estimated_entry),
                quantity=quantity,
                created_time=datetime.now(timezone.utc).isoformat(),
            )
            self._save_state()
            return True
        info = wait_for_order(self.exchange, order, normalize(combination.symbol))
        if str(info.get("status") or "").lower() != "closed":
            return False
        return self._activate_order(combination, signal.direction, stop, signal.target_offset, quantity, info, target_override=target_override)

    def enter_deribit_hybrid(self, combination: LiveCombination, frame: pd.DataFrame) -> bool:
        if frame.empty:
            return False
        if not combination.research_only or not self.settings.enable_deribit_hybrid or not self.settings.use_sandbox:
            return False
        if not self._can_enter() or not self.risk.can_trade(frame.index[-1]):
            return False
        levels = self._deribit_levels(combination.coin)
        if levels is None:
            return False
        _, indicators = prepare_signals(frame, combination.strategy)
        atr = self._resolve_atr(combination, indicators.iloc[-1]["atr"])
        if atr <= 0:
            return False
        bars = frame[["open", "high", "low", "close"]].to_dict("records")
        hybrid = calculate_hybrid_signal(
            bars,
            levels,
            atr,
            min_reward_r=self.settings.deribit_min_reward_r,
            stop_buffer_atr=combination.strategy.cube_stop_buffer_atr,
        )
        if hybrid is None:
            return False
        signal = Signal(
            model="combined",
            direction=hybrid.direction,
            entry_mode="market",
            limit_price=None,
            stop=hybrid.stop,
            target_offset=abs(hybrid.target - hybrid.entry),
            signal_index=len(frame) - 1,
            setup_index=len(frame) - 2,
        )
        return self._enter_signal(
            combination,
            signal,
            frame,
            len(frame) - 1,
            atr,
            entry_override=hybrid.entry,
            target_override=hybrid.target,
            apply_deribit_filter=False,
        )

    def _activate_order(self, combination: LiveCombination, direction: str, stop: float, target_offset: float, quantity: float, order: dict, target_override: float | None = None) -> bool:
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
        target = round_to_step(
            target_override if target_override is not None else entry + (1 if direction == "LONG" else -1) * target_offset,
            spec.price_step,
        )
        if direction == "LONG" and not stop < entry < target:
            flatten_symbol(self.exchange, combination.symbol, direction, self.hedge_mode)
            self.state_valid = False
            return False
        if direction == "SHORT" and not target < entry < stop:
            flatten_symbol(self.exchange, combination.symbol, direction, self.hedge_mode)
            self.state_valid = False
            return False
        position_id = f"{combination.coin}:{combination.timeframe}:{time.time_ns()}"
        live_position = LivePosition(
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
            entry_order_id=str(order.get("id") or ""),
            registered_pnl_usdt=0.0,
        )
        self.positions[position_id] = live_position
        self._save_state()
        self._log_position(live_position, "OPEN", contracts, state="ACTIVE")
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
            if self._activate_order(combination, pending.direction, pending.stop, pending.target_offset, pending.quantity, order):
                del self.pending[pending_id]
                self._save_state()
            else:
                pending.stage = "EMERGENCY"
                self.state_valid = False
                self._save_state()

    @staticmethod
    def _history_timestamp(value) -> int:
        if value is None:
            return 0
        if isinstance(value, (int, float)):
            numeric = float(value)
            return int(numeric if numeric > 1e12 else numeric * 1000)
        return int(pd.Timestamp(value).timestamp() * 1000)

    @staticmethod
    def _execution_side(execution: dict) -> str:
        value = str(execution.get("side") or execution.get("positionSide") or "").lower()
        if value in {"buy", "long"}:
            return "buy"
        if value in {"sell", "short"}:
            return "sell"
        return ""

    def _call_history(self, method_name: str, symbol: str, since: int) -> list:
        method = getattr(self.exchange, method_name, None)
        if method is None:
            return []
        try:
            return method(symbol, since=since, limit=1000) or []
        except TypeError:
            try:
                return method(since=since, limit=1000) or []
            except Exception:
                return []
        except Exception:
            return []

    def _fetch_position_executions(self, position: LivePosition) -> list[dict]:
        symbol = normalize(position.symbol)
        try:
            entry_time = pd.Timestamp(position.entry_time)
            since = int((entry_time - pd.Timedelta(days=1)).timestamp() * 1000)
        except Exception:
            since = 0
        executions = []
        for trade in self._call_history("fetch_my_trades", symbol, since):
            trade_symbol = trade.get("symbol")
            if trade_symbol and normalize(trade_symbol) != symbol:
                continue
            side = self._execution_side(trade)
            amount = float(trade.get("amount") or trade.get("filled") or trade.get("quantity") or 0)
            price = float(trade.get("price") or trade.get("average") or 0)
            if side not in {"buy", "sell"} or amount <= 0 or price <= 0:
                continue
            timestamp = self._history_timestamp(trade.get("timestamp") or trade.get("datetime") or trade.get("time"))
            order_id = str(trade.get("order") or trade.get("orderId") or trade.get("order_id") or trade.get("id") or "")
            execution_id = str(trade.get("id") or order_id or f"{timestamp}:{side}:{price}:{amount}")
            executions.append(
                {
                    "id": execution_id,
                    "order_id": order_id,
                    "timestamp": timestamp,
                    "side": side,
                    "amount": amount,
                    "price": price,
                    "fee": trade.get("fee") or {},
                }
            )
        if executions:
            return sorted(executions, key=lambda item: item["timestamp"])
        for order in self._call_history("fetch_closed_orders", symbol, since):
            if str(order.get("status") or "closed").lower() not in {"closed", "filled"}:
                continue
            order_symbol = order.get("symbol")
            if order_symbol and normalize(order_symbol) != symbol:
                continue
            side = self._execution_side(order)
            amount = float(order.get("filled") or order.get("amount") or 0)
            price = float(order.get("average") or order.get("price") or 0)
            if side not in {"buy", "sell"} or amount <= 0 or price <= 0:
                continue
            timestamp = self._history_timestamp(order.get("lastTradeTimestamp") or order.get("timestamp") or order.get("datetime"))
            order_id = str(order.get("id") or "")
            executions.append(
                {
                    "id": order_id or f"{timestamp}:{side}:{price}:{amount}",
                    "order_id": order_id,
                    "timestamp": timestamp,
                    "side": side,
                    "amount": amount,
                    "price": price,
                    "fee": order.get("fee") or {},
                }
            )
        return sorted(executions, key=lambda item: item["timestamp"])

    def _execution_fee_usdt(self, execution: dict, spec: InstrumentSpec) -> float:
        fee = execution.get("fee") or {}
        cost = fee.get("cost")
        currency = str(fee.get("currency") or "USDT").upper()
        if cost is not None and currency in {"USDT", "VST"}:
            return abs(float(cost))
        notional = execution["price"] * execution["amount"] * spec.contract_size
        return notional * self.settings.execution.taker_fee_bps / 10000

    def _match_position_history(self, position: LivePosition, executions: list[dict]):
        if not executions:
            return None
        entry_side = "buy" if position.direction == "LONG" else "sell"
        exit_side = "sell" if position.direction == "LONG" else "buy"
        ordered = sorted(executions, key=lambda item: item["timestamp"])
        candidates = []
        if position.entry_order_id:
            candidates = [
                index
                for index, execution in enumerate(ordered)
                if execution["side"] == entry_side and execution["order_id"] == position.entry_order_id
            ]
        if not candidates:
            try:
                entry_time = self._history_timestamp(position.entry_time)
            except Exception:
                return None
            spec = self._spec(position.symbol)
            price_tolerance = max(spec.price_step, abs(position.entry_price) * 1e-8)
            quantity_tolerance = max(spec.min_quantity, position.volume * 1e-6)
            candidates = [
                index
                for index, execution in enumerate(ordered)
                if execution["side"] == entry_side
                and abs(execution["price"] - position.entry_price) <= price_tolerance
                and abs(execution["amount"] - position.volume) <= quantity_tolerance
                and execution["timestamp"] >= entry_time - 300000
            ]
        if len(candidates) != 1:
            return None
        entry_index = candidates[0]
        next_entry = next(
            (index for index in range(entry_index + 1, len(ordered)) if ordered[index]["side"] == entry_side),
            len(ordered),
        )
        segment = ordered[entry_index + 1 : next_entry]
        if any(execution["side"] not in {entry_side, exit_side} for execution in segment):
            return None
        exits = [execution for execution in segment if execution["side"] == exit_side]
        if not exits:
            return None
        spec = self._spec(position.symbol)
        quantity_tolerance = max(spec.min_quantity, position.volume * 1e-6)
        entry = ordered[entry_index]
        if abs(entry["amount"] - position.volume) > quantity_tolerance:
            return None
        if abs(sum(execution["amount"] for execution in exits) - position.volume) > quantity_tolerance:
            return None
        entry_notional = entry["price"] * entry["amount"] * spec.contract_size
        exit_notional = sum(execution["price"] * execution["amount"] * spec.contract_size for execution in exits)
        gross = exit_notional - entry_notional if position.direction == "LONG" else entry_notional - exit_notional
        fees = sum(self._execution_fee_usdt(execution, spec) for execution in [entry, *exits])
        exit_quantity = sum(execution["amount"] for execution in exits)
        return {
            "net_pnl": gross - fees,
            "exit_price": exit_notional / (exit_quantity * spec.contract_size),
            "entry_trade": entry,
            "exit_trades": exits,
        }

    def _reconcile_closed_position(self, position: LivePosition) -> bool:
        match = self._match_position_history(position, self._fetch_position_executions(position))
        if match is None:
            self.state_valid = False
            logging.error("Could not reconcile %s from exchange history; position retained and entries blocked", position.symbol)
            return False
        registered = position.registered_pnl_usdt
        if registered is None:
            if position.partial_done:
                self.state_valid = False
                logging.error("Partial position %s has no registered PnL baseline; reconciliation blocked", position.position_id)
                return False
            registered = 0.0
        delta = match["net_pnl"] - registered
        trade_ids = {
            f"{position.symbol}:{match['entry_trade']['id']}",
            *(f"{position.symbol}:{execution['id']}" for execution in match["exit_trades"]),
        }
        new_trade_ids = trade_ids - self.reconciled_trade_ids
        try:
            if new_trade_ids and abs(delta) > 1e-9:
                self.risk.register_pnl(delta, pd.Timestamp.now(tz="UTC"))
            position.registered_pnl_usdt = match["net_pnl"]
            self.reconciled_trade_ids.update(new_trade_ids)
        except Exception:
            self.state_valid = False
            logging.exception("Could not register reconciled PnL for %s", position.symbol)
            return False
        self._log_position(
            position,
            "RECONCILED_CLOSE",
            position.remaining_volume,
            match["exit_price"],
            delta,
            "CLOSED",
        )
        del self.positions[position.position_id]
        self._save_state()
        return True

    def _reconcile_closed_positions(self):
        for position_id, position in list(self.positions.items()):
            try:
                _, contracts, _ = get_position(self.exchange, position.symbol, position.direction)
            except Exception:
                self.state_valid = False
                logging.exception("Could not fetch position %s during reconciliation", position.symbol)
                continue
            if contracts <= 0:
                self._reconcile_closed_position(position)
            else:
                position.remaining_volume = contracts
        self._save_state()

    def _register_close_pnl(self, position: LivePosition, exit_price: float, closed_quantity: float):
        if closed_quantity <= 0 or position.volume <= 0:
            return 0.0
        spec = self._spec(position.symbol)
        sign = 1 if position.direction == "LONG" else -1
        gross = sign * (exit_price - position.entry_price) * closed_quantity * spec.contract_size
        entry_notional = position.entry_price * closed_quantity * spec.contract_size
        exit_notional = exit_price * closed_quantity * spec.contract_size
        fees = (entry_notional + exit_notional) * self.settings.execution.taker_fee_bps / 10000
        spread = (entry_notional + exit_notional) * self.settings.execution.spread_bps / 10000
        slippage = exit_notional * self.settings.execution.exit_slippage_bps / 10000
        net = gross - fees - spread - slippage
        if position.registered_pnl_usdt is None:
            position.registered_pnl_usdt = 0.0
        position.registered_pnl_usdt += net
        self.risk.register_pnl(net, pd.Timestamp.now(tz="UTC"))
        return net

    def _close_or_partial(self, position: LivePosition, reason: str):
        if reason == "TP1" and not position.partial_done and position.remaining_volume >= 2 * self._spec(position.symbol).min_quantity:
            partial = position.remaining_volume * 0.8
            try:
                info = close_market(self.exchange, position.symbol, position.direction, partial, self.hedge_mode)
            except Exception:
                logging.exception("Partial close failed for %s", position.symbol)
                return
            exit_price = float(info.get("average") or info.get("price") or 0)
            if exit_price <= 0:
                self.state_valid = False
                logging.error("Partial close for %s has no execution price; entries blocked", position.symbol)
                return
            pnl = self._register_close_pnl(position, exit_price, partial)
            _, remaining, _ = get_position(self.exchange, position.symbol, position.direction)
            if remaining <= 0:
                residual = max(position.remaining_volume - partial, 0.0)
                self._register_close_pnl(position, exit_price, residual)
                del self.positions[position.position_id]
                state = "CLOSED"
            else:
                position.partial_done = True
                position.remaining_volume = remaining
                position.stop = position.entry_price
                position.target = None
                position.stage = "BREAKEVEN"
                state = position.stage
            self._save_state()
            self._log_position(position, "PARTIAL_80", partial, exit_price, pnl, state)
            return
        closed_quantity = position.remaining_volume
        try:
            info = close_market(self.exchange, position.symbol, position.direction, closed_quantity, self.hedge_mode)
        except Exception:
            logging.exception("Close failed for %s", position.symbol)
            return
        _, remaining, _ = get_position(self.exchange, position.symbol, position.direction)
        if remaining > 0:
            self.state_valid = False
            logging.error("Close for %s left %s contracts; entries blocked", position.symbol, remaining)
            return
        exit_price = float(info.get("average") or info.get("price") or 0)
        if exit_price <= 0:
            if self._reconcile_closed_position(position):
                return
            self.state_valid = False
            logging.error("Close for %s has no execution price; entries blocked", position.symbol)
            return
        pnl = self._register_close_pnl(position, exit_price, closed_quantity)
        del self.positions[position.position_id]
        self._save_state()
        self._log_position(position, reason, closed_quantity, exit_price, pnl, "CLOSED")

    def _manage_positions(self):
        for position_id, position in list(self.positions.items()):
            try:
                _, contracts, _ = get_position(self.exchange, position.symbol, position.direction)
            except Exception:
                self.state_valid = False
                logging.exception("Could not fetch position %s", position.symbol)
                continue
            if contracts <= 0:
                self._reconcile_closed_position(position)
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
                combination = self._combination_for_position(position)
                self._update_trailing_stop(position, combination)
                stopped = close_price <= position.stop if position.direction == "LONG" else close_price >= position.stop
                if stopped:
                    reason = "TRAILING_SL" if position.stop != position.entry_price else "BREAKEVEN_SL"
                    self._close_or_partial(position, reason)
        self._save_state()

    def reconcile_on_start(self):
        self._reconcile_pending()
        self._reconcile_closed_positions()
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
                self._reconcile_closed_position(position)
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
                if combination.research_only:
                    if self.enter_deribit_hybrid(combination, frame):
                        self.cooldowns[combination.coin] = time.time()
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
    settings = load_live_settings()
    configurations = portfolio_for_settings(settings)
    if not configurations:
        print("No approved combinations; live entries are blocked.")
        return
    exchange = create_bingx_exchange(settings)
    bot = BingxSorokafinLiveBot(exchange, configurations, settings, detect_hedge_mode(exchange))
    bot.reconcile_on_start()
    if args.once:
        bot.run_once()
    else:
        bot.run_forever()


if __name__ == "__main__":
    main()
