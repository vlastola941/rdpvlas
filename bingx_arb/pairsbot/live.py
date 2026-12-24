import argparse
import json
import logging
import math
import os
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .config import PairConfig
from .research import PairModel, add_zscore, expected_move_pct, fit_model, model_passes


@dataclass
class LiveSettings:
    api_key: str
    secret_key: str
    use_sandbox: bool
    allow_live_trading: bool
    leverage: int
    poll_seconds: int
    state_file: Path | None = None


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


def load_live_settings() -> LiveSettings:
    from dotenv import load_dotenv

    env_file = Path(os.getenv("BINGX_ENV_FILE", str(Path.home() / ".env")))
    load_dotenv(env_file)
    api_key = os.getenv("BINGX_API_KEY", "").strip()
    secret_key = os.getenv("BINGX_SECRET_KEY", "").strip()
    if not api_key or not secret_key:
        raise RuntimeError("BINGX_API_KEY and BINGX_SECRET_KEY must be set in the .env file")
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
        poll_seconds=int(os.getenv("BINGX_POLL_SECONDS", "20")),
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
        except Exception:
            pass
        try:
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


def flatten_symbol(exchange, symbol: str, hedge_mode: bool, fallback_side: str = "") -> bool:
    side, contracts = get_position(exchange, symbol)
    if contracts <= 0:
        return True
    position_side = side or fallback_side
    if position_side == "LONG":
        close_side = "sell"
    elif position_side == "SHORT":
        close_side = "buy"
    else:
        logging.error("Unknown position side for %s", symbol)
        return False
    place_market_order(
        exchange,
        symbol,
        close_side,
        contracts,
        hedge_mode,
        position_side=position_side,
        reduce_only=True,
    )
    return get_position(exchange, symbol)[1] <= 1e-12


