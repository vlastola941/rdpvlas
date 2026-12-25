#property copyright "Sorokafin Models research EA"
#property version "1.00"
#property strict

#include <Trade/Trade.mqh>

input group "=== Models ==="
input bool InpEnableCross = true;
input bool InpEnableCube = true;
input bool InpEnableReversal = false;
input bool InpCrossEntryUseOpen = false;
input double InpCrossMinBodyATR = 0.0;
input double InpCrossStopBufferATR = 0.0;
input double InpCrossTPR = 4.0;
input bool InpCubeUseLimit = false;
input double InpCubeMinBodyATR = 0.0;
input double InpCubeRewardMultiple = 1.75;
input double InpCubeStopBufferATR = 0.5;
input double InpCubeTrailATR = 1.0;
input int InpCubeMaxWaitBars = 12;
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_M15;
input int InpAtrPeriod = 14;

input group "=== Risk ==="
input double InpRiskPercent = 0.75;
input double InpMaxSpreadPoints = 50.0;
input double InpMaxDailyLossPct = 2.0;
input double InpMaxDrawdownPct = 5.0;
input int InpMaxPositions = 1;
input ulong InpMagicNumber = 20269923;
input int InpDeviationPoints = 30;
input int InpOrderExpiryMinutes = 180;

CTrade trade;

struct CrossPos
{
   ulong ticket;
   bool active;
   int direction;
   double entry;
   double sl;
   double tp;
   double volume;
   double risk;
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
};

CrossPos g_cross_positions[];
CubePos g_cube_positions[];
CubePending g_cube_pending_info;

bool g_reversal_used = false;

datetime g_last_signal_bar = 0;
double g_day_start_equity = 0.0;
double g_peak_equity = 0.0;
string g_risk_day = "";

bool g_bear_setup = false;
bool g_bull_setup = false;
datetime g_bear_time = 0;
datetime g_bull_time = 0;
double g_bear_high = 0.0;
double g_bear_local = 0.0;
double g_bull_low = 0.0;
double g_bull_local = 0.0;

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

double TrueRange(MqlRates &rates[], int index)
{
   double previous_close = rates[index + 1].close;
   return MathMax(rates[index].high - rates[index].low,
                  MathMax(MathAbs(rates[index].high - previous_close), MathAbs(rates[index].low - previous_close)));
}

double GetATR(MqlRates &rates[], int index, int period)
{
   if(index <= 0 || period < 1) return 0.0;
   int first = MathMax(1, index - period + 1);
   double sum = 0.0;
   int count = 0;
   for(int i = first; i <= index; i++)
   {
      sum += TrueRange(rates, i);
      count++;
   }
   return count > 0 ? sum / count : 0.0;
}

void ResetRiskState()
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   g_day_start_equity = equity;
   g_peak_equity = equity;
   g_risk_day = TimeToString(TimeGMT(), TIME_DATE);
}

void UpdateRiskState()
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   string day = TimeToString(TimeGMT(), TIME_DATE);
   if(day != g_risk_day || g_day_start_equity <= 0.0)
   {
      g_risk_day = day;
      g_day_start_equity = equity;
   }
   if(g_peak_equity <= 0.0 || equity > g_peak_equity) g_peak_equity = equity;
}

bool CheckRiskLimits()
{
   UpdateRiskState();
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0.0 || g_day_start_equity <= 0.0 || g_peak_equity <= 0.0) return false;
   double daily_loss = (g_day_start_equity - equity) / g_day_start_equity * 100.0;
   double drawdown = (g_peak_equity - equity) / g_peak_equity * 100.0;
   return daily_loss < InpMaxDailyLossPct && drawdown < InpMaxDrawdownPct;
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

bool CanOpen()
{
   return SymbolTradeAllowed() && CheckRiskLimits() && SpreadAllowed() && CountEAPositions() < InpMaxPositions && !HasEAOrders() && !g_cube_pending_info.active;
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
   return true;
}

bool SendMarket(int direction, double volume, double sl, double tp, string comment)
{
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
      if(ticket > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber && PositionGetString(POSITION_COMMENT) == comment) return ticket;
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
   ChartRedraw(0);
}

