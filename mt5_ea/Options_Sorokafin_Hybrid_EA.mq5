#property copyright "Options Sorokafin Hybrid research EA"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

input group "=== Research ==="
input bool InpEnableTrading = false;
input bool InpValidationApproved = false;
input bool InpSimulatedTrading = true;
input int InpPositionSyncTimeoutSec = 300;
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_H1;
input int InpAtrPeriod = 14;

input group "=== Option map ==="
input int InpMaxDataAgeMinutes = 90;
input int InpServerUtcOffsetHours = 0;
input bool InpRequireOiBias = false;
input double InpWallZoneATR = 0.75;
input double InpMinRewardToStop = 1.5;
input double InpTargetR = 1.75;
input double InpStopBufferATR = 0.5;
input double InpMaxPainBufferATR = 0.15;
input double InpPartialCloseRatio = 0.60;
input double InpTrailATR = 1.5;
input double InpTrailThrottleSec = 2.5;

input group "=== Sorokafin triggers ==="
input bool InpEnableLiquiditySweep = true;
input bool InpEnableCubeBreak = true;
input int InpFractalBars = 5;
input double InpImpulseMinATR = 1.0;

input group "=== Gamma squeeze ==="
input double InpGammaSqueezeRangeATR = 2.0;
input double InpGammaSqueezeVolumeRatio = 2.0;
input int InpGammaSqueezeLookback = 20;

input group "=== Risk ==="
input double InpRiskPercent = 0.5;
input double InpMaxSpreadPoints = 60.0;
input double InpMaxDailyLossPct = 2.0;
input double InpMaxDrawdownPct = 10.0;
input int InpMaxPositions = 1;
input ulong InpMagicNumber = 20269930;
input int InpDeviationPoints = 30;

struct OptionMap
{
   bool valid;
   string symbol;
   datetime updated;
   double call_wall;
   double put_wall;
   double max_pain;
   long call_oi;
   long put_oi;
   string bias;
   string source;
};

struct HybridPosition
{
   bool active;
   bool partial_done;
   ulong ticket;
   int direction;
   double entry;
   double stop;
   double target;
   double volume;
   string comment;
};

struct SignalSetup
{
   bool valid;
   int direction;
   double entry;
   double stop;
   double target;
   double volume;
   double atr;
   string trigger;
};

OptionMap g_option_map;
HybridPosition g_position;
CTrade trade;

void WriteTradeLog(string action, string comment, double volume, double entry, double exit_price, double sl, double tp, double pnl, bool pnl_valid);

int g_atr_handle = INVALID_HANDLE;
datetime g_last_signal_bar = 0;
datetime g_last_trail_tick = 0;
datetime g_position_request_time = 0;
double g_day_start_equity = 0.0;
double g_peak_balance = 0.0;
string g_risk_day = "";

int CandleColor(MqlRates &rates[], int index)
{
   if(rates[index].close > rates[index].open) return 1;
   if(rates[index].close < rates[index].open) return -1;
   return 0;
}

double BodyLow(MqlRates &rates[], int index)
{
   return MathMin(rates[index].open, rates[index].close);
}

double BodyHigh(MqlRates &rates[], int index)
{
   return MathMax(rates[index].open, rates[index].close);
}

string CleanSymbol(string sym)
{
   string s = sym;
   StringToUpper(s);
   if(StringFind(s, "EURUSD") >= 0) return "EURUSD";
   if(StringFind(s, "GBPUSD") >= 0) return "GBPUSD";
   if(StringFind(s, "USDCAD") >= 0) return "USDCAD";
   if(StringFind(s, "XAUUSD") >= 0 || StringFind(s, "GOLD") >= 0 || StringFind(s, "GC") >= 0) return "XAUUSD";
   return s;
}

bool SourceAllowed(string source)
{
   if(StringFind(source, "ERROR") >= 0 || StringFind(source, "NO_DATA") >= 0) return false;
   return StringFind(source, "CME_PUBLIC") == 0 || StringFind(source, "CME_LIVE") == 0 || StringFind(source, "YAHOO_ETF") == 0;
}

bool KnownBias(string bias)
{
   return bias == "CALL_OI_GT_PUT" || bias == "PUT_OI_GT_CALL" || bias == "OI_BALANCED";
}

bool IsDigits(string text)
{
   if(StringLen(text) == 0) return false;
   for(int i = 0; i < StringLen(text); i++)
   {
      string c = StringSubstr(text, i, 1);
      if(StringFind("0123456789", c) < 0) return false;
   }
   return true;
}

bool ParseDouble(string text, double &value)
{
   if(StringLen(text) == 0) return false;
   int dots = 0;
   int signs = 0;
   for(int i = 0; i < StringLen(text); i++)
   {
      string c = StringSubstr(text, i, 1);
      if(c == ".")
      {
         dots++;
         if(dots > 1) return false;
      }
      else if(c == "-" || c == "+")
      {
         signs++;
         if(signs > 1 || i != 0) return false;
      }
      else if(StringFind("0123456789", c) < 0) return false;
   }
   value = StringToDouble(text);
   return MathIsValidNumber(value);
}

