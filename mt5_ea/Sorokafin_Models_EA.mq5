#property copyright "Sorokafin Models research EA"
#property version "2.30"
#property strict

#include <Trade/Trade.mqh>

input group "=== Models ==="
input bool InpEnableCross = true;
input bool InpEnableCube = true;
input bool InpEnableLiquidity = true;
input bool InpEnableReversal = false;
input bool InpCrossEntryUseOpen = false;
input double InpCrossMinBodyATR = 0.0;
input double InpCrossStopBufferATR = 0.0;
input double InpCrossTPR = 3.75;
input double InpReversalTargetR = 2.5;
input double InpReversalStopR = 1.0;
input bool InpCubeUseLimit = false;
input double InpCubeMinBodyATR = 0.0;
input double InpCubeRewardMultiple = 1.75;
input double InpCubeStopBufferATR = 0.5;
input double InpCubeTrailATR = 0.0;
input int InpCubeMaxWaitBars = 12;
input bool InpLiquidityUseWick = false;
input double InpLiquidityImpulseATR = 1.5;
input double InpLiquidityRewardMultiple = 1.5;
input int InpLiquidityFractalBars = 5;
input double InpLiquidityStopBufferATR = 0.25;
input int InpLiquidityMaxWaitBars = 12;
input double InpLiquidityTrailATR = 1.5;
input double InpPartialCloseRatio = 0.60;
input double InpPartialBeBufferATR = 0.25;
input double InpLiquidityMinRR = 1.25;
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_H1;
input int InpAtrPeriod = 14;

input group "=== Filters ==="
input bool InpUseSessionFilter = true;
input int InpSessionStartHour = 8;
input int InpSessionEndHour = 19;
input int InpTrendEmaPeriod = 100;

input group "=== Logging / Visual ==="
input int InpMaxVisualObjects = 10;
input double InpTrailThrottleSec = 2.5;

input group "=== Risk ==="
input double InpRiskPercent = 1.0;
input double InpMaxSpreadPoints = 50.0;
input double InpMaxDailyLossPct = 2.0;
input double InpMaxDrawdownPct = 10.0;
input int InpMaxPositions = 1;
input ulong InpMagicNumber = 20269923;
input int InpDeviationPoints = 30;
input int InpOrderExpiryMinutes = 180;

CTrade trade;

struct CrossPos
{
   ulong ticket;
   bool active;
   bool partial_done;
   int direction;
   double entry;
   double sl;
   double tp;
   double volume;
   double risk;
   double breakout_level;
   string comment;
};

struct CubePending
{
   bool active;
   int direction;
   double stop;
   double target_offset;
   datetime created;
   string comment;
};

struct CubePos
{
   ulong ticket;
   bool active;
   bool partial_done;
   int direction;
   double entry;
   double stop;
   double target;
   double trail;
   double volume;
   string comment;
};

struct CrossPending
{
   bool active;
   int direction;
   double stop;
   double risk;
   double breakout_level;
   datetime created;
   string comment;
};

struct LiquidityPending
{
   bool active;
   int direction;
   double stop;
   double target_offset;
   datetime created;
   string comment;
};

struct LiquidityPos
{
   ulong ticket;
   bool active;
   bool partial_done;
   int direction;
   double entry;
   double stop;
   double target;
   double trail;
   double partial_price;
   double partial_atr;
   bool be_ready;
   double volume;
   string comment;
};

struct ReversalRequest
{
   bool active;
   int direction;
   double level;
   double risk;
   double volume;
};

CrossPos g_cross_positions[];
CubePos g_cube_positions[];
LiquidityPos g_liquidity_positions[];
CrossPending g_cross_pending_info;
CubePending g_cube_pending_info;
LiquidityPending g_liquidity_pending_info;
ReversalRequest g_reversal_request;

bool g_reversal_used = false;

datetime g_last_signal_bar = 0;
double g_day_start_equity = 0.0;
double g_peak_balance = 0.0;
string g_risk_day = "";
int g_atr_handle = INVALID_HANDLE;
int g_ma_handle = INVALID_HANDLE;
datetime g_last_trail_tick = 0;

bool g_bear_setup = false;
bool g_bull_setup = false;
datetime g_bear_time = 0;
datetime g_bull_time = 0;
double g_bear_high = 0.0;
double g_bear_local = 0.0;
double g_bull_low = 0.0;
double g_bull_local = 0.0;

bool g_liq_short_setup = false;
bool g_liq_long_setup = false;
datetime g_liq_short_time = 0;
datetime g_liq_long_time = 0;
double g_liq_short_high = 0.0;
double g_liq_short_low = 0.0;
double g_liq_short_body_high = 0.0;
double g_liq_short_body_low = 0.0;
double g_liq_long_high = 0.0;
double g_liq_long_low = 0.0;
double g_liq_long_body_high = 0.0;
double g_liq_long_body_low = 0.0;
double g_liq_short_wave = 0.0;
double g_liq_long_wave = 0.0;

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

double GetATR(MqlRates &rates[], int index, int period)
{
   if(index <= 0 || period < 1 || period != InpAtrPeriod || ArraySize(rates) <= index) return 0.0;
   return ReadATR(index);
}

string StateKey(string suffix)
{
   return StringFormat("SOROKAFIN_%I64u_%I64u_%s_%s", (ulong)InpMagicNumber, (ulong)AccountInfoInteger(ACCOUNT_LOGIN), _Symbol, suffix);
}

void SaveRiskState()
{
   GlobalVariableSet(StateKey("DAY_START_EQUITY"), g_day_start_equity);
   GlobalVariableSet(StateKey("PEAK_BALANCE"), g_peak_balance);
   GlobalVariableSet(StateKey("LAST_SIGNAL_BAR"), (double)g_last_signal_bar);
   GlobalVariableSet(StateKey("REVERSAL_USED"), g_reversal_used ? 1.0 : 0.0);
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
   key = StateKey("REVERSAL_USED");
   if(GlobalVariableCheck(key)) g_reversal_used = GlobalVariableGet(key) > 0.5;
}

void ResetRiskState()
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   g_day_start_equity = equity;
   g_peak_balance = balance;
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

bool SessionAllowed()
{
   if(!InpUseSessionFilter) return true;
   MqlDateTime server_time;
   TimeToStruct(TimeCurrent(), server_time);
   int hour = server_time.hour;
   if(InpSessionStartHour == InpSessionEndHour) return true;
   if(InpSessionStartHour < InpSessionEndHour)
      return hour >= InpSessionStartHour && hour < InpSessionEndHour;
   return hour >= InpSessionStartHour || hour < InpSessionEndHour;
}