class LiveArbBot:
    def __init__(self, exchange, config: PairConfig, settings: LiveSettings, hedge_mode: bool = False):
        if not settings.use_sandbox and not settings.allow_live_trading:
            raise RuntimeError("Real trading is disabled")
        self.exchange = exchange
        self.config = config
        self.settings = settings
        self.hedge_mode = hedge_mode
        if self.settings.state_file is None:
            self.settings.state_file = Path.home() / f".bingx_live_state_{config.name}.json"
        self.baskets = {}
        self.cooldowns = {}
        self.state_valid = True
        self._load_state()
        for symbol in {config.symbol_a, config.symbol_b}:
            try:
                params = {} if hedge_mode else {"side": "BOTH"}
                self.exchange.set_leverage(settings.leverage, normalize(symbol), params=params)
            except Exception as exc:
                logging.warning("Leverage setup failed for %s: %s", symbol, exc)

    def _load_state(self):
        path = self.settings.state_file
        if path and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.baskets = {name: LiveBasket(**item) for name, item in data.get("baskets", {}).items()}
                self.cooldowns = data.get("cooldowns", {})
            except Exception as exc:
                self.state_valid = False
                logging.error("Could not load live state: %s", exc)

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

    def reconcile_basket(self, basket: LiveBasket) -> bool:
        _, qty_a = get_position(self.exchange, basket.symbol_a)
        _, qty_b = get_position(self.exchange, basket.symbol_b)
        quantities_match = (
            math.isclose(qty_a, basket.qty_a, rel_tol=1e-6, abs_tol=1e-12)
            and math.isclose(qty_b, basket.qty_b, rel_tol=1e-6, abs_tol=1e-12)
        )
        if basket.stage == "ACTIVE" and quantities_match and qty_a > 0 and qty_b > 0:
            return True
        try:
            flatten_symbol(self.exchange, basket.symbol_a, self.hedge_mode, basket.fallback_side_a)
        except Exception:
            logging.exception("Could not flatten leg A for %s", basket.pair_name)
        try:
            flatten_symbol(self.exchange, basket.symbol_b, self.hedge_mode, basket.fallback_side_b)
        except Exception:
            logging.exception("Could not flatten leg B for %s", basket.pair_name)
        _, remaining_a = get_position(self.exchange, basket.symbol_a)
        _, remaining_b = get_position(self.exchange, basket.symbol_b)
        if remaining_a <= 1e-12 and remaining_b <= 1e-12:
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
        rows = self.exchange.fetch_ohlcv(normalize(symbol), "15m", limit=limit)
        frame = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
        frame["ts"] = pd.to_datetime(frame["ts"], unit="ms", utc=True)
        return frame.set_index("ts")["close"].astype(float)

    def fetch_closed_frame(self) -> pd.DataFrame:
        limit = max(self.config.lookback * 2, 200)
        series_a = self._ohlcv_series(self.config.symbol_a, limit)
        series_b = self._ohlcv_series(self.config.symbol_b, limit)
        frame = pd.concat([series_a.rename("A"), series_b.rename("B")], axis=1, join="inner").dropna().sort_index()
        now = pd.Timestamp(datetime.now(timezone.utc))
        return frame[frame.index + pd.Timedelta(minutes=15) <= now]

    def current_z(self, frame: pd.DataFrame, model: PairModel) -> float:
        return float(add_zscore(frame, model).iloc[-1]["z"])

    def should_exit(self, basket: LiveBasket, frame: pd.DataFrame) -> bool:
        z_score = self.current_z(frame, basket.model_obj)
        holding_bars = max((frame.index[-1].timestamp() - basket.entry_ts) / 900, 0)
        if basket.direction == "SHORT_A_LONG_B":
            return z_score <= self.config.exit_z or z_score >= self.config.stop_z or holding_bars >= self.config.max_hold_bars
        return z_score >= -self.config.exit_z or z_score <= -self.config.stop_z or holding_bars >= self.config.max_hold_bars

    def evaluate_entry(self, frame: pd.DataFrame):
        if len(frame) < self.config.lookback:
            return None
        model = fit_model(frame.iloc[-self.config.lookback :], self.config)
        if not model_passes(model, self.config):
            return None
        data = add_zscore(frame, model)
        latest = data.iloc[-1]
        z_score = float(latest["z"])
        expected_move = expected_move_pct(z_score, model, self.config)
        if expected_move < self.config.min_expected_move_pct:
            return None
        if z_score >= self.config.entry_z:
            direction = "SHORT_A_LONG_B"
        elif z_score <= -self.config.entry_z:
            direction = "LONG_A_SHORT_B"
        else:
            return None
        return direction, model, z_score, latest, data.index[-1]

    def enter(self, direction: str, model: PairModel, z_score: float, row, timestamp):
        price_a = float(row["A"])
        price_b = float(row["B"])
        basket = LiveBasket(
            pair_name=self.config.name,
            direction=direction,
            symbol_a=self.config.symbol_a,
            symbol_b=self.config.symbol_b,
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
        target_qty_a = self.config.notional_per_leg_usdt / price_a
        side_a = "sell" if direction == "SHORT_A_LONG_B" else "buy"
        position_side_a = "SHORT" if direction == "SHORT_A_LONG_B" else "LONG"
        try:
            info_a = place_market_order(
                self.exchange,
                self.config.symbol_a,
                side_a,
                target_qty_a,
                self.hedge_mode,
                position_side=position_side_a,
            )
        except Exception:
            logging.exception("Leg A order failed for %s", self.config.name)
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket)
            return
        filled_a = float(info_a.get("filled") or 0)
        status_a = str(info_a.get("status") or "").lower()
        basket.qty_a = filled_a
        basket.entry_a = float(info_a.get("average") or price_a)
        if filled_a <= 0 or status_a not in {"closed", "canceled", "expired"}:
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket)
            return
        basket.stage = "ENTRY_B"
        self._save_state()

        target_qty_b = model.beta * filled_a * basket.entry_a / price_b
        side_b = "buy" if direction == "SHORT_A_LONG_B" else "sell"
        position_side_b = "LONG" if direction == "SHORT_A_LONG_B" else "SHORT"
        try:
            info_b = place_market_order(
                self.exchange,
                self.config.symbol_b,
                side_b,
                target_qty_b,
                self.hedge_mode,
                position_side=position_side_b,
            )
        except Exception:
            logging.exception("Leg B hedge failed for %s", self.config.name)
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket)
            return
        filled_b = float(info_b.get("filled") or 0)
        status_b = str(info_b.get("status") or "").lower()
        if status_b not in {"closed", "canceled", "expired"} or filled_b <= 0 or not math.isclose(filled_b, target_qty_b, rel_tol=1e-6, abs_tol=1e-12):
            basket.stage = "EMERGENCY"
            self._save_state()
            self.reconcile_basket(basket)
            return
        basket.qty_b = filled_b
        basket.entry_b = float(info_b.get("average") or price_b)
        basket.stage = "ACTIVE"
        self._save_state()
        logging.info("Opened %s basket for %s", direction, self.config.name)

    def run_once(self):
        if not self.state_valid:
            logging.error("Live state is invalid; new entries are blocked")
            return
        frame = self.fetch_closed_frame()
        if frame.empty:
            return
        basket = self.baskets.get(self.config.name)
        if basket is not None:
            if basket.stage != "ACTIVE":
                self.reconcile_basket(basket)
                return
            if not self.reconcile_basket(basket):
                return
            if self.config.name not in self.baskets:
                return
            if self.should_exit(basket, frame):
                basket.stage = "CLOSING"
                self._save_state()
                self.reconcile_basket(basket)
            return
        cooldown = self.cooldowns.get(self.config.name, 0)
        if time.time() - cooldown < self.config.cooldown_minutes * 60:
            return
        signal = self.evaluate_entry(frame)
        if signal is not None:
            self.enter(*signal)

    def run_forever(self):
        logging.info("Live mode started; sandbox=%s", self.settings.use_sandbox)
        while True:
            try:
                self.run_once()
            except Exception:
                logging.exception("Live iteration failed")
            time.sleep(self.settings.poll_seconds)


def main():
    parser = argparse.ArgumentParser(prog="pairsbot-live")
    parser.add_argument("--pair-name", default="BTC_ETH")
    parser.add_argument("--symbol-a", default="ETH/USDT")
    parser.add_argument("--symbol-b", default="BTC/USDT")
    parser.add_argument("--lookback", type=int, default=144)
    parser.add_argument("--notional", type=float, default=250.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = PairConfig(
        name=args.pair_name,
        symbol_a=args.symbol_a,
        symbol_b=args.symbol_b,
        lookback=args.lookback,
        notional_per_leg_usdt=args.notional,
    )
    settings = load_live_settings()
    exchange = create_bingx_exchange(settings)
    bot = LiveArbBot(exchange, config, settings, detect_hedge_mode(exchange))
    bot.reconcile_on_start()
    if args.once:
        bot.run_once()
    else:
        bot.run_forever()


if __name__ == "__main__":
    main()
