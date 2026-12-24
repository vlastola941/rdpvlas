import csv
import ctypes
import os
import threading
import time
import winsound
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd
import requests

# ==========================================
# 1. НАСТРОЙКИ СТРАТЕГИИ И ФИЛЬТРОВ
# ==========================================
PROXIES = None

EMA_PERIOD = 20          # Быстрая EMA на M15
H1_EMA_PERIOD = 50       # Фильтр старшего тренда на H1
ADX_PERIOD = 14
ATR_PERIOD = 14

MIN_ADX = 18.0           # Минимальная сила тренда
MAX_CORR_DXY = -0.25     # Порог обратной корреляции
ATR_SL_MULT = 1.8
TARGET_RR = 1.5
BE_TRIGGER_R = 1.1

# Настройка торговой сессии (UTC)
START_HOUR_UTC = 7     # 17:00 по Комсомольску-на-Амуре (открытие Лондона)
END_HOUR_UTC = 18      # 04:00 по Комсомольску-на-Амуре

DESKTOP_DIR = os.path.join(os.path.expanduser("~"), "Desktop")
LOG_FILE = os.path.join(DESKTOP_DIR, "trades_log.csv")
ALERT_FILE = os.path.join(DESKTOP_DIR, "signal_alert.txt")

# Безопасная сборка адресов API
DOT = "."
SLASH = "/"
COLON = ":"
BINANCE_SPOT_KLINES = "https" + COLON + SLASH + SLASH + "api" + DOT + "binance" + DOT + "com" + SLASH + "api" + SLASH + "v3" + SLASH + "klines"
BINANCE_TICKER_PRICE = "https" + COLON + SLASH + SLASH + "api" + DOT + "binance" + DOT + "com" + SLASH + "api" + SLASH + "v3" + SLASH + "ticker" + SLASH + "price"
OKX_CANDLES_URL = "https" + COLON + SLASH + SLASH + "www" + DOT + "okx" + DOT + "com" + SLASH + "api" + SLASH + "v5" + SLASH + "market" + SLASH + "candles"
FRANKFURTER_URL = "https" + COLON + SLASH + SLASH + "api" + DOT + "frankfurter" + DOT + "app" + SLASH
ER_API_URL = "https" + COLON + SLASH + SLASH + "open" + DOT + "er-api" + DOT + "com" + SLASH + "v6" + SLASH + "latest" + SLASH + "USD"

# ==========================================
# 2. ФУНКЦИИ ОПОВЕЩЕНИЯ НА РАБОЧИЙ СТОЛ И ЛОГИРОВАНИЯ
# ==========================================
def show_popup_window(title: str, text: str):
    ctypes.windll.user32.MessageBoxW(0, text, title, 0x40 | 0x40000)

def desktop_alert(title: str, text: str):
    try:
        with open(ALERT_FILE, "w", encoding="utf-8") as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {title}\n{text}\n")
        threading.Thread(target=show_popup_window, args=(title, text), daemon=True).start()
        for _ in range(3):
            winsound.Beep(1000, 250)
            time.sleep(0.1)
    except Exception:
        pass

