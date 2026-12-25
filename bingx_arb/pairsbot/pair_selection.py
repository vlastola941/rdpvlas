import argparse
import logging
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from .config import RiskConfig
from .market_data import BingxPublicClient, LiquidCoin, complete_bar_end, historical_daily_volume_usdt
from .screening import ScreenConfig, screen_pair, screen_universe
from .sectors import ASSET_SECTORS, asset_from_symbol, sector_for_symbol
from .validation import align_ohlcv_pair, prepare_funding_frame, run_walk_forward

MANDATORY_PAIRS = (
    ("AVAX_LINK", "AVAX/USDT:USDT", "LINK/USDT:USDT"),
    ("DOGE_PEPE", "1000PEPE/USDT:USDT", "DOGE/USDT:USDT"),
)
MANDATORY_CONFIG_OVERRIDES = {
    "AVAX_LINK": {
        "lookback": 140,
        "entry_z": 2.25,
        "exit_z": 0.0,
        "stop_z": 4.0,
        "min_expected_move_pct": 1.0,
        "max_hold_bars": 56,
    },
    "DOGE_PEPE": {
        "lookback": 96,
        "entry_z": 2.45,
        "exit_z": 0.2,
        "stop_z": 4.2,
        "min_expected_move_pct": 1.5,
        "max_hold_bars": 48,
    },
}
UNIVERSE_ASSETS = tuple(dict.fromkeys([*ASSET_SECTORS, "ONDO", "INJ", "BLUR", "HOME", "FIL", "ENA"]))


def empty_funding_frame() -> pd.DataFrame:
    return pd.DataFrame({"rate": pd.Series(dtype=float)}, index=pd.DatetimeIndex([], tz="UTC"))


def empty_ohlcv_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex([], tz="UTC"))


def screening_funding_bps(funding_a: pd.DataFrame, funding_b: pd.DataFrame, start, end) -> float | None:
    if funding_a.empty or funding_b.empty:
        return None
    left = funding_a.loc[start:end, "rate"].abs()
    right = funding_b.loc[start:end, "rate"].abs()
    if left.empty or right.empty:
        return None
    return float((left.mean() + right.mean()) * 3 * 10000)


def _mandatory_config(base: ScreenConfig, name: str) -> ScreenConfig:
    return replace(base, **MANDATORY_CONFIG_OVERRIDES.get(name, {}))


def _validate_candidate(candidate, frames: dict, funding: dict, screen_end, risk_config: RiskConfig, fold_count: int, expected_bars: int | None = None) -> dict:
    item = {"candidate": candidate, "result": None, "status": "SCREEN_REJECTED", "funding_ok": False}
    if not candidate.passed:
        item["status"] = "SCREEN_REJECTED"
        return item
    try:
        aligned = align_ohlcv_pair(frames[candidate.symbol_a], frames[candidate.symbol_b])
        if expected_bars is not None and len(aligned) < expected_bars * 0.95:
            item["status"] = "INSUFFICIENT_HISTORY"
            return item
        possible_starts = aligned.index[aligned.index >= screen_end]
        if possible_starts.empty:
            item["status"] = "INSUFFICIENT_HOLDOUT"
            return item
        validation_start = possible_starts[0]
        funding_a = funding.get(candidate.symbol_a, empty_funding_frame())
        funding_b = funding.get(candidate.symbol_b, empty_funding_frame())
        item["funding_ok"] = not funding_a.empty and not funding_b.empty
        funding_frame = prepare_funding_frame(funding_a, funding_b)
        result = run_walk_forward(
            aligned,
            candidate.config,
            candidate.execution,
            risk_config,
            validation_start,
            fold_count=fold_count,
            funding_frame=funding_frame,
        )
        item.update(
            {
                "result": result,
                "validation_start": validation_start,
                "status": "VALIDATED",
            }
        )
        return item
    except Exception as exc:
        item["status"] = f"ERROR: {type(exc).__name__}"
        item["error"] = str(exc)
        return item


def _eligible_for_portfolio(item: dict, risk_config: RiskConfig) -> bool:
    result = item.get("result")
    if not item["candidate"].passed or result is None or not item["funding_ok"]:
        return False
    metrics = result["metrics"]
    return bool(
        metrics["trades"] >= 5
        and metrics["net_pnl_usdt"] > 0
        and metrics["profit_factor"] > 1
        and metrics["funding_complete"]
        and not result["model_rejected"]
        and result["folds_passed"] == len(result["folds"])
        and metrics["max_drawdown_pct"] < risk_config.max_drawdown_pct
    )


