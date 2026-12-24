import csv
import logging
import os
import time
from datetime import datetime, timezone

import pandas as pd

from .backtest import close_position, manage_bar, open_position
from .config import ExecutionConfig, RiskConfig, StrategyConfig
from .data import BinanceData, closed_candles
from .risk import RiskManager
from .strategy import add_indicators, generate_signals, in_session


class PaperBot:
    def __init__(
        self,
        data_client: BinanceData | None = None,
        strategy_config: StrategyConfig | None = None,
        risk_config: RiskConfig | None = None,
        execution_config: ExecutionConfig | None = None,
        log_file: str = "trades_log.csv",
    ):
        self.data = data_client or BinanceData()
        self.strategy_config = strategy_config or StrategyConfig()
        self.risk_config = risk_config or RiskConfig()
        self.execution_config = execution_config or ExecutionConfig()
        self.log_file = log_file
        self.risk = RiskManager(self.risk_config)
        self.position = None
        self.last_processed = None
        self.last_signal_time = None

    def _write_log(self, row: dict):
        file_exists = os.path.isfile(self.log_file)
        with open(self.log_file, mode="a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["time_utc", "action", "side", "entry", "exit", "quantity", "pnl", "r_multiple", "reason"],
            )
            if not file_exists:
                writer.writeheader()
            writer.writerow(row)

    def _open_signal(self, signal_row, timestamp, price: float):
        if self.position is not None or not self.risk.can_trade(timestamp) or not in_session(timestamp, self.strategy_config):
            return
        signal = {"side": signal_row["side"], "atr": signal_row["atr"]}
        position = open_position(signal, price, timestamp, self.risk, self.strategy_config, self.execution_config)
        if position is None:
            return
        self.position = position
        self._write_log(
            {
                "time_utc": datetime.now(timezone.utc).isoformat(),
                "action": "ENTRY",
                "side": position.side,
                "entry": position.entry,
                "exit": "",
                "quantity": position.quantity,
                "pnl": "",
                "r_multiple": "",
                "reason": signal_row.get("reason", ""),
            }
        )
        logging.info("PAPER ENTRY %s %s quantity=%s", position.side, position.entry, position.quantity)

    def _close_position(self, raw_price: float, timestamp, reason: str):
        trade = close_position(self.position, raw_price, timestamp, reason, self.risk, self.execution_config)
        self._write_log(
            {
                "time_utc": datetime.now(timezone.utc).isoformat(),
                "action": "EXIT",
                "side": trade["side"],
                "entry": trade["entry"],
                "exit": trade["exit"],
                "quantity": trade["quantity"],
                "pnl": trade["pnl"],
                "r_multiple": trade["r_multiple"],
                "reason": reason,
            }
        )
        logging.info("PAPER EXIT %s pnl=%s reason=%s", trade["side"], trade["pnl"], reason)
        self.position = None

    def run_once(self):
        now = datetime.now(timezone.utc)
        frame = self.data.get_klines()
        closed = closed_candles(frame, now)
        if closed.empty:
            return
        indicators = add_indicators(closed, self.strategy_config)
        signals = generate_signals(closed, self.strategy_config)

        if self.last_processed is None:
            self.last_processed = closed.index[-1]
            new_candles = closed.iloc[0:0]
        else:
            new_candles = closed[closed.index > self.last_processed]

        for timestamp in new_candles.index:
            row = closed.loc[timestamp]
            if self.position is not None:
                managed_exit = manage_bar(self.position, row, self.strategy_config)
                if managed_exit is not None:
                    raw_price, reason = managed_exit
                    self._close_position(raw_price, timestamp, reason)
            if self.position is not None and self.strategy_config.use_ema_exit:
                fast_ema = indicators.loc[timestamp, "fast_ema"]
                if not pd.isna(fast_ema):
                    if self.position.side == "LONG" and row["close"] < fast_ema:
                        self._close_position(row["close"], timestamp, "EMA exit")
                    elif self.position.side == "SHORT" and row["close"] > fast_ema:
                        self._close_position(row["close"], timestamp, "EMA exit")
        self.last_processed = closed.index[-1]

        latest_time = closed.index[-1]
        if self.last_signal_time != latest_time:
            self.last_signal_time = latest_time
            signal_row = signals.iloc[-1]
            if self.position is None and signal_row["side"] in ("LONG", "SHORT"):
                price = self.data.get_price()
                self._open_signal(signal_row, now, price)

    def run_forever(self, poll_seconds: int = 5):
        logging.info("Paper mode started. No real orders are sent.")
        while True:
            try:
                self.run_once()
            except Exception:
                logging.exception("Paper iteration failed")
            time.sleep(poll_seconds)
