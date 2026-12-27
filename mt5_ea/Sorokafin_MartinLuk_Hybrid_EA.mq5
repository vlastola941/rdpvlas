#property copyright "Martin Luk Sorokafin research EA"
#property version "1.00"
#property strict

#include <Trade/Trade.mqh>

input group "=== Safety ==="
input bool InpEnableTrading = false;
input bool InpValidationApproved = false;
input bool InpEnableCube = true;
input bool InpEnableLiquidity = true;

input group "=== Martin Luk filters ==="
input bool InpUseClusteredEma = true;
input bool InpUseEmaPullback = true;
input bool InpUseParabolicGuard = true;
input bool InpUseSlowScaleRisk = true;
input bool InpUseVolumeConfirmation = false;
input bool InpUseUtadFakeout = false;
input bool InpUseOptionLevels = false;
input double InpMaxEmaSpreadATR = 1.0;
input double InpParabolicATR = 4.0;
input double InpVolumeMultiplier = 1.8;
input int InpVolumePeriod = 20;

input group "=== Sorokafin models ==="
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_H1;
input int InpAtrPeriod = 14;
input double InpCubeRewardMultiple = 1.75;
input double InpCubeStopBufferATR = 0.5;
input double InpLiquidityRewardMultiple = 1.5;
input double InpLiquidityImpulseATR = 1.5;
input double InpLiquidityStopBufferATR = 0.25;
input int InpLiquidityFractalBars = 5;

input group "=== Risk and exits ==="
input double InpRiskPercent = 1.0;
input double InpReducedRiskPercent = 0.5;
input int InpRiskWinStreak = 3;
input double InpEquityGrowthThresholdPct = 5.0;
input double InpMaxDailyLossPct = 2.0;
input double InpMaxDrawdownPct = 20.0;
input int InpMaxPositions = 1;
input double InpPartialCloseRatio = 0.60;
input double InpAlternativePartialCloseRatio = 0.80;
input bool InpUseAlternativePartial = false;
input bool InpBreakevenAfterPartial = true;
input double InpTrailATR = 1.5;

input group "=== Option levels ==="
input int InpOptionMaxDataAgeMinutes = 90;
input double InpOptionMinRewardR = 1.5;
input int InpServerUtcOffsetHours = 0;
input string InpOptionSymbol = "";

input group "=== Execution ==="
input ulong InpMagicNumber = 20269930;
input int InpDeviationPoints = 30;

CTrade trade;

int g_ema9_handle = INVALID_HANDLE;
int g_ema21_handle = INVALID_HANDLE;
int g_ema50_handle = INVALID_HANDLE;
int g_atr_handle = INVALID_HANDLE;
datetime g_last_bar = 0;

struct HybridPosition
{
   ulong ticket;
   bool active;
   bool partial_done;
   int direction;
   double entry;
   double stop;
   double target;
   double volume;
   double remaining;
   double pnl_accum;
   string comment;
};

HybridPosition g_position;
int g_consecutive_wins = 0;
double g_start_equity = 0.0;
double g_peak_equity = 0.0;
double g_day_start_equity = 0.0;
string g_risk_day = "";

datetime g_option_bar = 0;
bool g_option_valid = false;
double g_call_wall = 0.0;
double g_put_wall = 0.0;
double g_max_pain = 0.0;

bool TesterMode()
{
   return MQLInfoInteger(MQL_TESTER) != 0;
}

bool TradingAllowed()
{
   if(TesterMode()) return true;
   return InpEnableTrading && InpValidationApproved;
}

void EnsureHandles()
{
   if(g_ema9_handle == INVALID_HANDLE) g_ema9_handle = iMA(_Symbol, InpTimeframe, 9, 0, MODE_EMA, PRICE_CLOSE);
   if(g_ema21_handle == INVALID_HANDLE) g_ema21_handle = iMA(_Symbol, InpTimeframe, 21, 0, MODE_EMA, PRICE_CLOSE);
   if(g_ema50_handle == INVALID_HANDLE) g_ema50_handle = iMA(_Symbol, InpTimeframe, 50, 0, MODE_EMA, PRICE_CLOSE);
   if(g_atr_handle == INVALID_HANDLE) g_atr_handle = iATR(_Symbol, InpTimeframe, InpAtrPeriod);
}

