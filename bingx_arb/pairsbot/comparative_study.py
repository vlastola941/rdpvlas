import argparse
import logging
import time
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from .config import ExecutionConfig, RiskConfig
from .kalman_validation import run_kalman_walk_forward
from .limit_execution import LimitExecutionConfig
from .market_data import BingxPublicClient, historical_daily_volume_usdt, timeframe_minutes
from .pair_selection import empty_funding_frame, empty_ohlcv_frame, screening_funding_bps
from .screening import ScreenConfig, screen_pair
from .sectors import asset_from_symbol, is_crypto_usdt_symbol
from .trend import TrendConfig, run_trend_walk_forward
from .validation import align_ohlcv_pair, prepare_funding_frame

NAMED_PAIRS = (
    ("BTC_ETH", "BTC/USDT:USDT", "ETH/USDT:USDT"),
    ("SOL_ETH", "SOL/USDT:USDT", "ETH/USDT:USDT"),
    ("AVAX_LINK", "AVAX/USDT:USDT", "LINK/USDT:USDT"),
    ("ADA_XRP", "ADA/USDT:USDT", "XRP/USDT:USDT"),
    ("SUI_SOL", "SUI/USDT:USDT", "SOL/USDT:USDT"),
    ("BNB_BTC", "BNB/USDT:USDT", "BTC/USDT:USDT"),
    ("DOGE_PEPE", "1000PEPE/USDT:USDT", "DOGE/USDT:USDT"),
)
REPORT_MARKER = "\n## Higher-timeframe comparative study\n"


def _utc(value) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        return timestamp.tz_localize("UTC")
    return timestamp.tz_convert("UTC")


def _default_end_exclusive() -> pd.Timestamp:
    return pd.Timestamp(datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0))