bool TrendAllowed(int direction)
{
   if(InpTrendEmaPeriod <= 0) return true;
   if(g_ma_handle == INVALID_HANDLE)
   {
      g_ma_handle = iMA(_Symbol, InpTimeframe, InpTrendEmaPeriod, 0, MODE_EMA, PRICE_CLOSE);
      if(g_ma_handle == INVALID_HANDLE) return false;
   }
   double ema[];
   ArraySetAsSeries(ema, true);
   if(CopyBuffer(g_ma_handle, 0, 1, 1, ema) != 1 || ema[0] <= 0.0) return false;
   double close = iClose(_Symbol, InpTimeframe, 1);
   if(close <= 0.0) return false;
   return direction > 0 ? close > ema[0] : close < ema[0];
}

double SystemATR()
{
   return ReadATR(0);
}

bool SpreadAllowed()
{
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   if(point <= 0.0) return false;
   return (SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID)) / point <= InpMaxSpreadPoints;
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

bool CanOpenBase()
{
   return SymbolTradeAllowed() && CheckRiskLimits() && SpreadAllowed() && CountEAPositions() < InpMaxPositions && !HasEAOrders() && !g_cross_pending_info.active && !g_cube_pending_info.active && !g_liquidity_pending_info.active;
}

bool CanOpen()
{
   return CanOpenBase() && !g_reversal_request.active;
}

int ChooseFillingMode(string sym)
{
   long mode = SymbolInfoInteger(sym, SYMBOL_FILLING_MODE);
   if((mode & SYMBOL_FILLING_IOC) != 0) return (int)ORDER_FILLING_IOC;
   if((mode & SYMBOL_FILLING_FOK) != 0) return (int)ORDER_FILLING_FOK;
   if((mode & SYMBOL_FILLING_RETURN) != 0) return (int)ORDER_FILLING_RETURN;
   return -1;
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

void WriteTradeLog(string action, string comment, double volume, double entry, double exit_price, double sl, double tp, double pnl, bool pnl_valid)
{
   int handle = FileOpen("Sorokafin_EA_Trades.csv", FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI, ";");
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

bool AcceptedRetcode(uint retcode)
{
   return retcode == TRADE_RETCODE_DONE || retcode == TRADE_RETCODE_DONE_PARTIAL || retcode == TRADE_RETCODE_PLACED;
}

bool SendPending(int direction, double volume, double price, double sl, double tp, string comment, ulong &order_ticket)
{
   if(!SessionAllowed() || !TrendAllowed(direction)) return false;
   int filling = ChooseFillingMode(_Symbol);
   if(filling < 0) return false;
   MqlTradeRequest request;
   MqlTradeResult result;
   ZeroMemory(request);
   ZeroMemory(result);
   int digits = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   request.action = TRADE_ACTION_PENDING;
   request.symbol = _Symbol;
   request.volume = volume;
   request.type = ORDER_TYPE_BUY_LIMIT;
   if(direction < 0) request.type = ORDER_TYPE_SELL_LIMIT;
   request.price = NormalizeDouble(price, digits);
   request.sl = NormalizeDouble(sl, digits);
   request.tp = NormalizeDouble(tp, digits);
   request.deviation = InpDeviationPoints;
   request.expiration = TimeCurrent() + InpOrderExpiryMinutes * 60;
   request.type_time = ORDER_TIME_SPECIFIED;
   request.type_filling = (ENUM_ORDER_TYPE_FILLING)filling;
   request.magic = InpMagicNumber;
   request.comment = comment;
   if(!OrderSend(request, result)) return false;
   if(!AcceptedRetcode(result.retcode)) return false;
   order_ticket = result.order;
   WriteTradeLog("PENDING", comment, volume, price, 0.0, sl, tp, 0.0, false);
   return true;
}

bool SendMarket(int direction, double volume, double sl, double tp, string comment)
{
   if(!TrendAllowed(direction)) return false;
   int filling = ChooseFillingMode(_Symbol);
   if(filling < 0) return false;
   trade.SetTypeFilling((ENUM_ORDER_TYPE_FILLING)filling);
   trade.SetExpertMagicNumber(InpMagicNumber);
   trade.SetDeviationInPoints(InpDeviationPoints);
   bool sent = direction > 0 ? trade.Buy(volume, _Symbol, 0.0, sl, tp, comment) : trade.Sell(volume, _Symbol, 0.0, sl, tp, comment);
   return sent && AcceptedRetcode(trade.ResultRetcode());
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

int FindCubeIndex(ulong ticket)
{
   for(int i = 0; i < ArraySize(g_cube_positions); i++)
      if(g_cube_positions[i].active && g_cube_positions[i].ticket == ticket) return i;
   return -1;
}

int FindCrossIndex(ulong ticket)
{
   for(int i = 0; i < ArraySize(g_cross_positions); i++)
      if(g_cross_positions[i].active && g_cross_positions[i].ticket == ticket) return i;
   return -1;
}

void TrimSorokafinObjects()
{
   int total = ObjectsTotal(0, 0, -1);
   int kept = 0;
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(StringFind(name, "SOROKAFIN_") != 0) continue;
      kept++;
      if(kept > InpMaxVisualObjects) ObjectDelete(0, name);
   }
}

void DrawCrossVisual(MqlRates &rates[], double entry, double sl, double tp)
{
   ObjectsDeleteAll(0, "SOROKAFIN_CROSS_");
   string prefix = StringFormat("SOROKAFIN_CROSS_%I64u", (ulong)rates[4].time);
   ObjectCreate(0, prefix + "_ENTRY", OBJ_TREND, 0, rates[4].time, entry, rates[1].time, entry);
   ObjectSetInteger(0, prefix + "_ENTRY", OBJPROP_COLOR, clrYellow);
   ObjectCreate(0, prefix + "_SL", OBJ_TREND, 0, rates[4].time, sl, rates[1].time, sl);
   ObjectSetInteger(0, prefix + "_SL", OBJPROP_COLOR, clrRed);
   ObjectCreate(0, prefix + "_TP", OBJ_TREND, 0, rates[4].time, tp, rates[1].time, tp);
   ObjectSetInteger(0, prefix + "_TP", OBJPROP_COLOR, clrLime);
   ObjectCreate(0, prefix + "_BODY", OBJ_RECTANGLE, 0, rates[4].time, BodyLow(rates, 4), rates[1].time, BodyHigh(rates, 1));
   ObjectSetInteger(0, prefix + "_BODY", OBJPROP_COLOR, clrGray);
   ObjectSetInteger(0, prefix + "_BODY", OBJPROP_BACK, true);
   TrimSorokafinObjects();
   ChartRedraw(0);
}

void DrawCubeVisual(bool long_setup, MqlRates &rates[], double cube_height, double target)
{
   ObjectsDeleteAll(0, "SOROKAFIN_CUBE_");
   datetime setup_time = long_setup ? g_bear_time : g_bull_time;
   double local_extreme = long_setup ? g_bear_local : g_bull_local;
   string prefix = StringFormat("SOROKAFIN_CUBE_%I64u", (ulong)rates[1].time);
   ObjectCreate(0, prefix + "_CUBE1", OBJ_RECTANGLE, 0, setup_time, local_extreme, rates[1].time, rates[1].close);
   ObjectSetInteger(0, prefix + "_CUBE1", OBJPROP_COLOR, clrDodgerBlue);
   ObjectSetInteger(0, prefix + "_CUBE1", OBJPROP_BACK, true);
   ObjectCreate(0, prefix + "_CUBE2", OBJ_RECTANGLE, 0, rates[1].time, rates[1].close, rates[1].time + PeriodSeconds(InpTimeframe) * 4, target);
   ObjectSetInteger(0, prefix + "_CUBE2", OBJPROP_COLOR, clrOrange);
   ObjectSetInteger(0, prefix + "_CUBE2", OBJPROP_BACK, true);
   ObjectCreate(0, prefix + "_HEIGHT", OBJ_TEXT, 0, rates[1].time, target);
   ObjectSetString(0, prefix + "_HEIGHT", OBJPROP_TEXT, StringFormat("Cube1 %.5f | target %.5f", cube_height, target));
   ObjectSetInteger(0, prefix + "_HEIGHT", OBJPROP_FONTSIZE, 10);
   ObjectSetInteger(0, prefix + "_HEIGHT", OBJPROP_COLOR, clrOrange);
   TrimSorokafinObjects();
   ChartRedraw(0);
}

bool WasCrossStopped(CrossPos &state)
{
   if(state.partial_done || !HistorySelectByPosition(state.ticket)) return false;
   double close_price = 0.0;
   int total = HistoryDealsTotal();
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   for(int i = 0; i < total; i++)
   {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0) continue;
      long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
      if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY) continue;
      close_price = HistoryDealGetDouble(deal, DEAL_PRICE);
      if(state.tp > 0.0 && ((state.direction > 0 && close_price >= state.tp - point * 2.0) || (state.direction < 0 && close_price <= state.tp + point * 2.0))) return false;
      if(state.direction > 0 && close_price <= state.sl + point * 2.0) return true;
      if(state.direction < 0 && close_price >= state.sl - point * 2.0) return true;
   }
   return false;
}