void ReleaseHandles()
{
   if(g_ema9_handle != INVALID_HANDLE) IndicatorRelease(g_ema9_handle);
   if(g_ema21_handle != INVALID_HANDLE) IndicatorRelease(g_ema21_handle);
   if(g_ema50_handle != INVALID_HANDLE) IndicatorRelease(g_ema50_handle);
   if(g_atr_handle != INVALID_HANDLE) IndicatorRelease(g_atr_handle);
}

double ReadBuffer(int handle, int shift)
{
   if(handle == INVALID_HANDLE || shift < 0) return 0.0;
   double values[];
   ArraySetAsSeries(values, true);
   if(CopyBuffer(handle, 0, shift, 1, values) != 1) return 0.0;
   return values[0];
}

double ReadEMA9(int shift)
{
   EnsureHandles();
   return ReadBuffer(g_ema9_handle, shift);
}

double ReadEMA21(int shift)
{
   EnsureHandles();
   return ReadBuffer(g_ema21_handle, shift);
}

double ReadEMA50(int shift)
{
   EnsureHandles();
   return ReadBuffer(g_ema50_handle, shift);
}

double ReadATR(int shift)
{
   EnsureHandles();
   return ReadBuffer(g_atr_handle, shift);
}

bool CopySignalRates(MqlRates &rates[])
{
   ArraySetAsSeries(rates, true);
   return CopyRates(_Symbol, InpTimeframe, 0, 12, rates) == 12;
}

double BodyLow(MqlRates &rates[], int index)
{
   return MathMin(rates[index].open, rates[index].close);
}

double BodyHigh(MqlRates &rates[], int index)
{
   return MathMax(rates[index].open, rates[index].close);
}

double TickVolume(int shift)
{
   return iVolume(_Symbol, InpTimeframe, shift);
}

double VolumeSMA(int shift)
{
   if(InpVolumePeriod < 1 || shift < 0) return 0.0;
   double sum = 0.0;
   for(int i = 0; i < InpVolumePeriod; i++)
   {
      double value = TickVolume(shift + i);
      if(value < 0.0) return 0.0;
      sum += value;
   }
   return sum / InpVolumePeriod;
}

bool ClusteredAt(MqlRates &rates[], int index)
{
   if(index < 0 || index >= ArraySize(rates)) return false;
   double atr = ReadATR(index);
   double fast = ReadEMA9(index);
   double medium = ReadEMA21(index);
   double slow = ReadEMA50(index);
   if(atr <= 0.0 || fast <= 0.0 || medium <= 0.0 || slow <= 0.0) return false;
   double spread = MathMax(fast, MathMax(medium, slow)) - MathMin(fast, MathMin(medium, slow));
   return spread <= InpMaxEmaSpreadATR * atr;
}

bool DirectionalExit(int direction, MqlRates &rates[])
{
   double fast = ReadEMA9(1);
   if(fast <= 0.0) return false;
   return direction > 0 ? rates[1].close > fast : rates[1].close < fast;
}

bool ClusteredAllowed(int direction, MqlRates &rates[])
{
   return (ClusteredAt(rates, 1) || ClusteredAt(rates, 2)) && DirectionalExit(direction, rates);
}

bool PullbackReclaim(int direction, MqlRates &rates[])
{
   if(ArraySize(rates) < 4) return false;
   double previous_fast = ReadEMA9(2);
   double previous_medium = ReadEMA21(2);
   double current_fast = ReadEMA9(1);
   if(previous_fast <= 0.0 || previous_medium <= 0.0 || current_fast <= 0.0) return false;
   double zone_low = MathMin(previous_fast, previous_medium);
   double zone_high = MathMax(previous_fast, previous_medium);
   bool touched = rates[2].low <= zone_high && rates[2].high >= zone_low;
   if(direction > 0) return touched && rates[1].close > current_fast;
   return touched && rates[1].close < current_fast;
}