bool WasCrossStopped(CrossPos &state)
{
   if(!HistorySelectByPosition(state.ticket)) return false;
   double close_price = 0.0;
   int total = HistoryDealsTotal();
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   for(int i = 0; i < total; i++)
   {
      ulong deal = HistoryDealGetTicket(state.ticket, i);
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

void OpenCrossReversal(CrossPos &state)
{
   if(!InpEnableReversal || g_reversal_used || !CanOpen()) return;
   int direction = -state.direction;
   double entry = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double sl = entry - direction * state.risk;
   double tp = entry + direction * state.risk;
   double volume = 0.0;
   if(!NormalizeVolume(_Symbol, state.volume, volume) || !ValidLevels(direction, entry, sl, tp)) return;
   string comment = StringFormat("SOROKAFIN_REVERSAL_%I64u", (ulong)TimeCurrent());
   if(SendMarket(direction, volume, sl, tp, comment)) g_reversal_used = true;
}

void SyncCrossPositions()
{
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
      state.volume = PositionGetDouble(POSITION_VOLUME);
      state.risk = MathAbs(state.entry - state.sl);
      int size = ArraySize(g_cross_positions);
      ArrayResize(g_cross_positions, size + 1);
      g_cross_positions[size] = state;
   }
   for(int i = ArraySize(g_cross_positions) - 1; i >= 0; i--)
   {
      if(!g_cross_positions[i].active) continue;
      if(PositionSelect(g_cross_positions[i].ticket)) continue;
      if(WasCrossStopped(g_cross_positions[i])) OpenCrossReversal(g_cross_positions[i]);
      g_cross_positions[i].active = false;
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
   int index = FindCubeIndex(ticket);
   if(index < 0)
   {
      index = ArraySize(g_cube_positions);
      ArrayResize(g_cube_positions, index + 1);
   }
   g_cube_positions[index] = state;
   if(ValidLevels(state.direction, state.entry, state.stop, state.target)) trade.PositionModify(ticket, state.stop, state.target);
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
      if(!PositionSelect(ticket))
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
            trade.PositionClose(ticket);
            g_cube_positions[i].active = false;
            continue;
         }
         if(targeted)
         {
            if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
            {
               trade.PositionClose(ticket);
               g_cube_positions[i].active = false;
               continue;
            }
            double minimum = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
            double volume = PositionGetDouble(POSITION_VOLUME);
            double partial = NormalizeDouble(volume * 0.8, 2);
            if(partial >= minimum && volume - partial >= minimum && trade.PositionClosePartial(ticket, partial) && AcceptedRetcode(trade.ResultRetcode()))
            {
               g_cube_positions[i].partial_done = true;
               g_cube_positions[i].stop = g_cube_positions[i].entry;
               g_cube_positions[i].trail = g_cube_positions[i].entry;
               g_cube_positions[i].target = 0.0;
               g_cube_positions[i].volume = volume - partial;
               trade.PositionModify(ticket, g_cube_positions[i].entry, 0.0);
            }
         }
      }
      else
      {
         bool trailing_stop = direction > 0 ? close_price <= g_cube_positions[i].trail : close_price >= g_cube_positions[i].trail;
         if(trailing_stop)
         {
            trade.PositionClose(ticket);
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
   double atr = GetATR(rates, 1, InpAtrPeriod);
   if(atr <= 0.0) return;
   for(int i = 0; i < ArraySize(g_cube_positions); i++)
   {
      if(!g_cube_positions[i].active || !g_cube_positions[i].partial_done) continue;
      if(g_cube_positions[i].direction > 0)
         g_cube_positions[i].trail = MathMax(g_cube_positions[i].entry, rates[1].close - atr * InpCubeTrailATR);
      else
         g_cube_positions[i].trail = MathMin(g_cube_positions[i].entry, rates[1].close + atr * InpCubeTrailATR);
      g_cube_positions[i].stop = g_cube_positions[i].trail;
      if(PositionSelect(g_cube_positions[i].ticket)) trade.PositionModify(g_cube_positions[i].ticket, g_cube_positions[i].trail, 0.0);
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
   double current = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(direction > 0 ? entry >= current : entry <= current) return false;
   double volume = CalculateVolume(direction, entry, sl);
   if(volume <= 0.0 || !ValidLevels(direction, entry, sl, tp)) return false;
   string comment = StringFormat("SOROKAFIN_CROSS_%I64u", (ulong)TimeCurrent());
   ulong order_ticket = 0;
   if(!SendPending(direction, volume, entry, sl, tp, comment, order_ticket)) return false;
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
   double stop = long_setup ? local_extreme - buffer : local_extreme + buffer;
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
      double current = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      if(direction > 0 ? entry_limit >= current : entry_limit <= current)
      {
         g_cube_pending_info.active = false;
         return;
      }
      ulong order_ticket = 0;
      if(!SendPending(direction, volume, entry_limit, stop, target, comment, order_ticket))
      {
         g_cube_pending_info.active = false;
         return;
      }
   }
   else
   {
      if(!SendMarket(direction, volume, stop, target, comment))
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

bool IsNewBar()
{
   datetime current = iTime(_Symbol, InpTimeframe, 0);
   if(current == g_last_signal_bar) return false;
   g_last_signal_bar = current;
   return true;
}

int OnInit()
{
   if(InpRiskPercent < 0.5 || InpRiskPercent > 1.0 || InpMaxSpreadPoints <= 0.0 || InpMaxDailyLossPct <= 0.0 || InpMaxDrawdownPct <= 0.0 || InpMaxPositions < 1 || InpAtrPeriod < 1 || InpCrossTPR <= 0.0 || InpCrossMinBodyATR < 0.0 || InpCrossStopBufferATR < 0.0 || InpCubeMinBodyATR < 0.0 || InpCubeStopBufferATR < 0.0 || InpCubeTrailATR <= 0.0 || InpCubeRewardMultiple <= 0.0 || InpCubeMaxWaitBars < 1 || InpOrderExpiryMinutes < 1 || (InpTimeframe != PERIOD_M15 && InpTimeframe != PERIOD_H1))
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
   ResetRiskState();
   g_last_signal_bar = 0;
   Print("Sorokafin Models EA initialized");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   ObjectsDeleteAll(0, "SOROKAFIN_");
   ChartRedraw(0);
   Print("Sorokafin Models EA stopped");
}

void OnTick()
{
   UpdateRiskState();
   CheckCubePendingExpiry();
   SyncCrossPositions();
   SyncCubePosition();
   ManageCubePositions();
   if(!IsNewBar()) return;
   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(_Symbol, InpTimeframe, 0, 200, rates);
   if(copied < 60) return;
   TryCross(rates);
   ProcessCubeSetups(rates);
   UpdateCubeTrail(rates);
}