void RequestCrossReversal(CrossPos &state)
{
   if(!InpEnableReversal || g_reversal_used || state.partial_done || state.breakout_level <= 0.0) return;
   g_reversal_request.active = true;
   g_reversal_request.direction = state.direction;
   g_reversal_request.level = state.breakout_level;
   g_reversal_request.risk = state.risk;
   g_reversal_request.volume = state.volume;
   g_reversal_used = true;
}

void ProcessCrossReversalRequest()
{
   if(!g_reversal_request.active || !CanOpenBase()) return;
   int direction = -g_reversal_request.direction;
   double entry = g_reversal_request.level;
   double risk = g_reversal_request.risk;
   double volume = 0.0;
   g_reversal_request.active = false;
   if(risk <= 0.0 || !NormalizeVolume(_Symbol, g_reversal_request.volume, volume)) return;
   double sl = entry - direction * risk * InpReversalStopR;
   double tp = entry + direction * risk * InpReversalTargetR;
   double current = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(direction > 0 ? entry >= current : entry <= current)
   {
      Print("Sorokafin: reversal limit is not valid; no market fallback");
      return;
   }
   if(!ValidLevels(direction, entry, sl, tp)) return;
   string comment = StringFormat("SOROKAFIN_REVERSAL_%I64u", (ulong)TimeCurrent());
   ulong order_ticket = 0;
   SendPending(direction, volume, entry, sl, tp, comment, order_ticket);
}

void CheckCrossPendingExpiry()
{
   if(g_cross_pending_info.active && g_cross_pending_info.created > 0 && TimeCurrent() - g_cross_pending_info.created > InpOrderExpiryMinutes * 60)
      g_cross_pending_info.active = false;
}

void SyncCrossPositions()
{
   if(g_cross_pending_info.active)
   {
      ulong pending_ticket = FindPositionByComment(g_cross_pending_info.comment);
      if(pending_ticket > 0 && FindCrossIndex(pending_ticket) < 0)
      {
         CrossPos pending_state;
         pending_state.ticket = pending_ticket;
         pending_state.active = true;
         pending_state.partial_done = false;
         pending_state.direction = g_cross_pending_info.direction;
         pending_state.entry = PositionGetDouble(POSITION_PRICE_OPEN);
         pending_state.sl = g_cross_pending_info.stop;
         pending_state.risk = MathAbs(pending_state.entry - pending_state.sl);
         pending_state.tp = pending_state.entry + pending_state.direction * pending_state.risk * InpCrossTPR;
         pending_state.volume = PositionGetDouble(POSITION_VOLUME);
         pending_state.breakout_level = g_cross_pending_info.breakout_level;
         pending_state.comment = g_cross_pending_info.comment;
         int pending_size = ArraySize(g_cross_positions);
         ArrayResize(g_cross_positions, pending_size + 1);
         g_cross_positions[pending_size] = pending_state;
         WriteTradeLog("OPEN", pending_state.comment, pending_state.volume, pending_state.entry, pending_state.entry, pending_state.sl, pending_state.tp, 0.0, false);
         if(ValidLevels(pending_state.direction, pending_state.entry, pending_state.sl, pending_state.tp)) trade.PositionModify(pending_ticket, pending_state.sl, 0.0);
      }
      if(pending_ticket > 0) g_cross_pending_info.active = false;
   }
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket <= 0 || PositionGetInteger(POSITION_MAGIC) != InpMagicNumber) continue;
      string comment = PositionGetString(POSITION_COMMENT);
      if(StringFind(comment, "SOROKAFIN_CROSS") != 0 || FindCrossIndex(ticket) >= 0) continue;
      CrossPos state;
      state.ticket = ticket;
      state.active = true;
      state.direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
      state.entry = PositionGetDouble(POSITION_PRICE_OPEN);
      state.sl = PositionGetDouble(POSITION_SL);
      state.tp = PositionGetDouble(POSITION_TP);
      double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
      state.partial_done = state.tp <= 0.0 && MathAbs(state.sl - state.entry) <= point * 2.0;
      state.volume = PositionGetDouble(POSITION_VOLUME);
      state.risk = MathAbs(state.entry - state.sl);
      state.breakout_level = state.sl;
      state.comment = comment;
      int size = ArraySize(g_cross_positions);
      ArrayResize(g_cross_positions, size + 1);
      g_cross_positions[size] = state;
   }
   for(int i = ArraySize(g_cross_positions) - 1; i >= 0; i--)
   {
      if(!g_cross_positions[i].active) continue;
      if(PositionSelectByTicket(g_cross_positions[i].ticket)) continue;
      if(WasCrossStopped(g_cross_positions[i])) RequestCrossReversal(g_cross_positions[i]);
      g_cross_positions[i].active = false;
   }
   for(int i = ArraySize(g_cross_positions) - 1; i >= 0; i--)
   {
      if(g_cross_positions[i].active) continue;
      for(int j = i; j < ArraySize(g_cross_positions) - 1; j++) g_cross_positions[j] = g_cross_positions[j + 1];
      ArrayResize(g_cross_positions, ArraySize(g_cross_positions) - 1);
   }
}