bool ParabolicReversal(int direction, MqlRates &rates[])
{
   if(ArraySize(rates) < 5) return false;
   double fast = ReadEMA9(1);
   double medium = ReadEMA21(1);
   if(fast <= 0.0 || medium <= 0.0) return false;
   double impulse_low = MathMin(rates[2].low, rates[3].low);
   double impulse_high = MathMax(rates[2].high, rates[3].high);
   if(direction < 0)
      return rates[1].close < fast && rates[1].close < medium && rates[1].low < impulse_low;
   return rates[1].close > fast && rates[1].close > medium && rates[1].high > impulse_high;
}

bool UtadFakeout(int direction, MqlRates &rates[])
{
   if(ArraySize(rates) < 7) return false;
   int extension_index = 4;
   int retrace_index = 3;
   double extension_atr = ReadATR(extension_index);
   double extension_ema = ReadEMA50(extension_index);
   if(extension_atr <= 0.0 || extension_ema <= 0.0) return false;
   double extension = (rates[extension_index].close - extension_ema) / extension_atr;
   if(direction < 0 && extension <= InpParabolicATR) return false;
   if(direction > 0 && extension >= -InpParabolicATR) return false;
   double retrace_medium = ReadEMA21(retrace_index);
   double retrace_slow = ReadEMA50(retrace_index);
   if(retrace_medium <= 0.0 || retrace_slow <= 0.0) return false;
   if(direction < 0)
   {
      if(rates[retrace_index].low > MathMin(retrace_medium, retrace_slow)) return false;
      if(rates[3].close >= rates[3].open && rates[2].close >= rates[2].open) return false;
      double bounce_high = MathMax(rates[2].high, rates[3].high);
      if(rates[1].high <= bounce_high) return false;
      return rates[1].close < ReadEMA9(1) && rates[1].close < ReadEMA21(1);
   }
   if(rates[retrace_index].high < MathMax(retrace_medium, retrace_slow)) return false;
   if(rates[3].close <= rates[3].open && rates[2].close <= rates[2].open) return false;
   double bounce_low = MathMin(rates[2].low, rates[3].low);
   if(rates[1].low >= bounce_low) return false;
   return rates[1].close > ReadEMA9(1) && rates[1].close > ReadEMA21(1);
}

bool ParabolicGuard(int direction, MqlRates &rates[])
{
   double atr = ReadATR(1);
   double slow = ReadEMA50(1);
   if(atr <= 0.0 || slow <= 0.0) return false;
   double extension = (rates[1].close - slow) / atr;
   if(MathAbs(extension) <= InpParabolicATR) return true;
   if(direction > 0 && extension > InpParabolicATR) return false;
   if(direction < 0 && extension < -InpParabolicATR) return false;
   if(InpUseUtadFakeout && UtadFakeout(direction, rates)) return true;
   return ParabolicReversal(direction, rates);
}

bool VolumeConfirmedBreak(int direction, MqlRates &rates[])
{
   if(ArraySize(rates) < 7) return false;
   int peak = 3;
   if(direction < 0)
   {
      for(int i = 4; i <= 6; i++) if(rates[i].high > rates[peak].high) peak = i;
   }
   else
   {
      for(int i = 4; i <= 6; i++) if(rates[i].low < rates[peak].low) peak = i;
   }
   double average = VolumeSMA(peak);
   if(average <= 0.0 || TickVolume(peak) < InpVolumeMultiplier * average) return false;
   double fast = ReadEMA9(1);
   if(fast <= 0.0) return false;
   return direction < 0 ? rates[1].close < fast : rates[1].close > fast;
}

bool OptionSymbolMatches(string candidate)
{
   if(candidate == "") return false;
   if(InpOptionSymbol != "") return candidate == InpOptionSymbol;
   if(candidate == _Symbol) return true;
   return StringFind(_Symbol, candidate) == 0 || StringFind(candidate, _Symbol) == 0;
}

datetime OptionTimestamp(string value)
{
   if(StringLen(value) < 19) return 0;
   string date = StringSubstr(value, 0, 10);
   string clock = StringSubstr(value, 11, 8);
   datetime parsed = StringToTime(date + " " + clock);
   return parsed + InpServerUtcOffsetHours * 3600;
}