def select_portfolio(items: list[dict], risk_config: RiskConfig, limit: int = 8) -> list[dict]:
    eligible = [item for item in items if _eligible_for_portfolio(item, risk_config)]
    eligible.sort(key=lambda item: (item["result"]["metrics"]["net_pnl_usdt"], item["result"]["metrics"]["expectancy_usdt"]), reverse=True)
    selected = []
    used_symbols = set()
    for item in eligible:
        candidate = item["candidate"]
        symbols = {candidate.symbol_a, candidate.symbol_b}
        if used_symbols.intersection(symbols):
            continue
        selected.append(item)
        used_symbols.update(symbols)
        if len(selected) >= limit:
            break
    return selected


def _format_number(value, digits: int = 2) -> str:
    if value is None or not np.isfinite(value):
        return "inf" if value == float("inf") else "-"
    return f"{value:.{digits}f}"


def _format_p(value) -> str:
    if value is None or not np.isfinite(value):
        return "-"
    return f"{value:.4g}"


def _status(item: dict, selected_names: set[str], risk_config: RiskConfig) -> str:
    candidate = item["candidate"]
    if not candidate.passed:
        return f"SCREEN_REJECTED: {candidate.rejection_reason}"
    if not item["funding_ok"]:
        return "FUNDING_INCOMPLETE"
    result = item.get("result")
    if result is None:
        return item["status"]
    metrics = result["metrics"]
    if candidate.name in selected_names:
        return "PORTFOLIO"
    if metrics["trades"] < 5:
        return "INSUFFICIENT_TRADES"
    if not metrics["funding_complete"]:
        return "FUNDING_INCOMPLETE"
    if metrics["net_pnl_usdt"] <= 0 or metrics["profit_factor"] <= 1:
        return "NO_POSITIVE_OOS"
    if result["folds_passed"] != len(result["folds"]):
        return "FOLD_FILTER_REJECTED"
    if metrics["max_drawdown_pct"] >= risk_config.max_drawdown_pct:
        return "DRAWDOWN_LIMIT"
    return "POSITIVE_NOT_SELECTED"