void ManageCrossPositions()
{
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   for(int i = 0; i < ArraySize(g_cross_positions); i++)
   {
      if(!g_cross_positions[i].active) continue;
      ulong ticket = g_cross_positions[i].ticket;
      if(!PositionSelectByTicket(ticket))
      {
         g_cross_positions[i].active = false;
         continue;
      }
      int direction = g_cross_positions[i].direction;
      double close_price = direction > 0 ? bid : ask;
      if(!g_cross_positions[i].partial_done)
      {
         bool stopped = direction > 0 ? close_price <= g_cross_positions[i].sl : close_price >= g_cross_positions[i].sl;
         bool targeted = g_cross_positions[i].tp > 0.0 && (direction > 0 ? close_price >= g_cross_positions[i].tp : close_price <= g_cross_positions[i].tp);
         if(stopped)
         {
            RequestCrossReversal(g_cross_positions[i]);
            ClosePositionTicket(ticket, "CLOSE");
            g_cross_positions[i].active = false;
            continue;
         }
         if(targeted)
         {
            double volume = PositionGetDouble(POSITION_VOLUME);
            if(ClosePartialPosition(ticket, volume * InpPartialCloseRatio))
            {
               WriteTradeLog("PARTIAL", g_cross_positions[i].comment, volume * InpPartialCloseRatio, g_cross_positions[i].entry, close_price, g_cross_positions[i].sl, g_cross_positions[i].tp, 0.0, false);
               ulong remaining_ticket = FindPositionByComment(g_cross_positions[i].comment);
               if(remaining_ticket == 0) remaining_ticket = ticket;
               g_cross_positions[i].ticket = remaining_ticket;
               g_cross_positions[i].partial_done = true;
               g_cross_positions[i].sl = g_cross_positions[i].entry;
               g_cross_positions[i].tp = 0.0;
               if(PositionSelectByTicket(remaining_ticket)) g_cross_positions[i].volume = PositionGetDouble(POSITION_VOLUME);
               trade.PositionModify(remaining_ticket, g_cross_positions[i].entry, 0.0);
            }
            else
            {
               ClosePositionTicket(ticket, "CLOSE");
               g_cross_positions[i].active = false;
            }
         }
      }
      else
      {
         bool stopped = direction > 0 ? close_price <= g_cross_positions[i].sl : close_price >= g_cross_positions[i].sl;
         if(stopped)
         {
            ClosePositionTicket(ticket, "CLOSE");
            g_cross_positions[i].active = false;
         }
      }
   }
   for(int i = ArraySize(g_cross_positions) - 1; i >= 0; i--)
   {
      if(g_cross_positions[i].active) continue;
      for(int j = i; j < ArraySize(g_cross_positions) - 1; j++) g_cross_positions[j] = g_cross_positions[j + 1];
      ArrayResize(g_cross_positions, ArraySize(g_cross_positions) - 1);
   }
}

void CheckCubePendingExpiry()
{
   if(g_cube_pending_info.active && g_cube_pending_info.created > 0 && TimeCurrent() - g_cube_pending_info.created > InpOrderExpiryMinutes * 60)
      g_cube_pending_info.active = false;
}

void SyncCubePosition()
{
   if(!g_cube_pending_info.active) return;
   ulong ticket = FindPositionByComment(g_cube_pending_info.comment);
   if(ticket == 0) return;
   CubePos state;
   state.ticket = ticket;
   state.active = true;
   state.partial_done = false;
   state.direction = g_cube_pending_info.direction;
   state.entry = PositionGetDouble(POSITION_PRICE_OPEN);
   state.stop = g_cube_pending_info.stop;
   state.target = state.entry + state.direction * g_cube_pending_info.target_offset;
   state.trail = state.entry;
   state.volume = PositionGetDouble(POSITION_VOLUME);
   state.comment = g_cube_pending_info.comment;
   int index = FindCubeIndex(ticket);
   if(index < 0)
   {
      index = ArraySize(g_cube_positions);
      ArrayResize(g_cube_positions, index + 1);
   }
   g_cube_positions[index] = state;
   WriteTradeLog("OPEN", state.comment, state.volume, state.entry, state.entry, state.stop, state.target, 0.0, false);
   if(ValidLevels(state.direction, state.entry, state.stop, state.target)) trade.PositionModify(ticket, state.stop, 0.0);
   g_cube_pending_info.active = false;
}

void ManageCubePositions()
{
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   for(int i = 0; i < ArraySize(g_cube_positions); i++)
   {
      if(!g_cube_positions[i].active) continue;
      ulong ticket = g_cube_positions[i].ticket;
      if(!PositionSelectByTicket(ticket))
      {
         g_cube_positions[i].active = false;
         continue;
      }
      int direction = g_cube_positions[i].direction;
      double close_price = direction > 0 ? bid : ask;
      if(!g_cube_positions[i].partial_done)
      {
         bool stopped = direction > 0 ? close_price <= g_cube_positions[i].stop : close_price >= g_cube_positions[i].stop;
         bool targeted = direction > 0 ? close_price >= g_cube_positions[i].target : close_price <= g_cube_positions[i].target;
         if(stopped)
         {
            ClosePositionTicket(ticket, "CLOSE");
            g_cube_positions[i].active = false;
            continue;
         }
         if(targeted)
         {
            double volume = PositionGetDouble(POSITION_VOLUME);
            if(ClosePartialPosition(ticket, volume * InpPartialCloseRatio))
            {
               WriteTradeLog("PARTIAL", g_cube_positions[i].comment, volume * InpPartialCloseRatio, g_cube_positions[i].entry, close_price, g_cube_positions[i].stop, g_cube_positions[i].target, 0.0, false);
               g_cube_positions[i].partial_done = true;
               g_cube_positions[i].stop = g_cube_positions[i].entry;
               g_cube_positions[i].trail = g_cube_positions[i].entry;
               g_cube_positions[i].target = 0.0;
               ulong remaining_ticket = FindPositionByComment(g_cube_positions[i].comment);
               if(remaining_ticket == 0) remaining_ticket = ticket;
               g_cube_positions[i].ticket = remaining_ticket;
               if(PositionSelectByTicket(remaining_ticket)) g_cube_positions[i].volume = PositionGetDouble(POSITION_VOLUME);
               trade.PositionModify(remaining_ticket, g_cube_positions[i].entry, 0.0);
            }
            else
            {
               ClosePositionTicket(ticket, "CLOSE");
               g_cube_positions[i].active = false;
            }
         }
      }
      else
      {
         bool trailing_stop = direction > 0 ? close_price <= g_cube_positions[i].trail : close_price >= g_cube_positions[i].trail;
         if(trailing_stop)
         {
            ClosePositionTicket(ticket, "CLOSE");
            g_cube_positions[i].active = false;
         }
      }
   }
   for(int i = ArraySize(g_cube_positions) - 1; i >= 0; i--)
   {
      if(g_cube_positions[i].active) continue;
      for(int j = i; j < ArraySize(g_cube_positions) - 1; j++) g_cube_positions[j] = g_cube_positions[j + 1];
      ArrayResize(g_cube_positions, ArraySize(g_cube_positions) - 1);
   }
}