bool ParseLong(string text, long &value)
{
   double number = 0.0;
   if(!ParseDouble(text, number) || number < 0.0 || number != MathFloor(number)) return false;
   value = (long)number;
   return true;
}

bool ParseTimestamp(string text, datetime &value)
{
   if(StringLen(text) != 19) return false;
   if(StringSubstr(text, 4, 1) != "." || StringSubstr(text, 7, 1) != ".") return false;
   if(StringSubstr(text, 10, 1) != " " || StringSubstr(text, 13, 1) != ":" || StringSubstr(text, 16, 1) != ":") return false;
   if(!IsDigits(StringSubstr(text, 0, 4)) || !IsDigits(StringSubstr(text, 5, 2)) || !IsDigits(StringSubstr(text, 8, 2))) return false;
   if(!IsDigits(StringSubstr(text, 11, 2)) || !IsDigits(StringSubstr(text, 14, 2)) || !IsDigits(StringSubstr(text, 17, 2))) return false;
   value = StringToTime(text);
   return value > 0;
}

bool LoadOptionMap()
{
   g_option_map.valid = false;
   int h = FileOpen("cme_levels.csv", FILE_READ | FILE_CSV | FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_ANSI, ';');
   if(h == INVALID_HANDLE) return false;
   string target = CleanSymbol(_Symbol);
   bool header = true;
   bool found = false;
   while(!FileIsEnding(h))
   {
      string updated = FileReadString(h);
      string sym = FileReadString(h);
      string cme_code = FileReadString(h);
      string s_call = FileReadString(h);
      string s_put = FileReadString(h);
      string s_mp = FileReadString(h);
      string s_coi = FileReadString(h);
      string s_poi = FileReadString(h);
      string bias = FileReadString(h);
      string source = FileReadString(h);
      if(header)
      {
         header = false;
         continue;
      }
      if(StringLen(sym) == 0) continue;
      if(CleanSymbol(sym) != target) continue;
      if(found)
      {
         found = false;
         break;
      }
      found = true;
      OptionMap parsed;
      double call_wall = 0.0;
      double put_wall = 0.0;
      double max_pain = 0.0;
      long call_oi = 0;
      long put_oi = 0;
      datetime updated_time = 0;
      bool ok = true;
      if(StringLen(cme_code) == 0) ok = false;
      if(!ParseDouble(s_call, call_wall)) ok = false;
      if(!ParseDouble(s_put, put_wall)) ok = false;
      if(StringLen(s_mp) > 0)
      {
         if(!ParseDouble(s_mp, max_pain) || max_pain <= 0.0) ok = false;
      }
      if(!ParseLong(s_coi, call_oi)) ok = false;
      if(!ParseLong(s_poi, put_oi)) ok = false;
      if(!ParseTimestamp(updated, updated_time)) ok = false;
      if(!SourceAllowed(source) || !KnownBias(bias)) ok = false;
      if(call_wall <= 0.0 || put_wall <= 0.0 || max_pain < 0.0 || call_oi < 0 || put_oi < 0) ok = false;
      if(call_oi == 0 && put_oi == 0) ok = false;
      datetime now_utc = TimeCurrent() - InpServerUtcOffsetHours * 3600;
      if(updated_time <= 0 || now_utc - updated_time > InpMaxDataAgeMinutes * 60 || updated_time > now_utc + 300) ok = false;
      if(ok)
      {
         parsed.valid = true;
         parsed.symbol = target;
         parsed.updated = updated_time;
         parsed.call_wall = call_wall;
         parsed.put_wall = put_wall;
         parsed.max_pain = max_pain;
         parsed.call_oi = call_oi;
         parsed.put_oi = put_oi;
         parsed.bias = bias;
         parsed.source = source;
         g_option_map = parsed;
      }
      break;
   }
   FileClose(h);
   return g_option_map.valid;
}

double ReadATR(int shift)
{
   if(shift < 0) return 0.0;
   if(g_atr_handle == INVALID_HANDLE)
   {
      g_atr_handle = iATR(_Symbol, InpTimeframe, InpAtrPeriod);
      if(g_atr_handle == INVALID_HANDLE) return 0.0;
   }
   double atr[];
   ArraySetAsSeries(atr, true);
   if(CopyBuffer(g_atr_handle, 0, shift, 1, atr) != 1) return 0.0;
   return atr[0] > 0.0 ? atr[0] : 0.0;
}

string StateKey(string suffix)
{
   return StringFormat("OPTIONS_HYBRID_%I64u_%I64u_%s_%s", (ulong)InpMagicNumber, (ulong)AccountInfoInteger(ACCOUNT_LOGIN), _Symbol, suffix);
}

void SaveRiskState()
{
   GlobalVariableSet(StateKey("DAY_START_EQUITY"), g_day_start_equity);
   GlobalVariableSet(StateKey("PEAK_BALANCE"), g_peak_balance);
   GlobalVariableSet(StateKey("LAST_SIGNAL_BAR"), (double)g_last_signal_bar);
   datetime day = StringToTime(g_risk_day);
   if(day > 0) GlobalVariableSet(StateKey("RISK_DAY"), (double)day);
}

