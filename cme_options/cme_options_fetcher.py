from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Callable

try:
    import curl_cffi.requests
except ImportError:
    curl_cffi = None


JsonFetcher = Callable[[str, int], Any]
CME_HOST = "https://www.cmegroup.com"
YHOO_HOST = "https://query1.finance.yahoo.com"
OUT_FILE = Path(os.getenv("CME_OUT_FILE", str(Path(__file__).with_name("cme_levels.csv"))))

PRODUCTS = {
    "EURUSD": {"cme_id": "58", "cme_code": "6E", "base": "EUR", "quote": "USD", "invert": False, "step": 0.0025, "fallback": 1.0725, "digits": 5},
    "GBPUSD": {"cme_id": "42", "cme_code": "6B", "base": "GBP", "quote": "USD", "invert": False, "step": 0.0025, "fallback": 1.2789, "digits": 5},
    "USDCAD": {"cme_id": "48", "cme_code": "6C", "base": "USD", "quote": "CAD", "invert": True, "step": 0.0025, "fallback": 1.4440, "digits": 5},
    "XAUUSD": {"cme_id": "437", "cme_code": "GC", "base": "XAU", "quote": "USD", "invert": False, "step": 10.0, "fallback": 3670.0, "digits": 2},
}
ETF_TICKERS = {"EURUSD": "FXE", "GBPUSD": "FXB", "USDCAD": "FXC", "XAUUSD": "GLD"}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.cmegroup.com",
}
CSV_FIELDS = ["updated", "symbol", "cme_code", "call_wall", "put_wall", "max_pain", "call_oi", "put_oi", "bias", "source"]
MONTH_CODES = "FGHJKMNQUVXZ"


class CmeDataError(RuntimeError):
    pass


class HttpStatusError(CmeDataError):
    def __init__(self, status: int, url: str):
        self.status = status
        self.status_code = status
        self.url = url
        super().__init__(f"HTTP {status} for {url}")


def is_http_403(exc: BaseException) -> bool:
    response = getattr(exc, "response", None)
    for candidate in (exc, response):
        if candidate is None:
            continue
        if any(getattr(candidate, attr, None) == 403 for attr in ("status", "status_code", "code")):
            return True
    return False


@dataclass(frozen=True)
class SpotQuote:
    price: Decimal
    source: str
    observed_at: str
    is_live: bool


@dataclass(frozen=True)
class FutureContract:
    expiration: datetime
    expiration_code: str
    last: Decimal | None


@dataclass(frozen=True)
class OptionExpiration:
    product_id: str
    code: str
    date: datetime


@dataclass(frozen=True)
class CmeLevels:
    call_wall: Decimal
    put_wall: Decimal
    max_pain: Decimal | None
    call_oi: int
    put_oi: int
    source: str
    expiration: str
    underlying: Decimal


def fetch_json(url: str, timeout: int = 10) -> Any:
    if curl_cffi is not None:
        try:
            response = curl_cffi.requests.get(url, impersonate="chrome124", headers=HEADERS, timeout=timeout)
        except Exception as exc:
            response_object = getattr(exc, "response", None)
            status = getattr(exc, "status_code", None) or getattr(response_object, "status_code", None)
            if status is not None:
                raise HttpStatusError(int(status), url) from exc
            raise
        status = int(getattr(response, "status_code", getattr(response, "status", 200)))
        if status >= 400:
            raise HttpStatusError(status, url)
        raw = getattr(response, "content", None)
        if raw is None:
            raw = getattr(response, "text", "").encode("utf-8")
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if len(raw) > 4_000_000:
            raise CmeDataError(f"response too large for {url}")
        return json.loads(raw.decode("utf-8"))

    try:
        request = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if status >= 400:
                raise HttpStatusError(status, url)
            raw = response.read(4_000_000)
    except urllib.error.HTTPError as exc:
        raise HttpStatusError(exc.code, url) from exc
    return json.loads(raw.decode("utf-8"))