def build_report(result: dict, risk_config: RiskConfig) -> str:
    items = result["items"]
    selected = result["portfolio"]
    selected_names = {item["candidate"].name for item in selected}
    lines = [
        "# Pair selection report",
        "",
        "Research only; no profitable outcome is guaranteed. Raw market data and credentials are not committed.",
        "",
        "## Data and validation design",
        "",
        f"- Source: public BingX USDT-M tickers, M15 OHLCV and 8h funding-rate history via `ccxt`.",
        f"- Window: {result['start'].isoformat()} through {result['end'].isoformat()} ({result['days']} days).",
        f"- Screening/train: before {result['screen_end'].isoformat()}; holdout: sequential walk-forward folds after that timestamp.",
        "- Execution: signal on a closed M15 bar, entry/exit at the next bar open; no future bars used for model fitting.",
        "- Costs: taker fees and slippage on both legs; signed historical funding cash flows. Incomplete funding data blocks portfolio selection. The screen cost hurdle is `[4 × (fee + slippage) + 2 × daily funding × holding days] / 100` percent of one-leg notional.",
        "- Strict filters: both legs >= 10M USDT average daily volume measured only on the screen window (M15 volume × close), correlation >= 0.80, Engle–Granger p <= 0.05, and spread movement above the round-trip cost hurdle. Current tickers are used only for symbol discovery.",
        "- Max drawdown uses the marked equity curve, including open-position mark-to-market before closing costs.",
        "",
        "## Candidate holdout results",
        "",
        "| Pair | Sector | Screen p | Fold p range | Trades | Win rate % | Profit factor | Max DD % | Expectancy USDT / % | Net PnL USDT | Funding | Status |",
        "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for item in items:
        candidate = item["candidate"]
        model = candidate.model
        screen_p = model.coint_pvalue if model is not None else None
        validation_result = item.get("result")
        if validation_result is None:
            fold_p = "-"
            metrics = {"trades": 0, "win_rate_pct": 0.0, "profit_factor": 0.0, "max_drawdown_pct": 0.0, "expectancy_usdt": 0.0, "expectancy_pct": 0.0, "net_pnl_usdt": 0.0}
            funding = "-"
        else:
            values = [fold["coint_pvalue"] for fold in validation_result["folds"] if np.isfinite(fold["coint_pvalue"])]
            fold_p = f"{min(values):.3g}–{max(values):.3g}" if values else "-"
            metrics = validation_result["metrics"]
            funding = "yes" if metrics["funding_complete"] and item["funding_ok"] else "no"
        status = _status(item, selected_names, risk_config)
        lines.append(
            "| {name} | {sector} | {screen_p} | {fold_p} | {trades} | {win_rate} | {pf} | {drawdown} | {expectancy} | {net_pnl} | {funding} | {status} |".format(
                name=candidate.name,
                sector=candidate.sector,
                screen_p=_format_p(screen_p),
                fold_p=fold_p,
                trades=metrics["trades"],
                win_rate=_format_number(metrics["win_rate_pct"]),
                pf=_format_number(metrics["profit_factor"]),
                drawdown=_format_number(metrics["max_drawdown_pct"]),
                expectancy=f"{_format_number(metrics['expectancy_usdt'])} / {_format_number(metrics['expectancy_pct'])}",
                net_pnl=_format_number(metrics["net_pnl_usdt"]),
                funding=funding,
                status=status,
            )
        )
    lines.extend(["", "## Portfolio decision", ""])
    if selected:
        lines.append("Only the following pairs passed positive holdout validation, funding completeness, drawdown and minimum-trade checks; overlapping coins were excluded:")
        lines.append("")
        for item in selected:
            candidate = item["candidate"]
            config = candidate.config
            lines.append(
                f"- `{candidate.name}`: {candidate.symbol_a} / {candidate.symbol_b}, lookback={config.lookback}, entry_z={config.entry_z}, stop_z={config.stop_z}, min_expected_move_pct={config.min_expected_move_pct}."
            )
    else:
        lines.append("No pair met all validation criteria. No unvalidated pair should be added to `DEFAULT_PORTFOLIO`.")
    sector_counts = {}
    for candidate in result["screen"].evaluated:
        if candidate.passed:
            sector_counts[candidate.sector] = sector_counts.get(candidate.sector, 0) + 1
    fold_passed = sum(
        1
        for item in items
        if item.get("result") is not None and item["result"]["folds_passed"] == len(item["result"]["folds"])
    )
    lines.extend(
        [
            "",
            "## Screening summary",
            "",
            f"- Evaluated pairs: {len(result['screen'].evaluated)}; passed screen: {sum(candidate.passed for candidate in result['screen'].evaluated)}; selected for validation: {len(result['screen'].selected)}.",
            f"- Passed by sector: {sector_counts}.",
            f"- Pairs passing the cointegration filter in every holdout fold: {fold_passed}.",
            "- AVAX_LINK and DOGE_PEPE were evaluated explicitly with their existing entry/exit settings; they did not bypass any filter.",
            f"- Regenerate with `python -m pairsbot.pair_selection --data-dir <external-cache> --days {result['days']} --end {result['end'].isoformat()} --report docs/PAIR_SELECTION_REPORT.md`.",
            "",
        ]
    )
    errors = result.get("data_errors", {})
    if errors.get("ohlcv") or errors.get("funding"):
        lines.extend(["", "## Data quality", ""])
        for key, label in (("ohlcv", "OHLCV unavailable"), ("funding", "Funding history unavailable")):
            if errors.get(key):
                details = ", ".join(f"`{symbol}` ({error})" for symbol, error in sorted(errors[key].items()))
                lines.append(f"- {label}: {details}. Affected pairs were excluded or marked incomplete.")
    return "\n".join(lines)


def run_pair_selection(
    data_dir: Path,
    days: int = 60,
    max_coins: int = 56,
    top_pairs: int = 20,
    refresh: bool = False,
    report_path: Path | None = None,
    client=None,
    end_time=None,
) -> dict:
    if not 60 <= days <= 90:
        raise ValueError("days must be between 60 and 90")
    if max_coins < 1:
        raise ValueError("max_coins must be positive")
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    client = client or BingxPublicClient()
    tickers = client.fetch_tickers()
    mandatory_symbols = [symbol for _, symbol_a, symbol_b in MANDATORY_PAIRS for symbol in (symbol_a, symbol_b)]
    universe_symbols = [f"{asset}/USDT:USDT" for asset in UNIVERSE_ASSETS]
    coins = [
        LiquidCoin(symbol, asset_from_symbol(symbol), sector_for_symbol(symbol), float(tickers[symbol].get("quoteVolume") or 0))
        for symbol in universe_symbols
        if symbol in tickers
    ]
    by_symbol = {coin.symbol: coin for coin in coins}
    for symbol in mandatory_symbols:
        if symbol not in by_symbol:
            by_symbol[symbol] = LiquidCoin(symbol, asset_from_symbol(symbol), sector_for_symbol(symbol), float(tickers.get(symbol, {}).get("quoteVolume") or 0))
    end = pd.Timestamp(end_time) if end_time is not None else pd.Timestamp(complete_bar_end())
    if end.tzinfo is None:
        end = end.tz_localize("UTC")
    else:
        end = end.tz_convert("UTC")
    start = end - pd.Timedelta(days=days) + pd.Timedelta(minutes=15)
    screen_end = start + pd.Timedelta(days=days * 2 // 3)
    frames = {}
    funding = {}
    data_errors = {"ohlcv": {}, "funding": {}}
    for symbol in sorted(by_symbol):
        try:
            frames[symbol] = client.fetch_ohlcv(symbol, start, end, data_dir, refresh=refresh)
        except Exception as exc:
            logging.warning("OHLCV failed for %s: %s", symbol, type(exc).__name__)
            data_errors["ohlcv"][symbol] = type(exc).__name__
            frames[symbol] = empty_ohlcv_frame()
        try:
            funding[symbol] = client.fetch_funding(symbol, start, end, data_dir, refresh=refresh)
        except Exception as exc:
            logging.warning("Funding failed for %s: %s", symbol, type(exc).__name__)
            data_errors["funding"][symbol] = type(exc).__name__
            funding[symbol] = empty_funding_frame()
    screen_frames = {symbol: frame.loc[: screen_end - pd.Timedelta(minutes=15)] for symbol, frame in frames.items()}
    historical_coins = [
        replace(
            coin,
            quote_volume_usdt=historical_daily_volume_usdt(frames[coin.symbol], start, screen_end),
        )
        for coin in by_symbol.values()
    ]
    historical_coins.sort(key=lambda coin: coin.quote_volume_usdt, reverse=True)
    if max_coins < len(historical_coins):
        mandatory = set(mandatory_symbols)
        capped = historical_coins[:max_coins]
        capped_symbols = {coin.symbol for coin in capped}
        capped.extend(coin for coin in historical_coins if coin.symbol in mandatory and coin.symbol not in capped_symbols)
        historical_coins = capped
    historical_by_symbol = {coin.symbol: coin for coin in historical_coins}
    base_config = ScreenConfig()

    def funding_provider(symbol_a, symbol_b):
        return screening_funding_bps(funding.get(symbol_a, empty_funding_frame()), funding.get(symbol_b, empty_funding_frame()), start, screen_end)

    screen = screen_universe(
        screen_frames,
        historical_coins,
        base_config,
        max_candidates=top_pairs,
        mandatory_pairs=(),
        funding_provider=funding_provider,
    )
    validation = list(screen.selected)
    for name, symbol_a, symbol_b in MANDATORY_PAIRS:
        config = _mandatory_config(base_config, name)
        candidate = screen_pair(
            screen_frames.get(symbol_a, empty_ohlcv_frame()),
            screen_frames.get(symbol_b, empty_ohlcv_frame()),
            symbol_a,
            symbol_b,
            config,
            name=name,
            funding_bps_per_day=funding_provider(symbol_a, symbol_b),
            mandatory=True,
        )
        coin_a = historical_by_symbol.get(symbol_a)
        coin_b = historical_by_symbol.get(symbol_b)
        if coin_a is None or coin_b is None or min(coin_a.quote_volume_usdt, coin_b.quote_volume_usdt) < base_config.min_daily_volume_usdt:
            candidate.passed = False
            candidate.rejection_reason = "daily volume below threshold"
        validation = [item for item in validation if item.name != name]
        validation.append(candidate)
        screen.evaluated.append(candidate)

    risk_config = RiskConfig(equity=10000, max_daily_loss_pct=2.0, max_drawdown_pct=6.0)
    items = [
        _validate_candidate(candidate, frames, funding, screen_end, risk_config, fold_count=4, expected_bars=days * 96)
        for candidate in validation
    ]
    portfolio = select_portfolio(items, risk_config)
    result = {
        "screen": screen,
        "items": items,
        "portfolio": portfolio,
        "start": start,
        "end": end,
        "screen_end": screen_end,
        "days": days,
        "risk_config": risk_config,
        "data_errors": data_errors,
    }
    result["report"] = build_report(result, risk_config)
    if report_path is not None:
        report_path = Path(report_path)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(result["report"], encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(prog="pairsbot-pair-selection")
    parser.add_argument("--data-dir", type=Path, default=Path.home() / ".bingx_pair_selection_cache")
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--max-coins", type=int, default=56)
    parser.add_argument("--top-pairs", type=int, default=20)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--end", help="Inclusive last complete M15 bar, ISO-8601 UTC")
    parser.add_argument("--report", type=Path, default=Path("docs/PAIR_SELECTION_REPORT.md"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    result = run_pair_selection(
        data_dir=args.data_dir,
        days=args.days,
        max_coins=args.max_coins,
        top_pairs=args.top_pairs,
        refresh=args.refresh,
        report_path=args.report,
        end_time=args.end,
    )
    print(f"Report: {args.report}")
    print("Portfolio:", ", ".join(item["candidate"].name for item in result["portfolio"]) or "NONE")


if __name__ == "__main__":
    main()