void LoadRiskState()
{
   string key = StateKey("RISK_DAY");
   if(GlobalVariableCheck(key)) g_risk_day = TimeToString((datetime)GlobalVariableGet(key), TIME_DATE);
   key = StateKey("DAY_START_EQUITY");
   if(GlobalVariableCheck(key))
   {
      double value = GlobalVariableGet(key);
      if(value > 0.0) g_day_start_equity = value;
   }
   key = StateKey("PEAK_BALANCE");
   if(GlobalVariableCheck(key))
   {
      double value = GlobalVariableGet(key);
      if(value > 0.0) g_peak_balance = value;
   }
   key = StateKey("LAST_SIGNAL_BAR");
   if(GlobalVariableCheck(key))
   {
      datetime value = (datetime)GlobalVariableGet(key);
      if(value > 0) g_last_signal_bar = value;
   }
}

void ResetRiskState()
{
   g_day_start_equity = AccountInfoDouble(ACCOUNT_EQUITY);
   g_peak_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   g_risk_day = TimeToString(TimeCurrent(), TIME_DATE);
}

void UpdateRiskState()
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   string day = TimeToString(TimeCurrent(), TIME_DATE);
   if(day != g_risk_day || g_day_start_equity <= 0.0)
   {
      g_risk_day = day;
      g_day_start_equity = equity;
      SaveRiskState();
   }
   if(g_peak_balance <= 0.0 || balance > g_peak_balance)
   {
      g_peak_balance = balance;
      SaveRiskState();
   }
}

bool CheckRiskLimits()
{
   UpdateRiskState();
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   if(equity <= 0.0 || balance <= 0.0 || g_day_start_equity <= 0.0 || g_peak_balance <= 0.0) return false;
   double daily_loss = (g_day_start_equity - equity) / g_day_start_equity * 100.0;
   double drawdown = (g_peak_balance - balance) / g_peak_balance * 100.0;
   return daily_loss < InpMaxDailyLossPct && drawdown < InpMaxDrawdownPct;
}

int CountEAPositions()
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber) count++;
   }
   return count;
}

bool HasEAOrders()
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong ticket = OrderGetTicket(i);
      if(ticket > 0 && OrderGetInteger(ORDER_MAGIC) == InpMagicNumber) return true;
   }
   return false;
}

bool SymbolTradeAllowed()
{
   long mode = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_MODE);
   return mode != SYMBOL_TRADE_MODE_DISABLED && mode != SYMBOL_TRADE_MODE_CLOSEONLY;
}

bool SpreadAllowed()
{
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   if(point <= 0.0) return false;
   return (SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID)) / point <= InpMaxSpreadPoints;
}

bool TradingAllowed()
{
   if(MQLInfoInteger(MQL_TESTER)) return InpSimulatedTrading;
   return InpEnableTrading && InpValidationApproved;
}

bool CanOpen()
{
   return TradingAllowed() && SymbolTradeAllowed() && CheckRiskLimits() && SpreadAllowed() && CountEAPositions() < InpMaxPositions && !HasEAOrders() && !g_position.active && StringLen(g_position.comment) == 0 && g_option_map.valid;
}

int ChooseFillingMode(string sym)
{
   long mode = SymbolInfoInteger(sym, SYMBOL_FILLING_MODE);
   if((mode & SYMBOL_FILLING_IOC) != 0) return (int)ORDER_FILLING_IOC;
   if((mode & SYMBOL_FILLING_FOK) != 0) return (int)ORDER_FILLING_FOK;
   return (int)ORDER_FILLING_RETURN;
}

int GetVolumeDigits(double step)
{
   for(int digits = 0; digits <= 8; digits++)
      if(NormalizeDouble(step, digits) == step) return digits;
   return 8;
}

bool NormalizeVolume(string sym, double requested, double &volume)
{
   double minimum = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double maximum = SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX);
   double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
   if(minimum <= 0.0 || maximum < minimum || step <= 0.0 || requested < minimum) return false;
   volume = NormalizeDouble(MathFloor(requested / step) * step, GetVolumeDigits(step));
   volume = MathMin(volume, maximum);
   return volume >= minimum && volume <= maximum;
}

double CalculateVolume(int direction, double entry, double stop)
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0.0 || entry <= 0.0 || stop <= 0.0 || MathAbs(entry - stop) <= 0.0) return 0.0;
   ENUM_ORDER_TYPE order_type = ORDER_TYPE_BUY;
   if(direction < 0) order_type = ORDER_TYPE_SELL;
   double profit = 0.0;
   if(!OrderCalcProfit(order_type, _Symbol, 1.0, entry, stop, profit)) return 0.0;
   double risk_per_lot = MathAbs(profit);
   if(risk_per_lot <= 0.0) return 0.0;
   double risk_money = equity * InpRiskPercent / 100.0;
   double requested = risk_money / risk_per_lot;
   double volume = 0.0;
   if(!NormalizeVolume(_Symbol, requested, volume)) return 0.0;
   return volume;
}