def study_window(end_exclusive, timeframe: str, days: int) -> dict:
    end = _utc(end_exclusive)
    minutes = timeframe_minutes(timeframe)
    interval_seconds = minutes * 60
    if int(end.timestamp()) % interval_seconds:
        raise ValueError("end_exclusive must align to the timeframe boundary")
    start = end - pd.Timedelta(days=days)
    last = end - pd.Timedelta(minutes=minutes)
    screen_end = start + pd.Timedelta(days=days * 2 // 3)
    return {"start": start, "end": last, "screen_end": screen_end, "end_exclusive": end}


def _get_ohlcv(client, symbol, window, timeframe, data_dir, refresh, cache, errors):
    key = (symbol, timeframe)
    if key in cache:
        return cache[key]
    frame = empty_ohlcv_frame()
    for attempt in range(3):
        try:
            frame = client.fetch_ohlcv(
                symbol,
                window["start"].to_pydatetime(),
                window["end_exclusive"].to_pydatetime(),
                data_dir,
                refresh=refresh,
                timeframe=timeframe,
            )
            if not frame.empty:
                frame = frame.loc[window["start"] : window["end"]]
            break
        except Exception as exc:
            if attempt < 2 and "Too many requests" in str(exc):
                time.sleep(3 * (attempt + 1))
                continue
            logging.warning("OHLCV failed for %s %s: %s", symbol, timeframe, type(exc).__name__)
            errors["ohlcv"][f"{symbol}:{timeframe}"] = type(exc).__name__
            frame = empty_ohlcv_frame()
            break
    cache[key] = frame
    return frame


def _get_funding(client, symbol, window, end, data_dir, refresh, cache, errors):
    if symbol in cache:
        return cache[symbol]
    frame = empty_funding_frame()
    for attempt in range(3):
        try:
            frame = client.fetch_funding(
                symbol,
                window["start"].to_pydatetime(),
                end.to_pydatetime(),
                data_dir,
                refresh=refresh,
            )
            if frame.empty:
                frame = empty_funding_frame()
            break
        except Exception as exc:
            if attempt < 2 and "Too many requests" in str(exc):
                time.sleep(3 * (attempt + 1))
                continue
            logging.warning("Funding failed for %s: %s", symbol, type(exc).__name__)
            errors["funding"][symbol] = type(exc).__name__
            frame = empty_funding_frame()
            break
    cache[symbol] = frame
    return frame


def _discover_symbols(client, mandatory_symbols, max_coins: int) -> list[str]:
    tickers = client.fetch_tickers()
    mandatory = set(mandatory_symbols)
    records = []
    for symbol, ticker in tickers.items():
        if not is_crypto_usdt_symbol(symbol):
            continue
        volume = float(ticker.get("quoteVolume") or 0)
        if volume >= 10_000_000:
            records.append((symbol, volume))
    records.sort(key=lambda item: item[1], reverse=True)
    selected = [symbol for symbol, _ in records[:max_coins]]
    for symbol in sorted(mandatory):
        if symbol not in selected:
            selected.append(symbol)
    return selected


def _historical_volumes(symbols, frame_cache, window) -> dict[str, float]:
    screen_end = window["screen_end"] - pd.Timedelta(hours=1)
    volumes = {}
    for symbol in symbols:
        frame = frame_cache.get((symbol, "1h"), empty_ohlcv_frame())
        period = frame.loc[window["start"] : screen_end] if not frame.empty else frame
        volumes[symbol] = historical_daily_volume_usdt(period, window["start"], screen_end, "1h")
    return volumes


def _pair_key(symbol_a: str, symbol_b: str) -> tuple[str, str]:
    return tuple(sorted((symbol_a, symbol_b)))


def _pair_name(symbol_a: str, symbol_b: str) -> str:
    return f"{asset_from_symbol(symbol_a)}_{asset_from_symbol(symbol_b)}"


def _select_pairs(symbols, volumes, top_pairs: int) -> list[dict]:
    eligible = [symbol for symbol in symbols if volumes.get(symbol, 0) >= 10_000_000]
    candidates = list(combinations(sorted(eligible), 2))
    candidates.sort(key=lambda pair: (min(volumes[pair[0]], volumes[pair[1]]), volumes[pair[0]] + volumes[pair[1]]), reverse=True)
    selected = [
        {"name": _pair_name(a, b), "symbol_a": a, "symbol_b": b, "mandatory": False}
        for a, b in candidates[:top_pairs]
    ]
    for name, symbol_a, symbol_b in NAMED_PAIRS:
        selected = [item for item in selected if _pair_key(item["symbol_a"], item["symbol_b"]) != _pair_key(symbol_a, symbol_b)]
        selected.append({"name": name, "symbol_a": symbol_a, "symbol_b": symbol_b, "mandatory": True})
    return selected


def _select_trend_symbols(symbols, volumes, mandatory_symbols, limit: int) -> list[str]:
    eligible = sorted((symbol for symbol in symbols if volumes.get(symbol, 0) >= 10_000_000), key=lambda symbol: volumes[symbol], reverse=True)
    selected = eligible[:limit]
    for symbol in sorted(mandatory_symbols):
        if symbol not in selected:
            selected.append(symbol)
    return selected


def _screen_config(timeframe: str) -> ScreenConfig:
    if timeframe == "1h":
        return ScreenConfig(
            lookback=240,
            entry_z=2.2,
            exit_z=0.0,
            stop_z=3.8,
            min_expected_move_pct=0.65,
            max_hold_bars=96,
            cooldown_minutes=60,
            timeframe_minutes=60,
        )
    if timeframe == "4h":
        return ScreenConfig(
            lookback=120,
            entry_z=2.2,
            exit_z=0.0,
            stop_z=3.8,
            min_expected_move_pct=0.65,
            max_hold_bars=24,
            cooldown_minutes=240,
            timeframe_minutes=240,
        )
    raise ValueError("pair study supports 1h and 4h")


def _validation_start(frame: pd.DataFrame, screen_end):
    possible = frame.index[frame.index >= screen_end]
    return possible[0] if len(possible) else None


def _funding_coverage(frame: pd.DataFrame, window: dict) -> bool:
    if frame is None or frame.empty:
        return False
    days = (window["end_exclusive"] - window["start"]).total_seconds() / 86400
    return bool(
        len(frame) >= days * 3 * 0.95
        and frame.index.min() <= window["start"]
        and frame.index.max() >= window["end_exclusive"] - pd.Timedelta(hours=8)
    )


def _run_pair_item(pair, timeframe, frame_cache, funding_cache, client, data_dir, refresh, errors, window, risk_config):
    symbol_a = pair["symbol_a"]
    symbol_b = pair["symbol_b"]
    minutes = timeframe_minutes(timeframe)
    screen_end = window["screen_end"] - pd.Timedelta(minutes=minutes)
    frame_a = _get_ohlcv(client, symbol_a, window, timeframe, data_dir, refresh, frame_cache, errors)
    frame_b = _get_ohlcv(client, symbol_b, window, timeframe, data_dir, refresh, frame_cache, errors)
    funding_a = funding_cache.get(symbol_a, empty_funding_frame())
    funding_b = funding_cache.get(symbol_b, empty_funding_frame())
    funding_bps = screening_funding_bps(funding_a, funding_b, window["start"], screen_end)
    candidate = screen_pair(
        frame_a.loc[window["start"] : screen_end] if not frame_a.empty else frame_a,
        frame_b.loc[window["start"] : screen_end] if not frame_b.empty else frame_b,
        symbol_a,
        symbol_b,
        _screen_config(timeframe),
        name=pair["name"],
        funding_bps_per_day=funding_bps,
        mandatory=pair["mandatory"],
    )
    item = {
        "name": pair["name"],
        "symbol_a": symbol_a,
        "symbol_b": symbol_b,
        "timeframe": timeframe,
        "candidate": candidate,
        "result": None,
        "status": "SCREEN_REJECTED",
        "funding_ok": _funding_coverage(funding_a, window) and _funding_coverage(funding_b, window),
        "validation_start": None,
    }
    if not item["funding_ok"]:
        for symbol in (symbol_a, symbol_b):
            if not _funding_coverage(funding_cache.get(symbol, empty_funding_frame()), window):
                errors["funding"].setdefault(symbol, "INCOMPLETE_WINDOW")
    try:
        aligned = align_ohlcv_pair(frame_a, frame_b)
        expected_bars = int(round((window["end_exclusive"] - window["start"]).total_seconds() / 86400 * 1440 / minutes))
        if (
            len(aligned) != expected_bars
            or aligned.index[0] != window["start"]
            or aligned.index[-1] != window["end"]
        ):
            errors["ohlcv"][f"{symbol_a}/{symbol_b}:{timeframe}"] = "INCOMPLETE_HISTORY"
            item["status"] = "INSUFFICIENT_HISTORY"
            return item
        validation_start = _validation_start(aligned, window["screen_end"])
        if validation_start is None:
            item["status"] = "INSUFFICIENT_HOLDOUT"
            return item
        item["validation_start"] = validation_start
        funding_frame = prepare_funding_frame(funding_a, funding_b)
        execution = LimitExecutionConfig(
            maker_fee_bps=2.0,
            taker_fee_bps=5.0,
            slippage_bps=5.0,
            funding_cost_bps_per_day=candidate.execution.funding_cost_bps_per_day,
            limit_offset_bps=1.0,
        )
        result = run_kalman_walk_forward(
            aligned,
            candidate.config,
            execution,
            risk_config,
            validation_start,
            fold_count=4,
            funding_frame=funding_frame,
        )
        item["result"] = result
        item["status"] = "VALIDATED" if candidate.passed else "SCREEN_REJECTED_DIAGNOSTIC"
    except Exception as exc:
        item["status"] = f"ERROR: {type(exc).__name__}"
        item["error"] = str(exc)
    return item


def _run_trend_item(symbol, timeframe, frame_cache, funding_cache, client, data_dir, refresh, errors, window, risk_config):
    frame = _get_ohlcv(client, symbol, window, timeframe, data_dir, refresh, frame_cache, errors)
    funding = funding_cache.get(symbol, empty_funding_frame())
    item = {
        "name": asset_from_symbol(symbol),
        "symbol": symbol,
        "timeframe": timeframe,
        "result": None,
        "status": "INSUFFICIENT_HISTORY",
        "funding_ok": _funding_coverage(funding, window),
        "validation_start": None,
    }
    if not item["funding_ok"]:
        errors["funding"].setdefault(symbol, "INCOMPLETE_WINDOW")
    try:
        if frame.empty:
            return item
        minutes = timeframe_minutes(timeframe)
        expected_bars = int(round((window["end_exclusive"] - window["start"]).total_seconds() / 86400 * 1440 / minutes))
        if (
            len(frame) != expected_bars
            or frame.index[0] != window["start"]
            or frame.index[-1] != window["end"]
        ):
            errors["ohlcv"][f"{symbol}:{timeframe}"] = "INCOMPLETE_HISTORY"
            return item
        validation_start = _validation_start(frame, window["screen_end"])
        if validation_start is None:
            item["status"] = "INSUFFICIENT_HOLDOUT"
            return item
        item["validation_start"] = validation_start
        config = TrendConfig(
            name=asset_from_symbol(symbol),
            symbol=symbol,
            donchian_bars=20,
            atr_period=14,
            max_hold_bars=24 if timeframe == "4h" else 20,
            notional_usdt=250.0,
        )
        result = run_trend_walk_forward(
            frame,
            config,
            ExecutionConfig(taker_fee_bps=5.0, slippage_bps=5.0),
            risk_config,
            validation_start,
            fold_count=4,
            funding_frame=funding,
        )
        item["result"] = result
        item["status"] = "VALIDATED"
    except Exception as exc:
        item["status"] = f"ERROR: {type(exc).__name__}"
        item["error"] = str(exc)
    return item


def _fold_results_positive(result: dict) -> bool:
    folds = result.get("folds", [])
    trades = result.get("trades", [])
    if not folds or any(fold.get("trades", 0) < 1 for fold in folds):
        return False
    for fold in folds:
        pnl = sum(
            trade["pnl"]
            for trade in trades
            if fold["start"] <= trade["exit_time"] <= fold["end"]
        )
        if pnl <= 0:
            return False
    return True


def _pair_eligible(item, risk_config) -> bool:
    result = item.get("result")
    if not item["candidate"].passed or result is None or not item["funding_ok"]:
        return False
    metrics = result["metrics"]
    return bool(
        metrics["trades"] >= 5
        and metrics["net_pnl_usdt"] > 0
        and metrics["profit_factor"] > 1
        and metrics["funding_complete"]
        and result["folds_passed"] == len(result["folds"])
        and metrics["max_drawdown_pct"] < risk_config.max_drawdown_pct
        and _fold_results_positive(result)
    )


def _trend_eligible(item, risk_config) -> bool:
    result = item.get("result")
    if result is None or not item["funding_ok"]:
        return False
    metrics = result["metrics"]
    return bool(
        metrics["trades"] >= 5
        and metrics["net_pnl_usdt"] > 0
        and metrics["profit_factor"] > 1
        and metrics["funding_complete"]
        and metrics["max_drawdown_pct"] < risk_config.max_drawdown_pct
        and _fold_results_positive(result)
    )


def _number(value, digits=2) -> str:
    if value is None or not np.isfinite(value):
        return "inf" if value == float("inf") else "-"
    return f"{value:.{digits}f}"


def _pvalue(value) -> str:
    if value is None or not np.isfinite(value):
        return "-"
    return f"{value:.3g}"


def _metrics(result):
    if result is None:
        return {"trades": 0, "win_rate_pct": 0.0, "profit_factor": 0.0, "max_drawdown_pct": 0.0, "expectancy_usdt": 0.0, "expectancy_pct": 0.0, "net_pnl_usdt": 0.0, "funding_complete": False}
    return result["metrics"]


def _pair_status(item, risk_config, eligible_names) -> str:
    if not item["candidate"].passed:
        diagnostic = "; OOS_DIAGNOSTIC" if item.get("result") is not None else ""
        return f"SCREEN_REJECTED: {item['candidate'].rejection_reason}{diagnostic}"
    result = item.get("result")
    if result is None:
        return item["status"]
    metrics = result["metrics"]
    if not item["funding_ok"] or not metrics["funding_complete"]:
        return "FUNDING_INCOMPLETE"
    if metrics["trades"] < 5:
        return "INSUFFICIENT_TRADES"
    if result["folds_passed"] != len(result["folds"]):
        return "FOLD_FILTER_REJECTED"
    if metrics["net_pnl_usdt"] <= 0 or metrics["profit_factor"] <= 1 or not _fold_results_positive(result):
        return "NO_POSITIVE_OOS"
    if metrics["max_drawdown_pct"] >= risk_config.max_drawdown_pct:
        return "DRAWDOWN_LIMIT"
    return "POSITIVE_OOS" if f"{item['name']}:{item['timeframe']}" in eligible_names else "POSITIVE_NOT_SELECTED"


def _trend_status(item, risk_config, eligible_names) -> str:
    result = item.get("result")
    if result is None:
        return item["status"]
    metrics = result["metrics"]
    if not item["funding_ok"] or not metrics["funding_complete"]:
        return "FUNDING_INCOMPLETE"
    if metrics["trades"] < 5:
        return "INSUFFICIENT_TRADES"
    if metrics["net_pnl_usdt"] <= 0 or metrics["profit_factor"] <= 1 or not _fold_results_positive(result):
        return "NO_POSITIVE_OOS"
    if metrics["max_drawdown_pct"] >= risk_config.max_drawdown_pct:
        return "DRAWDOWN_LIMIT"
    return "POSITIVE_OOS" if f"{item['name']}:{item['timeframe']}" in eligible_names else "POSITIVE_NOT_SELECTED"


def build_comparative_report(result: dict) -> str:
    risk = result["risk_config"]
    pair_items = result["pair_items"]
    trend_items = result["trend_items"]
    eligible_pairs = result["eligible_pairs"]
    eligible_trend = result["eligible_trend"]
    eligible_pair_names = {item["name"] + ":" + item["timeframe"] for item in eligible_pairs}
    eligible_trend_names = {item["name"] + ":" + item["timeframe"] for item in eligible_trend}
    lines = [
        "## Higher-timeframe comparative study",
        "",
        "Research only; no profitable outcome is guaranteed. This section is appended to the strict M15 Taker baseline above.",
        "",
        "### Design",
        "",
        f"- End-exclusive boundary: `{result['end_exclusive'].isoformat()}`; study length: {result['days']} days; screen/train: first {result['train_days']} days; OOS: final {result['days'] - result['train_days']} days.",
        f"- Common study start: `{result['start'].isoformat()}`. H1 last bar: `{result['windows']['1h']['end'].isoformat()}`; H4 last bar: `{result['windows']['4h']['end'].isoformat()}`; D1 last bar: `{result['windows']['1d']['end'].isoformat()}`.",
        "- Public BingX USDT-M data via `ccxt`; raw OHLCV/funding caches stay outside the repository. Current tickers are used only for discovery; pair ranking uses historical screen-window H1 volume.",
        "- Pair candidates: top liquid combinations plus BTC/ETH, SOL/ETH, AVAX/LINK, ADA/XRP, SUI/SOL, BNB/BTC and legacy DOGE/PEPE. Orientation is shown explicitly as A/B.",
        "- Strict pair filters are unchanged: correlation >= 0.80, Engle–Granger p <= 0.05, entry_z >= 2.1, and the taker-cost coverage hurdle is retained for screening. H1/H4 Kalman models are fitted only on prior fold data. Screen-rejected pairs receive OOS diagnostics only and can never be selected.",
        "- H1/H4 execution: next-bar limit orders referenced to the signal-bar close, both legs required for Maker pricing; one-sided fills are flattened at the execution-bar close with taker orders. Maker fee 2 bps, taker fee 5 bps, slippage 5 bps, signed historical funding. Bar timestamps label the execution bar.",
        "- H4/D1 trend: closed-bar Donchian breakout with fixed a-priori parameters, next-open taker entry, ATR trailing stop, TP3R partial exit of one third and TP5R/full/time/exit stops. Partial lots are reported separately; no fold fitting is performed.",
        "- Eligibility additionally requires at least five OOS lots, positive aggregate and each-fold net PnL, profit factor > 1, complete funding, all pair fold filters passed, and drawdown below the risk limit.",
        "",
        "### Method comparison",
        "",
        "| Study | Execution/model | Result |",
        "|---|---|---|",
        "| M15 static OLS baseline above | Taker; strict screen | 530 evaluated pairs; 0 positive OOS |",
        f"| H1/H4 Kalman | Maker/taker fallback; dynamic hedge | {len(pair_items)} pair-timeframe tests; {len(eligible_pairs)} eligible |",
        f"| H4/D1 Donchian trend | Taker; ATR trail and partial TP | {len(trend_items)} asset-timeframe tests; {len(eligible_trend)} eligible |",
        "",
        "### H1/H4 pair candidates",
        "",
        "| Study | Pair (A/B) | Screen p | Fold p range | Trades | Win rate % | PF | Max DD % | Expectancy USDT / % | Net PnL USDT | Funding | Status |",
        "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for item in pair_items:
        candidate = item["candidate"]
        result_item = item.get("result")
        metrics = _metrics(result_item)
        if result_item is None:
            fold_p = "-"
        else:
            values = [fold["coint_pvalue"] for fold in result_item["folds"] if np.isfinite(fold["coint_pvalue"])]
            fold_p = f"{min(values):.3g}–{max(values):.3g}" if values else "-"
        status = _pair_status(item, risk, eligible_pair_names)
        lines.append(
            "| {tf} | {name} ({a} / {b}) | {sp} | {fp} | {trades} | {wr} | {pf} | {dd} | {exp} | {pnl} | {funding} | {status} |".format(
                tf=item["timeframe"],
                name=item["name"],
                a=item["symbol_a"],
                b=item["symbol_b"],
                sp=_pvalue(candidate.model.coint_pvalue if candidate.model else None),
                fp=fold_p,
                trades=metrics["trades"],
                wr=_number(metrics["win_rate_pct"]),
                pf=_number(metrics["profit_factor"]),
                dd=_number(metrics["max_drawdown_pct"]),
                exp=f"{_number(metrics['expectancy_usdt'])} / {_number(metrics['expectancy_pct'])}",
                pnl=_number(metrics["net_pnl_usdt"]),
                funding="yes" if item["funding_ok"] and metrics["funding_complete"] else "no",
                status=status,
            )
        )
    lines.extend(
        [
            "",
            "### H4/D1 directional candidates",
            "",
            "| Symbol | TF | Trades | Win rate % | PF | Max DD % | Expectancy USDT / % | Net PnL USDT | Funding | Status |",
            "|---|---|---:|---:|---:|---:|---:|---:|---|---|",
        ]
    )
    for item in trend_items:
        metrics = _metrics(item.get("result"))
        status = _trend_status(item, risk, eligible_trend_names)
        lines.append(
            "| {symbol} | {tf} | {trades} | {wr} | {pf} | {dd} | {exp} | {pnl} | {funding} | {status} |".format(
                symbol=item["symbol"],
                tf=item["timeframe"],
                trades=metrics["trades"],
                wr=_number(metrics["win_rate_pct"]),
                pf=_number(metrics["profit_factor"]),
                dd=_number(metrics["max_drawdown_pct"]),
                exp=f"{_number(metrics['expectancy_usdt'])} / {_number(metrics['expectancy_pct'])}",
                pnl=_number(metrics["net_pnl_usdt"]),
                funding="yes" if item["funding_ok"] and metrics["funding_complete"] else "no",
                status=status,
            )
        )
    lines.extend(["", "### Portfolio decision", ""])
    if eligible_pairs:
        lines.append("Positive OOS pair candidates require manual review before any live configuration:")
        for item in eligible_pairs:
            lines.append(f"- `{item['name']}` {item['timeframe']}: {item['symbol_a']} / {item['symbol_b']}")
    else:
        lines.append("No pair met all positive OOS criteria. `DEFAULT_PORTFOLIO` remains empty; the empty-portfolio live guard is intentional.")
    if eligible_trend:
        lines.append("Positive directional candidates are research leads only and are not connected to live execution automatically:")
        for item in eligible_trend:
            lines.append(f"- `{item['name']}` {item['timeframe']}: {item['symbol']}")
    else:
        lines.append("No directional module met all positive OOS criteria; no live trend module was connected.")
    errors = result.get("data_errors", {})
    if errors.get("ohlcv") or errors.get("funding"):
        lines.extend(["", "### Data quality", ""])
        for key, label in (("ohlcv", "OHLCV unavailable"), ("funding", "Funding history unavailable")):
            if errors.get(key):
                details = ", ".join(f"`{symbol}` ({error})" for symbol, error in sorted(errors[key].items()))
                lines.append(f"- {label}: {details}. Affected results are incomplete and cannot be selected.")
    lines.append("")
    return "\n".join(lines)


def update_report(path: Path, section: str):
    path = Path(path)
    existing = path.read_text(encoding="utf-8") if path.exists() else "# Pair selection report\n"
    base = existing.split(REPORT_MARKER)[0].rstrip()
    path.write_text(base + "\n\n" + section.strip() + "\n", encoding="utf-8")


def run_comparative_study(
    data_dir: Path,
    days: int = 120,
    end_exclusive=None,
    refresh: bool = False,
    max_coins: int = 28,
    top_pairs: int = 20,
    trend_coins: int = 20,
    skip_trend: bool = False,
    report_path: Path | None = None,
    client=None,
) -> dict:
    if not 90 <= days <= 180:
        raise ValueError("days must be between 90 and 180")
    if max_coins < 2 or top_pairs < 1 or trend_coins < 1:
        raise ValueError("invalid universe settings")
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    client = client or BingxPublicClient()
    end = _utc(end_exclusive) if end_exclusive is not None else _default_end_exclusive()
    windows = {timeframe: study_window(end, timeframe, days) for timeframe in ("1h", "4h", "1d")}
    mandatory_symbols = sorted({symbol for _, a, b in NAMED_PAIRS for symbol in (a, b)})
    discovery = _discover_symbols(client, mandatory_symbols, max_coins)
    frame_cache = {}
    funding_cache = {}
    errors = {"ohlcv": {}, "funding": {}}
    for symbol in discovery:
        _get_ohlcv(client, symbol, windows["1h"], "1h", data_dir, refresh, frame_cache, errors)
    volumes = _historical_volumes(discovery, frame_cache, windows["1h"])
    pairs = _select_pairs(discovery, volumes, top_pairs)
    trend_symbols = _select_trend_symbols(discovery, volumes, mandatory_symbols, trend_coins)
    pair_symbols = {symbol for pair in pairs for symbol in (pair["symbol_a"], pair["symbol_b"])}
    needed_h1 = pair_symbols | set(trend_symbols)
    for symbol in sorted(needed_h1):
        _get_ohlcv(client, symbol, windows["1h"], "1h", data_dir, refresh, frame_cache, errors)
    for symbol in sorted(pair_symbols | set(trend_symbols)):
        _get_ohlcv(client, symbol, windows["4h"], "4h", data_dir, refresh, frame_cache, errors)
    if not skip_trend:
        for symbol in trend_symbols:
            _get_ohlcv(client, symbol, windows["1d"], "1d", data_dir, refresh, frame_cache, errors)
    for symbol in sorted(pair_symbols | set(trend_symbols)):
        _get_funding(client, symbol, windows["1h"], end, data_dir, refresh, funding_cache, errors)
    risk_config = RiskConfig(equity=10000, max_daily_loss_pct=2.0, max_drawdown_pct=6.0)
    pair_items = [
        _run_pair_item(pair, timeframe, frame_cache, funding_cache, client, data_dir, refresh, errors, windows[timeframe], risk_config)
        for pair in pairs
        for timeframe in ("1h", "4h")
    ]
    trend_items = []
    if not skip_trend:
        trend_items = [
            _run_trend_item(symbol, timeframe, frame_cache, funding_cache, client, data_dir, refresh, errors, windows[timeframe], risk_config)
            for symbol in trend_symbols
            for timeframe in ("4h", "1d")
        ]
    eligible_pairs = [item for item in pair_items if _pair_eligible(item, risk_config)]
    eligible_trend = [item for item in trend_items if _trend_eligible(item, risk_config)]
    result = {
        "days": days,
        "train_days": days * 2 // 3,
        "start": windows["1h"]["start"],
        "end_exclusive": end,
        "windows": windows,
        "discovery": discovery,
        "volumes": volumes,
        "pairs": pairs,
        "trend_symbols": trend_symbols,
        "pair_items": pair_items,
        "trend_items": trend_items,
        "eligible_pairs": eligible_pairs,
        "eligible_trend": eligible_trend,
        "risk_config": risk_config,
        "data_errors": errors,
    }
    result["report"] = build_comparative_report(result)
    if report_path is not None:
        update_report(report_path, result["report"])
    return result


def main():
    parser = argparse.ArgumentParser(prog="pairsbot-comparative-study")
    parser.add_argument("--data-dir", type=Path, default=Path.home() / ".bingx_comparative_cache")
    parser.add_argument("--days", type=int, default=120)
    parser.add_argument("--end-exclusive", help="Aligned end-exclusive boundary, ISO-8601 UTC")
    parser.add_argument("--max-coins", type=int, default=28)
    parser.add_argument("--top-pairs", type=int, default=20)
    parser.add_argument("--trend-coins", type=int, default=20)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--skip-trend", action="store_true")
    parser.add_argument("--report", type=Path, default=Path("docs/PAIR_SELECTION_REPORT.md"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    result = run_comparative_study(
        data_dir=args.data_dir,
        days=args.days,
        end_exclusive=args.end_exclusive,
        refresh=args.refresh,
        max_coins=args.max_coins,
        top_pairs=args.top_pairs,
        trend_coins=args.trend_coins,
        skip_trend=args.skip_trend,
        report_path=args.report,
    )
    print(f"Report: {args.report}")
    print("Eligible pairs:", ", ".join(f"{item['name']}:{item['timeframe']}" for item in result["eligible_pairs"]) or "NONE")
    print("Eligible trend:", ", ".join(f"{item['name']}:{item['timeframe']}" for item in result["eligible_trend"]) or "NONE")


if __name__ == "__main__":
    main()