void UpdateCubeTrail(MqlRates &rates[])
{
   if(InpCubeTrailATR <= 0.0) return;
   double atr = GetATR(rates, 1, InpAtrPeriod);
   if(atr <= 0.0) return;
   for(int i = 0; i < ArraySize(g_cube_positions); i++)
   {
      if(!g_cube_positions[i].active || !g_cube_positions[i].partial_done) continue;
      double candidate = g_cube_positions[i].direction > 0 ? rates[1].close - atr * InpCubeTrailATR : rates[1].close + atr * InpCubeTrailATR;
      if(g_cube_positions[i].direction > 0) candidate = MathMax(g_cube_positions[i].entry, candidate);
      else candidate = MathMin(g_cube_positions[i].entry, candidate);
      if(g_cube_positions[i].direction > 0 ? candidate <= g_cube_positions[i].trail : candidate >= g_cube_positions[i].trail) continue;
      g_cube_positions[i].trail = candidate;
      g_cube_positions[i].stop = candidate;
      if(PositionSelectByTicket(g_cube_positions[i].ticket)) trade.PositionModify(g_cube_positions[i].ticket, candidate, 0.0);
   }
}

bool CrossPattern(MqlRates &rates[])
{
   if(ArraySize(rates) < 5) return false;
   int colors[4];
   colors[0] = CandleColor(rates, 4);
   colors[1] = CandleColor(rates, 3);
   colors[2] = CandleColor(rates, 2);
   colors[3] = CandleColor(rates, 1);
   if(colors[0] == 0 || colors[1] != colors[0] || colors[2] != colors[0] || colors[3] == 0 || colors[3] == colors[0]) return false;
   double combined_low = MathMin(BodyLow(rates, 4), MathMin(BodyLow(rates, 3), BodyLow(rates, 2)));
   double combined_high = MathMax(BodyHigh(rates, 4), MathMax(BodyHigh(rates, 3), BodyHigh(rates, 2)));
   if(BodyLow(rates, 1) > combined_low || BodyHigh(rates, 1) < combined_high) return false;
   if(colors[0] > 0)
   {
      if(rates[1].open < rates[2].close || rates[1].close >= rates[4].open) return false;
   }
   else
   {
      if(rates[1].open > rates[2].close || rates[1].close <= rates[4].open) return false;
   }
   return true;
}

bool TryCross(MqlRates &rates[])
{
   if(!InpEnableCross || !CanOpen() || !CrossPattern(rates)) return false;
   double atr = GetATR(rates, 1, InpAtrPeriod);
   if(atr <= 0.0) return false;
   double fourth_body = MathAbs(rates[1].close - rates[1].open);
   if(InpCrossMinBodyATR > 0.0 && fourth_body < InpCrossMinBodyATR * atr) return false;
   int first_color = CandleColor(rates, 4);
   int direction = first_color > 0 ? -1 : 1;
   double entry = InpCrossEntryUseOpen ? rates[2].open : rates[2].close;
   double buffer = InpCrossStopBufferATR * atr;
   double sl = direction > 0 ? rates[1].low - buffer : rates[1].high + buffer;
   double risk = MathAbs(entry - sl);
   if(risk <= 0.0) return false;
   double tp = entry + direction * InpCrossTPR * risk;
   double current = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(direction > 0 ? entry >= current : entry <= current) return false;
   double volume = CalculateVolume(direction, entry, sl);
   if(volume <= 0.0 || !ValidLevels(direction, entry, sl, tp)) return false;
   string comment = StringFormat("SOROKAFIN_CROSS_%I64u", (ulong)TimeCurrent());
   g_cross_pending_info.active = true;
   g_cross_pending_info.direction = direction;
   g_cross_pending_info.stop = sl;
   g_cross_pending_info.risk = risk;
   g_cross_pending_info.breakout_level = direction > 0 ? rates[1].low : rates[1].high;
   g_cross_pending_info.created = TimeCurrent();
   g_cross_pending_info.comment = comment;
   ulong order_ticket = 0;
   if(!SendPending(direction, volume, entry, sl, 0.0, comment, order_ticket))
   {
      g_cross_pending_info.active = false;
      return false;
   }
   g_reversal_used = false;
   DrawCrossVisual(rates, entry, sl, tp);
   return true;
}

bool BearishEngulfing(MqlRates &rates[], int current, int previous)
{
   return CandleColor(rates, previous) > 0 && CandleColor(rates, current) < 0 && BodyHigh(rates, current) >= BodyHigh(rates, previous) && BodyLow(rates, current) <= BodyLow(rates, previous);
}

bool BullishEngulfing(MqlRates &rates[], int current, int previous)
{
   return CandleColor(rates, previous) < 0 && CandleColor(rates, current) > 0 && BodyLow(rates, current) <= BodyLow(rates, previous) && BodyHigh(rates, current) >= BodyHigh(rates, previous);
}

void HandleCubeConfirmation(bool long_setup, MqlRates &rates[])
{
   if(!CanOpen()) return;
   int direction = long_setup ? 1 : -1;
   double local_extreme = long_setup ? g_bear_local : g_bull_local;
   double cube_height = long_setup ? rates[1].close - local_extreme : local_extreme - rates[1].close;
   double atr = GetATR(rates, 1, InpAtrPeriod);
   if(cube_height <= 0.0 || atr <= 0.0) return;
   double buffer = InpCubeStopBufferATR * atr;
   double stop = long_setup ? rates[1].low - buffer : rates[1].high + buffer;
   double target_offset = cube_height * InpCubeRewardMultiple;
   double entry_limit = long_setup ? g_bear_high : g_bull_low;
   double estimated_entry = InpCubeUseLimit ? entry_limit : (direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID));
   double target = estimated_entry + direction * target_offset;
   double volume = CalculateVolume(direction, estimated_entry, stop);
   if(volume <= 0.0 || !ValidLevels(direction, estimated_entry, stop, target)) return;
   string comment = StringFormat("SOROKAFIN_CUBE_%I64u", (ulong)TimeCurrent());
   g_cube_pending_info.active = true;
   g_cube_pending_info.direction = direction;
   g_cube_pending_info.stop = stop;
   g_cube_pending_info.target_offset = target_offset;
   g_cube_pending_info.created = TimeCurrent();
   g_cube_pending_info.comment = comment;
   if(InpCubeUseLimit)
   {
      double current = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
      if(direction > 0 ? entry_limit >= current : entry_limit <= current)
      {
         g_cube_pending_info.active = false;
         return;
      }
      ulong order_ticket = 0;
      if(!SendPending(direction, volume, entry_limit, stop, 0.0, comment, order_ticket))
      {
         g_cube_pending_info.active = false;
         return;
      }
   }
   else
   {
      if(!SendMarket(direction, volume, stop, 0.0, comment))
      {
         g_cube_pending_info.active = false;
         return;
      }
   }
   DrawCubeVisual(long_setup, rates, cube_height, target);
}