bool LoadOptionLevels(datetime bar_time)
{
   if(g_option_bar == bar_time) return g_option_valid;
   g_option_bar = bar_time;
   g_option_valid = false;
   int handle = FileOpen("cme_levels.csv", FILE_READ | FILE_ANSI);
   if(handle == INVALID_HANDLE) return false;
   bool found = false;
   while(!FileIsEnding(handle))
   {
      string line = FileReadString(handle);
      if(line == "" || StringFind(line, "updated") == 0) continue;
      string fields[];
      int count = StringSplit(line, ',', fields);
      if(count < 10 || !OptionSymbolMatches(fields[1])) continue;
      datetime updated = OptionTimestamp(fields[0]);
      if(updated <= 0 || TimeCurrent() < updated || TimeCurrent() - updated > InpOptionMaxDataAgeMinutes * 60) continue;
      double call_wall = StringToDouble(fields[3]);
      double put_wall = StringToDouble(fields[4]);
      if(call_wall <= 0.0 || put_wall <= 0.0) continue;
      g_call_wall = call_wall;
      g_put_wall = put_wall;
      g_max_pain = StringToDouble(fields[5]);
      g_option_valid = true;
      found = true;
      break;
   }
   FileClose(handle);
   return found;
}

bool OptionLevelsAllowed(int direction, MqlRates &rates[], double entry, double stop)
{
   if(!InpUseOptionLevels) return true;
   if(ArraySize(rates) < 3 || !LoadOptionLevels(rates[1].time)) return false;
   if(direction < 0)
   {
      if(rates[2].high < g_call_wall || rates[1].close >= g_call_wall) return false;
   }
   else
   {
      if(rates[2].low > g_put_wall || rates[1].close <= g_put_wall) return false;
   }
   if(g_max_pain > 0.0)
   {
      double risk = MathAbs(entry - stop);
      if(risk <= 0.0) return false;
      double reward = direction < 0 ? entry - g_max_pain : g_max_pain - entry;
      if(reward < InpOptionMinRewardR * risk) return false;
   }
   return true;
}

bool FilterParametersValid()
{
   if(InpMaxEmaSpreadATR < 0.0 || InpParabolicATR <= 0.0 || InpVolumeMultiplier <= 0.0) return false;
   if(InpVolumePeriod < 1 || InpOptionMaxDataAgeMinutes < 0 || InpOptionMinRewardR <= 0.0) return false;
   return true;
}

bool FiltersAllowed(int direction, MqlRates &rates[], double entry, double stop)
{
   if(!FilterParametersValid()) return false;
   if(InpUseClusteredEma && !ClusteredAllowed(direction, rates)) return false;
   if(InpUseEmaPullback && !PullbackReclaim(direction, rates)) return false;
   if(InpUseParabolicGuard && !ParabolicGuard(direction, rates)) return false;
   if(InpUseVolumeConfirmation && !VolumeConfirmedBreak(direction, rates)) return false;
   if(InpUseUtadFakeout && !UtadFakeout(direction, rates)) return false;
   return OptionLevelsAllowed(direction, rates, entry, stop);
}

string RiskKey(string suffix)
{
   return StringFormat("MARTIN_LUK_%I64u_%I64u_%s_%s", (ulong)InpMagicNumber, (ulong)AccountInfoInteger(ACCOUNT_LOGIN), _Symbol, suffix);
}

void SaveRiskState()
{
   GlobalVariableSet(RiskKey("WINS"), g_consecutive_wins);
   GlobalVariableSet(RiskKey("START_EQUITY"), g_start_equity);
   GlobalVariableSet(RiskKey("PEAK_EQUITY"), g_peak_equity);
   GlobalVariableSet(RiskKey("DAY_START_EQUITY"), g_day_start_equity);
   if(g_risk_day != "") GlobalVariableSet(RiskKey("RISK_DAY"), (double)StringToTime(g_risk_day));
}