def to_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool) or isinstance(value, dict):
        return None
    text = str(value).strip().replace(",", "").replace(" ", "")
    if text.lower() in {"", "-", "—", "n/a", "null", "none"}:
        return None
    try:
        result = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def parse_int(value: Any) -> int:
    number = to_decimal(value)
    if number is None or number != number.to_integral_value():
        return 0
    return int(number)


def first(mapping: dict[str, Any], names: tuple[str, ...], default: Any = None) -> Any:
    for name in names:
        if name in mapping and mapping[name] is not None:
            return mapping[name]
    for name in names:
        for key, value in mapping.items():
            if key.lower() == name.lower() and value is not None:
                return value
    return default


def flatten_quote(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    result: dict[str, Any] = {}
    for key in ("change", "quote"):
        nested = first(raw, (key,))
        if isinstance(nested, dict):
            result.update(nested)
    result.update(raw)
    return result


def records(data: Any, *keys: str) -> list[Any]:
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        raise CmeDataError("expected a JSON object or array")
    value = first(data, keys)
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return list(value.values())
    raise CmeDataError(f"missing JSON array: {', '.join(keys)}")


def parse_date(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif value is not None:
        text = str(value).strip().replace("Z", "+00:00")
        parsed = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y.%m.%d %H:%M:%S", "%Y.%m.%d"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if parsed is None:
            try:
                parsed = datetime.fromisoformat(text.replace(".", "-"))
            except ValueError:
                return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def month_code(value: datetime) -> str:
    return f"{MONTH_CODES[value.month - 1]}{value.year % 10}"


def flag(value: Any) -> bool:
    return value is True or str(value).strip().lower() in {"1", "true", "yes"}


def fetch_spot_quote(cfg: dict[str, Any], fetcher: JsonFetcher | None = None, allow_stale: bool = False) -> SpotQuote | None:
    fetcher = fetcher or fetch_json
    ticker = "GC=F" if cfg["base"] == "XAU" else f"{cfg['base']}{cfg['quote']}=X"
    url = f"{YHOO_HOST}/v8/finance/chart/{ticker}?interval=1h&range=1d"
    try:
        data = fetcher(url, 8)
        meta = data["chart"]["result"][0]["meta"]
        price = to_decimal(meta.get("regularMarketPrice"))
        if price is not None and price > 0:
            observed = meta.get("regularMarketTime") or meta.get("regularMarketTimeFormatted") or ""
            return SpotQuote(price, "YAHOO_CHART", str(observed), True)
    except (KeyError, IndexError, TypeError, ValueError, OSError, CmeDataError):
        pass

    if allow_stale and cfg["base"] != "XAU":
        url = f"https://api.frankfurter.app/latest?from={cfg['base']}&to={cfg['quote']}"
        try:
            data = fetcher(url, 8)
            price = to_decimal(data["rates"][cfg["quote"]])
            if price is not None and price > 0:
                return SpotQuote(price, "FRANKFURTER_DAILY", str(data.get("date", "")), False)
        except (KeyError, TypeError, ValueError, OSError, CmeDataError):
            pass
    if allow_stale and cfg.get("fallback") is not None:
        price = to_decimal(cfg["fallback"])
        if price is not None and price > 0:
            return SpotQuote(price, "FALLBACK_STALE", "", False)
    return None


def fetch_spot_price(cfg: dict[str, Any], fetcher: JsonFetcher | None = None, allow_stale: bool = False) -> float:
    quote = fetch_spot_quote(cfg, fetcher, allow_stale=allow_stale)
    if quote is None or (not quote.is_live and not allow_stale):
        raise CmeDataError(f"no live spot price available for {cfg['base']}{cfg['quote']}")
    return float(quote.price)


def parse_future_contracts(data: Any, now: datetime) -> list[FutureContract]:
    result: list[FutureContract] = []
    for raw in records(data, "quotes", "contracts"):
        quote = flatten_quote(raw)
        expiration = parse_date(first(quote, ("expirationDate", "expiration", "date")))
        last = to_decimal(first(quote, ("last", "close", "settlement", "price")))
        code = first(quote, ("expirationCode", "contractCode", "code"))
        if expiration is None or not code:
            if expiration is not None:
                code = month_code(expiration)
            else:
                continue
        if expiration.date() < now.date() or (last is not None and last <= 0):
            continue
        result.append(FutureContract(expiration, str(code), last))
    return sorted(result, key=lambda contract: contract.expiration)


def select_option_expiration(data: Any, front: FutureContract, default_product_id: str, now: datetime) -> OptionExpiration:
    candidates: list[OptionExpiration] = []

    def add_item(item: Any, default_pid: str | None = None) -> None:
        if not isinstance(item, dict):
            return
        if str(first(item, ("optionType", "type"), "AME")).upper() not in {"", "AME", "AMERICAN"}:
            return
        if any(flag(first(item, (key,))) for key in ("daily", "weekly", "sto")):
            return
        product_id = first(item, ("productId", "optionProductId", "id"), default_pid)
        if product_id is None:
            return
        for expiration in first(item, ("expirations",), []) or []:
            if not isinstance(expiration, dict):
                continue
            date = parse_date(first(expiration, ("expiration", "date", "expirationDate")))
            if date is None:
                continue
            code = first(expiration, ("code", "expirationCode"))
            if code is None or len(str(code)) != 2:
                code = month_code(date)
            candidates.append(OptionExpiration(str(product_id), str(code), date))

    if isinstance(data, list):
        for item in data:
            add_item(item, default_product_id)
    elif isinstance(data, dict):
        if isinstance(first(data, ("expirations",)), list):
            add_item(data, default_product_id)
        for product_id, value in data.items():
            if isinstance(value, dict) and isinstance(first(value, ("expirations",)), list):
                add_item({"productId": product_id, "expirations": first(value, ("expirations",))}, default_product_id)
    else:
        raise CmeDataError("invalid option expiration response")

    if not candidates:
        raise CmeDataError("no American option expirations found")
    if front.expiration:
        matching = [item for item in candidates if item.date.year == front.expiration.year and item.date.month == front.expiration.month]
        if matching:
            candidates = matching
    future = [item for item in candidates if item.date >= now]
    if not future:
        raise CmeDataError("no unexpired option expiration found")
    return min(future, key=lambda item: item.date)


def parse_option_chain(data: Any, underlying: Decimal) -> tuple[dict[Decimal, int], dict[Decimal, int]]:
    call_oi: dict[Decimal, int] = {}
    put_oi: dict[Decimal, int] = {}
    if underlying <= 0:
        raise CmeDataError("underlying price must be positive")
    for raw in records(data, "optionContractQuotes", "quotes"):
        entries = raw if isinstance(raw, list) else [raw]
        for entry in entries:
            quote = flatten_quote(entry)
            strike = to_decimal(first(quote, ("strikePrice", "strike", "strike_price")))
            if strike is None or strike <= 0:
                continue
            call = parse_int(first(quote, ("callOpenInterest", "callOI", "call_oi")))
            put = parse_int(first(quote, ("putOpenInterest", "putOI", "put_oi")))
            call_object = first(quote, ("call",))
            put_object = first(quote, ("put",))
            if call == 0 and isinstance(call_object, dict):
                call = parse_int(first(call_object, ("openInterest", "OI", "oi")))
            if put == 0 and isinstance(put_object, dict):
                put = parse_int(first(put_object, ("openInterest", "OI", "oi")))
            right = str(first(quote, ("optionType", "right", "type", "optionRight"), "")).upper()
            open_interest = parse_int(first(quote, ("openInterest", "OI", "oi")))
            if open_interest > 0 and right in {"C", "CALL", "B", "BUY"}:
                call += open_interest
            elif open_interest > 0 and right in {"P", "PUT", "S", "SELL"}:
                put += open_interest
            if call > 0:
                call_oi[strike] = call_oi.get(strike, 0) + call
            if put > 0:
                put_oi[strike] = put_oi.get(strike, 0) + put
    return call_oi, put_oi


def calculate_levels(call_oi: dict[Decimal, int], put_oi: dict[Decimal, int]) -> tuple[Decimal, Decimal, Decimal, int, int] | None:
    if not call_oi or not put_oi:
        return None
    best_call = max(call_oi, key=call_oi.get)
    best_put = max(put_oi, key=put_oi.get)
    strikes = sorted(set(call_oi) | set(put_oi))

    def intrinsic(strike: Decimal) -> Decimal:
        calls = sum((max(strike - key, Decimal(0)) * oi for key, oi in call_oi.items()), Decimal(0))
        puts = sum((max(key - strike, Decimal(0)) * oi for key, oi in put_oi.items()), Decimal(0))
        return calls + puts

    best_mp = min(strikes, key=intrinsic)
    return best_call, best_put, best_mp, sum(call_oi.values()), sum(put_oi.values())


def yahoo_datetime(value: Any) -> datetime | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        return parse_date(value)
    try:
        timestamp = float(value)
    except (TypeError, ValueError):
        return parse_date(value)
    if timestamp > 10_000_000_000:
        timestamp /= 1000.0
    try:
        return datetime.fromtimestamp(timestamp, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def select_yahoo_option(data: Any, now: datetime) -> tuple[dict[str, Any], dict[str, Any], datetime]:
    chain = first(data, ("optionChain",)) if isinstance(data, dict) else None
    if not isinstance(chain, dict):
        raise CmeDataError("invalid Yahoo option chain response")
    result = first(chain, ("result",))
    if not isinstance(result, list) or not result or not isinstance(result[0], dict):
        raise CmeDataError("Yahoo option chain has no result")
    root = result[0]
    options = first(root, ("options",), [])
    if not isinstance(options, list):
        raise CmeDataError("Yahoo option chain has no options")
    candidates: list[tuple[datetime, dict[str, Any]]] = []
    for option in options:
        if not isinstance(option, dict):
            continue
        quotations = first(option, ("quotations",), [])
        if not isinstance(quotations, list) or not quotations:
            continue
        expiration = yahoo_datetime(first(option, ("expirationDate", "expiration_date", "expiration")))
        if expiration is None or expiration.date() < now.date():
            continue
        candidates.append((expiration, option))
    if not candidates:
        raise CmeDataError("Yahoo option chain has no unexpired quotations")
    expiration, selected = min(candidates, key=lambda item: item[0])
    return root, selected, expiration


def fetch_yahoo_chart_price(etf_ticker: str, fetcher: JsonFetcher) -> Decimal:
    url = f"{YHOO_HOST}/v8/finance/chart/{etf_ticker}?interval=1h&range=1d"
    data = fetcher(url, 8)
    try:
        meta = data["chart"]["result"][0]["meta"]
    except (KeyError, IndexError, TypeError) as exc:
        raise CmeDataError(f"invalid Yahoo chart response for {etf_ticker}") from exc
    price = to_decimal(meta.get("regularMarketPrice"))
    if price is None or price <= 0:
        raise CmeDataError(f"Yahoo chart has no positive price for {etf_ticker}")
    return price


def fetch_yahoo_etf_oi(
    symbol: str,
    spot: float | Decimal,
    fetcher: JsonFetcher | None = None,
    now: datetime | None = None,
) -> CmeLevels:
    fetcher = fetcher or fetch_json
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    etf_ticker = ETF_TICKERS.get(symbol)
    if etf_ticker is None:
        raise CmeDataError(f"no Yahoo ETF mapping for {symbol}")
    spot_decimal = to_decimal(spot)
    if spot_decimal is None or spot_decimal <= 0:
        raise CmeDataError("spot price must be positive")

    data = fetcher(f"{YHOO_HOST}/v7/finance/options/{etf_ticker}", 10)
    root, selected, expiration = select_yahoo_option(data, now)
    etf_price = to_decimal(first(selected, ("underlyingPrice",)))
    if etf_price is None:
        etf_price = to_decimal(first(root, ("underlyingPrice",)))
    if etf_price is None:
        etf_price = fetch_yahoo_chart_price(etf_ticker, fetcher)
    if etf_price <= 0:
        raise CmeDataError("ETF price must be positive")
    ratio = spot_decimal / etf_price

    call_oi: dict[Decimal, int] = {}
    put_oi: dict[Decimal, int] = {}
    quotations = first(selected, ("quotations",), [])
    for quotation in quotations:
        if not isinstance(quotation, dict):
            continue
        strike = to_decimal(first(quotation, ("strike", "strikePrice")))
        open_interest = parse_int(first(quotation, ("openInterest", "open_interest", "oi")))
        if strike is None or strike <= 0 or open_interest <= 0:
            continue
        scaled_strike = strike * ratio
        option_type = str(first(quotation, ("optionType", "right", "type"), "")).strip().lower()
        if option_type in {"call", "calls", "c"}:
            call_oi[scaled_strike] = call_oi.get(scaled_strike, 0) + open_interest
        elif option_type in {"put", "puts", "p"}:
            put_oi[scaled_strike] = put_oi.get(scaled_strike, 0) + open_interest

    calculated = calculate_levels(call_oi, put_oi)
    if calculated is None:
        raise CmeDataError(f"incomplete Yahoo option chain for {etf_ticker}")
    call_wall, put_wall, max_pain, call_total, put_total = calculated
    return CmeLevels(
        call_wall=call_wall,
        put_wall=put_wall,
        max_pain=max_pain,
        call_oi=call_total,
        put_oi=put_total,
        source=f"YAHOO_ETF_{etf_ticker}",
        expiration=expiration.strftime("%Y-%m-%d"),
        underlying=spot_decimal,
    )


def reciprocal_levels(levels: CmeLevels) -> CmeLevels:
    if levels.call_wall <= 0 or levels.put_wall <= 0:
        raise CmeDataError("cannot invert non-positive walls")
    return CmeLevels(
        call_wall=Decimal(1) / levels.put_wall,
        put_wall=Decimal(1) / levels.call_wall,
        max_pain=None,
        call_oi=levels.call_oi,
        put_oi=levels.put_oi,
        source="CME_PUBLIC_SPOT_WALLS",
        expiration=levels.expiration,
        underlying=levels.underlying,
    )


def _fetch_cme_live_oi(
    product_id: str,
    spot_ref: float | Decimal,
    step: float | Decimal,
    fetcher: JsonFetcher | None = None,
    invert: bool = False,
    now: datetime | None = None,
) -> CmeLevels:
    fetcher = fetcher or fetch_json
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if to_decimal(step) is None or to_decimal(step) <= 0:
        raise CmeDataError("step must be positive")

    future_data = fetcher(f"{CME_HOST}/CmeWS/mvc/Quotes/Future/{product_id}/G", 10)
    contracts = parse_future_contracts(future_data, now)
    if not contracts:
        raise CmeDataError(f"no active futures contracts for product {product_id}")
    front = contracts[0]
    underlying = front.last or to_decimal(spot_ref)
    if underlying is None or underlying <= 0:
        raise CmeDataError("no positive underlying price")

    expiration_data = fetcher(f"{CME_HOST}/CmeWS/mvc/Settlements/Options/TradeDateAndExpirations/{product_id}", 10)
    selected = select_option_expiration(expiration_data, front, product_id, now)
    chain_url = (
        f"{CME_HOST}/CmeWS/mvc/Quotes/Option/{selected.product_id}/G/{selected.code}/ALL"
        f"?optionProductId={selected.product_id}&strikeRange=ALL"
    )
    chain_data = fetcher(chain_url, 10)
    call_oi, put_oi = parse_option_chain(chain_data, underlying)
    calculated = calculate_levels(call_oi, put_oi)
    if calculated is None:
        raise CmeDataError("incomplete call/put open-interest chain")
    call_wall, put_wall, max_pain, call_total, put_total = calculated
    levels = CmeLevels(
        call_wall=call_wall,
        put_wall=put_wall,
        max_pain=max_pain,
        call_oi=call_total,
        put_oi=put_total,
        source="CME_PUBLIC_FUTURES",
        expiration=selected.code,
        underlying=underlying,
    )
    return reciprocal_levels(levels) if invert else levels


def fetch_cme_live_oi(
    product_id: str,
    spot_ref: float | Decimal,
    step: float | Decimal,
    fetcher: JsonFetcher | None = None,
    invert: bool = False,
    now: datetime | None = None,
    symbol: str | None = None,
) -> CmeLevels:
    try:
        return _fetch_cme_live_oi(product_id, spot_ref, step, fetcher=fetcher, invert=invert, now=now)
    except Exception as exc:
        if symbol is None:
            symbol = next((name for name, cfg in PRODUCTS.items() if cfg["cme_id"] == str(product_id)), None)
        if symbol is None or not is_http_403(exc):
            raise
        return fetch_yahoo_etf_oi(symbol, spot_ref, fetcher=fetcher, now=now)


def format_price(value: Decimal | None, cfg: dict[str, Any]) -> str:
    if value is None:
        return ""
    digits = int(cfg.get("digits", 5))
    quantum = Decimal(1).scaleb(-digits)
    return format(value.quantize(quantum, rounding=ROUND_HALF_UP), f".{digits}f")


def oi_bias(call_oi: int, put_oi: int) -> str:
    if call_oi == 0 and put_oi == 0:
        return "NO_DATA"
    if Decimal(call_oi) > Decimal(put_oi) * Decimal("1.15"):
        return "CALL_OI_GT_PUT"
    if Decimal(put_oi) > Decimal(call_oi) * Decimal("1.15"):
        return "PUT_OI_GT_CALL"
    return "OI_BALANCED"


def write_rows(rows: list[list[Any]], output_file: str | Path) -> None:
    path = Path(output_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False
        ) as handle:
            temporary_name = handle.name
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(CSV_FIELDS)
            writer.writerows(rows)
        os.replace(temporary_name, path)
    finally:
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)


def update_all(
    output_file: str | Path | None = None,
    fetcher: JsonFetcher | None = None,
    allow_stale: bool = False,
    now: datetime | None = None,
) -> list[list[Any]]:
    now = now or datetime.now(timezone.utc)
    now_str = now.strftime("%Y.%m.%d %H:%M:%S")
    rows: list[list[Any]] = []
    for symbol, cfg in PRODUCTS.items():
        try:
            spot = fetch_spot_quote(cfg, fetcher, allow_stale=allow_stale)
            if spot is None or (not spot.is_live and not allow_stale):
                raise CmeDataError("live spot price unavailable")
            levels = fetch_cme_live_oi(
                cfg["cme_id"], spot.price, cfg["step"], fetcher=fetcher, invert=cfg["invert"], now=now, symbol=symbol
            )
            source = f"{levels.source}@{levels.expiration}"
            rows.append(
                [
                    now_str,
                    symbol,
                    cfg["cme_code"],
                    format_price(levels.call_wall, cfg),
                    format_price(levels.put_wall, cfg),
                    format_price(levels.max_pain, cfg),
                    levels.call_oi,
                    levels.put_oi,
                    oi_bias(levels.call_oi, levels.put_oi),
                    source,
                ]
            )
        except Exception as exc:
            print(f"  [!] {symbol}: {type(exc).__name__}: {exc}; NO_DATA")
            rows.append([now_str, symbol, cfg["cme_code"], "", "", "", 0, 0, "NO_DATA", "ERROR"])
    write_rows(rows, output_file or OUT_FILE)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch CME option levels without placing orders")
    parser.add_argument("--once", action="store_true", help="run one update and exit")
    parser.add_argument("--interval", type=int, default=1800, help="seconds between updates")
    parser.add_argument("--output", type=Path, default=OUT_FILE, help="CSV output path")
    parser.add_argument("--allow-stale-fallback", action="store_true", help="allow explicitly marked daily/stale spot data")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("--interval must be positive")
    print("CME options fetcher started; no orders are placed.")
    while True:
        try:
            update_all(args.output, allow_stale=args.allow_stale_fallback)
        except Exception as exc:
            print(f"update failed: {type(exc).__name__}: {exc}")
        if args.once:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