double MinimumStopDistance(string sym)
{
   double point = SymbolInfoDouble(sym, SYMBOL_POINT);
   long stops_level = SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL);
   double spread = SymbolInfoDouble(sym, SYMBOL_ASK) - SymbolInfoDouble(sym, SYMBOL_BID);
   return MathMax((double)stops_level * point, spread);
}

bool ValidLevels(int direction, double entry, double sl, double tp)
{
   if(entry <= 0.0 || sl <= 0.0 || tp <= 0.0) return false;
   double minimum = MinimumStopDistance(_Symbol);
   if(direction > 0)
      return sl < entry && tp > entry && entry - sl >= minimum && tp - entry >= minimum;
   return sl > entry && tp < entry && sl - entry >= minimum && entry - tp >= minimum;
}

bool AcceptedRetcode(uint retcode)
{
   return retcode == TRADE_RETCODE_DONE || retcode == TRADE_RETCODE_DONE_PARTIAL || retcode == TRADE_RETCODE_PLACED;
}

bool SendMarket(int direction, double volume, double sl, double tp, string comment)
{
   if(!CanOpen()) return false;
   int filling = ChooseFillingMode(_Symbol);
   trade.SetTypeFilling((ENUM_ORDER_TYPE_FILLING)filling);
   trade.SetExpertMagicNumber(InpMagicNumber);
   trade.SetDeviationInPoints(InpDeviationPoints);
   bool sent = direction > 0 ? trade.Buy(volume, _Symbol, 0.0, sl, tp, comment) : trade.Sell(volume, _Symbol, 0.0, sl, tp, comment);
   bool accepted = sent && AcceptedRetcode(trade.ResultRetcode());
   if(accepted) WriteTradeLog("SIGNAL", comment, volume, 0.0, 0.0, sl, tp, 0.0, false);
   return accepted;
}

void WriteTradeLog(string action, string comment, double volume, double entry, double exit_price, double sl, double tp, double pnl, bool pnl_valid)
{
   int handle = FileOpen("Options_Sorokafin_Trades.csv", FILE_READ | FILE_WRITE | FILE_CSV | FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_ANSI, ';');
   if(handle == INVALID_HANDLE) return;
   FileSeek(handle, 0, SEEK_END);
   if(FileTell(handle) == 0)
      FileWrite(handle, "time_server", "action", "comment", "volume", "entry_price", "exit_price", "sl", "tp", "pnl_usdt");
   FileWrite(handle,
             TimeToString(TimeCurrent(), TIME_DATE | TIME_MINUTES),
             action,
             comment,
             StringFormat("%.8f", volume),
             StringFormat("%.8f", entry),
             StringFormat("%.8f", exit_price),
             StringFormat("%.8f", sl),
             StringFormat("%.8f", tp),
             pnl_valid ? StringFormat("%.2f", pnl) : "");
   FileClose(handle);
}

ulong FindPositionByComment(string comment)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber && PositionGetString(POSITION_COMMENT) == comment)
      {
         PositionSelectByTicket(ticket);
         return ticket;
      }
   }
   return 0;
}

void LogClosedPosition(HybridPosition &state)
{
   double close_price = 0.0;
   double pnl = 0.0;
   bool pnl_valid = false;
   if(HistorySelectByPosition(state.ticket))
   {
      int total = HistoryDealsTotal();
      for(int i = 0; i < total; i++)
      {
         ulong deal = HistoryDealGetTicket(i);
         if(deal == 0) continue;
         long entry_type = HistoryDealGetInteger(deal, DEAL_ENTRY);
         if(entry_type != DEAL_ENTRY_OUT && entry_type != DEAL_ENTRY_OUT_BY) continue;
         close_price = HistoryDealGetDouble(deal, DEAL_PRICE);
         ENUM_ORDER_TYPE close_type = ORDER_TYPE_SELL;
         if(state.direction < 0) close_type = ORDER_TYPE_BUY;
         pnl_valid = OrderCalcProfit(close_type, _Symbol, state.volume, state.entry, close_price, pnl);
         break;
      }
   }
   WriteTradeLog("CLOSE", state.comment, state.volume, state.entry, close_price, state.stop, state.target, pnl, pnl_valid);
}

bool ClosePositionTicket(ulong ticket, string reason)
{
   if(!PositionSelectByTicket(ticket)) return false;
   double volume = PositionGetDouble(POSITION_VOLUME);
   double entry = PositionGetDouble(POSITION_PRICE_OPEN);
   double sl = PositionGetDouble(POSITION_SL);
   double tp = PositionGetDouble(POSITION_TP);
   string comment = PositionGetString(POSITION_COMMENT);
   int direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
   double exit_price = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double pnl = 0.0;
   ENUM_ORDER_TYPE close_type = ORDER_TYPE_SELL;
   if(direction < 0) close_type = ORDER_TYPE_BUY;
   bool pnl_valid = OrderCalcProfit(close_type, _Symbol, volume, entry, exit_price, pnl);
   bool closed = trade.PositionClose(ticket);
   if(closed) WriteTradeLog(reason, comment, volume, entry, exit_price, sl, tp, pnl, pnl_valid);
   return closed;
}