void LoadRiskState()
{
   string key = RiskKey("WINS");
   if(GlobalVariableCheck(key)) g_consecutive_wins = (int)GlobalVariableGet(key);
   key = RiskKey("START_EQUITY");
   if(GlobalVariableCheck(key)) g_start_equity = GlobalVariableGet(key);
   key = RiskKey("PEAK_EQUITY");
   if(GlobalVariableCheck(key)) g_peak_equity = GlobalVariableGet(key);
   key = RiskKey("DAY_START_EQUITY");
   if(GlobalVariableCheck(key)) g_day_start_equity = GlobalVariableGet(key);
   key = RiskKey("RISK_DAY");
   if(GlobalVariableCheck(key))
   {
      datetime day = (datetime)GlobalVariableGet(key);
      if(day > 0) g_risk_day = TimeToString(day, TIME_DATE);
   }
}

bool RiskParametersValid()
{
   if(InpRiskPercent <= 0.0 || InpReducedRiskPercent <= 0.0 || InpReducedRiskPercent > InpRiskPercent) return false;
   if(InpRiskWinStreak < 1 || InpEquityGrowthThresholdPct < 0.0) return false;
   if(InpMaxDailyLossPct <= 0.0 || InpMaxDrawdownPct <= 0.0 || InpMaxPositions < 1) return false;
   if(InpPartialCloseRatio <= 0.0 || InpPartialCloseRatio >= 1.0) return false;
   if(InpAlternativePartialCloseRatio <= 0.0 || InpAlternativePartialCloseRatio >= 1.0) return false;
   return true;
}

void UpdateRiskState()
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   string day = TimeToString(TimeCurrent(), TIME_DATE);
   bool changed = false;
   if(g_start_equity <= 0.0)
   {
      g_start_equity = equity;
      changed = true;
   }
   if(g_risk_day == "" || day != g_risk_day || g_day_start_equity <= 0.0)
   {
      g_risk_day = day;
      g_day_start_equity = equity;
      changed = true;
   }
   if(g_peak_equity <= 0.0 || equity > g_peak_equity)
   {
      g_peak_equity = equity;
      changed = true;
   }
   if(changed) SaveRiskState();
}

bool RiskAllowed()
{
   if(!RiskParametersValid() || !TradingAllowed()) return false;
   UpdateRiskState();
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0.0 || g_day_start_equity <= 0.0 || g_peak_equity <= 0.0) return false;
   double daily_loss = (g_day_start_equity - equity) / g_day_start_equity * 100.0;
   double drawdown = (g_peak_equity - equity) / g_peak_equity * 100.0;
   return daily_loss < InpMaxDailyLossPct && drawdown < InpMaxDrawdownPct;
}

double SlowScaleRiskPercent()
{
   UpdateRiskState();
   if(!InpUseSlowScaleRisk) return InpRiskPercent;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(g_consecutive_wins >= InpRiskWinStreak) return InpReducedRiskPercent;
   if(equity > g_start_equity * (1.0 + InpEquityGrowthThresholdPct / 100.0)) return InpReducedRiskPercent;
   return InpRiskPercent;
}