void ProcessCubeSetups(MqlRates &rates[])
{
   if(!InpEnableCube || ArraySize(rates) < 3) return;
   if(g_bear_setup)
   {
      if((rates[1].time - g_bear_time) / PeriodSeconds(InpTimeframe) > InpCubeMaxWaitBars) g_bear_setup = false;
      else
      {
         g_bear_local = MathMin(g_bear_local, rates[1].low);
         if(rates[1].close > g_bear_high)
         {
            g_bear_setup = false;
            HandleCubeConfirmation(true, rates);
         }
      }
   }
   if(g_bull_setup)
   {
      if((rates[1].time - g_bull_time) / PeriodSeconds(InpTimeframe) > InpCubeMaxWaitBars) g_bull_setup = false;
      else
      {
         g_bull_local = MathMax(g_bull_local, rates[1].high);
         if(rates[1].close < g_bull_low)
         {
            g_bull_setup = false;
            HandleCubeConfirmation(false, rates);
         }
      }
   }
   double atr = GetATR(rates, 1, InpAtrPeriod);
   if(atr <= 0.0) return;
   if(!g_bear_setup && BearishEngulfing(rates, 1, 2))
   {
      double body = MathAbs(rates[1].close - rates[1].open);
      if(InpCubeMinBodyATR <= 0.0 || body >= InpCubeMinBodyATR * atr)
      {
         g_bear_setup = true;
         g_bear_time = rates[1].time;
         g_bear_high = rates[1].high;
         g_bear_local = rates[1].low;
      }
   }
   if(!g_bull_setup && BullishEngulfing(rates, 1, 2))
   {
      double body = MathAbs(rates[1].close - rates[1].open);
      if(InpCubeMinBodyATR <= 0.0 || body >= InpCubeMinBodyATR * atr)
      {
         g_bull_setup = true;
         g_bull_time = rates[1].time;
         g_bull_low = rates[1].low;
         g_bull_local = rates[1].high;
      }
   }
}

int FindLiquidityIndex(ulong ticket)
{
   for(int i = 0; i < ArraySize(g_liquidity_positions); i++)
      if(g_liquidity_positions[i].active && g_liquidity_positions[i].ticket == ticket) return i;
   return -1;
}

void DrawLiquidityVisual(bool short_setup, MqlRates &rates[], double entry, double stop, double target)
{
   ObjectsDeleteAll(0, "SOROKAFIN_LIQUIDITY_");
   datetime setup_time = short_setup ? g_liq_short_time : g_liq_long_time;
   double high = short_setup ? g_liq_short_high : g_liq_long_high;
   double low = short_setup ? g_liq_short_low : g_liq_long_low;
   double body_high = short_setup ? g_liq_short_body_high : g_liq_long_body_high;
   double body_low = short_setup ? g_liq_short_body_low : g_liq_long_body_low;
   string prefix = StringFormat("SOROKAFIN_LIQUIDITY_%I64u", (ulong)rates[1].time);
   ObjectCreate(0, prefix + "_HIGH", OBJ_TREND, 0, setup_time, high, rates[1].time, high);
   ObjectSetInteger(0, prefix + "_HIGH", OBJPROP_COLOR, clrRed);
   ObjectCreate(0, prefix + "_LOW", OBJ_TREND, 0, setup_time, low, rates[1].time, low);
   ObjectSetInteger(0, prefix + "_LOW", OBJPROP_COLOR, clrLime);
   ObjectCreate(0, prefix + "_ENTRY", OBJ_TREND, 0, setup_time, entry, rates[1].time, entry);
   ObjectSetInteger(0, prefix + "_ENTRY", OBJPROP_COLOR, clrYellow);
   ObjectCreate(0, prefix + "_STOP", OBJ_TREND, 0, setup_time, stop, rates[1].time, stop);
   ObjectSetInteger(0, prefix + "_STOP", OBJPROP_COLOR, clrRed);
   ObjectCreate(0, prefix + "_TARGET", OBJ_TREND, 0, setup_time, target, rates[1].time, target);
   ObjectSetInteger(0, prefix + "_TARGET", OBJPROP_COLOR, clrLime);
   ObjectCreate(0, prefix + "_BODY", OBJ_RECTANGLE, 0, setup_time, body_low, rates[1].time, body_high);
   ObjectSetInteger(0, prefix + "_BODY", OBJPROP_COLOR, clrGray);
   ObjectSetInteger(0, prefix + "_BODY", OBJPROP_BACK, true);
   TrimSorokafinObjects();
   ChartRedraw(0);
}

void CheckLiquidityPendingExpiry()
{
   if(g_liquidity_pending_info.active && g_liquidity_pending_info.created > 0 && TimeCurrent() - g_liquidity_pending_info.created > InpOrderExpiryMinutes * 60)
      g_liquidity_pending_info.active = false;
}

void SyncLiquidityPosition()
{
   if(!g_liquidity_pending_info.active) return;
   ulong ticket = FindPositionByComment(g_liquidity_pending_info.comment);
   if(ticket == 0) return;
   LiquidityPos state;
   state.ticket = ticket;
   state.active = true;
   state.partial_done = false;
   state.direction = g_liquidity_pending_info.direction;
   state.entry = PositionGetDouble(POSITION_PRICE_OPEN);
   state.stop = g_liquidity_pending_info.stop;
   state.target = state.entry + state.direction * g_liquidity_pending_info.target_offset;
   state.trail = state.entry;
   state.partial_price = 0.0;
   state.partial_atr = 0.0;
   state.be_ready = false;
   state.volume = PositionGetDouble(POSITION_VOLUME);
   state.comment = g_liquidity_pending_info.comment;
   int index = FindLiquidityIndex(ticket);
   if(index < 0)
   {
      index = ArraySize(g_liquidity_positions);
      ArrayResize(g_liquidity_positions, index + 1);
   }
   g_liquidity_positions[index] = state;
   WriteTradeLog("OPEN", state.comment, state.volume, state.entry, state.entry, state.stop, state.target, 0.0, false);
   if(ValidLevels(state.direction, state.entry, state.stop, state.target)) trade.PositionModify(ticket, state.stop, 0.0);
   g_liquidity_pending_info.active = false;
}