bool ClosePartialPosition(ulong ticket, double requested)
{
   if(!PositionSelectByTicket(ticket)) return false;
   double current = PositionGetDouble(POSITION_VOLUME);
   double minimum = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(current <= 0.0 || minimum <= 0.0 || step <= 0.0) return false;
   double partial = requested;
   if(partial < minimum && current >= minimum * 2.0) partial = minimum;
   double normalized = 0.0;
   if(!NormalizeVolume(_Symbol, partial, normalized)) return false;
   if(current - normalized < minimum) return false;
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
   {
      bool closed = trade.PositionClosePartial(ticket, normalized);
      uint partial_retcode = trade.ResultRetcode();
      return closed && (partial_retcode == TRADE_RETCODE_DONE || partial_retcode == TRADE_RETCODE_DONE_PARTIAL || partial_retcode == TRADE_RETCODE_PLACED);
   }
   int direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
   string comment = PositionGetString(POSITION_COMMENT) + "_REDUCE";
   bool sent = direction > 0 ? trade.Sell(normalized, _Symbol, 0.0, 0.0, 0.0, comment) : trade.Buy(normalized, _Symbol, 0.0, 0.0, 0.0, comment);
   uint market_retcode = trade.ResultRetcode();
   return sent && (market_retcode == TRADE_RETCODE_DONE || market_retcode == TRADE_RETCODE_DONE_PARTIAL || market_retcode == TRADE_RETCODE_PLACED);
}

void SavePositionState()
{
   GlobalVariableSet(StateKey("POS_ACTIVE"), g_position.active ? 1.0 : 0.0);
   GlobalVariableSet(StateKey("POS_PARTIAL"), g_position.partial_done ? 1.0 : 0.0);
   GlobalVariableSet(StateKey("POS_TICKET"), (double)g_position.ticket);
   GlobalVariableSet(StateKey("POS_DIRECTION"), g_position.direction);
   GlobalVariableSet(StateKey("POS_ENTRY"), g_position.entry);
   GlobalVariableSet(StateKey("POS_STOP"), g_position.stop);
   GlobalVariableSet(StateKey("POS_TARGET"), g_position.target);
   GlobalVariableSet(StateKey("POS_VOLUME"), g_position.volume);
}

void LoadPositionState()
{
   string key = StateKey("POS_ACTIVE");
   if(GlobalVariableCheck(key)) g_position.active = GlobalVariableGet(key) > 0.5;
   key = StateKey("POS_PARTIAL");
   if(GlobalVariableCheck(key)) g_position.partial_done = GlobalVariableGet(key) > 0.5;
   key = StateKey("POS_TICKET");
   if(GlobalVariableCheck(key)) g_position.ticket = (ulong)GlobalVariableGet(key);
   key = StateKey("POS_DIRECTION");
   if(GlobalVariableCheck(key)) g_position.direction = (int)GlobalVariableGet(key);
   key = StateKey("POS_ENTRY");
   if(GlobalVariableCheck(key)) g_position.entry = GlobalVariableGet(key);
   key = StateKey("POS_STOP");
   if(GlobalVariableCheck(key)) g_position.stop = GlobalVariableGet(key);
   key = StateKey("POS_TARGET");
   if(GlobalVariableCheck(key)) g_position.target = GlobalVariableGet(key);
   key = StateKey("POS_VOLUME");
   if(GlobalVariableCheck(key)) g_position.volume = GlobalVariableGet(key);
}