void RegisterTradeResult(double pnl)
{
   if(pnl > 0.0) g_consecutive_wins++;
   else if(pnl < 0.0) g_consecutive_wins = 0;
   SaveRiskState();
   UpdateRiskState();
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

bool CanOpen()
{
   return CountEAPositions() < InpMaxPositions && !HasEAOrders() && !g_position.active;
}

bool NormalizeVolume(string symbol, double requested, double &volume)
{
   double minimum = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
   double maximum = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
   double step = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
   if(minimum <= 0.0 || maximum < minimum || step <= 0.0 || requested < minimum) return false;
   int digits = 8;
   for(int i = 0; i <= 8; i++)
   {
      if(NormalizeDouble(step, i) == step)
      {
         digits = i;
         break;
      }
   }
   volume = NormalizeDouble(MathFloor(requested / step) * step, digits);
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
   double requested = equity * SlowScaleRiskPercent() / 100.0 / risk_per_lot;
   double volume = 0.0;
   if(!NormalizeVolume(_Symbol, requested, volume)) return 0.0;
   return volume;
}

bool AcceptedRetcode(uint retcode)
{
   return retcode == TRADE_RETCODE_DONE || retcode == TRADE_RETCODE_DONE_PARTIAL || retcode == TRADE_RETCODE_PLACED;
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

double PartialRatio()
{
   return InpUseAlternativePartial ? InpAlternativePartialCloseRatio : InpPartialCloseRatio;
}

bool ClosePartialPosition(ulong ticket, double requested, ulong &remaining_ticket, double &closed_pnl)
{
   remaining_ticket = 0;
   closed_pnl = 0.0;
   if(!PositionSelectByTicket(ticket)) return false;
   double current = PositionGetDouble(POSITION_VOLUME);
   double minimum = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double normalized = 0.0;
   if(current <= 0.0 || !NormalizeVolume(_Symbol, requested, normalized)) return false;
   if(current - normalized < minimum) return false;
   int direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
   double entry = PositionGetDouble(POSITION_PRICE_OPEN);
   double exit_price = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   ENUM_ORDER_TYPE close_type = ORDER_TYPE_SELL;
   if(direction < 0) close_type = ORDER_TYPE_BUY;
   if(!OrderCalcProfit(close_type, _Symbol, normalized, entry, exit_price, closed_pnl)) return false;
   string comment = PositionGetString(POSITION_COMMENT);
   bool sent = false;
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
      sent = trade.PositionClosePartial(ticket, normalized);
   else
      sent = direction > 0 ? trade.Sell(normalized, _Symbol, 0.0, 0.0, 0.0, comment + "_REDUCE") : trade.Buy(normalized, _Symbol, 0.0, 0.0, 0.0, comment + "_REDUCE");
   if(!sent || !AcceptedRetcode(trade.ResultRetcode())) return false;
   remaining_ticket = FindPositionByComment(comment);
   if(remaining_ticket == 0 && PositionSelectByTicket(ticket)) remaining_ticket = ticket;
   return remaining_ticket > 0;
}

bool ClosePositionTicket(ulong ticket)
{
   if(!PositionSelectByTicket(ticket)) return false;
   int direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
   double volume = PositionGetDouble(POSITION_VOLUME);
   double entry = PositionGetDouble(POSITION_PRICE_OPEN);
   double exit_price = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   ENUM_ORDER_TYPE close_type = ORDER_TYPE_SELL;
   if(direction < 0) close_type = ORDER_TYPE_BUY;
   double pnl = 0.0;
   OrderCalcProfit(close_type, _Symbol, volume, entry, exit_price, pnl);
   if(!trade.PositionClose(ticket) || !AcceptedRetcode(trade.ResultRetcode())) return false;
   if(g_position.active && g_position.ticket == ticket)
   {
      g_position.pnl_accum += pnl;
      RegisterTradeResult(g_position.pnl_accum);
      g_position.active = false;
   }
   return true;
}

bool LastExitDealPnL(ulong ticket, double &pnl)
{
   pnl = 0.0;
   if(!HistorySelectByPosition(ticket)) return false;
   bool found = false;
   datetime latest = 0;
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
   {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0 || HistoryDealGetInteger(deal, DEAL_POSITION_ID) != (long)ticket) continue;
      long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
      if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY) continue;
      datetime deal_time = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
      if(!found || deal_time >= latest)
      {
         latest = deal_time;
         pnl = HistoryDealGetDouble(deal, DEAL_PROFIT) + HistoryDealGetDouble(deal, DEAL_SWAP) + HistoryDealGetDouble(deal, DEAL_COMMISSION);
         found = true;
      }
   }
   return found;
}