void ManageLiquidityPositions()
{
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   for(int i = 0; i < ArraySize(g_liquidity_positions); i++)
   {
      if(!g_liquidity_positions[i].active) continue;
      ulong ticket = g_liquidity_positions[i].ticket;
      if(!PositionSelectByTicket(ticket))
      {
         g_liquidity_positions[i].active = false;
         continue;
      }
      int direction = g_liquidity_positions[i].direction;
      double close_price = direction > 0 ? bid : ask;
      if(!g_liquidity_positions[i].partial_done)
      {
         bool stopped = direction > 0 ? close_price <= g_liquidity_positions[i].stop : close_price >= g_liquidity_positions[i].stop;
         bool targeted = direction > 0 ? close_price >= g_liquidity_positions[i].target : close_price <= g_liquidity_positions[i].target;
         if(stopped)
         {
            ClosePositionTicket(ticket, "CLOSE");
            g_liquidity_positions[i].active = false;
            continue;
         }
         if(targeted)
         {
            double volume = PositionGetDouble(POSITION_VOLUME);
            if(ClosePartialPosition(ticket, volume * InpPartialCloseRatio))
            {
               double atr = SystemATR();
               double buffered_stop = g_liquidity_positions[i].stop;
               if(atr > 0.0)
               {
                  double candidate_stop = g_liquidity_positions[i].entry - direction * InpPartialBeBufferATR * atr;
                  if(direction > 0) buffered_stop = MathMax(g_liquidity_positions[i].stop, candidate_stop);
                  else buffered_stop = MathMin(g_liquidity_positions[i].stop, candidate_stop);
               }
               WriteTradeLog("PARTIAL", g_liquidity_positions[i].comment, volume * InpPartialCloseRatio, g_liquidity_positions[i].entry, close_price, buffered_stop, g_liquidity_positions[i].target, 0.0, false);
               ulong remaining_ticket = FindPositionByComment(g_liquidity_positions[i].comment);
               if(remaining_ticket == 0) remaining_ticket = ticket;
               g_liquidity_positions[i].ticket = remaining_ticket;
               g_liquidity_positions[i].partial_done = true;
               g_liquidity_positions[i].stop = buffered_stop;
               g_liquidity_positions[i].trail = buffered_stop;
               g_liquidity_positions[i].partial_price = close_price;
               g_liquidity_positions[i].partial_atr = atr;
               g_liquidity_positions[i].be_ready = false;
               g_liquidity_positions[i].target = 0.0;
               if(PositionSelectByTicket(remaining_ticket)) g_liquidity_positions[i].volume = PositionGetDouble(POSITION_VOLUME);
               trade.PositionModify(remaining_ticket, buffered_stop, 0.0);
            }
            else
            {
               ClosePositionTicket(ticket, "CLOSE");
               g_liquidity_positions[i].active = false;
            }
         }
      }
      else
      {
         bool stopped = direction > 0 ? close_price <= g_liquidity_positions[i].stop : close_price >= g_liquidity_positions[i].stop;
         if(stopped)
         {
            ClosePositionTicket(ticket, "CLOSE");
            g_liquidity_positions[i].active = false;
         }
      }
   }
   for(int i = ArraySize(g_liquidity_positions) - 1; i >= 0; i--)
   {
      if(g_liquidity_positions[i].active) continue;
      for(int j = i; j < ArraySize(g_liquidity_positions) - 1; j++) g_liquidity_positions[j] = g_liquidity_positions[j + 1];
      ArrayResize(g_liquidity_positions, ArraySize(g_liquidity_positions) - 1);
   }
}

void TrailOne()
{
   if(InpLiquidityTrailATR <= 0.0) return;
   if(InpTrailThrottleSec > 0.0 && g_last_trail_tick > 0 && (double)(TimeCurrent() - g_last_trail_tick) < InpTrailThrottleSec) return;
   g_last_trail_tick = TimeCurrent();
   double atr = SystemATR();
   if(atr <= 0.0) return;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   for(int i = 0; i < ArraySize(g_liquidity_positions); i++)
   {
      if(!g_liquidity_positions[i].active || !g_liquidity_positions[i].partial_done) continue;
      int direction = g_liquidity_positions[i].direction;
      double price = direction > 0 ? bid : ask;
      if(price <= 0.0) continue;
      double position_atr = g_liquidity_positions[i].partial_atr > 0.0 ? g_liquidity_positions[i].partial_atr : atr;
      if(g_liquidity_positions[i].partial_atr <= 0.0) g_liquidity_positions[i].partial_atr = position_atr;
      if(g_liquidity_positions[i].partial_price <= 0.0) g_liquidity_positions[i].partial_price = price;
      if(!g_liquidity_positions[i].be_ready)
      {
         double activation_price = g_liquidity_positions[i].partial_price + direction * 0.5 * position_atr;
         if(direction > 0 ? price < activation_price : price > activation_price) continue;
         g_liquidity_positions[i].be_ready = true;
      }
      double candidate = direction > 0 ? price - atr * InpLiquidityTrailATR : price + atr * InpLiquidityTrailATR;
      if(direction > 0) candidate = MathMax(g_liquidity_positions[i].entry, candidate);
      else candidate = MathMin(g_liquidity_positions[i].entry, candidate);
      if(direction > 0 ? candidate <= g_liquidity_positions[i].stop : candidate >= g_liquidity_positions[i].stop) continue;
      if(!PositionSelectByTicket(g_liquidity_positions[i].ticket)) continue;
      if(trade.PositionModify(g_liquidity_positions[i].ticket, candidate, 0.0) && AcceptedRetcode(trade.ResultRetcode()))
      {
         g_liquidity_positions[i].trail = candidate;
         g_liquidity_positions[i].stop = candidate;
      }
   }
}

void HandleLiquidityConfirmation(bool short_setup, MqlRates &rates[])
{
   if(!CanOpen()) return;
   int direction = short_setup ? -1 : 1;
   double impulse_high = short_setup ? g_liq_short_high : g_liq_long_high;
   double impulse_low = short_setup ? g_liq_short_low : g_liq_long_low;
   double body_high = short_setup ? g_liq_short_body_high : g_liq_long_body_high;
   double body_low = short_setup ? g_liq_short_body_low : g_liq_long_body_low;
   double wave_height = short_setup ? g_liq_short_wave : g_liq_long_wave;
   double atr = GetATR(rates, 1, InpAtrPeriod);
   if(atr <= 0.0 || wave_height <= 0.0) return;
   double entry_limit = short_setup ? (InpLiquidityUseWick ? impulse_low : body_low) : (InpLiquidityUseWick ? impulse_high : body_high);
   double buffer = InpLiquidityStopBufferATR * atr;
   double stop = short_setup ? impulse_high + buffer : impulse_low - buffer;
   double target_offset = wave_height * InpLiquidityRewardMultiple;
   if(MathAbs(entry_limit - stop) <= 0.0 || target_offset / MathAbs(entry_limit - stop) < InpLiquidityMinRR) return;
   double target = entry_limit + direction * target_offset;
   double current = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(direction > 0 ? entry_limit >= current : entry_limit <= current) return;
   double volume = CalculateVolume(direction, entry_limit, stop);
   if(volume <= 0.0 || !ValidLevels(direction, entry_limit, stop, target)) return;
   string comment = StringFormat("SOROKAFIN_LIQUIDITY_%I64u", (ulong)TimeCurrent());
   g_liquidity_pending_info.active = true;
   g_liquidity_pending_info.direction = direction;
   g_liquidity_pending_info.stop = stop;
   g_liquidity_pending_info.target_offset = target_offset;
   g_liquidity_pending_info.created = TimeCurrent();
   g_liquidity_pending_info.comment = comment;
   ulong order_ticket = 0;
   if(!SendPending(direction, volume, entry_limit, stop, 0.0, comment, order_ticket))
   {
      g_liquidity_pending_info.active = false;
      return;
   }
   DrawLiquidityVisual(short_setup, rates, entry_limit, stop, target);
}

