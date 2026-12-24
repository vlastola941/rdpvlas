import argparse
import csv
import json
import logging
import math
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from .config import ExecutionConfig, PairConfig, RiskConfig
from .research import PairModel, add_zscore, expected_move_pct, fit_model, model_passes
from .risk import RiskManager

DEFAULT_PORTFOLIO = [
    PairConfig(name="SOL_ETH", symbol_a="SOL/USDT", symbol_b="ETH/USDT", lookback=120, entry_z=2.15, exit_z=0.0, stop_z=3.8, min_expected_move_pct=0.85, max_hold_bars=56),
    PairConfig(name="ADA_XRP", symbol_a="ADA/USDT", symbol_b="XRP/USDT", lookback=140, entry_z=2.25, exit_z=0.0, stop_z=4.0, min_expected_move_pct=0.95, max_hold_bars=56),
    PairConfig(name="AVAX_LINK", symbol_a="AVAX/USDT", symbol_b="LINK/USDT", lookback=140, entry_z=2.25, exit_z=0.0, stop_z=4.0, min_expected_move_pct=1.00, max_hold_bars=56),
    PairConfig(name="SUI_SOL", symbol_a="SUI/USDT", symbol_b="SOL/USDT", lookback=100, entry_z=2.35, exit_z=0.1, stop_z=4.0, min_expected_move_pct=1.15, max_hold_bars=48),
    PairConfig(name="DOGE_PEPE", symbol_a="1000PEPE/USDT", symbol_b="DOGE/USDT", lookback=96, entry_z=2.45, exit_z=0.2, stop_z=4.2, min_expected_move_pct=1.50, max_hold_bars=48),
]

MAX_ACTIVE_BASKETS = 2
MAX_ADAPTIVE_Z = 2.95
HOME = Path.home()


@dataclass
class LiveSettings:
    api_key: str
    secret_key: str
    use_sandbox: bool
    allow_live_trading: bool
    leverage: int
    poll_seconds: int
    notional_per_leg: float = 250.0
    taker_fee_bps: float = 5.0
    slippage_bps: float = 5.0
    funding_cost_bps_per_day: float = 0.0
    max_daily_loss_pct: float = 3.0
    max_drawdown_pct: float = 8.0
    enable_telegram: bool = False
    state_file: Path | None = None
    log_file: Path | None = None
    alert_file: Path | None = None


@dataclass
class LiveBasket:
    pair_name: str
    direction: str
    symbol_a: str
    symbol_b: str
    qty_a: float
    qty_b: float
    entry_a: float
    entry_b: float
    entry_ts: float
    entry_z: float
    stage: str
    model: dict
    exit_a: float | None = None
    exit_b: float | None = None
    closed_ts: float | None = None
    close_reason: str | None = None

    @property
    def model_obj(self) -> PairModel:
        return PairModel(**self.model)

    @property
    def fallback_side_a(self) -> str:
        return "SHORT" if self.direction == "SHORT_A_LONG_B" else "LONG"

    @property
    def fallback_side_b(self) -> str:
        return "LONG" if self.direction == "SHORT_A_LONG_B" else "SHORT"


def env_flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def default_log_file() -> Path:
    return Path(os.getenv("BINGX_LOG_FILE", str(HOME / "bingx_pairsbot_live.csv")))


def default_alert_file() -> Path:
    return Path(os.getenv("BINGX_ALERT_FILE", str(HOME / "bingx_pairsbot_alert.txt")))


def desktop_notify(title: str, text: str, alert_file: Path | None = None, enable_telegram: bool = False):
    path = alert_file or default_alert_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {title}\n{text}\n", encoding="utf-8")
    except Exception:
        logging.exception("Could not write alert file")

    if sys.platform == "win32":
        try:
            import ctypes
            import winsound

            threading.Thread(
                target=lambda: ctypes.windll.user32.MessageBoxW(0, text, title, 0x40 | 0x40000),
                daemon=True,
            ).start()
            for _ in range(3):
                winsound.Beep(1350, 200)
                time.sleep(0.08)
        except Exception:
            logging.debug("Windows notification unavailable")

    if not enable_telegram:
        return
    tg_token = (os.getenv("TG_TOKEN") or "").strip()
    tg_chat = (os.getenv("TG_CHAT_ID") or "").strip()
    tg_proxy = (os.getenv("TG_PROXY") or "").strip()
    if not tg_token or not tg_chat:
        return
    proxies = {"http": tg_proxy, "https": tg_proxy} if tg_proxy else None
    try:
        requests.post(
            f"https://api.telegram.org/bot{tg_token}/sendMessage",
            data={"chat_id": tg_chat, "text": f"<b>{title}</b>\n{text}", "parse_mode": "HTML"},
            timeout=10,
            proxies=proxies,
        )
    except Exception as exc:
        logging.error("Telegram notification failed: %s", type(exc).__name__)