void ManagePosition()
{
   if(!g_position.active) return;
   if(g_position.ticket == 0) g_position.ticket = FindPositionByComment(g_position.comment);
   if(g_position.ticket == 0 || !PositionSelectByTicket(g_position.ticket))
   {
      if(g_position.ticket > 0)
      {
         double residual_pnl = 0.0;
         if(LastExitDealPnL(g_position.ticket, residual_pnl))
         {
            g_position.pnl_accum += residual_pnl;
            RegisterTradeResult(g_position.pnl_accum);
            g_position.active = false;
         }
      }
      return;
   }
   g_position.remaining = PositionGetDouble(POSITION_VOLUME);
   int direction = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
   double close_price = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   bool stopped = direction > 0 ? close_price <= g_position.stop : close_price >= g_position.stop;
   if(stopped)
   {
      ClosePositionTicket(g_position.ticket);
      return;
   }
   if(!g_position.partial_done && g_position.target > 0.0)
   {
      bool targeted = direction > 0 ? close_price >= g_position.target : close_price <= g_position.target;
      if(targeted)
      {
         ulong remaining_ticket = 0;
         double closed_pnl = 0.0;
         if(ClosePartialPosition(g_position.ticket, g_position.remaining * PartialRatio(), remaining_ticket, closed_pnl))
         {
            g_position.pnl_accum += closed_pnl;
            g_position.ticket = remaining_ticket;
            g_position.partial_done = true;
            g_position.target = 0.0;
            if(InpBreakevenAfterPartial) g_position.stop = g_position.entry;
            if(PositionSelectByTicket(remaining_ticket))
            {
               g_position.volume = PositionGetDouble(POSITION_VOLUME);
               g_position.remaining = g_position.volume;
               trade.PositionModify(remaining_ticket, g_position.stop, 0.0);
            }
         }
         return;
      }
   }
   if(g_position.partial_done && InpTrailATR > 0.0)
   {
      double atr = ReadATR(1);
      if(atr > 0.0)
      {
         double candidate = direction > 0 ? MathMax(g_position.entry, close_price - InpTrailATR * atr) : MathMin(g_position.entry, close_price + InpTrailATR * atr);
         if((direction > 0 && candidate > g_position.stop) || (direction < 0 && candidate < g_position.stop))
         {
            if(PositionSelectByTicket(g_position.ticket) && trade.PositionModify(g_position.ticket, candidate, 0.0)) g_position.stop = candidate;
         }
      }
   }
   stopped = direction > 0 ? close_price <= g_position.stop : close_price >= g_position.stop;
   if(stopped) ClosePositionTicket(g_position.ticket);
}

bool ValidLevels(int direction, double entry, double stop, double target)
{
   if(entry <= 0.0 || stop <= 0.0 || target <= 0.0) return false;
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   long stops_level = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double minimum = MathMax((double)stops_level * point, SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID));
   if(direction > 0) return stop < entry && target > entry && entry - stop >= minimum && target - entry >= minimum;
   return stop > entry && target < entry && stop - entry >= minimum && entry - target >= minimum;
}

bool SendMarket(int direction, double volume, double stop, double target)
{
   if(!RiskAllowed() || !CanOpen()) return false;
   string comment = StringFormat("MARTIN_LUK_%I64u", (ulong)TimeCurrent());
   trade.SetExpertMagicNumber(InpMagicNumber);
   trade.SetDeviationInPoints(InpDeviationPoints);
   bool sent = direction > 0 ? trade.Buy(volume, _Symbol, 0.0, stop, target, comment) : trade.Sell(volume, _Symbol, 0.0, stop, target, comment);
   if(!sent || !AcceptedRetcode(trade.ResultRetcode())) return false;
   g_position.active = true;
   g_position.partial_done = false;
   g_position.direction = direction;
   g_position.entry = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   g_position.stop = stop;
   g_position.target = target;
   g_position.volume = volume;
   g_position.remaining = volume;
   g_position.pnl_accum = 0.0;
   g_position.comment = comment;
   g_position.ticket = FindPositionByComment(comment);
   if(g_position.ticket > 0 && PositionSelectByTicket(g_position.ticket))
   {
      double target_offset = MathAbs(g_position.target - g_position.entry);
      g_position.entry = PositionGetDouble(POSITION_PRICE_OPEN);
      g_position.target = g_position.entry + direction * target_offset;
      g_position.volume = PositionGetDouble(POSITION_VOLUME);
      g_position.remaining = g_position.volume;
   }
   return true;
}