void ProcessLiquiditySetups(MqlRates &rates[])
{
   if(!InpEnableLiquidity) return;
   if(g_liq_short_setup)
   {
      if((rates[1].time - g_liq_short_time) / PeriodSeconds(InpTimeframe) > InpLiquidityMaxWaitBars) g_liq_short_setup = false;
      else if(rates[1].close < g_liq_short_low)
      {
         g_liq_short_setup = false;
         HandleLiquidityConfirmation(true, rates);
      }
   }
   if(g_liq_long_setup)
   {
      if((rates[1].time - g_liq_long_time) / PeriodSeconds(InpTimeframe) > InpLiquidityMaxWaitBars) g_liq_long_setup = false;
      else if(rates[1].close > g_liq_long_high)
      {
         g_liq_long_setup = false;
         HandleLiquidityConfirmation(false, rates);
      }
   }
   if(ArraySize(rates) < InpLiquidityFractalBars + 2) return;
   double atr = GetATR(rates, 1, InpAtrPeriod);
   if(atr <= 0.0) return;
   double previous_high = rates[2].high;
   double previous_low = rates[2].low;
   for(int j = 3; j <= InpLiquidityFractalBars + 1; j++)
   {
      previous_high = MathMax(previous_high, rates[j].high);
      previous_low = MathMin(previous_low, rates[j].low);
   }
   double range = rates[1].high - rates[1].low;
   if(range <= InpLiquidityImpulseATR * atr) return;
   if(CandleColor(rates, 1) > 0 && rates[1].high > previous_high && !g_liq_short_setup)
   {
      g_liq_short_setup = true;
      g_liq_short_time = rates[1].time;
      g_liq_short_high = rates[1].high;
      g_liq_short_low = rates[1].low;
      g_liq_short_body_high = BodyHigh(rates, 1);
      g_liq_short_body_low = BodyLow(rates, 1);
      g_liq_short_wave = range;
   }
   if(CandleColor(rates, 1) < 0 && rates[1].low < previous_low && !g_liq_long_setup)
   {
      g_liq_long_setup = true;
      g_liq_long_time = rates[1].time;
      g_liq_long_high = rates[1].high;
      g_liq_long_low = rates[1].low;
      g_liq_long_body_high = BodyHigh(rates, 1);
      g_liq_long_body_low = BodyLow(rates, 1);
      g_liq_long_wave = range;
   }
}

bool IsNewBar()
{
   datetime current = iTime(_Symbol, InpTimeframe, 0);
   if(current == g_last_signal_bar) return false;
   g_last_signal_bar = current;
   return true;
}

int OnInit()
{
   if(InpRiskPercent < 0.5 || InpRiskPercent > 1.0 ||
      InpMaxSpreadPoints <= 0.0 || InpMaxDailyLossPct <= 0.0 || InpMaxDrawdownPct <= 0.0 ||
      InpMaxPositions < 1 || InpAtrPeriod < 1 || InpCrossTPR < 3.5 || InpCrossTPR > 4.0 ||
      InpReversalTargetR < 2.0 || InpReversalTargetR > 3.0 || InpReversalStopR <= 0.0 ||
      InpCrossMinBodyATR < 0.0 || InpCrossStopBufferATR < 0.0 || InpCubeMinBodyATR < 0.0 ||
      InpCubeStopBufferATR < 0.0 || InpCubeTrailATR < 0.0 || InpCubeRewardMultiple <= 0.0 ||
      InpCubeMaxWaitBars < 1 || InpLiquidityImpulseATR <= 0.0 || InpLiquidityRewardMultiple <= 0.0 ||
      InpLiquidityFractalBars < 1 || InpLiquidityFractalBars > 50 || InpLiquidityStopBufferATR < 0.0 ||
      InpLiquidityMaxWaitBars < 1 || InpLiquidityTrailATR < 0.0 || InpPartialCloseRatio <= 0.0 ||
      InpPartialCloseRatio >= 1.0 || InpPartialBeBufferATR < 0.0 || InpLiquidityMinRR <= 0.0 ||
      InpSessionStartHour < 0 || InpSessionStartHour > 23 ||
      InpSessionEndHour < 0 || InpSessionEndHour > 23 || InpTrendEmaPeriod < 0 ||
      InpMaxVisualObjects < 1 || InpTrailThrottleSec < 0.0 || InpOrderExpiryMinutes < 1 ||
      (InpTimeframe != PERIOD_H1 && InpTimeframe != PERIOD_H4))
   {
      Print("Sorokafin: invalid input parameters");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(!SymbolSelect(_Symbol, true))
   {
      Print("Sorokafin: symbol is not selected in Market Watch");
      return INIT_FAILED;
   }
   trade.SetExpertMagicNumber(InpMagicNumber);
   trade.SetDeviationInPoints(InpDeviationPoints);
   g_last_signal_bar = 0;
   g_last_trail_tick = 0;
   g_reversal_used = false;
   ResetRiskState();
   LoadRiskState();
   Print("Sorokafin Models EA v2.20 initialized");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   SaveRiskState();
   if(g_atr_handle != INVALID_HANDLE)
   {
      IndicatorRelease(g_atr_handle);
      g_atr_handle = INVALID_HANDLE;
   }
   if(g_ma_handle != INVALID_HANDLE)
   {
      IndicatorRelease(g_ma_handle);
      g_ma_handle = INVALID_HANDLE;
   }
   ObjectsDeleteAll(0, "SOROKAFIN_");
   ChartRedraw(0);
   Print("Sorokafin Models EA stopped");
}

void OnTick()
{
   UpdateRiskState();
   CheckCrossPendingExpiry();
   CheckCubePendingExpiry();
   CheckLiquidityPendingExpiry();
   ProcessCrossReversalRequest();
   SyncCrossPositions();
   SyncCubePosition();
   SyncLiquidityPosition();
   ManageCrossPositions();
   ManageCubePositions();
   ManageLiquidityPositions();
   TrailOne();
   if(!IsNewBar()) return;
   SaveRiskState();
   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(_Symbol, InpTimeframe, 0, 200, rates);
   if(copied < 60) return;
   TryCross(rates);
   ProcessCubeSetups(rates);
   ProcessLiquiditySetups(rates);
   UpdateCubeTrail(rates);
}