void SyncPosition()
{
   if(g_position.active)
   {
      if(g_position.ticket == 0)
      {
         g_position.active = false;
         g_position.comment = "";
         g_position_request_time = 0;
         SavePositionState();
      }
      else if(PositionSelectByTicket(g_position.ticket))
      {
         g_position.entry = PositionGetDouble(POSITION_PRICE_OPEN);
         g_position.volume = PositionGetDouble(POSITION_VOLUME);
         g_position.direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
         string actual_comment = PositionGetString(POSITION_COMMENT);
         if(StringLen(actual_comment) > 0) g_position.comment = actual_comment;
         double actual_stop = PositionGetDouble(POSITION_SL);
         double actual_target = PositionGetDouble(POSITION_TP);
         if(actual_stop > 0.0) g_position.stop = actual_stop;
         if(actual_target > 0.0 || g_position.partial_done) g_position.target = actual_target;
         g_position_request_time = 0;
         return;
      }
      else
      {
         LogClosedPosition(g_position);
         g_position.active = false;
         g_position.ticket = 0;
         g_position.comment = "";
         g_position_request_time = 0;
         SavePositionState();
      }
   }
   if(StringLen(g_position.comment) > 0)
   {
      ulong pending_ticket = FindPositionByComment(g_position.comment);
      if(pending_ticket > 0)
      {
         g_position.ticket = pending_ticket;
         g_position.active = true;
         g_position.direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
         g_position.entry = PositionGetDouble(POSITION_PRICE_OPEN);
         g_position.stop = PositionGetDouble(POSITION_SL);
         double pending_target = PositionGetDouble(POSITION_TP);
         if(pending_target > 0.0 || g_position.partial_done) g_position.target = pending_target;
         g_position.volume = PositionGetDouble(POSITION_VOLUME);
         g_position_request_time = 0;
         WriteTradeLog("OPEN", g_position.comment, g_position.volume, g_position.entry, g_position.entry, g_position.stop, g_position.target, 0.0, false);
         SavePositionState();
         return;
      }
      if(g_position_request_time > 0 && TimeCurrent() - g_position_request_time > InpPositionSyncTimeoutSec)
      {
         g_position.active = false;
         g_position.ticket = 0;
         g_position.comment = "";
         g_position_request_time = 0;
         SavePositionState();
      }
   }
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket <= 0 || PositionGetInteger(POSITION_MAGIC) != InpMagicNumber) continue;
      string comment = PositionGetString(POSITION_COMMENT);
      if(StringFind(comment, "SOROKAFIN_HYBRID_") != 0) continue;
      bool same_saved = g_position.ticket > 0 && g_position.ticket == ticket;
      if(PositionSelectByTicket(ticket))
      {
         if(!same_saved)
         {
            g_position.partial_done = false;
            g_position.direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
            g_position.entry = PositionGetDouble(POSITION_PRICE_OPEN);
            g_position.stop = PositionGetDouble(POSITION_SL);
            g_position.target = PositionGetDouble(POSITION_TP);
         }
         g_position.ticket = ticket;
         g_position.active = true;
         g_position.comment = comment;
         g_position.volume = PositionGetDouble(POSITION_VOLUME);
         g_position_request_time = 0;
         WriteTradeLog("OPEN", comment, g_position.volume, g_position.entry, g_position.entry, g_position.stop, g_position.target, 0.0, false);
         SavePositionState();
         return;
      }
   }
}

void ManagePosition()
{
   if(!g_position.active) return;
   if(!PositionSelectByTicket(g_position.ticket)) return;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double close_price = g_position.direction > 0 ? bid : ask;
   if(g_position.partial_done || g_position.target <= 0.0) return;
   bool targeted = g_position.direction > 0 ? close_price >= g_position.target : close_price <= g_position.target;
   if(!targeted) return;
   double volume = PositionGetDouble(POSITION_VOLUME);
   if(ClosePartialPosition(g_position.ticket, volume * InpPartialCloseRatio))
   {
      WriteTradeLog("PARTIAL", g_position.comment, volume * InpPartialCloseRatio, g_position.entry, close_price, g_position.stop, g_position.target, 0.0, false);
      ulong remaining_ticket = FindPositionByComment(g_position.comment);
      if(remaining_ticket == 0) remaining_ticket = g_position.ticket;
      g_position.ticket = remaining_ticket;
      g_position.partial_done = true;
      g_position.stop = g_position.entry;
      g_position.target = 0.0;
      if(PositionSelectByTicket(remaining_ticket))
      {
         g_position.volume = PositionGetDouble(POSITION_VOLUME);
         trade.PositionModify(remaining_ticket, g_position.entry, 0.0);
      }
      SavePositionState();
   }
   else
   {
      ClosePositionTicket(g_position.ticket, "CLOSE");
      g_position.active = false;
      g_position.ticket = 0;
      g_position.comment = "";
      g_position_request_time = 0;
      SavePositionState();
   }
}

void TrailOne()
{
   if(!g_position.active || !g_position.partial_done || InpTrailATR <= 0.0) return;
   if(InpTrailThrottleSec > 0.0 && g_last_trail_tick > 0 && (double)(TimeCurrent() - g_last_trail_tick) < InpTrailThrottleSec) return;
   g_last_trail_tick = TimeCurrent();
   double atr = ReadATR(1);
   if(atr <= 0.0) return;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double price = g_position.direction > 0 ? bid : ask;
   if(price <= 0.0 || !PositionSelectByTicket(g_position.ticket)) return;
   double candidate = g_position.direction > 0 ? price - atr * InpTrailATR : price + atr * InpTrailATR;
   if(g_position.direction > 0) candidate = MathMax(g_position.entry, candidate);
   else candidate = MathMin(g_position.entry, candidate);
   if(g_position.direction > 0 ? candidate <= g_position.stop : candidate >= g_position.stop) return;
   if(trade.PositionModify(g_position.ticket, candidate, 0.0) && AcceptedRetcode(trade.ResultRetcode()))
   {
      g_position.stop = candidate;
      SavePositionState();
   }
}

bool LiquiditySweep(MqlRates &rates[], double wall, int direction, double atr)
{
   if(ArraySize(rates) < InpFractalBars + 3 || atr <= 0.0) return false;
   double impulse_range = rates[2].high - rates[2].low;
   if(impulse_range < InpImpulseMinATR * atr) return false;
   if(direction < 0)
   {
      if(CandleColor(rates, 2) <= 0 || rates[2].high <= wall || rates[1].close >= wall) return false;
      double fractal_high = rates[3].high;
      for(int j = 4; j <= InpFractalBars + 2; j++) fractal_high = MathMax(fractal_high, rates[j].high);
      return rates[2].high > fractal_high;
   }
   if(CandleColor(rates, 2) >= 0 || rates[2].low >= wall || rates[1].close <= wall) return false;
   double fractal_low = rates[3].low;
   for(int j = 4; j <= InpFractalBars + 2; j++) fractal_low = MathMin(fractal_low, rates[j].low);
   return rates[2].low < fractal_low;
}