bool CubeSignal(MqlRates &rates[], int &direction, double &stop, double &target_offset)
{
   if(ArraySize(rates) < 4) return false;
   bool bearish = rates[2].close > rates[2].open && rates[1].close < rates[1].open && BodyHigh(rates, 1) >= BodyHigh(rates, 2) && BodyLow(rates, 1) <= BodyLow(rates, 2);
   bool bullish = rates[2].close < rates[2].open && rates[1].close > rates[1].open && BodyLow(rates, 1) <= BodyLow(rates, 2) && BodyHigh(rates, 1) >= BodyHigh(rates, 2);
   if(!bearish && !bullish) return false;
   double atr = ReadATR(1);
   if(atr <= 0.0) return false;
   direction = bearish ? 1 : -1;
   stop = direction > 0 ? rates[1].low - InpCubeStopBufferATR * atr : rates[1].high + InpCubeStopBufferATR * atr;
   double height = direction > 0 ? rates[1].close - BodyLow(rates, 1) : BodyHigh(rates, 1) - rates[1].close;
   if(height <= 0.0) height = MathAbs(rates[1].close - rates[1].open);
   target_offset = height * InpCubeRewardMultiple;
   return stop > 0.0 && target_offset > 0.0;
}

bool LiquiditySignal(MqlRates &rates[], int &direction, double &stop, double &target_offset)
{
   if(ArraySize(rates) < 8 || InpLiquidityFractalBars < 1) return false;
   int impulse = 2;
   double atr = ReadATR(impulse);
   if(atr <= 0.0 || rates[impulse].high - rates[impulse].low <= InpLiquidityImpulseATR * atr) return false;
   double prior_high = rates[3].high;
   double prior_low = rates[3].low;
   for(int i = 4; i < 3 + InpLiquidityFractalBars && i < ArraySize(rates); i++)
   {
      prior_high = MathMax(prior_high, rates[i].high);
      prior_low = MathMin(prior_low, rates[i].low);
   }
   bool bullish = rates[impulse].close > rates[impulse].open && rates[impulse].high > prior_high;
   bool bearish = rates[impulse].close < rates[impulse].open && rates[impulse].low < prior_low;
   if(bullish)
   {
      if(rates[1].close >= rates[impulse].low) return false;
      direction = -1;
      stop = rates[impulse].high + InpLiquidityStopBufferATR * ReadATR(1);
   }
   else if(bearish)
   {
      if(rates[1].close <= rates[impulse].high) return false;
      direction = 1;
      stop = rates[impulse].low - InpLiquidityStopBufferATR * ReadATR(1);
   }
   else return false;
   target_offset = (rates[impulse].high - rates[impulse].low) * InpLiquidityRewardMultiple;
   return stop > 0.0 && target_offset > 0.0;
}

void TryEntries(MqlRates &rates[])
{
   if(!TradingAllowed() || !RiskAllowed() || !CanOpen()) return;
   int direction = 0;
   double stop = 0.0;
   double target_offset = 0.0;
   bool found = false;
   if(InpEnableCube) found = CubeSignal(rates, direction, stop, target_offset);
   if(!found && InpEnableLiquidity) found = LiquiditySignal(rates, direction, stop, target_offset);
   if(!found) return;
   double entry = direction > 0 ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double target = entry + direction * target_offset;
   if(!ValidLevels(direction, entry, stop, target) || !FiltersAllowed(direction, rates, entry, stop)) return;
   double volume = CalculateVolume(direction, entry, stop);
   if(volume > 0.0) SendMarket(direction, volume, stop, target);
}

int OnInit()
{
   EnsureHandles();
   LoadRiskState();
   UpdateRiskState();
   g_last_bar = iTime(_Symbol, InpTimeframe, 0);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   ReleaseHandles();
}

void OnTick()
{
   ManagePosition();
   datetime current_bar = iTime(_Symbol, InpTimeframe, 0);
   if(current_bar == 0 || current_bar == g_last_bar) return;
   g_last_bar = current_bar;
   MqlRates rates[];
   if(!CopySignalRates(rates)) return;
   TryEntries(rates);
}