def append_csv_log(
    pair_name: str,
    action: str,
    direction: str,
    model: PairModel,
    z_score: float,
    pnl_est: float = 0.0,
    log_file: Path | None = None,
):
    path = log_file or default_log_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with open(path, mode="a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter=";")
        if not exists:
            writer.writerow(["Time_UTC", "Pair", "Action", "Direction", "Beta", "Corr", "Coint_P", "Z_Score", "PnL_Est_USDT"])
        writer.writerow(
            [
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                pair_name,
                action,
                direction,
                round(model.beta, 4),
                round(model.correlation, 3),
                round(model.coint_pvalue, 4),
                round(z_score, 2),
                round(pnl_est, 2),
            ]
        )


def load_live_settings() -> LiveSettings:
    from dotenv import load_dotenv

    env_file = Path(os.getenv("BINGX_ENV_FILE", str(HOME / ".env")))
    load_dotenv(env_file)
    api_key = os.getenv("BINGX_API_KEY", "").strip()
    secret_key = os.getenv("BINGX_SECRET_KEY", "").strip()
    if not api_key or not secret_key:
        raise RuntimeError(f"BINGX_API_KEY and BINGX_SECRET_KEY must be set in {env_file}")
    use_sandbox = env_flag("USE_SANDBOX", True)
    allow_live = env_flag("ALLOW_LIVE_TRADING", False)
    if not use_sandbox and not allow_live:
        raise RuntimeError("Real trading requires ALLOW_LIVE_TRADING=True")
    return LiveSettings(
        api_key=api_key,
        secret_key=secret_key,
        use_sandbox=use_sandbox,
        allow_live_trading=allow_live,
        leverage=int(os.getenv("BINGX_LEVERAGE", "5")),
        poll_seconds=int(os.getenv("BINGX_POLL_SECONDS", "25")),
        notional_per_leg=float(os.getenv("BINGX_NOTIONAL_USDT", "250.0")),
        taker_fee_bps=float(os.getenv("BINGX_TAKER_FEE_BPS", "5.0")),
        slippage_bps=float(os.getenv("BINGX_SLIPPAGE_BPS", "5.0")),
        funding_cost_bps_per_day=float(os.getenv("BINGX_FUNDING_BPS_PER_DAY", "0.0")),
        max_daily_loss_pct=float(os.getenv("BINGX_MAX_DAILY_LOSS_PCT", "3.0")),
        max_drawdown_pct=float(os.getenv("BINGX_MAX_DRAWDOWN_PCT", "8.0")),
        enable_telegram=env_flag("ENABLE_TELEGRAM", False),
        log_file=Path(os.getenv("BINGX_LOG_FILE", str(default_log_file()))),
        alert_file=Path(os.getenv("BINGX_ALERT_FILE", str(default_alert_file()))),
    )


def create_bingx_exchange(settings: LiveSettings):
    import ccxt

    exchange = ccxt.bingx(
        {
            "apiKey": settings.api_key,
            "secret": settings.secret_key,
            "enableRateLimit": True,
            "options": {"defaultType": "swap", "adjustForTimeDifference": True},
            "timeout": 30000,
        }
    )
    exchange.set_sandbox_mode(settings.use_sandbox)
    exchange.load_time_difference()
    exchange.load_markets()
    return exchange


def normalize(symbol: str) -> str:
    return symbol + ":USDT"


def detect_hedge_mode(exchange) -> bool:
    configured = os.getenv("HEDGE_MODE")
    if configured is not None:
        return configured.strip().lower() == "true"
    try:
        positions = exchange.fetch_positions()
        return any(
            position.get("positionSide") in {"LONG", "SHORT"}
            and abs(float(position.get("contracts") or 0)) > 0.0001
            for position in positions
        )
    except Exception:
        return False


def get_position(exchange, symbol: str):
    positions = exchange.fetch_positions([normalize(symbol)])
    for position in positions:
        contracts = abs(float(position.get("contracts") or 0))
        if contracts > 0:
            side = position.get("positionSide") or position.get("side") or ""
            return side, contracts
    return "", 0.0


def wait_for_order(exchange, order: dict, symbol: str, timeout: float = 10.0) -> dict:
    order_id = order.get("id")
    info = order
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            info = exchange.fetch_order(order_id, symbol)
        except Exception:
            pass
        if str(info.get("status") or "").lower() in {"closed", "canceled", "expired"}:
            break
        time.sleep(1)
    status = str(info.get("status") or "").lower()
    if status not in {"closed", "canceled", "expired"}:
        try:
            exchange.cancel_order(order_id, symbol)
            info = exchange.fetch_order(order_id, symbol)
        except Exception:
            pass
    return info


def place_market_order(exchange, symbol: str, side: str, amount: float, hedge_mode: bool, position_side: str = "", reduce_only: bool = False) -> dict:
    normalized = normalize(symbol)
    quantity = exchange.amount_to_precision(normalized, amount)
    params = {}
    if hedge_mode:
        params["positionSide"] = position_side
    if reduce_only:
        params["reduceOnly"] = True
    order = exchange.create_order(normalized, "market", side, quantity, params=params)
    return wait_for_order(exchange, order, normalized)


def flatten_symbol_detailed(exchange, symbol: str, hedge_mode: bool, fallback_side: str = "") -> dict:
    side, contracts = get_position(exchange, symbol)
    if contracts <= 0:
        return {"flat": True, "fill_price": None, "filled": 0.0, "status": "flat"}
    position_side = side or fallback_side
    if position_side == "LONG":
        close_side = "sell"
    elif position_side == "SHORT":
        close_side = "buy"
    else:
        logging.error("Unknown position side for %s", symbol)
        return {"flat": False, "fill_price": None, "filled": 0.0, "status": "unknown_side"}
    try:
        info = place_market_order(
            exchange,
            symbol,
            close_side,
            contracts,
            hedge_mode,
            position_side=position_side,
            reduce_only=True,
        )
    except Exception as exc:
        return {"flat": False, "fill_price": None, "filled": 0.0, "status": type(exc).__name__}
    remaining = get_position(exchange, symbol)[1]
    average = info.get("average") or info.get("price")
    return {
        "flat": remaining <= 1e-12,
        "fill_price": float(average) if average else None,
        "filled": float(info.get("filled") or contracts),
        "status": str(info.get("status") or ""),
    }


def flatten_symbol(exchange, symbol: str, hedge_mode: bool, fallback_side: str = "") -> bool:
    return bool(flatten_symbol_detailed(exchange, symbol, hedge_mode, fallback_side)["flat"])


def calculate_basket_pnl(basket: LiveBasket, execution: ExecutionConfig) -> float | None:
    if basket.qty_a > 0 and basket.exit_a is None:
        return None
    if basket.qty_b > 0 and basket.exit_b is None:
        return None
    exit_a = basket.exit_a if basket.qty_a > 0 else basket.entry_a
    exit_b = basket.exit_b if basket.qty_b > 0 else basket.entry_b
    sign_a = -1 if basket.direction == "SHORT_A_LONG_B" else 1
    sign_b = -sign_a
    pnl = sign_a * (exit_a - basket.entry_a) * basket.qty_a + sign_b * (exit_b - basket.entry_b) * basket.qty_b
    entry_notional = basket.entry_a * basket.qty_a + basket.entry_b * basket.qty_b
    exit_notional = exit_a * basket.qty_a + exit_b * basket.qty_b
    fees = (entry_notional + exit_notional) * execution.taker_fee_bps / 10000
    closed_ts = basket.closed_ts or time.time()
    holding_days = max((closed_ts - basket.entry_ts) / 86400, 0.0)
    funding = entry_notional * execution.funding_cost_bps_per_day * holding_days / 10000
    return pnl - fees - funding


class AdaptiveMultiArbBot:
    def __init__(self, exchange, configs: list[PairConfig] | PairConfig, settings: LiveSettings, hedge_mode: bool = False):
        if not settings.use_sandbox and not settings.allow_live_trading:
            raise RuntimeError("Real trading is disabled")
        if isinstance(configs, PairConfig):
            configs = [configs]
        self.exchange = exchange
        self.configs = [replace(config, notional_per_leg_usdt=settings.notional_per_leg) for config in configs]
        self.config = self.configs[0] if len(self.configs) == 1 else None
        self.settings = settings
        self.hedge_mode = hedge_mode
        self.execution = ExecutionConfig(
            taker_fee_bps=settings.taker_fee_bps,
            slippage_bps=settings.slippage_bps,
            funding_cost_bps_per_day=settings.funding_cost_bps_per_day,
        )
        if self.settings.state_file is None:
            self.settings.state_file = HOME / ".bingx_adaptive_multi_state.json"
        self.log_file = settings.log_file or default_log_file()
        self.alert_file = settings.alert_file or default_alert_file()
        self.baskets: dict[str, LiveBasket] = {}
        self.cooldowns: dict[str, float] = {}
        self.last_pnl: dict[str, float] = {}
        self.state_valid = True
        self.ohlcv_cache = {}
        self.cache_ttl = max(60, settings.poll_seconds * 2)
        self._load_state()
        self.account_equity, self.free_balance = self._fetch_balances()
        self.balance_valid = self.account_equity > 0 and self.free_balance > 0
        start_equity = self.account_equity if self.account_equity > 0 else 1.0
        self.risk_manager = RiskManager(
            RiskConfig(
                equity=start_equity,
                max_daily_loss_pct=settings.max_daily_loss_pct,
                max_drawdown_pct=settings.max_drawdown_pct,
            )
        )
        unique_symbols = {config.symbol_a for config in self.configs} | {config.symbol_b for config in self.configs}
        for symbol in sorted(unique_symbols):
            try:
                params = {} if hedge_mode else {"side": "BOTH"}
                self.exchange.set_leverage(settings.leverage, normalize(symbol), params=params)
            except Exception as exc:
                logging.warning("Leverage setup failed for %s: %s", symbol, type(exc).__name__)

    def _fetch_balances(self):
        currency = "VST" if self.settings.use_sandbox else "USDT"
        try:
            balance = self.exchange.fetch_balance()
            total = float(balance.get("total", {}).get(currency, 0) or 0)
            free = float(balance.get("free", {}).get(currency, 0) or 0)
            return total, free
        except Exception:
            return 0.0, 0.0

    def get_balance(self) -> float:
        total, _ = self._fetch_balances()
        return round(total, 2)

    def _load_state(self):
        path = self.settings.state_file
        if path and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.baskets = {name: LiveBasket(**item) for name, item in data.get("baskets", {}).items()}
                self.cooldowns = data.get("cooldowns", {})
            except Exception as exc:
                self.state_valid = False
                logging.error("Could not load live state: %s", type(exc).__name__)

    def _save_state(self):
        path = self.settings.state_file
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "baskets": {name: asdict(basket) for name, basket in self.baskets.items()},
            "cooldowns": self.cooldowns,
        }
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temporary.replace(path)

    def _remove_basket(self, pair_name: str):
        self.baskets.pop(pair_name, None)
        self.cooldowns[pair_name] = time.time()
        self._save_state()

    def _is_coin_in_use(self, sym_a: str, sym_b: str) -> bool:
        for basket in self.baskets.values():
            if sym_a in (basket.symbol_a, basket.symbol_b) or sym_b in (basket.symbol_a, basket.symbol_b):
                return True
        return False

    def reconcile_basket(self, basket: LiveBasket, timestamp=None) -> bool:
        timestamp = timestamp or pd.Timestamp.now(tz="UTC")
        _, qty_a = get_position(self.exchange, basket.symbol_a)
        _, qty_b = get_position(self.exchange, basket.symbol_b)
        quantities_match = (
            math.isclose(qty_a, basket.qty_a, rel_tol=1e-4, abs_tol=1e-8)
            and math.isclose(qty_b, basket.qty_b, rel_tol=1e-4, abs_tol=1e-8)
        )
        if basket.stage == "ACTIVE" and quantities_match and qty_a > 0 and qty_b > 0:
            return True

        logging.warning("Flattening basket %s (stage=%s)", basket.pair_name, basket.stage)
        try:
            result_a = flatten_symbol_detailed(self.exchange, basket.symbol_a, self.hedge_mode, basket.fallback_side_a)
        except Exception:
            logging.exception("Could not flatten leg A for %s", basket.pair_name)
            result_a = {"flat": False, "fill_price": None}
        try:
            result_b = flatten_symbol_detailed(self.exchange, basket.symbol_b, self.hedge_mode, basket.fallback_side_b)
        except Exception:
            logging.exception("Could not flatten leg B for %s", basket.pair_name)
            result_b = {"flat": False, "fill_price": None}
        if result_a.get("fill_price") is not None:
            basket.exit_a = result_a["fill_price"]
        if result_b.get("fill_price") is not None:
            basket.exit_b = result_b["fill_price"]
        try:
            _, remaining_a = get_position(self.exchange, basket.symbol_a)
            _, remaining_b = get_position(self.exchange, basket.symbol_b)
        except Exception:
            basket.stage = "EMERGENCY"
            self.baskets[basket.pair_name] = basket
            self._save_state()
            return False
        if remaining_a <= 1e-12 and remaining_b <= 1e-12:
            basket.closed_ts = time.time()
            pnl = calculate_basket_pnl(basket, self.execution)
            if pnl is not None:
                self.risk_manager.register_pnl(pnl, timestamp)
                self.last_pnl[basket.pair_name] = pnl
            else:
                logging.warning("Incomplete exit prices for PnL of %s", basket.pair_name)
            action = f"CLOSE_{basket.close_reason}" if basket.close_reason else "FLATTEN"
            append_csv_log(
                basket.pair_name,
                action,
                basket.direction,
                basket.model_obj,
                basket.entry_z,
                pnl_est=pnl if pnl is not None else 0.0,
                log_file=self.log_file,
            )
            self._remove_basket(basket.pair_name)
            return True
        basket.stage = "EMERGENCY"
        self.baskets[basket.pair_name] = basket
        self._save_state()
        return False

    def reconcile_on_start(self):
        for basket in list(self.baskets.values()):
            self.reconcile_basket(basket)

    def _ohlcv_series(self, symbol: str, limit: int) -> pd.Series:
        now = time.time()
        cached = self.ohlcv_cache.get(symbol)
        if cached and now - cached["ts"] < self.cache_ttl and len(cached["series"]) >= limit:
            return cached["series"]
        rows = self.exchange.fetch_ohlcv(normalize(symbol), "15m", limit=limit)
        frame = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
        frame["ts"] = pd.to_datetime(frame["ts"], unit="ms", utc=True)
        series = frame.set_index("ts")["close"].astype(float)
        self.ohlcv_cache[symbol] = {"ts": now, "series": series}
        time.sleep(0.12)
        return series

    def fetch_closed_frame(self, cfg: PairConfig) -> pd.DataFrame:
        limit = max(cfg.lookback + 20, 180)
        series_a = self._ohlcv_series(cfg.symbol_a, limit)
        series_b = self._ohlcv_series(cfg.symbol_b, limit)
        frame = pd.concat([series_a.rename("A"), series_b.rename("B")], axis=1, join="inner").dropna().sort_index()
        now = pd.Timestamp(datetime.now(timezone.utc))
        return frame[frame.index + pd.Timedelta(minutes=15) <= now]

    def current_z(self, frame: pd.DataFrame, model: PairModel) -> float:
        return float(add_zscore(frame, model).iloc[-1]["z"])

    def check_exit_reason(self, basket: LiveBasket, cfg: PairConfig, frame: pd.DataFrame) -> str | None:
        z_score = self.current_z(frame, basket.model_obj)
        holding_bars = max((frame.index[-1].timestamp() - basket.entry_ts) / 900, 0)
        if basket.direction == "SHORT_A_LONG_B":
            if z_score <= cfg.exit_z:
                return "TP"
            if z_score >= cfg.stop_z:
                return "SL"
            if holding_bars >= cfg.max_hold_bars:
                return "TIME_STOP"
        else:
            if z_score >= -cfg.exit_z:
                return "TP"
            if z_score <= -cfg.stop_z:
                return "SL"
            if holding_bars >= cfg.max_hold_bars:
                return "TIME_STOP"
        return None

    def compute_adaptive_entry_z(self, cfg: PairConfig, model: PairModel) -> float:
        if model.spread_std <= 0:
            return MAX_ADAPTIVE_Z
        required_z = abs(cfg.exit_z) + (cfg.min_expected_move_pct / 100.0) / model.spread_std
        return float(min(max(cfg.entry_z, required_z), MAX_ADAPTIVE_Z))

    def enter(self, cfg: PairConfig, direction: str, model: PairModel, z_score: float, row, timestamp):
        price_a = float(row["A"])
        price_b = float(row["B"])
        basket = LiveBasket(
            pair_name=cfg.name,
            direction=direction,
            symbol_a=cfg.symbol_a,
            symbol_b=cfg.symbol_b,
            qty_a=0.0,
            qty_b=0.0,
            entry_a=price_a,
            entry_b=0.0,
            entry_ts=timestamp.timestamp(),
            entry_z=z_score,
            stage="ENTRY_A",
            model=asdict(model),
        )
        self.baskets[basket.pair_name] = basket
        self._save_state()

        target_qty_a = cfg.notional_per_leg_usdt / price_a
        side_a = "sell" if direction == "SHORT_A_LONG_B" else "buy"
        position_side_a = "SHORT" if direction == "SHORT_A_LONG_B" else "LONG"
        try:
            info_a = place_market_order(
                self.exchange,
                cfg.symbol_a,
                side_a,
                target_qty_a,
                self.hedge_mode,
                position_side=position_side_a,
            )
        except Exception:
            logging.exception("Leg A failed for %s", cfg.name)
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket, timestamp)
            return

        filled_a = float(info_a.get("filled") or 0)
        status_a = str(info_a.get("status") or "").lower()
        basket.qty_a = filled_a
        basket.entry_a = float(info_a.get("average") or price_a)
        if filled_a <= 0 or status_a not in {"closed", "canceled", "expired"}:
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket, timestamp)
            return
        basket.stage = "ENTRY_B"
        self._save_state()

        target_qty_b = model.beta * filled_a * basket.entry_a / price_b
        side_b = "buy" if direction == "SHORT_A_LONG_B" else "sell"
        position_side_b = "LONG" if direction == "SHORT_A_LONG_B" else "SHORT"
        try:
            info_b = place_market_order(
                self.exchange,
                cfg.symbol_b,
                side_b,
                target_qty_b,
                self.hedge_mode,
                position_side=position_side_b,
            )
        except Exception:
            logging.exception("Leg B hedge failed for %s", cfg.name)
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket, timestamp)
            return

        filled_b = float(info_b.get("filled") or 0)
        status_b = str(info_b.get("status") or "").lower()
        if status_b not in {"closed", "canceled", "expired"} or filled_b <= 0 or not math.isclose(filled_b, target_qty_b, rel_tol=1e-4, abs_tol=1e-8):
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket, timestamp)
            return
        basket.qty_b = filled_b
        basket.entry_b = float(info_b.get("average") or price_b)
        basket.stage = "ACTIVE"
        self._save_state()
        append_csv_log(cfg.name, "OPEN", direction, model, z_score, log_file=self.log_file)
        desktop_notify(
            f"BINGX [{cfg.name}]: OPEN",
            f"Direction: {direction}\nBeta: {model.beta:.2f} | Coint p: {model.coint_pvalue:.3f} | Z: {z_score:+.2f}",
            alert_file=self.alert_file,
            enable_telegram=self.settings.enable_telegram,
        )

    def run_once(self):
        if not self.state_valid:
            logging.error("Live state corrupted; entries blocked")
            return
        now_ts = pd.Timestamp.now(tz="UTC")
        print(f"\n--- Adaptive recalculation [{now_ts.strftime('%H:%M:%S')} UTC] | Active: {len(self.baskets)}/{MAX_ACTIVE_BASKETS} ---")
        for cfg in self.configs:
            try:
                frame = self.fetch_closed_frame(cfg)
                if len(frame) < cfg.lookback:
                    continue
                basket = self.baskets.get(cfg.name)
                if basket is not None:
                    if basket.stage != "ACTIVE":
                        self.reconcile_basket(basket, now_ts)
                        continue
                    if not self.reconcile_basket(basket, now_ts):
                        continue
                    if cfg.name not in self.baskets:
                        continue
                    current_z = self.current_z(frame, basket.model_obj)
                    print(f"  {cfg.name:<10} | [IN POSITION {basket.direction}] Z: {current_z:+.2f}")
                    exit_reason = self.check_exit_reason(basket, cfg, frame)
                    if exit_reason:
                        basket.close_reason = exit_reason
                        basket.stage = "CLOSING"
                        self._save_state()
                        if self.reconcile_basket(basket, now_ts):
                            pnl = self.last_pnl.get(cfg.name)
                            desktop_notify(
                                f"BINGX [{cfg.name}]: CLOSED ({exit_reason})",
                                f"Z-Score: {current_z:+.2f}\nPnL: {pnl if pnl is not None else 'unavailable'}",
                                alert_file=self.alert_file,
                                enable_telegram=self.settings.enable_telegram,
                            )
                    continue

                model = fit_model(frame.iloc[-cfg.lookback :], cfg)
                passed = model_passes(model, cfg)
                data = add_zscore(frame, model)
                latest = data.iloc[-1]
                z_score = float(latest["z"])
                expected_move = expected_move_pct(z_score, model, cfg)
                adaptive_z = self.compute_adaptive_entry_z(cfg, model)
                status = "LIVE LINK" if passed else f"PAUSE (p={model.coint_pvalue:.2f})"
                print(
                    f"  {cfg.name:<10} | Beta:{model.beta:.2f} | Corr:{model.correlation:.2f} | "
                    f"p:{model.coint_pvalue:.3f} | Z:{z_score:+5.2f} (threshold:{adaptive_z:.2f}) | Move:{expected_move:4.2f}% [{status}]"
                )
                if not passed:
                    continue
                if not self.balance_valid or not self.risk_manager.can_trade(now_ts):
                    continue
                if len(self.baskets) >= MAX_ACTIVE_BASKETS or self._is_coin_in_use(cfg.symbol_a, cfg.symbol_b):
                    continue
                if time.time() - self.cooldowns.get(cfg.name, 0) < cfg.cooldown_minutes * 60:
                    continue
                if expected_move < cfg.min_expected_move_pct:
                    continue
                if z_score >= adaptive_z:
                    self.enter(cfg, "SHORT_A_LONG_B", model, z_score, latest, data.index[-1])
                elif z_score <= -adaptive_z:
                    self.enter(cfg, "LONG_A_SHORT_B", model, z_score, latest, data.index[-1])
            except Exception as exc:
                print(f"  Error in pair {cfg.name}: {type(exc).__name__}")

    def run_forever(self):
        balance = self.get_balance()
        mode = "DEMO (VST)" if self.settings.use_sandbox else "REAL (USDT)"
        print(f">>> Adaptive multi pairs bot started [{mode}] | Balance: {balance} <<<")
        while True:
            try:
                self.run_once()
            except Exception:
                logging.exception("Live iteration failed")
            time.sleep(self.settings.poll_seconds)


class LiveArbBot(AdaptiveMultiArbBot):
    def __init__(self, exchange, config: PairConfig, settings: LiveSettings, hedge_mode: bool = False):
        super().__init__(exchange, [config], settings, hedge_mode)

    def enter(self, direction: str, model: PairModel, z_score: float, row, timestamp):
        return super().enter(self.config, direction, model, z_score, row, timestamp)


def main():
    parser = argparse.ArgumentParser(prog="pairsbot-live")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_live_settings()
    exchange = create_bingx_exchange(settings)
    bot = AdaptiveMultiArbBot(exchange, DEFAULT_PORTFOLIO, settings, detect_hedge_mode(exchange))
    bot.reconcile_on_start()
    if args.once:
        bot.run_once()
    else:
        bot.run_forever()


if __name__ == "__main__":
    main()
