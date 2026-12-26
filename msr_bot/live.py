#!/usr/bin/env python3
# MSNR Bot v1.9.6 | kichgds methodology | Оптимизированная версия
# Зоны: кластеры + SNR (RBS/SBR) + OCL | Контекст: тренд/наклон, discount, flow
# Вход: limit (0.5/FVG) или market (QM/V/инверсия) | partial 1.5R → BE + ATR trail | 9 пар
import os, sys, time, json, logging, signal, csv, shutil
from datetime import datetime, timezone
import requests
from dotenv import load_dotenv
import ccxt
import pandas as pd
import numpy as np

from .config import DEFAULT_RISK_BY_PAIR, OOS_QUALIFIED_SYMBOLS, load_safety_settings
from .risk import calculate_position_size
from .strategy import adx_entry_mode

HOME = os.path.expanduser("~")
LOG_FILE = os.path.join(HOME, "bot_msnr.log")
STATE_FILE = os.path.join(HOME, "bot_msnr_state.json")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[logging.FileHandler(LOG_FILE)]
)
logger = logging.getLogger(__name__)
load_dotenv(os.path.join(HOME, ".env"))

POSITIONS_CACHE_TTL = 30

class MSNRBot:
    def _cleanup_cache(self):
        """Очистка кэша для предотвращения утечки памяти"""
        now = time.time()
        keys_to_remove = []
        for key, value in list(self.cache.items()):
            if now - value.get('ts', 0) > 7200:
                keys_to_remove.append(key)
        for key in keys_to_remove:
            self.cache.pop(key, None)
        if len(self.cache) > 500:
            sorted_keys = sorted(self.cache.keys(), key=lambda k: self.cache[k].get('ts', 0))
            for key in sorted_keys[:len(self.cache) - 500]:
                self.cache.pop(key, None)

    def __init__(self, exchange=None, binance_exchange=None, initialize=True):
        settings = load_safety_settings()
        sandbox_on = settings.use_sandbox
        self.use_sandbox = sandbox_on
        self.allow_live_trading = settings.allow_live_trading
        self.leverage = settings.leverage
        self.ex = exchange or ccxt.bingx({
            'apiKey': os.getenv("BINGX_API_KEY"),
            'secret': os.getenv("BINGX_SECRET_KEY"),
            'enableRateLimit': True,
            'options': {'defaultType': 'swap', 'adjustForTimeDifference': True},
            'timeout': 30000
        })
        self.ex_binance = binance_exchange or ccxt.binance({
            'enableRateLimit': True,
            'options': {'defaultType': 'future', 'adjustForTimeDifference': True},
            'timeout': 10000
        })
        if initialize:
            self.ex.set_sandbox_mode(sandbox_on)
            env_hedge = os.getenv("HEDGE_MODE")
            if env_hedge is not None:
                self.hedge_mode = env_hedge.lower() == "true"
            else:
                self._detect_mode()
                logger.info(f"HEDGE_MODE не задан в .env — определён автоматически: {self.hedge_mode}")
            self.sync_server_time()
        else:
            self.hedge_mode = False

        self.tg_token = os.getenv("TG_TOKEN", "")
        self.tg_chat = os.getenv("TG_CHAT_ID", "")

        self.symbols = list(OOS_QUALIFIED_SYMBOLS)
        self.clusters = {"BTC/USDT":"majors","ETH/USDT":"majors",
                         "SOL/USDT":"alts","BNB/USDT":"alts",
                         "LINK/USDT":"alts","ADA/USDT":"alts","DOGE/USDT":"memes",
                         "HYPE/USDT":"alts", "AVAX/USDT":"alts"}

        self.htf = "4h"
        self.ltf = "15m"

        self.pivot_k = 5
        self.cluster_tol = 0.0015
        self.min_touches = 2
        self.max_touches = 4
        self.zone_recency = 48
        self.zone_atr_mult = 0.30
        self.zone_min_width_pct = 0.0015
        self.zone_max_dist_pct = 0.02
        self.zone_invalidate_atr = 0.5

        self.use_snr_zones = True
        self.snr_max_age = 12

        self.use_ocl_zones = True
        self.ocl_tf = "1h"
        self.ocl_impulse_atr = 1.0
        self.ocl_recency = 48

        self.htf_ma_len = 200
        self.htf_fast_len = 50
        self.htf_buffer_pct = 0.002
        self.htf_slope_bars = 3
        self.use_chop_filter = True
        self.use_discount_filter = True

        self.discount_days = 7
        self.discount_tol = 0.015
        self.max_entry_drift_atr = 1.3  # Увеличено для снижения NO_LATE

        self.use_flow_filter = True
        self.flow_min_zones = 1
        self.flow_recency = 12

        self.qm_k = 3
        self.qm_sweep_lookback = 4
        self.vshape_kick_atr = 0.4
        self.vshape_recover = 0.6
        self.vshape_max_candles = 3
        self.inv_lookback = 6

        self.confirm_body_atr = 0.25
        self.pin_wick_ratio = 0.50
        self.pin_max_body_pct = 0.35
        self.volume_mult = 1.15

        self.entry_mode = 'limit'
        self.limit_ttl_min = 240
        self.sl_zone_buffer_atr = 0.75
        self.min_room_r = 2.0
        self.fallback_rr = 3.0
        self.use_structural_target = True

        self.use_partial_tp = True
        self.partial_r = 1.5
        self.partial_pct = 0.5
        self.be_trigger_r = 2.0
        self.be_offset_pct = 0.0007
        self.atr_trail_period = 14
        self.atr_trail_mult = 1.0

        self.risk_pct = 0.25
        self.risk_by_pair = {symbol: DEFAULT_RISK_BY_PAIR[symbol] for symbol in self.symbols}
        self.max_notional_usdt = 100000
        self.max_positions = 2
        self.max_daily_loss_pct = 3.0
        self.cooldown_min = 30
        self.scan_interval = 60
        self.trade_weekends = True  # ФИЛЬТР ВЫХОДНЫХ: False = не открывать новые сделки в Сб/Вс
        self.max_per_cluster = 1
        self.sl_streak_max = 3
        self.sl_streak = 0
        self._streak_logged = None

        self.journal_file = os.path.join(HOME, "bot_msnr_trades.csv")
        self.tg_spool_file = os.path.join(HOME, "bot_msnr_tg_spool.txt")
        self.tg_fail_count = 0

        self.current_utc_day = None
        self.daily_start_balance = None
        self.traded_zones_today = set()
        self.last_signal_times = {}
        self.open_trades = {}
        self.checked_trades = {}
        self.pending = {}
        self.htf_cache = {}
        self.cache = {}
        self._positions_cache = {'ts': 0, 'data': [], 'ok': True}
        self._last_regime = {}
        self._owned_orders = {}
        self.recent_order_ttl = 24 * 60 * 60

        self.reject_stats = {"NO_ZONE":0, "NO_STRUCT":0, "NO_CHOP":0, "NO_TREND":0, "NO_DISCOUNT":0, "NO_FUNDING":0,
                             "NO_FLOW":0, "NO_PROX":0, "NO_TOUCH":0, "ZONE_USED":0,
                             "NO_CONFIRM":0, "LOW_VOLUME":0, "NO_STOP":0, "NO_ROOM":0,
                             "NO_LATE":0, "CLUSTER":0, "SL_DETECTED":0, "BE_MOVE":0,
                             "PARTIAL":0, "SIGNAL":0, "SIGNAL_BLOCKED":0, "LIMIT_PLACED":0, "LIMIT_FILLED":0,
                             "LIMIT_EXPIRED":0, "EMERGENCY_CLOSE":0,
                             "CONF_QM":0, "CONF_V":0, "CONF_INV":0, "CONF_CANDLE":0}

        self.last_heartbeat = datetime.now()

        if not initialize:
            return
        self._load_state()
        self._set_leverage_once()
        self._cleanup_orphans()
        self._sync_manual_stops()

        self._pid_file = STATE_FILE + '.pid'
        if os.path.exists(self._pid_file):
            try:
                opid = int(open(self._pid_file).read().strip())
                if opid != os.getpid():
                    try:
                        os.kill(opid, 0)
                        logger.error('DUP PID %d - exit' % opid)
                        sys.exit(1)
                    except OSError:
                        pass
            except Exception as e:
                logger.warning('PID check: %r' % e)
        try:
            open(self._pid_file, 'w').write(str(os.getpid()))
        except Exception as e:
            logger.warning('PID write: %r' % e)

        signal.signal(signal.SIGTERM, self._graceful_shutdown)
        signal.signal(signal.SIGINT, self._graceful_shutdown)

        bal = self.get_balance()
        if bal is None:
            logger.error("Баланс недоступен при старте (API error) — продолжаю, проверки защищены")
            bal = 0.0
        logger.info(f"MSNR Bot v1.9.6 | sandbox={sandbox_on} | hedge={self.hedge_mode} | pairs={len(self.symbols)} | Баланс: {bal} USDT")
        self.send_tg(f"MSNR v1.9.6 | 10 пар | discount=7d | drift=1.3 ATR\nБаланс: {bal} USDT")

    def sync_server_time(self):
        # ccxt (adjustForTimeDifference) сам подставляет корректировку в каждый запрос.
        # Здесь: форсируем пересчёт смещения (лечит дрейф часов устройства).
        try:
            self.ex.load_time_difference()
            self._time_offset = self.ex.options.get('timeDifference', 0)
            logger.info(f"Время синхронизировано: смещение {self._time_offset} мс")
        except Exception as e:
            logger.warning(f"sync_server_time: {repr(e)}")

    def _detect_mode(self):
        try:
            pos = self.ex.fetch_positions()
            self.hedge_mode = any(p.get('positionSide') in ['LONG','SHORT'] and float(p.get('contracts',0))>0.0001 for p in pos)
        except Exception as e:
            self.hedge_mode = False
            logger.warning(f"_detect_mode: {repr(e)} -> hedge_mode=False")

    def _set_leverage_once(self):
        for sym in self.symbols:
            sides = ('LONG', 'SHORT') if self.hedge_mode else ('BOTH',)
            for side in sides:
                try:
                    self.ex.set_leverage(self.leverage, self._norm(sym), params={'side': side})
                except Exception as e:
                    logger.warning(f"set_leverage {sym} {side}: {repr(e)}")

    def send_tg(self, msg):
        if not self.tg_token or not self.tg_chat: return
        self._tg_spool_append(msg)
        self._tg_flush()

    def _tg_spool_append(self, msg):
        try:
            with open(self.tg_spool_file, 'a') as f:
                f.write(json.dumps({'ts': time.time(), 'msg': msg}) + '\n')
        except Exception as e:
            logger.warning(f"TG spool write: {repr(e)}")

    def _tg_flush(self):
        if not os.path.exists(self.tg_spool_file): return
        try:
            with open(self.tg_spool_file) as f:
                lines = [l for l in f.read().splitlines() if l.strip()]
        except Exception as e:
            logger.warning(f"TG spool read: {repr(e)}")
            return
        if not lines: return
        proxy = (os.getenv("TG_PROXY") or "").strip()
        proxies = {'http': proxy, 'https': proxy} if proxy else None
        remaining = []
        delivered = 0
        for line in lines:
            try:
                item = json.loads(line)
            except Exception:
                continue  # битая строка - выбрасываем
            ok = False
            for attempt in range(2):
                try:
                    requests.post(f"https://api.telegram.org/bot{self.tg_token}/sendMessage",
                                  data={'chat_id': self.tg_chat, 'text': item['msg'], 'parse_mode': 'HTML'},
                                  timeout=10, proxies=proxies)
                    ok = True
                    break
                except requests.exceptions.RequestException:
                    if attempt == 0: time.sleep(2)
            if ok:
                delivered += 1
            else:
                remaining.append(line)
        try:
            with open(self.tg_spool_file, 'w') as f:
                if remaining:
                    f.write('\n'.join(remaining) + '\n')
        except Exception as e:
            logger.warning(f"TG spool rewrite: {repr(e)}")
        if remaining:
            self.tg_fail_count += 1
            if self.tg_fail_count == 1 or self.tg_fail_count % 20 == 0:
                logger.warning(f"TG: {len(remaining)} сообщений в очереди (доставка невозможна - VPN/proxy выкл?)")
        elif delivered:
            logger.info(f"TG: доставлено {delivered} сообщений из очереди")
            self.tg_fail_count = 0

    def _norm(self, sym):
        return sym if sym.endswith(':USDT') else sym + ':USDT'

    def _base(self, sym):
        return self._norm(sym).split(':')[0]

    def _register_order(self, order_id, sym, active=True):
        if order_id is None:
            return
        self._owned_orders[str(order_id)] = {
            'symbol': self._norm(sym),
            'ts': time.time(),
            'active': bool(active),
        }

    def _tracked_symbol(self, sym):
        base = self._base(sym)
        return base in self.open_trades or base in self.pending

    def _pending_fill_confirmed(self, sym, pending):
        order_id = pending.get('order_id')
        if order_id is None:
            return False
        try:
            order = self.ex.fetch_order(str(order_id), self._norm(sym))
        except Exception:
            return False
        status = str(order.get('status') or '').lower()
        return float(order.get('filled') or 0) > 0 and status not in {'rejected', 'expired'}

    def _owned_order_ids(self, sym, include_recent=True):
        base = self._base(sym)
        ids = set()
        for key, trade in self.open_trades.items():
            if self._base(key) != base:
                continue
            for field in ('sl_order_id', 'order_id', 'partial_sl_id'):
                if trade.get(field) is not None:
                    ids.add(str(trade[field]))
            for field in ('order_ids', 'bracket_order_ids'):
                ids.update(str(value) for value in (trade.get(field) or []))
        for key, pending in self.pending.items():
            if self._base(key) != base:
                continue
            for field in ('order_id', 'partial_sl_id'):
                if pending.get(field) is not None:
                    ids.add(str(pending[field]))
        now = time.time()
        ttl = getattr(self, 'recent_order_ttl', 24 * 60 * 60)
        for order_id, meta in getattr(self, '_owned_orders', {}).items():
            if not isinstance(meta, dict) or not meta.get('symbol') or self._base(meta['symbol']) != base:
                continue
            if meta.get('active') or (include_recent and now - float(meta.get('ts', 0)) <= ttl):
                ids.add(str(order_id))
        return ids

    def _is_protective_order(self, order):
        kind = str(order.get('type') or '').upper()
        info_kind = str((order.get('info') or {}).get('orderType') or '').upper()
        return kind in {'STOP', 'STOP_MARKET', 'TAKE_PROFIT', 'TAKE_PROFIT_MARKET'} or info_kind.startswith(('STOP', 'TAKE_PROFIT'))

    def get_balance(self):
        try:
            bal = self.ex.fetch_balance()
            currencies = ('VST',) if getattr(self, 'use_sandbox', True) else ('USDT',)
            for currency in currencies:
                if currency in bal['total']:
                    return round(float(bal['total'][currency]), 2)
            return 0.0
        except Exception as e:
            logger.error(f"get_balance FAILED: {repr(e)}")
            return None

    def _positions_all(self, force=False):
        now = time.time()
        if not force and now - self._positions_cache['ts'] < POSITIONS_CACHE_TTL and self._positions_cache.get('ok', True):
            return self._positions_cache['data']
        try:
            data = self.ex.fetch_positions()
            self._positions_cache = {'ts': now, 'data': data, 'ok': True}
            return data
        except Exception as e:
            logger.error(f"fetch_positions FAILED: {repr(e)}")
            self._positions_cache['ok'] = False
            return self._positions_cache['data']

    def _positions_for(self, sym, force=False):
        norm = self._norm(sym)
        return [p for p in self._positions_all(force) if p.get('symbol') == norm]

    def _cancel_orphan_orders(self, sym, include_protective=True, skip_pending=False):
        owned_ids = self._owned_order_ids(sym)
        if not owned_ids:
            return
        pending_ids = set()
        if skip_pending:
            for key, pending in self.pending.items():
                if self._base(key) == self._base(sym):
                    pending_ids.update(str(pending.get(field)) for field in ('order_id', 'partial_sl_id') if pending.get(field) is not None)
        try:
            open_orders = self.ex.fetch_open_orders(self._norm(sym)) or []
        except Exception as e:
            logger.warning(f"orphan fetch {sym}: {repr(e)}")
            return
        cancelled = 0
        for order in open_orders:
            order_id = str(order.get('id'))
            if order_id not in owned_ids:
                continue
            if skip_pending and order_id in pending_ids:
                continue
            if not include_protective and self._is_protective_order(order):
                continue
            try:
                self.ex.cancel_order(order_id, self._norm(sym))
                self._register_order(order_id, sym, active=False)
                cancelled += 1
            except Exception as e:
                logger.warning(f"orphan cancel {sym} {order_id}: {repr(e)}")
        if cancelled:
            logger.info(f"Orphan orders cancelled {sym}: {cancelled}")

    def _manage_time_stop(self):
        max_hold_hours = 24
        for sym, t in list(self.open_trades.items()):
            hold_h = (time.time() - float(t.get('opened_at', 0))) / 3600
            if hold_h < max_hold_hours: continue
            try:
                mark = float(self.ex.fetch_ticker(self._norm(sym))['last'])
            except Exception:
                continue
            entry = float(t['entry']); is_buy = t['side'] == 'BUY'
            unreal_r = ((mark - entry) if is_buy else (entry - mark)) / float(t.get('risk0') or 1e-9)
            if unreal_r < 0:
                logger.warning(f"⏱ TIME-STOP {sym}: {hold_h:.0f}h, {unreal_r:.2f}R — закрытие")
                self.send_tg(f"⏱ {sym}: time-stop {hold_h:.0f}ч ({unreal_r:.2f}R)")
                cs = 'sell' if is_buy else 'buy'
                params = {'reduceOnly': True}
                if self.hedge_mode:
                    params['positionSide'] = "LONG" if is_buy else "SHORT"
                actual = self._get_actual_position_size(sym)
                if actual > 0:
                    try:
                        self.ex.create_order(self._norm(sym), 'market', cs, actual, params=params)
                        self._positions_cache['ts'] = 0
                    except Exception as e:
                        logger.error(f"time-stop close {sym}: {e}")

    def check_daily_loss(self):
        if self.daily_start_balance is None:
            self.daily_start_balance = self.get_balance()
            if self.daily_start_balance is None:
                logger.warning("check_daily_loss: базовый баланс недоступен (API) — пропуск проверки")
                return False
            self._save_state()
        cur = self.get_balance()
        if cur is None:
            logger.warning("check_daily_loss: баланс недоступен (API) — пропуск проверки")
            return False
        if self.daily_start_balance <= 0: return False
        return (self.daily_start_balance - cur)/self.daily_start_balance*100 >= self.max_daily_loss_pct

    def _journal(self, event, **kw):
        row = {'ts': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M'),
               'event': event, 'symbol': kw.get('symbol',''), 'side': kw.get('side',''),
               'strategy': kw.get('strategy',''), 'zone': kw.get('zkey',''),
               'entry': kw.get('entry',''), 'sl': kw.get('sl',''), 'tp': kw.get('tp',''),
               'size': kw.get('size',''), 'risk_usdt': kw.get('risk_usdt',''),
               'closed': kw.get('closed',''), 'result_r': kw.get('result_r',''),
               'adx': kw.get('adx',''), 'adx_src': kw.get('adx_src',''), 'mode': kw.get('mode','')}
        exists = os.path.exists(self.journal_file)
        try:
            with open(self.journal_file, 'a', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(row.keys()))
                if not exists: w.writeheader()
                w.writerow(row)
        except Exception as e:
            logger.warning(f"Journal: {e}")

    def _load_state(self):
        try:
            with open(STATE_FILE) as f:
                d = json.load(f)
            self.daily_start_balance = d.get('daily_start_balance')
            loaded = d.get('reject_stats', {})
            for k, v in loaded.items():
                self.reject_stats[k] = v
            self.sl_streak = d.get('sl_streak', 0)
            self._last_regime = d.get('last_regime', {})
            self._owned_orders = d.get('owned_orders', {})
            self.open_trades = d.get('open_trades', {})
            self.pending = d.get('pending', {})
            saved_day = d.get('current_utc_day')
            today = datetime.now(timezone.utc).date().isoformat()
            if saved_day == today:
                self.current_utc_day = datetime.now(timezone.utc).date()
                self.traded_zones_today = set(d.get('traded_zones_today', []))
                logger.info(f"State восстановлен: zones={len(self.traded_zones_today)} pending={list(self.pending)} streak={self.sl_streak}")
        except FileNotFoundError:
            pass
        except Exception as e:
            logger.warning(f"State load: {e}")

    def _save_state(self):
        try:
            tmp = STATE_FILE + ".tmp"
            with open(tmp, 'w') as f:
                json.dump({
                    'daily_start_balance': self.daily_start_balance,
                    'reject_stats': self.reject_stats,
                    'current_utc_day': self.current_utc_day.isoformat() if self.current_utc_day else None,
                    'traded_zones_today': list(self.traded_zones_today),
                    'open_trades': self.open_trades,
                    'pending': self.pending,
                    'sl_streak': self.sl_streak,
                    'last_regime': self._last_regime,
                    'owned_orders': self._owned_orders,
                }, f)
            if os.path.exists(STATE_FILE):
                shutil.copy(STATE_FILE, STATE_FILE + '.bak')
            os.replace(tmp, STATE_FILE)
        except Exception as e:
            logger.error(f"State save CRITICAL: {e}")

    def _sync_manual_stops(self):
        """Синхронизация ручных стопов. risk0 НЕ трогаем."""
        for sym, t in list(self.open_trades.items()):
            try:
                orders = self.ex.fetch_open_orders(self._norm(sym))
                owned_ids = self._owned_order_ids(sym)
                stops = [
                    o for o in orders
                    if str(o.get('id')) in owned_ids
                    and (
                        o.get('type') in ('STOP_MARKET', 'stop')
                        or ((o.get('info') or {}).get('orderType') or '').upper().startswith('STOP')
                    )
                ]
                if not stops:
                    actual_pos = self._get_actual_position_size(sym)
                    if actual_pos > 0:
                        entry = float(t['entry'])
                        risk0 = float(t.get('risk0') or abs(entry - float(t['sl'])))
                        emg_sl = entry + risk0 if t['side'] == 'SELL' else entry - risk0
                        try:
                            new_id = self._place_stop_only(sym, t['side'], actual_pos, emg_sl)
                            t['sl_order_id'] = new_id
                            t['sl'] = emg_sl
                            logger.critical(f"🚨 SYNC {sym}: позиция без стопа! Аварийный стоп {emg_sl} x{actual_pos} (ID {new_id})")
                            self.send_tg(f"🚨 {sym}: позиция была без стопа — поставлен аварийный {emg_sl}")
                            self._save_state()
                        except Exception as e2:
                            logger.critical(f"🚨 SYNC {sym}: аварийный стоп НЕ поставлен: {e2} — ЗАКРОЙ ВРУЧНУЮ")
                            self.send_tg(f"🔥 {sym}: нет стопа и не ставится! Закрой вручную!")
                    else:
                        logger.info(f"Sync {sym}: ни позиции, ни стопа — фантомная запись, пропускаю")
                    continue
                if len(stops) > 1:
                    logger.warning(f"⚠️ Sync {sym}: найдено {len(stops)} стоп-ордеров — беру первый")
                for o in stops:
                    sp = o.get('stopPrice') or (o.get('info') or {}).get('stopPrice')
                    if sp is None: continue
                    sp = float(sp)
                    t['sl_order_id'] = o['id']
                    if abs(sp - float(t.get('sl', 0))) > 1e-9:
                        old_sl = float(t['sl'])
                        t['sl'] = sp
                        entry = float(t['entry'])
                        if (t['side'] == 'SELL' and sp >= entry) or (t['side'] == 'BUY' and sp <= entry):
                            t['be_done'] = True
                        logger.warning(f"🔄 Стоп {sym}: {old_sl} -> {sp} (ID {o['id']}) be_done={t.get('be_done')}")
                        self._save_state()
                    break
            except Exception as e:
                logger.warning(f"Sync stop {sym}: {repr(e)}")

    def _cleanup_orphans(self):
        symbols = set(self.symbols) | set(self.open_trades) | set(self.pending)
        for meta in getattr(self, '_owned_orders', {}).values():
            if isinstance(meta, dict) and meta.get('symbol'):
                symbols.add(self._base(meta['symbol']))
        for sym in symbols:
            self._cancel_orphan_orders(sym, include_protective=False, skip_pending=True)

    def _graceful_shutdown(self, *args):
        logger.warning("Shutdown: отмена лимиток и сохранение state (позиции НЕ трогаю — SL/TP на бирже)")
        for sym in list(self.pending.keys()):
            self._cancel_pending(sym, 'shutdown')
        try:
            for p in self._positions_all(force=True):
                sym_raw = str(p.get('symbol', ''))
                contracts = float(p.get('contracts', 0))
                if contracts <= 0.0001: continue
                base = sym_raw.replace(':USDT', '')
                if base in self.open_trades: continue
                if base in self.symbols:
                    logger.warning(f"⚠️ Позиция {sym_raw} существует вне учёта бота — проверь вручную")
                    self.send_tg(f"⚠️ Shutdown: на счете есть {sym_raw} вне учёта бота — SL/TP на бирже, проверь.")
        except Exception as e:
            logger.warning(f"Shutdown positions check: {repr(e)}")
        try:
            pf = getattr(self, '_pid_file', '')
            if pf and os.path.exists(pf):
                os.remove(pf)
        except Exception:
            pass
        self._save_state()
        sys.exit(0)

    def get_data(self, sym, interval, limit=220):
        key = f"{sym}_{interval}_{limit}"
        now = time.time()
        if key in self.cache and now - self.cache[key].get('ts',0) < 60:
            return self.cache[key]['data']
        last_err = None
        for attempt in range(5):
            try:
                ohlcv = self.ex.fetch_ohlcv(self._norm(sym), interval, limit=limit)
                if not ohlcv: raise Exception("empty")
                df = pd.DataFrame(ohlcv, columns=['ts','open','high','low','close','volume'])
                df['ts'] = pd.to_datetime(df['ts'], unit='ms', utc=True)
                df = df.set_index('ts')
                self.cache[key] = {'data':df, 'ts':now}
                return df
            except Exception as e:
                last_err = e
                # Если биржа говорит, что символа нет — прекращаем попытки и не спамим
                if 'BadSymbol' in str(type(e)) or 'does not have market symbol' in str(e):
                    logger.warning(f"⏭️ Пара {sym} недоступна на бирже, пропускаем.")
                    return pd.DataFrame()
                if attempt < 4: time.sleep(2); continue
        logger.error(f"Data error {sym} ({interval}) после 5 попыток: {repr(last_err)}")
        return pd.DataFrame()

    def _rej(self, reason):
        self.reject_stats[reason] = self.reject_stats.get(reason, 0) + 1
        return None

    def _is_confirmation_candle(self, candle, direction, atr):
        o=float(candle['open']); h=float(candle['high'])
        l=float(candle['low']);  c=float(candle['close'])
        body=abs(c-o); total=h-l
        if total<=0: return False
        if direction=='bullish':
            is_body = c>o and body>=self.confirm_body_atr*atr
            is_pin = (min(o,c)-l)>=self.pin_wick_ratio*total and c>=o and body<=self.pin_max_body_pct*total
            return is_body or is_pin
        else:
            is_body = c<o and body>=self.confirm_body_atr*atr
            is_pin = (h-max(o,c))>=self.pin_wick_ratio*total and c<=o and body<=self.pin_max_body_pct*total
            return is_body or is_pin

    def _closed_frame(self, df):
        return df if getattr(self, '_closed_bars_only', False) else df.iloc[:-1]

    def _htf_context(self, sym):
        now = time.time()
        df = self.get_data(sym, self.htf, limit=220)
        ocl_df = self.get_data(sym, self.ocl_tf, limit=120) if self.use_ocl_zones else None
        htf_token = df.index[-1] if len(df) else None
        ocl_token = ocl_df.index[-1] if ocl_df is not None and len(ocl_df) else None
        token = (htf_token, ocl_token)
        hit = self.htf_cache.get(sym)
        if hit and hit.get('token') == token:
            return hit['ctx']
        ctx = None
        if len(df) >= 120:
            dfc = self._closed_frame(df)
            pc = dfc['close'].shift(1)
            tr = pd.concat([dfc['high']-dfc['low'], (dfc['high']-pc).abs(), (dfc['low']-pc).abs()], axis=1).max(axis=1)
            atr_h4 = float(tr.rolling(14).mean().iloc[-1])
            price_h4 = float(dfc['close'].iloc[-1])
            n = len(dfc)
            ema = dfc['close'].ewm(span=self.htf_ma_len, adjust=False).mean()
            trend = None; slope_ok = None
            if n >= self.htf_ma_len and not pd.isna(ema.iloc[-1]):
                m = float(ema.iloc[-1])
                m_fast = float(dfc['close'].ewm(span=self.htf_fast_len, adjust=False).mean().iloc[-1])
                if price_h4 > m * (1 + self.htf_buffer_pct) and price_h4 > m_fast: trend = 'bullish'
                elif price_h4 < m * (1 - self.htf_buffer_pct) and price_h4 < m_fast: trend = 'bearish'
                if trend and n > self.htf_ma_len + self.htf_slope_bars:
                    m_prev = float(ema.iloc[-1 - self.htf_slope_bars])
                    if abs(m - m_prev) / m > 0.0005:
                        slope_ok = 'bullish' if m > m_prev else 'bearish'
                    else:
                        slope_ok = 'flat'
            # Якорь: EMA50
            range_mid = float(dfc['close'].ewm(span=self.htf_fast_len, adjust=False).mean().iloc[-1])
            highs = dfc['high'].values; lows = dfc['low'].values
            k = self.pivot_k
            clusters = []
            for i in range(k, n - k):
                is_ph = highs[i] == max(highs[i-k:i+k+1])
                is_pl = lows[i] == min(lows[i-k:i+k+1])
                if not (is_ph or is_pl): continue
                price = float(highs[i] if is_ph else lows[i])
                typ = 'resistance' if is_ph else 'support'
                placed = False
                for c in clusters:
                    if c['type'] == typ and abs(c['price'] - price)/price < self.cluster_tol:
                        c['price'] = (c['price']*c['n'] + price)/(c['n']+1)
                        c['n'] += 1; c['touches'] += 1
                        c['last_idx'] = max(c['last_idx'], i)
                        placed = True; break
                if not placed:
                    clusters.append({'price': price, 'type': typ, 'n': 1, 'touches': 1, 'last_idx': i})
            zones = [c for c in clusters if self.min_touches <= c['touches'] <= self.max_touches and c['last_idx'] >= n - self.zone_recency and abs(price_h4 - c['price'])/price_h4 < self.zone_max_dist_pct]
            if self.use_snr_zones: zones.extend(self._snr_zones(dfc, atr_h4))
            if self.use_ocl_zones: zones.extend(self._ocl_zones(sym))
            if np.isfinite(atr_h4) and atr_h4 > 0:
                close_h4 = float(dfc['close'].iloc[-1])
                zw_h4 = max(self.zone_min_width_pct * price_h4, self.zone_atr_mult * atr_h4)
                alive = []
                for z in zones:
                    zb = z.get('bottom', z['price'] - zw_h4)
                    zt = z.get('top', z['price'] + zw_h4)
                    if z['type'] == 'support' and close_h4 < zb - self.zone_invalidate_atr * atr_h4: continue
                    if z['type'] == 'resistance' and close_h4 > zt + self.zone_invalidate_atr * atr_h4: continue
                    alive.append(z)
                zones = alive
            zones.sort(key=lambda z: abs(z['price'] - price_h4))
            if trend and zones and np.isfinite(atr_h4) and atr_h4 > 0:
                adx_val, adx_src = self._get_adx_h4(sym)
                ctx = {'trend': trend, 'slope_ok': slope_ok, 'zones': zones, 'atr_h4': atr_h4, 'range_mid': range_mid, 'n': n, 'adx': adx_val, 'adx_src': adx_src}
            self.htf_cache[sym] = {'ts': now, 'ctx': ctx, 'token': token}
        return ctx

    def _snr_zones(self, dfc, atr_h4):
        o = dfc['open'].values; c = dfc['close'].values
        l = dfc['low'].values;  h = dfc['high'].values
        n = len(dfc)
        zones = []
        for i in range(1, n - 2):
            if c[i-1] > o[i-1] and c[i] < o[i]:
                level = min(c[i-1], o[i])
                sweep_low = None
                for j in range(i + 1, n):
                    if sweep_low is None or l[j] < sweep_low: sweep_low = float(l[j])
                    if c[j] > level:
                        if sweep_low is not None and sweep_low < level:
                            zones.append({'price': level, 'type': 'support', 'top': level, 'bottom': sweep_low, 'touches': 1, 'last_idx': j, 'snr': True})
                        break
            elif c[i-1] < o[i-1] and c[i] > o[i]:
                level = max(c[i-1], o[i])
                sweep_high = None
                for j in range(i + 1, n):
                    if sweep_high is None or h[j] > sweep_high: sweep_high = float(h[j])
                    if c[j] < level:
                        if sweep_high is not None and sweep_high > level:
                            zones.append({'price': level, 'type': 'resistance', 'top': sweep_high, 'bottom': level, 'touches': 1, 'last_idx': j, 'snr': True})
                        break
        return [z for z in zones if n - z['last_idx'] <= self.snr_max_age]

    def _ocl_zones(self, sym):
        df = self.get_data(sym, self.ocl_tf, limit=120)
        if len(df) < 30: return []
        dfc = self._closed_frame(df)
        o = dfc['open'].values
        pc = dfc['close'].shift(1)
        tr = pd.concat([dfc['high']-dfc['low'], (dfc['high']-pc).abs(), (dfc['low']-pc).abs()], axis=1).max(axis=1)
        atr1h_s = tr.rolling(14).mean()
        n = len(dfc)
        zones = []
        for i in range(15, n - 1):
            atr1 = float(atr1h_s.iloc[i])
            if not np.isfinite(atr1) or atr1 <= 0: continue
            if n - i > self.ocl_recency: continue
            move_up = float(dfc['high'].iloc[i]) - o[i]
            move_dn = o[i] - float(dfc['low'].iloc[i])
            zw = 0.0015 * o[i]
            if move_up >= self.ocl_impulse_atr * atr1:
                bottom = float(o[i]) - zw
                future_close = dfc['close'].iloc[i + 1:]
                if len(future_close) and float(future_close.min()) < bottom:
                    continue
                zones.append({'price': float(o[i]), 'type': 'support', 'top': float(o[i]) + zw, 'bottom': bottom, 'touches': 1, 'last_idx': i, 'ocl': True})
            elif move_dn >= self.ocl_impulse_atr * atr1:
                top = float(o[i]) + zw
                future_close = dfc['close'].iloc[i + 1:]
                if len(future_close) and float(future_close.max()) > top:
                    continue
                zones.append({'price': float(o[i]), 'type': 'resistance', 'top': top, 'bottom': float(o[i]) - zw, 'touches': 1, 'last_idx': i, 'ocl': True})
        return zones

    def _fvg_in_zone(self, sym, z_bot, z_top):
        df = self.get_data(sym, self.htf, limit=120)
        if len(df) < 10: return None
        dfc = self._closed_frame(df)
        h = dfc['high'].values; l = dfc['low'].values
        best = None
        for i in range(2, len(dfc)):
            if l[i] > h[i-2]:
                mid = (float(h[i-2]) + float(l[i])) / 2
                if z_bot <= mid <= z_top: best = mid
            elif h[i] < l[i-2]:
                mid = (float(l[i-2]) + float(h[i])) / 2
                if z_bot <= mid <= z_top: best = mid
        return best

    def _pivots_minor(self, values, k, kind='high'):
        out = []
        n = len(values)
        for i in range(k, n - k):
            seg = values[i-k:i+k+1]
            if kind == 'high' and values[i] == max(seg): out.append((i, float(values[i])))
            if kind == 'low'  and values[i] == min(seg): out.append((i, float(values[i])))
        return out

    def _conf_qm(self, dfc, direction, level, atr):
        h = dfc['high'].values; l = dfc['low'].values; c = dfc['close'].values
        n = len(dfc); lb = self.qm_sweep_lookback
        if n < 2*self.qm_k + lb + 2: return False
        if direction == 'bullish':
            sweep_bar = None
            for j in range(n - lb, n):
                if l[j] < level: sweep_bar = j; break
            if sweep_bar is None: return False
            ph = [p for p in self._pivots_minor(h, self.qm_k, 'high') if p[0] < sweep_bar]
            if not ph: return False
            brk = ph[-1][1]
            if c[-1] <= brk: return False
            if l[-1] > brk * 1.001: return False
            return True
        else:
            sweep_bar = None
            for j in range(n - lb, n):
                if h[j] > level: sweep_bar = j; break
            if sweep_bar is None: return False
            pl = [p for p in self._pivots_minor(l, self.qm_k, 'low') if p[0] < sweep_bar]
            if not pl: return False
            brk = pl[-1][1]
            if c[-1] >= brk: return False
            if h[-1] < brk * 0.999: return False
            return True

    def _conf_vshape(self, dfc, direction, level, atr):
        m = self.vshape_max_candles
        w = dfc.iloc[-(2*m+1):]
        lo = w['low'].values; hi = w['high'].values; cl = w['close'].values
        if direction == 'bullish':
            mn = min(lo)
            if mn > level or level - mn < self.vshape_kick_atr * atr: return False
            idx = int(np.argmin(lo)); after = cl[idx:]
            return len(after) >= 2 and (after[-1] - mn) >= self.vshape_recover * (level - mn) and after[-1] > mn
        else:
            mx = max(hi)
            if mx < level or mx - level < self.vshape_kick_atr * atr: return False
            idx = int(np.argmax(hi)); after = cl[idx:]
            return len(after) >= 2 and (mx - after[-1]) >= self.vshape_recover * (mx - level) and after[-1] < mx

    def _conf_inversion(self, dfc, direction, zone_top, zone_bottom):
        m = self.inv_lookback
        w = dfc.iloc[-(m+1):]
        cl = w['close'].values
        if direction == 'bullish':
            return any(x < zone_bottom for x in cl[:-1]) and cl[-1] > zone_top * 0.999
        else:
            return any(x > zone_top for x in cl[:-1]) and cl[-1] < zone_bottom * 1.001

    def _detect_confirmation(self, dfc, direction, zone, atr):
        zb, zt = zone['bottom'], zone['top']
        level = zb if direction == 'bullish' else zt
        if self._conf_qm(dfc, direction, level, atr): return 'QM'
        if self._conf_vshape(dfc, direction, level, atr): return 'VSHAPE'
        if self._conf_inversion(dfc, direction, zt, zb): return 'INVERSION'
        if self._is_confirmation_candle(dfc.iloc[-1], direction, atr): return 'CANDLE'
        return None

    def _cancel_pending(self, sym, reason):
        p = self.pending.get(sym)
        if not p: return
        try:
            self.ex.cancel_order(p['order_id'], self._norm(sym))
            logger.info(f"Limit cancel {sym} ({reason})")
        except Exception as e:
            logger.warning(f"Cancel {sym}: {e}")
        confirmed_fill = self._pending_fill_confirmed(sym, p)
        actual = self._get_actual_position_size(sym)
        if (p.get('partial_sl_id') or sym in self.open_trades or confirmed_fill) and actual > 0:
            logger.warning(f"🧩 {sym}: отмена лимитки ({reason}) при частичной позиции -> бракет")
            try:
                self._on_limit_filled(sym, p)
            except Exception as e2:
                logger.error(f"promote {sym}: {e2}")
            return
        self.pending.pop(sym, None)
        self._save_state()

    def _zone_still_alive(self, sym, p):
        ctx = self._htf_context(sym)
        if not ctx: return True
        entry = float(p.get('price', 0))
        side_type = 'support' if p.get('side') == 'BUY' else 'resistance'
        for z in ctx['zones']:
            if z['type'] != side_type: continue
            zb = z.get('bottom', z['price'] * 0.999)
            zt = z.get('top', z['price'] * 1.001)
            if entry > 0 and zb <= entry <= zt:
                return True
        return False

    def _monitor_pending(self):
        for sym, p in list(self.pending.items()):
            norm = self._norm(sym)
            try:
                orders = self.ex.fetch_open_orders(norm)
            except Exception as e:
                logger.warning(f"_monitor_pending fetch_open_orders {sym}: {repr(e)}")
                continue
            still = any(str(o.get('id')) == str(p['order_id']) for o in orders)
            pos_open = self.has_open_position(sym)
            if pos_open and sym not in self.open_trades and not self._pending_fill_confirmed(sym, p):
                logger.warning(f"Ambiguous position {sym}: own fill is not confirmed; leaving it untouched")
                continue
            if pos_open and still and sym not in self.open_trades:
                actual = self._get_actual_position_size(sym)
                if actual > 0:
                    if not p.get('partial_sl_id'):
                        try:
                            p['partial_sl_id'] = self._place_stop_only(sym, p['side'], actual, p['sl'])
                            p['bracket_size'] = actual
                            logger.warning(f"🧩 Partial-SL {sym}: {actual} @ {p['sl']} (лимитка исполнена не полностью)")
                            self._save_state()
                        except Exception as e:
                            logger.critical(f"🚨 Partial-SL FAILED {sym}: {e} — ЧАСТИЧНАЯ ПОЗИЦИЯ БЕЗ СТОПА!")
                    elif actual > float(p.get('bracket_size', 0)) * 1.01:
                        try:
                            self.ex.cancel_order(p['partial_sl_id'], self._norm(sym))
                            p['partial_sl_id'] = self._place_stop_only(sym, p['side'], actual, p['sl'])
                            p['bracket_size'] = actual
                            logger.info(f"🧩 Partial-SL resized {sym}: {actual}")
                            self._save_state()
                        except Exception as e:
                            logger.warning(f"partial resize {sym}: {e}")
            if pos_open and not still:
                self._on_limit_filled(sym, p)
                continue
            if not still and not pos_open:
                logger.info(f"Limit исчез без позиции {sym}")
                self.pending.pop(sym, None)
                self._save_state()
                continue
            if not self._zone_still_alive(sym, p):
                self.reject_stats["LIMIT_EXPIRED"] += 1
                self._cancel_pending(sym, 'ZONE_DEAD')
                self.last_signal_times[sym] = time.time()
                continue
            if time.time() - p.get('ts', 0) > self.limit_ttl_min * 60:
                self.reject_stats["LIMIT_EXPIRED"] += 1
                self._cancel_pending(sym, 'TTL')

    def _place_bracket(self, sym, side, size, entry, sl, tp):
        norm = self._norm(sym)
        cs = 'sell' if side == 'BUY' else 'buy'
        ps = "LONG" if side == "BUY" else "SHORT"
        risk = abs(entry - sl)
        sl = float(self.ex.price_to_precision(norm, sl))
        tp = float(self.ex.price_to_precision(norm, tp))
        sl_params = {'stopPrice': sl, 'reduceOnly': True, 'workingType': 'MARK_PRICE'}
        if self.hedge_mode: sl_params['positionSide'] = ps
        sl_res = self.ex.create_order(norm, 'STOP_MARKET', cs, size, None, sl_params)
        self._register_order(sl_res.get('id'), sym)
        if self.use_partial_tp and risk > 0:
            half = float(self.ex.amount_to_precision(norm, size * self.partial_pct))
            rest = float(self.ex.amount_to_precision(norm, size - half))
            tp1 = float(self.ex.price_to_precision(norm, entry + risk * self.partial_r if side == 'BUY' else entry - risk * self.partial_r))
            tp1_params = {'stopPrice': tp1, 'reduceOnly': True, 'workingType': 'MARK_PRICE'}
            if self.hedge_mode: tp1_params['positionSide'] = ps
            tp1_res = self.ex.create_order(norm, 'TAKE_PROFIT_MARKET', cs, half, None, tp1_params)
            self._register_order(tp1_res.get('id'), sym)
            tp2_params = {'stopPrice': tp, 'reduceOnly': True, 'workingType': 'MARK_PRICE'}
            if self.hedge_mode: tp2_params['positionSide'] = ps
            tp2_res = self.ex.create_order(norm, 'TAKE_PROFIT_MARKET', cs, rest, None, tp2_params)
            self._register_order(tp2_res.get('id'), sym)
            logger.info(f"Bracket: SL {sl} (full) | TP1 {tp1} x{half} | TP2 {tp} x{rest}")
            return sl_res.get('id'), rest, tp1
        else:
            tp_params = {'stopPrice': tp, 'reduceOnly': True, 'workingType': 'MARK_PRICE'}
            if self.hedge_mode: tp_params['positionSide'] = ps
            tp_res = self.ex.create_order(norm, 'TAKE_PROFIT_MARKET', cs, size, None, tp_params)
            self._register_order(tp_res.get('id'), sym)
            logger.info(f"Bracket: SL {sl} (full) | TP {tp} x{size}")
            return sl_res.get('id'), None, None

    def _place_stop_only(self, sym, side, size, sl):
        norm = self._norm(sym)
        cs = 'sell' if side == 'BUY' else 'buy'
        slp = {'stopPrice': float(sl), 'reduceOnly': True, 'workingType': 'MARK_PRICE'}
        if self.hedge_mode:
            slp['positionSide'] = "LONG" if side == "BUY" else "SHORT"
        r = self.ex.create_order(norm, 'STOP_MARKET', cs, float(size), None, slp)
        self._register_order(r.get('id'), sym)
        return r.get('id')

    def _on_limit_filled(self, sym, p):
        try:
            if p.get('partial_sl_id'):
                try: self.ex.cancel_order(p['partial_sl_id'], self._norm(sym))
                except Exception: pass
            actual_b = self._get_actual_position_size(sym)
            bsize = actual_b if actual_b > 0 else float(p['size'])
            sl_id, rest, tp1 = self._place_bracket(sym, p['side'], bsize, float(p['price']), float(p['sl']), float(p['tp']))
        except Exception as e:
            logger.critical(f"🚨 CRITICAL: нет SL у {sym} после лимитки: {e}")
            self.send_tg(f"🚨 АВАРИЯ: нет стопа у {sym}! Аварийное закрытие.")
            self.reject_stats["EMERGENCY_CLOSE"] += 1
            self._journal('EMERGENCY', symbol=sym, side=p['side'], entry=p['price'])
            try:
                cs = 'sell' if p['side'] == 'BUY' else 'buy'
                close_params = {'reduceOnly': True}
                if self.hedge_mode:
                    close_params['positionSide'] = "LONG" if p['side'] == "BUY" else "SHORT"
                self.ex.create_order(self._norm(sym), 'market', cs, self._get_actual_position_size(sym) or float(p['size']), params=close_params)
                logger.warning(f"Аварийное закрытие {sym} выполнено")
            except Exception as close_err:
                logger.critical(f"DOUBLE CRITICAL: закрой {sym} ВРУЧНУЮ: {close_err}")
                self.send_tg(f"🔥 ДВОЙНАЯ АВАРИЯ: закрой {sym} вручную! {close_err}")
            self.last_signal_times[sym] = time.time()
            self.pending.pop(sym, None)
            self._save_state()
            return
        try:
            self.checked_trades.pop(sym, None)
            self.traded_zones_today.add(p['zkey'])
            risk0 = abs(float(p['price']) - float(p['sl']))
            self.open_trades[sym] = {
                'side': p['side'], 'entry': float(p['price']), 'sl': float(p['sl']),
                'tp': float(p['tp']), 'size': float(p['size']), 'sl_order_id': sl_id,
                'size_rest': rest, 'partial_done': False, 'tp1_price': tp1,
                'risk0': risk0, 'be_done': False, 'opened_at': time.time(),
                'strategy': p.get('strategy', 'MSNR_LIMIT'),
                'adx': p.get('adx', ''), 'adx_src': p.get('adx_src', ''), 'mode': p.get('mode', '')
            }
            self.reject_stats["LIMIT_FILLED"] += 1
            logger.info(f"✅ Limit filled {p['side']} {sym} @ {p['price']}")
            self.send_tg(f"[LIMIT✅] {p['side']} {sym} @ {p['price']:.4f}\nSL:{p['sl']:.4f} TP:{p['tp']:.4f}")
            self._journal('OPEN', symbol=sym, side=p['side'], strategy=p.get('strategy'), zkey=p['zkey'], entry=p['price'], sl=p['sl'], tp=p['tp'], size=p['size'], risk_usdt=round(float(p['size']) * risk0, 2), adx=p.get('adx', ''), adx_src=p.get('adx_src', ''), mode=p.get('mode', ''))
        except Exception as e:
            logger.error(f"Limit fill handling CRITICAL {sym}: {e}")
            self.send_tg(f"⚠️ Ошибка после исполнения лимитки {sym}: {e}")
        self.pending.pop(sym, None)
        self._save_state()

    def _get_actual_position_size(self, sym):
        if not self._tracked_symbol(sym):
            return 0.0
        trade = self.open_trades.get(self._base(sym)) or self.pending.get(self._base(sym)) or {}
        try:
            for p in self._positions_for(sym):
                if float(p.get('contracts', 0)) > 0.0001 and self._position_side_matches(p, trade.get('side')):
                    return float(p['contracts'])
        except Exception as e:
            logger.warning(f"_get_actual_position_size {sym}: {repr(e)}")
        return 0.0

    def _resize_sl(self, sym, t, new_size, stop_price=None):
        try:
            cs = 'sell' if t['side'] == 'BUY' else 'buy'
            target_sl = float(t['sl'] if stop_price is None else stop_price)
            rounded_sl = float(self.ex.price_to_precision(self._norm(sym), target_sl))
            params = {'stopPrice': rounded_sl, 'reduceOnly': True, 'workingType': 'MARK_PRICE'}
            if self.hedge_mode: params['positionSide'] = "LONG" if t['side'] == "BUY" else "SHORT"
            size = float(self.ex.amount_to_precision(self._norm(sym), new_size))
            res = self.ex.create_order(self._norm(sym), 'STOP_MARKET', cs, size, None, params)
            self._register_order(res.get('id'), sym)
            if t.get('sl_order_id'):
                try: self.ex.cancel_order(t['sl_order_id'], self._norm(sym))
                except Exception as e: logger.debug(f"SL cancel {sym}: {repr(e)}")
            t['sl_order_id'] = res.get('id')
            t['sl'] = rounded_sl
            return True
        except Exception as e:
            logger.error(f"Resize SL {sym}: {e}")
            return False

    def _move_sl_to_breakeven(self, sym, t, actual_size):
        entry = float(t['entry'])
        new_sl = float(self.ex.price_to_precision(self._norm(sym), entry * (1 + self.be_offset_pct) if t['side'] == 'BUY' else entry * (1 - self.be_offset_pct)))
        if self._resize_sl(sym, t, actual_size, stop_price=new_sl):
            t['sl'] = new_sl
            t['be_done'] = True
            self.reject_stats["BE_MOVE"] += 1
            logger.info(f"🛡 BE move {sym} | new SL {new_sl} | size {actual_size}")
            self.send_tg(f"🛡 {sym}: стоп в безубыток ({new_sl})")
            self._save_state()
            return True
        return False

    def _manage_partial(self):
        if not self.use_partial_tp: return
        for sym, t in list(self.open_trades.items()):
            if t.get('partial_done'): continue
            actual = self._get_actual_position_size(sym)
            if actual <= 0: continue
            expected_rest = float(t.get('size_rest') or actual)
            if actual <= expected_rest * 1.05:
                self.reject_stats["PARTIAL"] += 1
                logger.info(f"💰 Partial TP1 {sym} | остаток {actual}")
                self.send_tg(f"💰 {sym}: +{self.partial_r}R на половине")
                if self._move_sl_to_breakeven(sym, t, actual):
                    t['partial_done'] = True
                else:
                    continue
                self._save_state()

    def _manage_breakeven(self):
        for sym, t in list(self.open_trades.items()):
            if t.get('be_done'): continue
            actual = self._get_actual_position_size(sym)
            if actual <= 0: continue
            try:
                mark = float(self.ex.fetch_ticker(self._norm(sym))['last'])
            except Exception as e:
                logger.warning(f"fetch_ticker {sym}: {repr(e)}")
                continue
            entry = float(t['entry']); sl = float(t['sl'])
            risk = abs(entry - sl)
            if risk <= 0: continue
            if t['side'] == 'BUY':
                hit = mark >= entry + self.be_trigger_r * risk
            else:
                hit = mark <= entry - self.be_trigger_r * risk
            if not hit: continue
            self._move_sl_to_breakeven(sym, t, actual)

    def _current_atr(self, sym, period=None):
        period = period or getattr(self, 'atr_trail_period', 14)
        df = self.get_data(sym, self.ltf, limit=period + 2)
        dfc = self._closed_frame(df)
        if len(dfc) < period + 1:
            return None
        previous_close = dfc['close'].shift(1)
        true_range = pd.concat([
            dfc['high'] - dfc['low'],
            (dfc['high'] - previous_close).abs(),
            (dfc['low'] - previous_close).abs(),
        ], axis=1).max(axis=1)
        value = float(true_range.rolling(period).mean().iloc[-1])
        return value if np.isfinite(value) and value > 0 else None

    def _manage_atr_trailing(self):
        for sym, trade in list(self.open_trades.items()):
            if not trade.get('partial_done'):
                continue
            actual = self._get_actual_position_size(sym)
            if actual <= 0:
                continue
            atr = self._current_atr(sym)
            if atr is None:
                continue
            try:
                mark = float(self.ex.fetch_ticker(self._norm(sym))['last'])
            except Exception:
                continue
            entry = float(trade['entry'])
            current_sl = float(trade['sl'])
            if trade['side'] == 'BUY':
                if mark <= entry:
                    continue
                candidate = mark - getattr(self, 'atr_trail_mult', 1.0) * atr
                new_sl = max(current_sl, candidate, entry * (1 + self.be_offset_pct))
                if new_sl >= mark:
                    continue
            else:
                if mark >= entry:
                    continue
                candidate = mark + getattr(self, 'atr_trail_mult', 1.0) * atr
                new_sl = min(current_sl, candidate, entry * (1 - self.be_offset_pct))
                if new_sl <= mark:
                    continue
            rounded_sl = float(self.ex.price_to_precision(self._norm(sym), new_sl))
            if trade['side'] == 'BUY' and rounded_sl <= current_sl:
                continue
            if trade['side'] == 'SELL' and rounded_sl >= current_sl:
                continue
            if self._resize_sl(sym, trade, actual, stop_price=rounded_sl):
                trade['trail_active'] = True
                self._save_state()

    def _monitor_closed_positions(self):
        for sym in self.symbols:
            trade = self.open_trades.get(sym)
            if not trade or self.checked_trades.get(sym): continue
            if self.has_open_position(sym): continue
            if not self._positions_cache.get('ok', True): continue
            self._positions_all(force=True)  # 1 запрос вместо 10
            if self.has_open_position(sym):
                logger.info(f"{sym}: закрытие не подтверждено повторно — пропуск")
                continue
            closed_price = None
            price_src = None
            sl_oid = trade.get('sl_order_id')
            if sl_oid:
                try:
                    o = self.ex.fetch_order(sl_oid, self._norm(sym))
                    if o and str(o.get('status')) == 'closed' and float(o.get('filled') or 0) > 0:
                        closed_price = float(o.get('average') or o.get('price') or 0) or None
                        if closed_price is not None: price_src = 'sl_order'
                except Exception as e:
                    logger.warning('fetch_order SL %s: %r' % (sym, e))
            if closed_price is None:
                try:
                    trades = self.ex.fetch_my_trades(self._norm(sym), limit=5)
                    owned_ids = self._owned_order_ids(sym)
                    own_trades = []
                    for item in trades or []:
                        info = item.get('info') or {}
                        trade_order_id = item.get('order') or item.get('orderId') or item.get('order_id') or info.get('orderId')
                        if trade_order_id is not None and str(trade_order_id) in owned_ids:
                            own_trades.append(item)
                    if own_trades:
                        last = sorted(own_trades, key=lambda x: x.get('timestamp') or 0)[-1]
                        p = float(last.get('price', 0)) or None
                        if p is not None:
                            closed_price = p
                            price_src = 'trades'
                except Exception as e:
                    logger.warning('fetch_my_trades %s: %r' % (sym, e))
            if closed_price is None:
                try:
                    ticker = self.ex.fetch_ticker(self._norm(sym))
                    p = float(ticker.get('last', 0)) or None
                    if p is not None:
                        closed_price = p
                        price_src = 'ticker'
                        logger.warning('WARN %s: close price from TICKER' % sym)
                except Exception as e:
                    logger.warning('fetch_ticker %s: %r' % (sym, e))
            if closed_price is None:
                trade['close_misses'] = int(trade.get('close_misses', 0)) + 1
                if trade['close_misses'] >= 10:
                    logger.error(f"⚠️ {sym}: 10 циклов без цены закрытия — снимаю учёт")
                    self._journal('CLOSE_UNKNOWN', symbol=sym, side=trade['side'], strategy=trade.get('strategy'), zkey='')
                    self.checked_trades[sym] = True
                    self.open_trades.pop(sym, None)
                    self._save_state()
                continue
            sl = float(trade['sl']); tp = float(trade['tp'])
            entry = float(trade['entry'])
            risk0 = float(trade.get('risk0') or 1e-9)
            is_buy = trade['side'] == 'BUY'
            sl_tol = sl * 1.003 if is_buy else sl * 0.997
            tp_tol = tp * 0.997 if is_buy else tp * 1.003
            if price_src == 'ticker':
                near_sl = abs(closed_price - sl) / sl < 0.005
                near_tp = abs(closed_price - tp) / tp < 0.005
                if not (near_sl or near_tp):
                    logger.warning('WARN %s: ticker far from SL/TP - APPROX' % sym)
                    self._journal('CLOSE_APPROX', symbol=sym, side=trade['side'], strategy=trade.get('strategy'), entry=entry, closed=closed_price, result_r='')
                    self.checked_trades[sym] = True
                    self.open_trades.pop(sym, None)
                    self._save_state()
                    continue
            hit_sl = (is_buy and closed_price <= sl_tol) or (not is_buy and closed_price >= sl_tol)
            slip = abs(closed_price - sl) / sl if sl > 0 else 0
            if hit_sl and trade.get('be_done') and slip <= 0.003:
                actual_r = None
                if price_src in ('sl_order', 'trades'):
                    actual_r = round(((closed_price - entry)/risk0) if is_buy else ((entry - closed_price)/risk0), 2)
                if trade.get('partial_done'):
                    base = round(self.partial_pct * self.partial_r, 2)
                    result_r = round(base + (1 - self.partial_pct) * actual_r, 2) if actual_r is not None else base
                else:
                    result_r = actual_r if actual_r is not None else 0.0
                logger.info(f"🛡 BE-close {sym} @ {closed_price} ({result_r}R)")
                self.send_tg(f"🛡 {sym}: закрытие в BE ({result_r}R)")
            elif hit_sl:
                self.reject_stats["SL_DETECTED"] += 1
                self.sl_streak += 1
                logger.warning(f"🔴 SL {sym} @ {closed_price} | streak {self.sl_streak}")
                self.send_tg(f"🔴 {sym}: стоп @ {closed_price} (серия {self.sl_streak})")
                if price_src in ('sl_order', 'trades'):
                    result_r = round(((closed_price - entry)/risk0) if is_buy else ((entry - closed_price)/risk0), 2)
                else:
                    result_r = round(-(1 - self.partial_pct), 2) if trade.get('partial_done') else -1.0
                self._save_state()
            elif (is_buy and closed_price >= tp_tol) or (not is_buy and closed_price <= tp_tol):
                logger.info(f"🟢 TP {sym} @ {closed_price}")
                self.send_tg(f"🟢 {sym}: тейк @ {closed_price}")
                self.sl_streak = 0
                actual_r = round(((closed_price - entry)/risk0) if is_buy else ((entry - closed_price)/risk0), 2)
                if trade.get('partial_done') and price_src in ('sl_order', 'trades'):
                    result_r = round(self.partial_pct * self.partial_r + (1 - self.partial_pct) * actual_r, 2)
                else:
                    result_r = actual_r
                self._save_state()
            else:
                logger.info(f"⚪ Закрытие {sym} @ {closed_price} (src={price_src})")
                result_r = round(((closed_price - entry)/risk0) if is_buy else ((entry - closed_price)/risk0), 2)
            self._cancel_orphan_orders(sym)
            self._journal('CLOSE', symbol=sym, side=trade['side'], strategy=trade.get('strategy'), entry=trade.get('entry'), sl=trade.get('sl'), tp=trade.get('tp'), size=trade.get('size'), risk_usdt=round(float(trade.get('size',0)) * risk0, 2), closed=closed_price, result_r=result_r, adx=trade.get('adx', ''), adx_src=trade.get('adx_src', ''), mode=trade.get('mode', ''))
            self.checked_trades[sym] = True
            self.open_trades.pop(sym, None)
            self._save_state()

    def _get_adx_h4(self, sym):
        # Возвращает (adx, source): источник данных всегда соответствует значению.
        df = pd.DataFrame()
        src = 'Binance'
        try:
            ohlcv = self.ex_binance.fetch_ohlcv(self._norm(sym), '4h', limit=100)
            if ohlcv and len(ohlcv) >= 40:
                df = pd.DataFrame(ohlcv, columns=['ts','open','high','low','close','volume'])
        except Exception as e:
            logger.debug(f"Binance ADX fetch fail {sym}: {e}")
        if len(df) < 40:
            src = 'BingX (fallback)'
            df = self.get_data(sym, self.htf, limit=100)
            if len(df) < 40: return None, src
        h = df['high'].values; l = df['low'].values; c = df['close'].values
        n = len(c); period = 14
        tr = np.zeros(n); pdm = np.zeros(n); mdm = np.zeros(n)
        for i in range(1, n):
            tr[i] = max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1]))
            up = h[i]-h[i-1]; dn = l[i-1]-l[i]
            pdm[i] = up if (up > dn and up > 0) else 0.0
            mdm[i] = dn if (dn > up and dn > 0) else 0.0
        tr_s = np.zeros(n); ps = np.zeros(n); ms = np.zeros(n)
        tr_s[period] = tr[1:period+1].sum()
        ps[period] = pdm[1:period+1].sum()
        ms[period] = mdm[1:period+1].sum()
        for i in range(period+1, n):
            tr_s[i] = tr_s[i-1] - tr_s[i-1]/period + tr[i]
            ps[i] = ps[i-1] - ps[i-1]/period + pdm[i]
            ms[i] = ms[i-1] - ms[i-1]/period + mdm[i]
        dx = []
        for i in range(period, n):
            pdi = ps[i]/tr_s[i]*100 if tr_s[i] > 0 else 0.0
            mdi = ms[i]/tr_s[i]*100 if tr_s[i] > 0 else 0.0
            dx.append(abs(pdi-mdi)/(pdi+mdi)*100 if (pdi+mdi) > 0 else 0.0)
        adx = dx[0]
        for v in dx[1:]:
            adx = (adx*(period-1) + v)/period
        return float(adx), src

    def _check_funding(self, sym, side):
        try:
            fr = self.ex.fetch_funding_rate(self._norm(sym))
            rate = float(fr.get('fundingRate', 0))
            if side == 'BUY' and rate > 0.0005:
                logger.info(f"⛔ Funding filter {sym}: rate={rate*100:.4f}% > 0.05% (лонги перегреты)")
                return False
            if side == 'SELL' and rate < -0.0005:
                logger.info(f"⛔ Funding filter {sym}: rate={rate*100:.4f}% < -0.05% (шорты перегреты)")
                return False
        except Exception as e:
            logger.warning(f"Funding check fail {sym}: {e}")
        return True

    def _msnr_signal(self, sym):
        df = self.get_data(sym, self.ltf, limit=220)
        if len(df) < 100: return self._rej("NO_ZONE")
        dfc = self._closed_frame(df)
        if len(dfc) < 100: return self._rej("NO_ZONE")
        pc = dfc['close'].shift(1)
        tr = pd.concat([dfc['high']-dfc['low'], (dfc['high']-pc).abs(), (dfc['low']-pc).abs()], axis=1).max(axis=1)
        atr_s = tr.rolling(14).mean()
        if atr_s.empty or pd.isna(atr_s.iloc[-1]): return self._rej("NO_ZONE")
        atr15 = float(atr_s.iloc[-1])
        if not np.isfinite(atr15) or atr15 <= 0: return self._rej("NO_ZONE")
        price = float(dfc['close'].iloc[-1])
        last = dfc.iloc[-1]
        ctx = self._htf_context(sym)
        if not ctx: return self._rej("NO_ZONE")
        trend = ctx['trend']
        atr_h4 = ctx['atr_h4']
        zw = max(self.zone_min_width_pct * price, self.zone_atr_mult * atr_h4)
        if self.use_chop_filter and ctx.get('slope_ok') != trend:
            return self._rej("NO_CHOP")
        if self.use_discount_filter:
            mid = ctx.get('range_mid')
            if mid:
                # Адаптивный discount: ослабляем в сильном тренде
                adx = ctx.get('adx')
                if adx is None: tol = self.discount_tol
                elif adx >= 40:
                    tol = self.discount_tol * 3.0
                elif adx >= 30:
                    tol = self.discount_tol * 2.0
                else: tol = self.discount_tol
                if trend == 'bullish' and price > mid * (1 + tol):
                    return self._rej("NO_DISCOUNT")
                if trend == 'bearish' and price < mid * (1 - tol):
                    return self._rej("NO_DISCOUNT")
        if self.use_flow_filter:
            need = 'support' if trend == 'bullish' else 'resistance'
            flow = sum(1 for z in ctx['zones'] if z['type'] == need and (z.get('snr') or z.get('ocl')) and (ctx['n'] - z['last_idx']) <= self.flow_recency)
            if flow < self.flow_min_zones:
                return self._rej("NO_FLOW")
        saw_inside = saw_touch = saw_conf = saw_vol = False
        for zone in ctx['zones']:
            zt = zone['type']
            if trend == 'bullish' and zt != 'support': continue
            if trend == 'bearish' and zt != 'resistance': continue
            z_bot = zone.get('bottom', zone['price'] - zw)
            z_top = zone.get('top', zone['price'] + zw)
            if not (z_bot <= price <= z_top):
                self.reject_stats['NO_PROX'] = self.reject_stats.get('NO_PROX',0)+1; continue
            saw_inside = True
            zkey = f"{sym}|{zt}|{round(zone['price'], 2)}"
            if zkey in self.traded_zones_today:
                self.reject_stats["ZONE_USED"] += 1
                continue
            touched = (float(last['low']) <= zone['price']) if trend == 'bullish' else (float(last['high']) >= zone['price'])
            if not touched:
                self.reject_stats['NO_TOUCH'] = self.reject_stats.get('NO_TOUCH',0)+1; continue
            saw_touch = True
            drift = abs(price - zone['price']) / atr15
            if drift > self.max_entry_drift_atr:
                self.reject_stats["NO_LATE"] += 1
                continue
            side = 'BUY' if trend == 'bullish' else 'SELL'
            if not self._check_funding(sym, side):
                self.reject_stats.setdefault("NO_FUNDING", 0)
                self.reject_stats["NO_FUNDING"] += 1
                continue
            adx_val = ctx.get('adx')
            if adx_val is None:
                adx_val, adx_src = self._get_adx_h4(sym)
            else:
                adx_src = ctx.get('adx_src', 'unknown')
            mode = adx_entry_mode(adx_val, self._last_regime.get(sym, 'limit'))
            if mode == 'chop':
                self._last_regime[sym] = 'chop'
                return self._rej('NO_CHOP')
            if mode == 'unknown':
                return self._rej('NO_TREND')
            self.current_mode = mode
            self._last_regime[sym] = mode
            pattern = None
            if self.current_mode == 'market':
                pattern = self._detect_confirmation(dfc, trend, {'top': z_top, 'bottom': z_bot}, atr15)
                if not pattern:
                    self.reject_stats['NO_CONFIRM'] = self.reject_stats.get('NO_CONFIRM',0)+1; continue
            saw_conf = True
            vols = dfc['volume'].iloc[-21:-1]
            med = float(vols.median()) if len(vols) >= 10 else 0.0
            if med > 0:
                if float(last['volume']) < self.volume_mult * med:
                    self.reject_stats['LOW_VOLUME'] = self.reject_stats.get('LOW_VOLUME',0)+1; continue
            saw_vol = True
            if trend == 'bullish':
                recent_low = float(dfc['low'].iloc[-self.qm_sweep_lookback-1:].min())
                sl_base = min(z_bot, recent_low)
                sl = round(sl_base - self.sl_zone_buffer_atr * atr_h4, 6)
                sl_dist = (price - sl) / price
            else:
                recent_high = float(dfc['high'].iloc[-self.qm_sweep_lookback-1:].max())
                sl_base = max(z_top, recent_high)
                sl = round(sl_base + self.sl_zone_buffer_atr * atr_h4, 6)
                sl_dist = (sl - price) / price
            if not np.isfinite(sl_dist) or sl_dist > 0.025 or sl_dist < 0.0015:
                return self._rej("NO_STOP")
            risk = price - sl if trend == 'bullish' else sl - price
            opp_type = 'resistance' if trend == 'bullish' else 'support'
            opp = [z for z in ctx['zones'] if z['type'] == opp_type]
            if trend == 'bullish':
                opp = [z for z in opp if z['price'] > price + risk * self.min_room_r]
            else:
                opp = [z for z in opp if z['price'] < price - risk * self.min_room_r]
            if opp:
                if trend == 'bullish':
                    tgt = min(opp, key=lambda z: abs(z['price'] - price))['price']
                else:
                    tgt = max(opp, key=lambda z: abs(z['price'] - price))['price']
                tp = round(tgt, 6)
                if trend == 'bullish' and tp <= price: self._rej('NO_TP'); return None
                if trend == 'bearish' and tp >= price: self._rej('NO_TP'); return None
                tgt_kind = 'STRUCT'
            else:
                any_opp = [z for z in ctx['zones'] if z['type'] == opp_type]
                near = False
                for z in any_opp:
                    d = (z['price'] - price) if trend == 'bullish' else (price - z['price'])
                    if 0 < d < risk * self.min_room_r: near = True; break
                if self.use_structural_target and near:
                    return self._rej("NO_ROOM")
                tp = round(price + risk * self.fallback_rr, 6) if trend == 'bullish' else round(price - risk * self.fallback_rr, 6)
                tgt_kind = f'FIX{self.fallback_rr}R'
            if getattr(self, 'current_mode', 'limit') == 'limit':
                ref = self._fvg_in_zone(sym, z_bot, z_top)
                if ref is None:
                    ref = (z_top + z_bot) / 2
                entry_price = round(ref, 6)
                if side == 'BUY' and entry_price >= price: continue
                if side == 'SELL' and entry_price <= price: continue
                kind = 'limit'
            else:
                entry_price = price
                kind = f'market_{pattern}'
            self.reject_stats["SIGNAL"] += 1
            if pattern:
                self.reject_stats[f"CONF_{pattern if pattern != 'VSHAPE' else 'V'}"] += 1
            logger.info(f"Signal MSNR {side} {sym} | {kind} @ {entry_price:.4f} (zone {zone['price']:.4f}) SL {sl:.4f} TP {tp:.4f} [{tgt_kind}]")
            return {'side': side, 'price': entry_price, 'sl_price': sl, 'tp_price': tp, 'symbol': sym, 'strategy': f'MSNR_{kind}', 'zkey': zkey, 'adx': adx_val, 'adx_src': adx_src, 'mode': self.current_mode}
        if not saw_inside: return self._rej("NO_PROX")
        if not saw_touch: return self._rej("NO_TOUCH")
        if not saw_conf: return self._rej("NO_CONFIRM")
        if not saw_vol: return self._rej("LOW_VOLUME")
        return None

    def _cluster_allows(self, sym, side):
        base = self._base(sym)
        cl = self.clusters.get(base, base)
        cnt = 0
        for key, trade in self.open_trades.items():
            key_base = self._base(key)
            if self.clusters.get(key_base, key_base) == cl and trade.get('side') == side:
                cnt += 1
        for key, pending in self.pending.items():
            key_base = self._base(key)
            if self.clusters.get(key_base, key_base) == cl and pending.get('side') == side:
                cnt += 1
        if not self._positions_cache.get('ok', True):
            logger.warning(f"CLUSTER {sym}: API fail — не пускаю (fail-closed)")
            return False
        return cnt < self.max_per_cluster

    def analyze(self, sym, open_positions):
        if sym not in self.symbols:
            return None
        utc_now = datetime.now(timezone.utc)
        utc_date = utc_now.date()
        if self.current_utc_day != utc_date:
            self.current_utc_day = utc_date
            self.traded_zones_today = set()
            self.checked_trades = {}
            self.sl_streak = 0
            self._streak_logged = None
            self.daily_start_balance = self.get_balance()
            if self.daily_start_balance is None:
                logger.warning("Новый день: баланс недоступен (API) — baseline будет взят при следующем успешном запросе")
            self._save_state()
            logger.info(f"Новый UTC-день: {utc_date} | baseline={self.daily_start_balance}")
        if sym in self.pending: return None
        if self.sl_streak >= self.sl_streak_max:
            if self._streak_logged != utc_date:
                self._streak_logged = utc_date
                logger.warning(f"⛔ Серия {self.sl_streak} SL — входы до конца дня заблокированы")
                self.send_tg(f"⛔ {self.sl_streak} стопов подряд. Пауза до завтра.")
            return None
        if time.time() - self.last_signal_times.get(sym, 0) < self.cooldown_min*60:
            return None
        if open_positions >= self.max_positions:
            return None
        # --- ФИЛЬТР ВЫХОДНЫХ ---
        # Если сегодня Суббота (5) или Воскресенье (6) и фильтр включен — не ищем новые входы
        if not self.trade_weekends and utc_now.weekday() in [5, 6]:
            return None
        # -----------------------
        sig = self._msnr_signal(sym)
        if sig:
            if self.has_open_position(sym):
                self.reject_stats["SIGNAL_BLOCKED"] += 1
                return None
            if not self._cluster_allows(sym, sig['side']):
                self.reject_stats["CLUSTER"] += 1
                self.reject_stats["SIGNAL_BLOCKED"] += 1
                return None
            return sig
        return None

    def open_trade(self, data):
        if not data or 'side' not in data or data.get('symbol') not in self.symbols:
            return False
        sym = data['symbol']; side = data['side']
        sl_price = float(data.get('sl_price') or 0)
        tp_price = float(data.get('tp_price') or 0)
        price = float(data['price'])
        if sl_price <= 0 or tp_price <= 0:
            logger.error(f"Invalid SL/TP {sym}"); return False
        if (self.check_daily_loss() or self.count_positions() >= self.max_positions or self.has_open_position(sym) or sym in self.pending):
            self.last_signal_times[sym] = time.time()
            return False
        bal = self.get_balance()
        if bal is None:
            logger.warning(f"open_trade {sym}: баланс недоступен (API) — вход пропущен")
            self.last_signal_times[sym] = time.time()
            return False
        try:
            norm = self._norm(sym)
            market = self.ex.market(norm)
            min_amt = float(market.get('limits', {}).get('amount', {}).get('min') or 0)
            pair_risk = self.risk_by_pair.get(sym, self.risk_pct)
            try:
                size, risk_usdt, sl_dist = calculate_position_size(
                    bal,
                    price,
                    sl_price,
                    pair_risk,
                    self.max_notional_usdt,
                    lambda amount: self.ex.amount_to_precision(norm, amount),
                )
            except ValueError as exc:
                logger.error(f"open_trade {sym}: {exc}")
                return False
            if size <= 0 or (min_amt > 0 and size < min_amt):
                logger.warning(f"⛔ Пропуск {sym}: размер {size} < min_lot {min_amt}")
                self._journal('REJECT_MIN_LOT', symbol=sym, side=side, entry=price)
                return False
            entry_params = {}
            if self.hedge_mode:
                entry_params['positionSide'] = "LONG" if side == "BUY" else "SHORT"
            if getattr(self, 'current_mode', 'limit') == 'limit':
                entry_params['timeInForce'] = 'GTC'
                entry_params['postOnly'] = True
                try:
                    res = self.ex.create_order(norm, 'limit', side.lower(), size, price, entry_params)
                except Exception:
                    entry_params.pop('postOnly', None)
                    res = self.ex.create_order(norm, 'limit', side.lower(), size, price, entry_params)
                    logger.info(f"Limit без postOnly {sym} (цена прошла уровень)")
                self._register_order(res.get('id'), sym)
                self.pending[sym] = {
                    'order_id': res.get('id'), 'side': side, 'price': price, 'sl': sl_price, 'tp': tp_price, 'size': size,
                    'zkey': data.get('zkey', f"{sym}|unknown"), 'strategy': data.get('strategy', 'MSNR_LIMIT'), 'ts': time.time()
                }
                self.last_signal_times[sym] = time.time()
                self._save_state()
                self.reject_stats["LIMIT_PLACED"] += 1
                logger.info(f"⏳ Limit placed {side} {sym} @ {price} | ID {res.get('id')}")
                self.send_tg(f"[LIMIT⏳] {side} {sym} @ {price:.4f}\nSL:{sl_price:.4f} TP:{tp_price:.4f}")
                return True
            order = self.ex.create_order(norm, 'market', side.lower(), size, params=entry_params)
            fill_price = float(order.get('average') or order.get('price') or price)
            sl_id, rest, tp1 = self._place_bracket(sym, side, size, fill_price, sl_price, tp_price)
            self.last_signal_times[sym] = time.time()
            self.traded_zones_today.add(data.get('zkey', f"{sym}|unknown"))
            risk0 = abs(fill_price - sl_price)
            self.open_trades[sym] = {
                'side': side, 'entry': fill_price, 'sl': sl_price, 'tp': tp_price, 'size': size, 'sl_order_id': sl_id,
                'size_rest': rest, 'partial_done': False, 'tp1_price': tp1, 'risk0': risk0, 'be_done': False, 'opened_at': time.time(),
                'strategy': data.get('strategy', 'MSNR'),
                'adx': data.get('adx', ''), 'adx_src': data.get('adx_src', ''), 'mode': data.get('mode', '')
            }
            self.checked_trades.pop(sym, None)
            self._save_state()
            self._journal('OPEN', symbol=sym, side=side, strategy=data.get('strategy'), zkey=data.get('zkey'), entry=fill_price, sl=sl_price, tp=tp_price, size=size, risk_usdt=round(size * sl_dist * fill_price, 2), adx=data.get('adx', ''), adx_src=data.get('adx_src', ''), mode=data.get('mode', ''))
            self.send_tg(f"[{data.get('strategy','MSNR')}] {side} {sym} @ {fill_price:.4f}\nSL:{sl_price:.4f} TP:{tp_price:.4f}")
            logger.info(f"✅ Market Open {side} {sym} | size {size} @ {fill_price}")
            return True
        except Exception as e:
            logger.error(f"open_trade CRITICAL {sym}: {e}")
            self.send_tg(f"⚠️ Ошибка открытия {sym}: {e}")
            return False

    def count_positions(self):
        try:
            self._positions_all()
            if not self._positions_cache.get('ok', True):
                logger.warning("count_positions: API fail — блокирую новые входы (fail-closed)")
                return self.max_positions
            return len(set(self.open_trades) | set(self.pending))
        except Exception as e:
            logger.warning(f"count_positions: {repr(e)} — fail-closed")
            return self.max_positions

    def _position_side_matches(self, position, side):
        if side not in {'BUY', 'SELL'}:
            return True
        expected = 'LONG' if side == 'BUY' else 'SHORT'
        actual = str(position.get('positionSide') or position.get('side') or '').upper()
        if not actual or actual == 'BOTH':
            return True
        return actual in {expected, 'BUY' if expected == 'LONG' else 'SELL'}

    def has_open_position(self, sym):
        if not self._tracked_symbol(sym):
            return False
        trade = self.open_trades.get(self._base(sym)) or self.pending.get(self._base(sym)) or {}
        data = self._positions_for(sym)
        if any(
            float(p.get('contracts', 0)) > 0.0001 and self._position_side_matches(p, trade.get('side'))
            for p in data
        ):
            return True
        if not self._positions_cache.get('ok', True):
            logger.warning(f"has_open_position {sym}: API fail — assume OPEN (fail-closed)")
            return True
        return False

    def run(self):
        logger.info("Bot started")
        while True:
            try:
                self._monitor_pending()
                self._manage_partial()
                self._manage_breakeven()
                self._manage_atr_trailing()
                self._manage_time_stop()
                self._monitor_closed_positions()
                open_positions = self.count_positions()
                for sym in self.symbols:
                    res = self.analyze(sym, open_positions)
                    if res:
                        if self.open_trade(res):
                            open_positions = self.count_positions()
                    time.sleep(1.0)
                if (datetime.now()-self.last_heartbeat).seconds >= 1800:
                    self._cleanup_cache()
                    bal = self.get_balance()
                    pos = self.count_positions()
                    logger.info(f"Heartbeat | Balance: {bal} | Positions: {pos} | Pending: {list(self.pending)} | Streak: {self.sl_streak}")
                    logger.info(f"Rejected: {self.reject_stats}")
                    logger.info(f"Zones used: {len(self.traded_zones_today)}")
                    self.send_tg(f"Heartbeat MSNR v1.9.6\nBalance: {bal if bal is not None else 'N/A (API error)'} USDT | Pos: {pos} | SL streak: {self.sl_streak}")
                    self.last_heartbeat = datetime.now()
                    self.sync_server_time()
                    self._save_state()
                time.sleep(self.scan_interval)
            except KeyboardInterrupt:
                self._graceful_shutdown(); break
            except Exception as e:
                logger.error(f"Loop error: {e}")
                time.sleep(60)

if __name__ == "__main__":
    MSNRBot().run()