bool BearishEngulfing(MqlRates &rates[], int current, int previous)
{
   return CandleColor(rates, previous) > 0 && CandleColor(rates, current) < 0 && BodyHigh(rates, current) >= BodyHigh(rates, previous) && BodyLow(rates, current) <= BodyLow(rates, previous);
}

bool BullishEngulfing(MqlRates &rates[], int current, int previous)
{
   return CandleColor(rates, previous) < 0 && CandleColor(rates, current) > 0 && BodyLow(rates, current) <= BodyLow(rates, previous) && BodyHigh(rates, current) >= BodyHigh(rates, previous);
}

bool CubeBreak(MqlRates &rates[], double wall, int direction)
{
   if(ArraySize(rates) < 4) return false;
   if(direction < 0)
   {
      if(!BearishEngulfing(rates, 2, 3) || rates[2].high < wall) return false;
      return CandleColor(rates, 1) < 0 && rates[1].low < rates[2].low && rates[1].close < rates[2].low;
   }
   if(!BullishEngulfing(rates, 2, 3) || rates[2].low > wall) return false;
   return CandleColor(rates, 1) > 0 && rates[1].high > rates[2].high && rates[1].close > rates[2].high;
}

bool GammaSqueeze(MqlRates &rates[], double wall, int direction, double atr)
{
   if(ArraySize(rates) < 4 || atr <= 0.0 || InpGammaSqueezeRangeATR <= 0.0) return false;
   bool broken = direction < 0 ? rates[2].high > wall : rates[2].low < wall;
   if(!broken) return false;
   double impulse_range = rates[2].high - rates[2].low;
   if(impulse_range <= InpGammaSqueezeRangeATR * atr) return false;
   if(InpGammaSqueezeVolumeRatio <= 0.0) return true;
   double volume_sum = 0.0;
   int count = 0;
   for(int j = 3; j < ArraySize(rates) && count < InpGammaSqueezeLookback; j++)
   {
      volume_sum += rates[j].tick_volume;
      count++;
   }
   if(count < InpGammaSqueezeLookback || volume_sum <= 0.0) return true;
   double average_volume = volume_sum / count;
   return rates[2].tick_volume > average_volume * InpGammaSqueezeVolumeRatio;
}

int OptionZoneDirection(double bid, double ask, double atr)
{
   double middle = (bid + ask) * 0.5;
   double zone = atr * InpWallZoneATR;
   bool short_zone = middle >= g_option_map.call_wall - zone;
   bool long_zone = middle <= g_option_map.put_wall + zone;
   if(short_zone == long_zone) return 0;
   return short_zone ? -1 : 1;
}

bool OiBiasAllowed(int direction, string bias)
{
   if(!InpRequireOiBias) return true;
   if(direction < 0) return bias == "CALL_OI_GT_PUT";
   return bias == "PUT_OI_GT_CALL";
}

double NaturalTarget(int direction, double entry, double atr, bool &available)
{
   available = false;
   double buffer = InpMaxPainBufferATR * atr;
   double candidate = 0.0;
   if(g_option_map.max_pain > 0.0)
   {
      if(direction < 0 && g_option_map.max_pain < entry)
      {
         candidate = g_option_map.max_pain + buffer;
         available = true;
      }
      else if(direction > 0 && g_option_map.max_pain > entry)
      {
         candidate = g_option_map.max_pain - buffer;
         available = true;
      }
   }
   if(!available)
   {
      double opposite = direction < 0 ? g_option_map.put_wall : g_option_map.call_wall;
      if(direction < 0 && opposite < entry)
      {
         candidate = opposite + buffer;
         available = true;
      }
      else if(direction > 0 && opposite > entry)
      {
         candidate = opposite - buffer;
         available = true;
      }
   }
   return candidate;
}