def log_trade_to_csv(action: str, side: str, price: float, sl: float, tp: float, reason: str, pnl_r: float = 0.0):
    file_exists = os.path.isfile(LOG_FILE)
    with open(LOG_FILE, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        if not file_exists:
            writer.writerow(["Time_UTC", "Action", "Side", "Price", "SL", "TP", "Reason", "Result_R"])
        writer.writerow([
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            action, side, round(price, 2), round(sl, 2), round(tp, 2), reason, round(pnl_r, 2)
        ])

# ==========================================
# 3. ПОЛУЧЕНИЕ ЖИВЫХ КОТИРОВОК И ИСТОРИИ (С АВТОПОВТОРАМИ)
# ==========================================
def calc_dxy_formula(eur_usd, usd_jpy, gbp_usd, usd_cad, usd_chf):
    return (
        53.8542
        * (eur_usd ** -0.576)
        * (usd_jpy ** 0.136)
        * (gbp_usd ** -0.119)
        * (usd_cad ** 0.091)
        * (usd_chf ** 0.036)
    )

def get_live_gold_price() -> float | None:
    for _ in range(2):
        try:
            resp = requests.get(BINANCE_TICKER_PRICE, params={"symbol": "PAXGUSDT"}, proxies=PROXIES, timeout=15)
            return float(resp.json()["price"])
        except Exception:
            time.sleep(1)
    return None

def get_live_dxy() -> float | None:
    try:
        eur_resp = requests.get(BINANCE_TICKER_PRICE, params={"symbol": "EURUSDT"}, proxies=PROXIES, timeout=15)
        eur_usd = float(eur_resp.json()["price"])

        fx_resp = requests.get(ER_API_URL, timeout=15)
        rates = fx_resp.json().get("rates", {})
        gbp_usd = 1.0 / float(rates["GBP"])
        usd_jpy = float(rates["JPY"])
        usd_cad = float(rates["CAD"])
        usd_chf = float(rates["CHF"])

        return round(float(calc_dxy_formula(eur_usd, usd_jpy, gbp_usd, usd_cad, usd_chf)), 4)
    except Exception:
        return None

def get_gold_history(interval: str = "15m", limit: int = 100) -> pd.DataFrame:
    last_err = None
    for attempt in range(3):
        try:
            resp = requests.get(
                BINANCE_SPOT_KLINES,
                params={"symbol": "PAXGUSDT", "interval": interval, "limit": limit},
                proxies=PROXIES,
                timeout=20,
            )
            resp.raise_for_status()
            cols = ["open_time", "open", "high", "low", "close", "volume", "ct", "qv", "tr", "tbb", "tbq", "ig"]
            df = pd.DataFrame(resp.json(), columns=cols)
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = df[col].astype(float)
            df["time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
            return df.set_index("time")
        except Exception as e:
            last_err = e
            time.sleep(2)
    raise RuntimeError(f"Не удалось загрузить свечи золота после 3 попыток: {last_err}")

def get_silver_history(limit: int = 100) -> pd.DataFrame | None:
    for _ in range(2):
        try:
            resp = requests.get(
                OKX_CANDLES_URL,
                params={"instId": "XAG-USDT-SWAP", "bar": "15m", "limit": str(limit)},
                proxies=PROXIES,
                timeout=15,
            )
            raw = resp.json().get("data", [])
            if not raw:
                return None
            raw.reverse()
            cols = ["ts", "open", "high", "low", "close", "vol", "volCcy", "volCcyQuote", "confirm"]
            df = pd.DataFrame(raw, columns=cols)
            for col in ["open", "high", "low", "close"]:
                df[col] = df[col].astype(float)
            df["time"] = pd.to_datetime(df["ts"].astype(int), unit="ms", utc=True)
            return df.set_index("time")
        except Exception:
            time.sleep(1)
    return None

def calc_ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()

def calc_atr(df: pd.DataFrame, period: int) -> pd.Series:
    tr = pd.concat([
        df["high"] - df["low"],
        np.abs(df["high"] - df["close"].shift()),
        np.abs(df["low"] - df["close"].shift())
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()

def calc_adx(df: pd.DataFrame, period: int) -> pd.Series:
    up_move = df["high"].diff()
    down_move = -df["low"].diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    atr = calc_atr(df, period)
    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr
    dx = (np.abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    return dx.ewm(alpha=1 / period, adjust=False).mean()

# ==========================================
# 4. ПРОГРЕВ ИСТОРИИ DXY ПРИ ЗАПУСКЕ
# ==========================================
def warmup_dxy_history() -> list[float]:
    print("[Warmup] Загрузка истории DXY для расчета EMA 20...")
    history = []
    try:
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
        url = f"{FRANKFURTER_URL}{start_date}..?from=USD&to=EUR,JPY,GBP,CAD,CHF"
        resp = requests.get(url, timeout=15)
        rates = resp.json().get("rates", {})
        for day_str in sorted(rates.keys()):
            r = rates[day_str]
            dxy_val = calc_dxy_formula(1.0 / r["EUR"], r["JPY"], 1.0 / r["GBP"], r["CAD"], r["CHF"])
            history.append(round(float(dxy_val), 4))
    except Exception as e:
        print(f"[Warmup] Ошибка загрузки истории: {e}")

    live_dxy = get_live_dxy()
    if live_dxy is not None:
        history.append(live_dxy)
    print(f"[Warmup] Готово! Актуальный DXY: {history[-1]:.3f}")
    return history

# ==========================================
# 5. ОСНОВНОЙ ТОРГОВЫЙ ЦИКЛ (XAU + XAG + DXY)
# ==========================================
def run_bot():
    dxy_history = warmup_dxy_history()
    active_position = None
    last_candle_minute = None

    xau_start = get_live_gold_price()
    silver_init = get_silver_history(5)
    xag_start_str = f"{silver_init['close'].iloc[-1]:.3f}" if silver_init is not None else "подключено"

    print(f"\n>>> БОТ СТАБИЛЬНО ЗАПУЩЕН (ПОЛНАЯ ТРОЙКА: XAU + XAG + DXY)! <<<")
    print(f"Золото (PAXGUSDT): {xau_start:.2f} | Серебро (OKX): {xag_start_str} | DXY: {dxy_history[-1]:.3f}")
    print(f"Уведомления и логи сохраняются на Рабочий стол: {DESKTOP_DIR}\n")

    while True:
        now = datetime.now(timezone.utc)
        xau_val = get_live_gold_price()

        # 1. Контроль открытой позиции каждые 5 секунд (SL / TP / Безубыток)
        if active_position is not None and xau_val is not None:
            side = active_position["side"]
            risk = abs(active_position["entry"] - active_position["init_sl"])

            if side == "LONG":
                if not active_position["be_moved"] and xau_val >= active_position["be"]:
                    active_position["sl"] = active_position["entry"]
                    active_position["be_moved"] = True
                    print(f"\n[BE] Цена {xau_val:.2f}. SL переведен в безубыток ({active_position['entry']:.2f})!")
                    desktop_alert("БЕЗУБЫТОК (LONG)", f"SL переведен на {active_position['entry']:.2f}")

                if xau_val <= active_position["sl"]:
                    pnl_r = (xau_val - active_position["entry"]) / risk if risk else 0
                    print(f"\n<<< ВЫХОД ИЗ LONG ПО SL/BE @ {xau_val:.2f} (Итог: {pnl_r:+.2f}R) >>>")
                    log_trade_to_csv("EXIT", "LONG", xau_val, active_position["sl"], active_position["tp"], "SL/BE", pnl_r)
                    desktop_alert("ВЫХОД ИЗ LONG (SL/BE)", f"Цена: {xau_val:.2f}\nИтог: {pnl_r:+.2f}R")
                    active_position = None

                elif xau_val >= active_position["tp"]:
                    print(f"\n<<< ВЫХОД ИЗ LONG ПО TAKE PROFIT @ {xau_val:.2f} (Итог: +{TARGET_RR:.2f}R) >>>")
                    log_trade_to_csv("EXIT", "LONG", xau_val, active_position["sl"], active_position["tp"], "Take Profit", TARGET_RR)
                    desktop_alert("ВЫХОД ИЗ LONG (TAKE PROFIT)", f"Цена: {xau_val:.2f}\nИтог: +{TARGET_RR:.2f}R")
                    active_position = None

            elif side == "SHORT":
                if not active_position["be_moved"] and xau_val <= active_position["be"]:
                    active_position["sl"] = active_position["entry"]
                    active_position["be_moved"] = True
                    print(f"\n[BE] Цена {xau_val:.2f}. SL переведен в безубыток ({active_position['entry']:.2f})!")
                    desktop_alert("БЕЗУБЫТОК (SHORT)", f"SL переведен на {active_position['entry']:.2f}")

                if xau_val >= active_position["sl"]:
                    pnl_r = (active_position["entry"] - xau_val) / risk if risk else 0
                    print(f"\n<<< ВЫХОД ИЗ SHORT ПО SL/BE @ {xau_val:.2f} (Итог: {pnl_r:+.2f}R) >>>")
                    log_trade_to_csv("EXIT", "SHORT", xau_val, active_position["sl"], active_position["tp"], "SL/BE", pnl_r)
                    desktop_alert("ВЫХОД ИЗ SHORT (SL/BE)", f"Цена: {xau_val:.2f}\nИтог: {pnl_r:+.2f}R")
                    active_position = None

                elif xau_val <= active_position["tp"]:
                    print(f"\n<<< ВЫХОД ИЗ SHORT ПО TAKE PROFIT @ {xau_val:.2f} (Итог: +{TARGET_RR:.2f}R) >>>")
                    log_trade_to_csv("EXIT", "SHORT", xau_val, active_position["sl"], active_position["tp"], "Take Profit", TARGET_RR)
                    desktop_alert("ВЫХОД ИЗ SHORT (TAKE PROFIT)", f"Цена: {xau_val:.2f}\nИтог: +{TARGET_RR:.2f}R")
                    active_position = None

        # 2. Анализ закрытой 15-минутной свечи
        current_quarter = (now.year, now.month, now.day, now.hour, now.minute // 15)
        if last_candle_minute != current_quarter and now.second >= 2:
            try:
                gold_df = get_gold_history("15m", 100)
                gold_h1 = get_gold_history("1h", 100)
                silver_df = get_silver_history(100)

                dxy_val = get_live_dxy() or dxy_history[-1]
                dxy_history.append(dxy_val)
                if len(dxy_history) > 150:
                    dxy_history.pop(0)

                # Фиксируем свечу как обработанную ТОЛЬКО после успешной загрузки всех данных
                last_candle_minute = current_quarter

                gold_df["EMA20"] = calc_ema(gold_df["close"], EMA_PERIOD)
                gold_df["ATR"] = calc_atr(gold_df, ATR_PERIOD)
                gold_df["ADX"] = calc_adx(gold_df, ADX_PERIOD)
                gold_h1["EMA50"] = calc_ema(gold_h1["close"], H1_EMA_PERIOD)

                g_prev, g_curr = gold_df.iloc[-3], gold_df.iloc[-2]
                h1_curr = gold_h1.iloc[-2]
                if xau_val is None:
                    xau_val = float(g_curr["close"])

                if silver_df is not None and len(silver_df) >= 25:
                    silver_df["EMA20"] = calc_ema(silver_df["close"], EMA_PERIOD)
                    s_curr = silver_df.iloc[-2]
                    silver_bull = s_curr["close"] > s_curr["EMA20"]
                    silver_bear = s_curr["close"] < s_curr["EMA20"]
                    xag_str = f" | XAG: {s_curr['close']:.3f} (EMA20: {s_curr['EMA20']:.3f})"
                else:
                    silver_bull = True
                    silver_bear = True
                    xag_str = " | XAG: недоступен"

                h1_bullish = h1_curr["close"] > h1_curr["EMA50"]
                h1_bearish = h1_curr["close"] < h1_curr["EMA50"]

                dxy_series = pd.Series(dxy_history)
                dxy_ema = dxy_series.ewm(span=EMA_PERIOD, adjust=False).mean().iloc[-1]
                dollar_weak = dxy_val < dxy_ema
                dollar_strong = dxy_val > dxy_ema

                corr_status = "OK"
                if len(dxy_history) >= 24:
                    g_tail = gold_df["close"].iloc[-25:-1].reset_index(drop=True)
                    d_tail = dxy_series.iloc[-24:].reset_index(drop=True)
                    corr_val = float(g_tail.corr(d_tail))
                    corr_status = f"{corr_val:.2f}"
                    if corr_val > MAX_CORR_DXY:
                        dollar_weak = True
                        dollar_strong = True
                        corr_status += " (пауза DXY)"

                h1_str = "UP" if h1_bullish else "DOWN"
                print(f"[{now.strftime('%H:%M:%S')} UTC] M15 | XAU: {g_curr['close']:.2f} (H1: {h1_str}, ADX: {g_curr['ADX']:.1f})"
                      f"{xag_str} | DXY: {dxy_val:.3f} (EMA20: {dxy_ema:.3f}, Corr: {corr_status})")

                if active_position is not None:
                    risk = abs(active_position["entry"] - active_position["init_sl"])
                    if active_position["side"] == "LONG" and (g_curr["close"] < g_curr["EMA20"]):
                        pnl_r = (xau_val - active_position["entry"]) / risk if risk else 0
                        print(f"<<< ДОСРОЧНЫЙ ВЫХОД ИЗ LONG (XAU < EMA20) @ {xau_val:.2f} (Итог: {pnl_r:+.2f}R) >>>")
                        log_trade_to_csv("EXIT", "LONG", xau_val, active_position["sl"], active_position["tp"], "Early Exit EMA20", pnl_r)
                        desktop_alert("ДОСРОЧНЫЙ ВЫХОД ИЗ LONG", f"Цена: {xau_val:.2f}\nИтог: {pnl_r:+.2f}R")
                        active_position = None
                    elif active_position["side"] == "SHORT" and (g_curr["close"] > g_curr["EMA20"]):
                        pnl_r = (active_position["entry"] - xau_val) / risk if risk else 0
                        print(f"<<< ДОСРОЧНЫЙ ВЫХОД ИЗ SHORT (XAU > EMA20) @ {xau_val:.2f} (Итог: {pnl_r:+.2f}R) >>>")
                        log_trade_to_csv("EXIT", "SHORT", xau_val, active_position["sl"], active_position["tp"], "Early Exit EMA20", pnl_r)
                        desktop_alert("ДОСРОЧНЫЙ ВЫХОД ИЗ SHORT", f"Цена: {xau_val:.2f}\nИтог: {pnl_r:+.2f}R")
                        active_position = None

                in_session = (now.weekday() < 5) and (START_HOUR_UTC <= now.hour < END_HOUR_UTC)
                if active_position is None and in_session:
                    long_cond = (
                        h1_bullish and
                        (g_curr["close"] > g_curr["EMA20"]) and
                        (g_prev["close"] <= g_prev["EMA20"] or g_curr["close"] > g_prev["high"]) and
                        (g_curr["ADX"] >= MIN_ADX) and
                        silver_bull and
                        dollar_weak
                    )
                    short_cond = (
                        h1_bearish and
                        (g_curr["close"] < g_curr["EMA20"]) and
                        (g_prev["close"] >= g_prev["EMA20"] or g_curr["close"] < g_prev["low"]) and
                        (g_curr["ADX"] >= MIN_ADX) and
                        silver_bear and
                        dollar_strong
                    )

                    sl_dist = g_curr["ATR"] * ATR_SL_MULT
                    if long_cond:
                        sl = xau_val - sl_dist
                        tp = xau_val + (sl_dist * TARGET_RR)
                        be = xau_val + (sl_dist * BE_TRIGGER_R)
                        active_position = {
                            "side": "LONG", "entry": xau_val, "init_sl": sl, "sl": sl, "tp": tp, "be": be, "be_moved": False
                        }
                        print(f">>> СИГНАЛ НА ВХОД: BUY (LONG) XAU @ {xau_val:.2f} | SL: {sl:.2f} | TP: {tp:.2f} | BE: {be:.2f} <<<")
                        log_trade_to_csv("ENTRY", "LONG", xau_val, sl, tp, f"ADX={g_curr['ADX']:.1f}")
                        desktop_alert("СИГНАЛ BUY (LONG) XAU", f"Вход: {xau_val:.2f}\nSL: {sl:.2f}\nTP: {tp:.2f}\nBE: {be:.2f}")

                    elif short_cond:
                        sl = xau_val + sl_dist
                        tp = xau_val - (sl_dist * TARGET_RR)
                        be = xau_val - (sl_dist * BE_TRIGGER_R)
                        active_position = {
                            "side": "SHORT", "entry": xau_val, "init_sl": sl, "sl": sl, "tp": tp, "be": be, "be_moved": False
                        }
                        print(f">>> СИГНАЛ НА ВХОД: SELL (SHORT) XAU @ {xau_val:.2f} | SL: {sl:.2f} | TP: {tp:.2f} | BE: {be:.2f} <<<")
                        log_trade_to_csv("ENTRY", "SHORT", xau_val, sl, tp, f"ADX={g_curr['ADX']:.1f}")
                        desktop_alert("СИГНАЛ SELL (SHORT) XAU", f"Вход: {xau_val:.2f}\nSL: {sl:.2f}\nTP: {tp:.2f}\nBE: {be:.2f}")

            except Exception as e:
                print(f"Временный сбой сети (повтор через 5 сек): {e}")

        time.sleep(5)

if __name__ == "__main__":
    try:
        run_bot()
    except KeyboardInterrupt:
        print("\nОстановка бота.")