bool BuildSignal(SignalSetup &signal)
{
   signal.valid = false;
   if(!CanOpen()) return false;
   double atr = ReadATR(1);
   if(atr <= 0.0) return false;
   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(_Symbol, InpTimeframe, 0, 200, rates);
   if(copied < InpFractalBars + 3) return false;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(bid <= 0.0 || ask <= 0.0) return false;
   int zone = OptionZoneDirection(bid, ask, atr);
   if(zone == 0 || !OiBiasAllowed(zone, g_option_map.bias)) return false;
   double wall = zone < 0 ? g_option_map.call_wall : g_option_map.put_wall;
   if(GammaSqueeze(rates, wall, zone, atr)) return false;
   bool triggered = false;
   string trigger = "";
   if(InpEnableLiquiditySweep && LiquiditySweep(rates, wall, zone, atr))
   {
      triggered = true;
      trigger = "LIQUIDITY_SWEEP";
   }
   if(!triggered && InpEnableCubeBreak && CubeBreak(rates, wall, zone))
   {
      triggered = true;
      trigger = "CUBE_BREAK";
   }
   if(!triggered) return false;
   int direction = zone;
   double entry = direction > 0 ? ask : bid;
   double stop = direction > 0 ? rates[2].low - InpStopBufferATR * atr : rates[2].high + InpStopBufferATR * atr;
   double risk = MathAbs(entry - stop);
   if(risk <= 0.0) return false;
   bool natural_available = false;
   double natural = NaturalTarget(direction, entry, atr, natural_available);
   double target = 0.0;
   if(natural_available)
   {
      double reward = direction > 0 ? natural - entry : entry - natural;
      if(reward < InpMinRewardToStop * risk) return false;
      target = natural;
   }
   else target = entry + direction * InpTargetR * risk;
   if(!ValidLevels(direction, entry, stop, target)) return false;
   double volume = CalculateVolume(direction, entry, stop);
   if(volume <= 0.0) return false;
   signal.valid = true;
   signal.direction = direction;
   signal.entry = entry;
   signal.stop = stop;
   signal.target = target;
   signal.volume = volume;
   signal.atr = atr;
   signal.trigger = trigger;
   return true;
}

void EnterSignal(SignalSetup &signal)
{
   string comment = StringFormat("SOROKAFIN_HYBRID_%I64u_%I64u", (ulong)InpMagicNumber, (ulong)TimeCurrent());
   if(!SendMarket(signal.direction, signal.volume, signal.stop, signal.target, comment)) return;
   g_position.active = false;
   g_position.partial_done = false;
   g_position.ticket = 0;
   g_position.direction = signal.direction;
   g_position.entry = signal.entry;
   g_position.stop = signal.stop;
   g_position.target = signal.target;
   g_position.volume = signal.volume;
   g_position.comment = comment;
   g_position_request_time = TimeCurrent();
   SavePositionState();
}

bool IsNewBar()
{
   datetime current = iTime(_Symbol, InpTimeframe, 0);
   if(current == g_last_signal_bar) return false;
   g_last_signal_bar = current;
   return true;
}

void ClearVisuals()
{
   int total = ObjectsTotal(0);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i);
      if(StringFind(name, "OPTIONS_HYBRID_") == 0) ObjectDelete(0, name);
   }
}

int OnInit()
{
   if((InpTimeframe != PERIOD_H1 && InpTimeframe != PERIOD_H4) || InpAtrPeriod < 1 || InpMaxDataAgeMinutes < 1 || InpPositionSyncTimeoutSec < 1 ||
      InpServerUtcOffsetHours < -12 || InpServerUtcOffsetHours > 14 || InpWallZoneATR <= 0.0 ||
      InpMinRewardToStop <= 0.0 || InpTargetR <= 0.0 || InpStopBufferATR < 0.0 || InpMaxPainBufferATR < 0.0 ||
      InpPartialCloseRatio <= 0.0 || InpPartialCloseRatio >= 1.0 || InpTrailATR < 0.0 || InpTrailThrottleSec < 0.0 ||
      InpFractalBars < 1 || InpImpulseMinATR <= 0.0 || InpGammaSqueezeRangeATR < 0.0 ||
      InpGammaSqueezeVolumeRatio < 0.0 || InpGammaSqueezeLookback < 5 || InpRiskPercent <= 0.0 ||
      InpMaxSpreadPoints <= 0.0 || InpMaxDailyLossPct <= 0.0 || InpMaxDrawdownPct <= 0.0 || InpMaxPositions < 1)
   {
      Print("Options Sorokafin Hybrid: invalid input parameters");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(!SymbolSelect(_Symbol, true))
   {
      Print("Options Sorokafin Hybrid: symbol is not selected");
      return INIT_FAILED;
   }
   trade.SetExpertMagicNumber(InpMagicNumber);
   trade.SetDeviationInPoints(InpDeviationPoints);
   g_last_signal_bar = 0;
   g_last_trail_tick = 0;
   g_position_request_time = 0;
   ResetRiskState();
   LoadRiskState();
   LoadPositionState();
   if(!InpEnableTrading || !InpValidationApproved) Print("Options Sorokafin Hybrid: RESEARCH ONLY; live orders blocked, tester simulation allowed");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   SaveRiskState();
   SavePositionState();
   if(g_atr_handle != INVALID_HANDLE)
   {
      IndicatorRelease(g_atr_handle);
      g_atr_handle = INVALID_HANDLE;
   }
   ClearVisuals();
   ChartRedraw(0);
   Print("Options Sorokafin Hybrid stopped");
}

void OnTick()
{
   UpdateRiskState();
   bool options_ok = LoadOptionMap();
   SyncPosition();
   ManagePosition();
   TrailOne();
   if(!IsNewBar() || !options_ok) return;
   SaveRiskState();
   SignalSetup signal;
   if(BuildSignal(signal)) EnterSignal(signal);
}
