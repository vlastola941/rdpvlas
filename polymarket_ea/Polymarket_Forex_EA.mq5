#property copyright "Polymarket Macro MT5"
#property version   "3.30"
#property strict

#include <Trade/Trade.mqh>

input group "=== Торговля ==="
input double   InpLotSize          = 0.01;
input ENUM_TIMEFRAMES InpAtrTF     = PERIOD_M15;
input int      InpAtrPeriod        = 14;
input double   InpAtrSlMult        = 1.8;
input double   InpTargetRR         = 2.0;
input double   InpBeTriggerR       = 1.1;
input ulong    InpMagicNumber      = 20269922;
input int      InpCooldownMin      = 20;
input int      InpMaxPositions     = 3;
input double   InpMinFreeMarginPct = 30.0;
input bool     InpBlockWeekend     = true;
input double   InpMaxDailyLossPct  = 2.0;
input double   InpMaxDrawdownPct   = 5.0;

input group "=== Polymarket ==="
input double   InpMinLiquidity     = 30000.0;
input bool     InpDynamicThreshold = true;
input double   InpManualJumpPct    = 6.5;
input int      InpWindowMinutes    = 10;
input int      InpPollSeconds      = 30;
input int      InpMinDaysToExpiry  = 3;

input group "=== Символы ==="
input string   InpSymGold          = "XAUUSD";
input string   InpSymOil           = "USOIL";
input string   InpSymIndex         = "US100";
input string   InpSymUsdJpy        = "USDJPY";
input string   InpSymEurUsd        = "EURUSD";

CTrade trade;

struct MarketHist
{
   string   id;
   double   probs[];
   datetime times[];
   datetime lastSeen;
};

struct CooldownItem
{
   string   symbol;
   datetime lastTime;
};

MarketHist   g_markets[];
CooldownItem g_cooldowns[];
datetime     g_lastBeCheck = 0;
int          g_apiErrorCount = 0;
int          g_signalCount = 0;
double       g_dayStartEquity = 0.0;
double       g_peakEquity = 0.0;
string       g_riskDay = "";

bool IsDigit(ushort c)
{
   return c >= 48 && c <= 57;
}

bool ParseFixedInt(string &s, int pos, int count, int &value)
{
   if(pos < 0 || count < 1 || pos + count > StringLen(s)) return false;
   value = 0;
   for(int i = 0; i < count; i++)
   {
      ushort c = StringGetCharacter(s, pos + i);
      if(!IsDigit(c)) return false;
      value = value * 10 + (c - 48);
   }
   return true;
}

bool IsLeapYear(int year)
{
   return (year % 4 == 0 && year % 100 != 0) || year % 400 == 0;
}

int DaysInMonth(int year, int month)
{
   if(month == 2) return IsLeapYear(year) ? 29 : 28;
   if(month == 4 || month == 6 || month == 9 || month == 11) return 30;
   return 31;
}

long DaysFromCivil(long year, long month, long day)
{
   year -= (month <= 2 ? 1 : 0);
   long era = (year >= 0 ? year : year - 399) / 400;
   long yoe = year - era * 400;
   long mp = month + (month > 2 ? -3 : 9);
   long doy = (153 * mp + 2) / 5 + day - 1;
   long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
   return era * 146097 + doe - 719468;
}

datetime ParseIso8601Utc(string iso)
{
   StringTrimLeft(iso);
   StringTrimRight(iso);
   int len = StringLen(iso);
   if(len < 19) return 0;
   if(StringGetCharacter(iso, 4) != 45 || StringGetCharacter(iso, 7) != 45) return 0;
   if(StringGetCharacter(iso, 10) != 84 && StringGetCharacter(iso, 10) != 116 && StringGetCharacter(iso, 10) != 32) return 0;
   if(StringGetCharacter(iso, 13) != 58 || StringGetCharacter(iso, 16) != 58) return 0;

   int year, month, day, hour, minute, second;
   if(!ParseFixedInt(iso, 0, 4, year) || !ParseFixedInt(iso, 5, 2, month) ||
      !ParseFixedInt(iso, 8, 2, day) || !ParseFixedInt(iso, 11, 2, hour) ||
      !ParseFixedInt(iso, 14, 2, minute) || !ParseFixedInt(iso, 17, 2, second)) return 0;
   if(month < 1 || month > 12 || day < 1 || day > DaysInMonth(year, month)) return 0;
   if(hour > 23 || minute > 59 || second > 59) return 0;

   int pos = 19;
   if(pos < len && StringGetCharacter(iso, pos) == 46)
   {
      pos++;
      int fractionStart = pos;
      while(pos < len && IsDigit(StringGetCharacter(iso, pos))) pos++;
      if(pos == fractionStart) return 0;
   }

   int offsetSeconds = 0;
   if(pos < len)
   {
      ushort zone = StringGetCharacter(iso, pos);
      if(zone == 90 || zone == 122)
      {
         pos++;
      }
      else if(zone == 43 || zone == 45)
      {
         int sign = zone == 43 ? 1 : -1;
         pos++;
         int zoneHour, zoneMinute;
         if(!ParseFixedInt(iso, pos, 2, zoneHour)) return 0;
         pos += 2;
         if(pos < len && StringGetCharacter(iso, pos) == 58) pos++;
         if(!ParseFixedInt(iso, pos, 2, zoneMinute)) return 0;
         pos += 2;
         if(zoneHour > 23 || zoneMinute > 59) return 0;
         offsetSeconds = sign * (zoneHour * 3600 + zoneMinute * 60);
      }
      else return 0;
   }
   if(pos != len) return 0;

   long days = DaysFromCivil(year, month, day);
   long total = days * 86400 + hour * 3600 + minute * 60 + second - offsetSeconds;
   return (datetime)total;
}

void JsonSkipWhitespace(string &s, int &pos)
{
   while(pos < StringLen(s))
   {
      ushort c = StringGetCharacter(s, pos);
      if(c == 32 || c == 9 || c == 10 || c == 13) pos++;
      else break;
   }
}

bool JsonReadStringRaw(string &s, int &pos, int &start, int &end)
{
   if(pos >= StringLen(s) || StringGetCharacter(s, pos) != 34) return false;
   pos++;
   start = pos;
   while(pos < StringLen(s))
   {
      ushort c = StringGetCharacter(s, pos);
      if(c == 92)
      {
         pos += 2;
         continue;
      }
      if(c == 34)
      {
         end = pos;
         pos++;
         return true;
      }
      pos++;
   }
   return false;
}

string JsonUnescape(string value)
{
   string result = "";
   int pos = 0;
   int len = StringLen(value);
   while(pos < len)
   {
      int start = pos;
      while(pos < len && StringGetCharacter(value, pos) != 92) pos++;
      if(pos > start) result += StringSubstr(value, start, pos - start);
      if(pos >= len) break;
      pos++;
      if(pos >= len)
      {
         result += "\\";
         break;
      }
      ushort escaped = StringGetCharacter(value, pos);
      pos++;
      if(escaped == 34) result += "\"";
      else if(escaped == 92) result += "\\";
      else if(escaped == 47) result += "/";
      else if(escaped == 110) result += "\n";
      else if(escaped == 114) result += "\r";
      else if(escaped == 116) result += "\t";
      else if(escaped == 117)
      {
         int remaining = len - (pos - 2);
         if(remaining >= 6)
         {
            result += StringSubstr(value, pos - 2, 6);
            pos += 4;
         }
         else
         {
            result += StringSubstr(value, pos - 2, remaining);
            pos = len;
         }
      }
      else result += StringSubstr(value, pos - 2, 2);
   }
   return result;
}

bool JsonSkipValue(string &s, int &pos)
{
   JsonSkipWhitespace(s, pos);
   if(pos >= StringLen(s)) return false;
   ushort c = StringGetCharacter(s, pos);
   if(c == 34)
   {
      int start, end;
      return JsonReadStringRaw(s, pos, start, end);
   }
   if(c == 123 || c == 91)
   {
      int depth = 0;
      bool inString = false;
      bool escaped = false;
      while(pos < StringLen(s))
      {
         c = StringGetCharacter(s, pos);
         if(inString)
         {
            if(escaped) escaped = false;
            else if(c == 92) escaped = true;
            else if(c == 34) inString = false;
            pos++;
            continue;
         }
         if(c == 34)
         {
            inString = true;
            pos++;
            continue;
         }
         if(c == 123 || c == 91)
         {
            depth++;
            pos++;
            continue;
         }
         if(c == 125 || c == 93)
         {
            if(depth <= 0) return false;
            depth--;
            pos++;
            if(depth == 0) return true;
            continue;
         }
         pos++;
      }
      return false;
   }

   int start = pos;
   while(pos < StringLen(s))
   {
      c = StringGetCharacter(s, pos);
      if(c == 44 || c == 125 || c == 93) break;
      pos++;
   }
   return pos > start;
}

bool JsonGetField(string &obj, string wanted, string &raw)
{
   int pos = 0;
   JsonSkipWhitespace(obj, pos);
   if(pos >= StringLen(obj) || StringGetCharacter(obj, pos) != 123) return false;
   pos++;
   while(pos < StringLen(obj))
   {
      JsonSkipWhitespace(obj, pos);
      if(pos >= StringLen(obj)) return false;
      if(StringGetCharacter(obj, pos) == 125) return false;
      int keyStart, keyEnd;
      if(!JsonReadStringRaw(obj, pos, keyStart, keyEnd)) return false;
      string key = JsonUnescape(StringSubstr(obj, keyStart, keyEnd - keyStart));
      JsonSkipWhitespace(obj, pos);
      if(pos >= StringLen(obj) || StringGetCharacter(obj, pos) != 58) return false;
      pos++;
      JsonSkipWhitespace(obj, pos);
      int valueStart = pos;
      if(!JsonSkipValue(obj, pos)) return false;
      if(key == wanted)
      {
         raw = StringSubstr(obj, valueStart, pos - valueStart);
         return true;
      }
      JsonSkipWhitespace(obj, pos);
      if(pos < StringLen(obj) && StringGetCharacter(obj, pos) == 44)
      {
         pos++;
         continue;
      }
      if(pos < StringLen(obj) && StringGetCharacter(obj, pos) == 125)
      {
         pos++;
         return false;
      }
      return false;
   }
   return false;
}

string JsonStringValue(string raw)
{
   StringTrimLeft(raw);
   StringTrimRight(raw);
   int len = StringLen(raw);
   if(len < 2 || StringGetCharacter(raw, 0) != 34 || StringGetCharacter(raw, len - 1) != 34) return "";
   return JsonUnescape(StringSubstr(raw, 1, len - 2));
}

bool JsonNumberSyntax(string &s)
{
   int pos = 0;
   int len = StringLen(s);
   if(len == 0) return false;
   ushort c = StringGetCharacter(s, pos);
   if(c == 45 || c == 43) pos++;
   int digits = 0;
   while(pos < len && IsDigit(StringGetCharacter(s, pos)))
   {
      pos++;
      digits++;
   }
   if(pos < len && StringGetCharacter(s, pos) == 46)
   {
      pos++;
      while(pos < len && IsDigit(StringGetCharacter(s, pos)))
      {
         pos++;
         digits++;
      }
   }
   if(digits == 0) return false;
   if(pos < len && (StringGetCharacter(s, pos) == 101 || StringGetCharacter(s, pos) == 69))
   {
      pos++;
      if(pos < len && (StringGetCharacter(s, pos) == 45 || StringGetCharacter(s, pos) == 43)) pos++;
      int exponentDigits = 0;
      while(pos < len && IsDigit(StringGetCharacter(s, pos)))
      {
         pos++;
         exponentDigits++;
      }
      if(exponentDigits == 0) return false;
   }
   return pos == len;
}

bool JsonParseNumber(string raw, double &value)
{
   StringTrimLeft(raw);
   StringTrimRight(raw);
   int len = StringLen(raw);
   if(len >= 2 && StringGetCharacter(raw, 0) == 34 && StringGetCharacter(raw, len - 1) == 34)
   {
      raw = JsonUnescape(StringSubstr(raw, 1, len - 2));
      StringTrimLeft(raw);
      StringTrimRight(raw);
   }
   if(!JsonNumberSyntax(raw)) return false;
   value = StringToDouble(raw);
   return true;
}

bool JsonFieldNumber(string &obj, string key, double &value)
{
   string raw;
   if(!JsonGetField(obj, key, raw)) return false;
   return JsonParseNumber(raw, value);
}

string JsonFieldString(string &obj, string key)
{
   string raw;
   if(!JsonGetField(obj, key, raw)) return "";
   return JsonStringValue(raw);
}

string JsonFieldArray(string &obj, string key)
{
   string raw;
   if(!JsonGetField(obj, key, raw)) return "";
   StringTrimLeft(raw);
   StringTrimRight(raw);
   if(StringLen(raw) > 0 && StringGetCharacter(raw, 0) == 91) return raw;
   string decoded = JsonStringValue(raw);
   StringTrimLeft(decoded);
   StringTrimRight(decoded);
   if(StringLen(decoded) > 0 && StringGetCharacter(decoded, 0) == 91) return decoded;
   return "";
}

bool JsonArrayItemRaw(string &s, int wanted, string &raw)
{
   if(wanted < 0) return false;
   int pos = 0;
   JsonSkipWhitespace(s, pos);
   if(pos >= StringLen(s) || StringGetCharacter(s, pos) != 91) return false;
   pos++;
   int index = 0;
   while(pos < StringLen(s))
   {
      JsonSkipWhitespace(s, pos);
      if(pos >= StringLen(s) || StringGetCharacter(s, pos) == 93) return false;
      int start = pos;
      if(!JsonSkipValue(s, pos)) return false;
      if(index == wanted)
      {
         raw = StringSubstr(s, start, pos - start);
         return true;
      }
      index++;
      JsonSkipWhitespace(s, pos);
      if(pos < StringLen(s) && StringGetCharacter(s, pos) == 44)
      {
         pos++;
         continue;
      }
      if(pos < StringLen(s) && StringGetCharacter(s, pos) == 93)
      {
         pos++;
         return false;
      }
      return false;
   }
   return false;
}

double GetYesProbability(string &chunk)
{
   string outcomesRaw = JsonFieldArray(chunk, "outcomes");
   string pricesRaw = JsonFieldArray(chunk, "outcomePrices");
   if(outcomesRaw == "" || pricesRaw == "") return 0.0;

   int yesIndex = -1;
   for(int i = 0; i < 1000; i++)
   {
      string item;
      if(!JsonArrayItemRaw(outcomesRaw, i, item)) break;
      string outcome = JsonStringValue(item);
      StringTrimLeft(outcome);
      StringTrimRight(outcome);
      StringToLower(outcome);
      if(outcome == "yes")
      {
         yesIndex = i;
         break;
      }
   }
   if(yesIndex < 0) return 0.0;

   string priceRaw;
   double price = 0.0;
   if(!JsonArrayItemRaw(pricesRaw, yesIndex, priceRaw)) return 0.0;
   if(!JsonParseNumber(priceRaw, price)) return 0.0;
   if(price < 0.0 || price > 1.0) return 0.0;
   return price;
}

double GetRequiredJumpPct(double liquidityUsd)
{
   if(!InpDynamicThreshold) return InpManualJumpPct;
   if(liquidityUsd >= 500000.0) return 4.5;
   if(liquidityUsd >= 100000.0) return 6.0;
   return 8.0;
}

bool MapMacroQuestion(string question, string &outSymbol, int &outSign)
{
   string q = " " + question + " ";
   StringToLower(q);
   outSign = 1;

   if(StringFind(q, "esports") != -1 || StringFind(q, "counter-strike") != -1 ||
      StringFind(q, " vs ") != -1 || StringFind(q, " vs. ") != -1 ||
      StringFind(q, "nba") != -1 || StringFind(q, "nfl") != -1 ||
      StringFind(q, "nhl") != -1 || StringFind(q, "mlb") != -1 ||
      StringFind(q, "champions league") != -1 || StringFind(q, "premier league") != -1)
      return false;

   if(StringFind(q, "oil") != -1 || StringFind(q, "opec") != -1 ||
      StringFind(q, "iran") != -1 || StringFind(q, "hormuz") != -1 || StringFind(q, "sanction") != -1)
   {
      int sign = (StringFind(q, "ceasefire") != -1 || StringFind(q, "peace") != -1 || StringFind(q, "deal") != -1) ? -1 : 1;
      if(InpSymOil != "")  { outSymbol = InpSymOil;  outSign = sign; return true; }
      if(InpSymGold != "") { outSymbol = InpSymGold; outSign = sign; return true; }
   }

   if(StringFind(q, "rate cut") != -1 || StringFind(q, "fed cut") != -1 ||
      StringFind(q, "cut interest") != -1 || StringFind(q, "decrease interest") != -1)
   {
      if(InpSymGold != "") { outSymbol = InpSymGold; outSign = 1; return true; }
   }

   if(StringFind(q, "rate hike") != -1 || StringFind(q, "increase interest") != -1 ||
      StringFind(q, "no change") != -1 || StringFind(q, "hold rates") != -1 || StringFind(q, "fomc") != -1)
   {
      if(InpSymUsdJpy != "") { outSymbol = InpSymUsdJpy; outSign = 1; return true; }
      if(InpSymGold != "")   { outSymbol = InpSymGold;   outSign = -1; return true; }
   }

   if(StringFind(q, "tariff") != -1 || StringFind(q, "taiwan") != -1 ||
      StringFind(q, "russia") != -1 || StringFind(q, "ukraine") != -1 || StringFind(q, "ceasefire") != -1)
   {
      int sign = (StringFind(q, "ceasefire") != -1 || StringFind(q, "peace") != -1) ? -1 : 1;
      if(InpSymGold != "") { outSymbol = InpSymGold; outSign = sign; return true; }
   }

   if(StringFind(q, "recession") != -1 || StringFind(q, "shutdown") != -1 || StringFind(q, "default") != -1)
   {
      if(InpSymIndex != "") { outSymbol = InpSymIndex; outSign = -1; return true; }
      if(InpSymGold != "")  { outSymbol = InpSymGold;  outSign = 1; return true; }
   }

   if(StringFind(q, "gold") != -1 || StringFind(q, "inflation") != -1 || StringFind(q, "cpi") != -1)
   {
      if(InpSymGold != "") { outSymbol = InpSymGold; outSign = 1; return true; }
   }

   if(StringFind(q, "ecb") != -1 || StringFind(q, "european central bank") != -1)
   {
      int sign = 1;
      if(StringFind(q, "cut") != -1 || StringFind(q, "decrease") != -1 || StringFind(q, "lower") != -1) sign = -1;
      if(InpSymEurUsd != "") { outSymbol = InpSymEurUsd; outSign = sign; return true; }
   }
   return false;
}

double UpdateHistoryAndGetJump(string id, double prob, datetime now, int windowSec)
{
   int idx = -1;
   int total = ArraySize(g_markets);
   for(int i = 0; i < total; i++)
      if(g_markets[i].id == id) { idx = i; break; }

   if(idx == -1)
   {
      idx = total;
      ArrayResize(g_markets, total + 1);
      g_markets[idx].id = id;
   }
   g_markets[idx].lastSeen = now;

   int count = ArraySize(g_markets[idx].times);
   int keepStart = 0;
   while(keepStart < count && (now - g_markets[idx].times[keepStart]) > windowSec) keepStart++;

   if(keepStart > 0)
   {
      int newCount = count - keepStart;
      for(int j = 0; j < newCount; j++)
      {
         g_markets[idx].times[j] = g_markets[idx].times[keepStart + j];
         g_markets[idx].probs[j] = g_markets[idx].probs[keepStart + j];
      }
      ArrayResize(g_markets[idx].times, newCount);
      ArrayResize(g_markets[idx].probs, newCount);
   }

   int curSize = ArraySize(g_markets[idx].times);
   ArrayResize(g_markets[idx].times, curSize + 1);
   ArrayResize(g_markets[idx].probs, curSize + 1);
   g_markets[idx].times[curSize] = now;
   g_markets[idx].probs[curSize] = prob;

   if(curSize + 1 < 2) return 0.0;
   return (prob - g_markets[idx].probs[0]) * 100.0;
}

void ClearMarketHistory(string id)
{
   for(int i = 0; i < ArraySize(g_markets); i++)
   {
      if(g_markets[i].id == id)
      {
         ArrayResize(g_markets[i].times, 0);
         ArrayResize(g_markets[i].probs, 0);
         break;
      }
   }
}

void CleanupStaleMarkets(string &seenIds)
{
   for(int i = ArraySize(g_markets) - 1; i >= 0; i--)
   {
      string id = g_markets[i].id;
      if(StringFind(seenIds, "|" + id + "|") == -1)
      {
         int total = ArraySize(g_markets);
         for(int j = i; j < total - 1; j++)
         {
            g_markets[j].id = g_markets[j + 1].id;
            g_markets[j].lastSeen = g_markets[j + 1].lastSeen;
            int count = ArraySize(g_markets[j + 1].times);
            ArrayResize(g_markets[j].times, count);
            ArrayResize(g_markets[j].probs, count);
            for(int k = 0; k < count; k++)
            {
               g_markets[j].times[k] = g_markets[j + 1].times[k];
               g_markets[j].probs[k] = g_markets[j + 1].probs[k];
            }
         }
         ArrayResize(g_markets, total - 1);
      }
   }
}

void CleanupCooldowns(datetime now)
{
   for(int i = ArraySize(g_cooldowns) - 1; i >= 0; i--)
   {
      if(now - g_cooldowns[i].lastTime >= InpCooldownMin * 60)
      {
         int total = ArraySize(g_cooldowns);
         for(int j = i; j < total - 1; j++)
         {
            g_cooldowns[j].symbol = g_cooldowns[j + 1].symbol;
            g_cooldowns[j].lastTime = g_cooldowns[j + 1].lastTime;
         }
         ArrayResize(g_cooldowns, total - 1);
      }
   }
}

bool IsSymbolOnCooldown(string sym, datetime now)
{
   for(int i = 0; i < ArraySize(g_cooldowns); i++)
      if(g_cooldowns[i].symbol == sym)
         return (now - g_cooldowns[i].lastTime) < (InpCooldownMin * 60);
   return false;
}

void SetSymbolCooldown(string sym, datetime now)
{
   for(int i = 0; i < ArraySize(g_cooldowns); i++)
      if(g_cooldowns[i].symbol == sym) { g_cooldowns[i].lastTime = now; return; }
   int sz = ArraySize(g_cooldowns);
   ArrayResize(g_cooldowns, sz + 1);
   g_cooldowns[sz].symbol = sym;
   g_cooldowns[sz].lastTime = now;
}

bool HasBotPosition(string sym)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionGetString(POSITION_SYMBOL) == sym && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber)
         return true;
   }
   return false;
}

int CountBotPositions()
{
   int cnt = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber) cnt++;
   }
   return cnt;
}

bool CheckMargin()
{
   double freeMargin = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0) return false;
   double freePct = (freeMargin / equity) * 100.0;
   if(freePct < InpMinFreeMarginPct)
   {
      PrintFormat("[MARGIN] Свободная маржа %.1f%% < %.1f%% — пропуск", freePct, InpMinFreeMarginPct);
      return false;
   }
   return true;
}

void ResetRiskState()
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   g_dayStartEquity = equity;
   g_peakEquity = equity;
   g_riskDay = TimeToString(TimeGMT(), TIME_DATE);
}

bool CheckRiskLimits()
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0) return false;
   string day = TimeToString(TimeGMT(), TIME_DATE);
   if(day != g_riskDay || g_dayStartEquity <= 0.0)
   {
      g_riskDay = day;
      g_dayStartEquity = equity;
   }
   if(g_peakEquity <= 0.0) g_peakEquity = equity;
   if(equity > g_peakEquity) g_peakEquity = equity;
   double dailyLoss = (g_dayStartEquity - equity) / g_dayStartEquity * 100.0;
   double drawdown = (g_peakEquity - equity) / g_peakEquity * 100.0;
   if(dailyLoss >= InpMaxDailyLossPct || drawdown >= InpMaxDrawdownPct)
   {
      PrintFormat("[RISK] Daily loss %.2f%% | drawdown %.2f%% — новые сделки заблокированы", dailyLoss, drawdown);
      return false;
   }
   return true;
}

bool IsWeekend()
{
   MqlDateTime dt;
   TimeToStruct(TimeGMT(), dt);
   return dt.day_of_week == 0 || dt.day_of_week == 6;
}

double GetSymbolATR(string sym)
{
   int handle = iATR(sym, InpAtrTF, InpAtrPeriod);
   if(handle == INVALID_HANDLE) return 0.0;
   double atrBuf[];
   ArraySetAsSeries(atrBuf, true);
   double val = 0.0;
   if(CopyBuffer(handle, 0, 1, 1, atrBuf) > 0) val = atrBuf[0];
   IndicatorRelease(handle);
   return val;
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

bool GetOrderVolume(string sym, double &volume)
{
   double minVolume = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double maxVolume = SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX);
   double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
   if(minVolume <= 0.0 || maxVolume < minVolume || step <= 0.0 || InpLotSize < minVolume) return false;
   double steps = MathFloor(InpLotSize / step);
   volume = NormalizeDouble(steps * step, GetVolumeDigits(step));
   return volume >= minVolume && volume <= maxVolume;
}

bool IsValidStops(double price, double sl, double tp, double minDist, bool isBuy)
{
   if(price <= 0.0 || sl <= 0.0 || tp <= 0.0) return false;
   if(isBuy)
   {
      if(sl >= price || tp <= price) return false;
      return price - sl >= minDist && tp - price >= minDist;
   }
   if(sl <= price || tp >= price) return false;
   return sl - price >= minDist && price - tp >= minDist;
}

bool IsOrderRequestAccepted(uint retcode)
{
   return retcode == TRADE_RETCODE_DONE || retcode == TRADE_RETCODE_DONE_PARTIAL || retcode == TRADE_RETCODE_PLACED;
}

bool OpenMT5Position(string sym, string side, string question, double deltaPct)
{
   if(side != "BUY" && side != "SELL") return false;
   if(InpBlockWeekend && IsWeekend())
   {
      Print("[WEEKEND] Пропуск — выходные");
      return false;
   }
   if(CountBotPositions() >= InpMaxPositions)
   {
      PrintFormat("[LIMIT] Уже %d позиций — пропуск", CountBotPositions());
      return false;
   }
   if(!CheckRiskLimits() || !CheckMargin()) return false;
   if(!SymbolSelect(sym, true))
   {
      PrintFormat("[SYMBOL] %s не найден в Обзоре рынка", sym);
      return false;
   }
   long tradeMode = SymbolInfoInteger(sym, SYMBOL_TRADE_MODE);
   if(tradeMode == SYMBOL_TRADE_MODE_DISABLED || tradeMode == SYMBOL_TRADE_MODE_CLOSEONLY)
   {
      PrintFormat("[SYMBOL] %s доступен только для закрытия", sym);
      return false;
   }
   if(HasBotPosition(sym)) return false;

   double atr = GetSymbolATR(sym);
   if(atr <= 0.0)
   {
      PrintFormat("[ATR] Не удалось рассчитать для %s", sym);
      return false;
   }

   int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
   double bid = SymbolInfoDouble(sym, SYMBOL_BID);
   double point = SymbolInfoDouble(sym, SYMBOL_POINT);
   if(ask <= 0.0 || bid <= 0.0 || point <= 0.0) return false;

   double volume;
   if(!GetOrderVolume(sym, volume))
   {
      PrintFormat("[VOLUME] Некорректный лот для %s", sym);
      return false;
   }

   long stopsLevel = SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL);
   double minDist = MathMax((double)stopsLevel * point, MathAbs(ask - bid));
   double slDist = MathMax(atr * InpAtrSlMult, minDist * 1.5);
   double tpDist = slDist * InpTargetRR;
   int filling = ChooseFillingMode(sym);
   if(filling < 0)
   {
      PrintFormat("[FILLING] Нет поддерживаемого режима для %s", sym);
      return false;
   }
   trade.SetTypeFilling((ENUM_ORDER_TYPE_FILLING)filling);

   bool ok = false;
   double sl = 0.0, tp = 0.0;
   if(side == "BUY")
   {
      sl = NormalizeDouble(ask - slDist, digits);
      tp = NormalizeDouble(ask + tpDist, digits);
      if(!IsValidStops(ask, sl, tp, minDist, true))
      {
         PrintFormat("[STOPS] Некорректные SL/TP для %s", sym);
         return false;
      }
      ok = trade.Buy(volume, sym, ask, sl, tp, "PolyMacro: " + StringSubstr(question, 0, 18));
   }
   else
   {
      sl = NormalizeDouble(bid + slDist, digits);
      tp = NormalizeDouble(bid - tpDist, digits);
      if(!IsValidStops(bid, sl, tp, minDist, false))
      {
         PrintFormat("[STOPS] Некорректные SL/TP для %s", sym);
         return false;
      }
      ok = trade.Sell(volume, sym, bid, sl, tp, "PolyMacro: " + StringSubstr(question, 0, 18));
   }

   uint retcode = trade.ResultRetcode();
   if(ok && IsOrderRequestAccepted(retcode))
   {
      if(retcode != TRADE_RETCODE_DONE)
         PrintFormat("[ORDER] Запрос принят с retcode=%u (%s), требуется проверка позиции", retcode, trade.ResultRetcodeDescription());
      Alert(StringFormat("POLYMARKET: %s %s | Скачок %+.1f%% | SL %s | TP %s", side, sym, deltaPct, DoubleToString(sl, digits), DoubleToString(tp, digits)));
      return true;
   }
   SetSymbolCooldown(sym, TimeGMT());
   PrintFormat("[ORDER] Ошибка %s %s | retcode=%u (%s)", side, sym, retcode, trade.ResultRetcodeDescription());
   return false;
}

void ProcessMarket(string &chunk, datetime now, int windowSec, int &trackedCount, string &hudLines, string &seenIds)
{
   string marketId = JsonFieldString(chunk, "id");
   if(marketId == "") return;
   seenIds += marketId + "|";

   double liq = 0.0;
   if(!JsonFieldNumber(chunk, "liquidityNum", liq) || liq < InpMinLiquidity) return;
   string question = JsonFieldString(chunk, "question");
   if(question == "") return;

   string endDateStr = JsonFieldString(chunk, "endDate");
   if(endDateStr == "") return;
   datetime endDate = ParseIso8601Utc(endDateStr);
   if(endDate <= 0) return;
   int daysLeft = (int)((endDate - now) / 86400);
   if(endDate <= now || daysLeft < InpMinDaysToExpiry) return;

   string targetSymbol = "";
   int dirSign = 1;
   if(!MapMacroQuestion(question, targetSymbol, dirSign)) return;
   double probYes = GetYesProbability(chunk);
   if(probYes <= 0.02 || probYes >= 0.98) return;

   trackedCount++;
   double deltaPct = UpdateHistoryAndGetJump(marketId, probYes, now, windowSec);
   double reqJump = GetRequiredJumpPct(liq);

   if(trackedCount <= 15)
   {
      string shortQ = (StringLen(question) > 48) ? StringSubstr(question, 0, 45) + "..." : question;
      string liqStr = (liq >= 1000000.0) ? StringFormat("$%.1fM", liq / 1000000.0) : StringFormat("$%.0fk", liq / 1000.0);
      string signTag = (dirSign > 0) ? "+" : "-";
      hudLines += StringFormat("\n%2d. [%s (%s) | Пул: %s | Порог: %.1f%%] Вер-ть: %.1f%% (%+.1f%%) — %s", trackedCount, targetSymbol, signTag, liqStr, reqJump, probYes * 100.0, deltaPct, shortQ);
   }

   if(MathAbs(deltaPct) >= reqJump && !IsSymbolOnCooldown(targetSymbol, now))
   {
      double effectiveMove = deltaPct * dirSign;
      string side = (effectiveMove > 0) ? "BUY" : "SELL";
      PrintFormat("[TRIGGER] %s | Пул: $%.0f | Скачок: %+.1f%% (порог %.1f%%) -> %s %s", question, liq, deltaPct, reqJump, side, targetSymbol);
      if(OpenMT5Position(targetSymbol, side, question, deltaPct))
      {
         SetSymbolCooldown(targetSymbol, now);
         ClearMarketHistory(marketId);
         g_signalCount++;
      }
   }
}

void ParseAndEvaluateMarkets(string &json)
{
   int pos = 0;
   JsonSkipWhitespace(json, pos);
   if(pos >= StringLen(json) || StringGetCharacter(json, pos) != 91)
   {
      Print("[JSON] Ожидался массив рынков; история сохранена");
      return;
   }
   pos++;

   datetime now = TimeGMT();
   int windowSec = InpWindowMinutes * 60;
   int trackedCount = 0;
   string hudLines = "";
   string seenIds = "|";
   bool validResponse = false;
   bool complete = true;

   while(pos < StringLen(json))
   {
      JsonSkipWhitespace(json, pos);
      if(pos >= StringLen(json)) break;
      if(StringGetCharacter(json, pos) == 93)
      {
         pos++;
         JsonSkipWhitespace(json, pos);
         validResponse = pos == StringLen(json);
         if(!validResponse) complete = false;
         break;
      }
      if(StringGetCharacter(json, pos) != 123)
      {
         complete = false;
         if(!JsonSkipValue(json, pos)) break;
      }
      else
      {
         int start = pos;
         if(!JsonSkipValue(json, pos))
         {
            complete = false;
            break;
         }
         string chunk = StringSubstr(json, start, pos - start);
         string chunkId = JsonFieldString(chunk, "id");
         if(chunkId == "") complete = false;
         else ProcessMarket(chunk, now, windowSec, trackedCount, hudLines, seenIds);
      }
      JsonSkipWhitespace(json, pos);
      if(pos >= StringLen(json)) break;
      ushort separator = StringGetCharacter(json, pos);
      if(separator == 44)
      {
         pos++;
         continue;
      }
      if(separator == 93)
      {
         pos++;
         JsonSkipWhitespace(json, pos);
         validResponse = pos == StringLen(json);
         if(!validResponse) complete = false;
         break;
      }
      complete = false;
      break;
   }

   if(!validResponse || !complete)
   {
      Comment("Polymarket Macro: некорректный API response; история сохранена");
      return;
   }

   CleanupStaleMarkets(seenIds);
   CleanupCooldowns(now);

   string modeLabel = InpDynamicThreshold ? "Авто (4.5%-8%)" : StringFormat("Ручной (%.1f%%)", InpManualJumpPct);
   string header = StringFormat("Polymarket Macro v3.3 | Пулов: %d | %s | Сигналов: %d | %s GMT", trackedCount, modeLabel, g_signalCount, TimeToString(now, TIME_MINUTES | TIME_SECONDS));
   if(trackedCount == 0) hudLines = "\n(Активных пулов выше порога не найдено)";
   Comment(header + "\n-------------------------------------------------------------------------------------------------------" + hudLines);
}

int OnInit()
{
   if(InpPollSeconds < 1 || InpWindowMinutes < 1 || InpLotSize <= 0.0 || InpMaxPositions < 1 ||
      InpAtrPeriod < 1 || InpCooldownMin < 0 || InpMinFreeMarginPct < 0.0 || InpMinFreeMarginPct > 100.0 ||
      InpTargetRR <= 0.0 || InpAtrSlMult <= 0.0 || InpBeTriggerR < 1.0 ||
      InpMinLiquidity < 0.0 || InpManualJumpPct <= 0.0 || InpMinDaysToExpiry < 0 ||
      InpMaxDailyLossPct <= 0.0 || InpMaxDailyLossPct > 100.0 ||
      InpMaxDrawdownPct <= 0.0 || InpMaxDrawdownPct > 100.0)
   {
      Print("[INIT] Некорректные входные параметры");
      return INIT_PARAMETERS_INCORRECT;
   }

   trade.SetExpertMagicNumber(InpMagicNumber);
   trade.SetDeviationInPoints(30);
   trade.SetAsyncMode(false);
   ResetRiskState();

   Print(">>> Polymarket Macro -> MT5 v3.3 запущен.");
   PrintFormat("Лимит позиций: %d | Cooldown: %d мин | Мин. маржа: %.0f%%", InpMaxPositions, InpCooldownMin, InpMinFreeMarginPct);
   EventSetTimer(InpPollSeconds);
   OnTimer();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   Comment("");
   Print("Советник остановлен.");
}

void OnTick()
{
   datetime now = TimeGMT();
   if(now - g_lastBeCheck < 5) return;
   g_lastBeCheck = now;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagicNumber) continue;

      string sym = PositionGetString(POSITION_SYMBOL);
      long type = PositionGetInteger(POSITION_TYPE);
      double openPr = PositionGetDouble(POSITION_PRICE_OPEN);
      double curSl = PositionGetDouble(POSITION_SL);
      double curTp = PositionGetDouble(POSITION_TP);
      int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      if(curSl == 0.0) continue;

      if(type == POSITION_TYPE_BUY)
      {
         double risk = openPr - curSl;
         if(risk <= 0) continue;
         double bid = SymbolInfoDouble(sym, SYMBOL_BID);
         if(bid >= openPr + risk * InpBeTriggerR)
         {
            double newSl = NormalizeDouble(openPr + risk * 0.05, digits);
            if(newSl > curSl && newSl < bid && trade.PositionModify(ticket, newSl, curTp))
               PrintFormat("[BE] #%I64u (%s) -> SL %s", ticket, sym, DoubleToString(newSl, digits));
         }
      }
      else if(type == POSITION_TYPE_SELL)
      {
         double risk = curSl - openPr;
         if(risk <= 0) continue;
         double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
         if(ask <= openPr - risk * InpBeTriggerR)
         {
            double newSl = NormalizeDouble(openPr - risk * 0.05, digits);
            if(newSl < curSl && newSl > ask && trade.PositionModify(ticket, newSl, curTp))
               PrintFormat("[BE] #%I64u (%s) -> SL %s", ticket, sym, DoubleToString(newSl, digits));
         }
      }
   }
}

void OnTimer()
{
   string url = "https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=100&order=volume24hr&ascending=false";
   char post[], result[];
   string resHeaders;

   ResetLastError();
   int res = WebRequest("GET", url, "", 10000, post, result, resHeaders);
   if(res == -1)
   {
      g_apiErrorCount++;
      if(g_apiErrorCount >= 3)
      {
         PrintFormat("[API] WebRequest error %d (разрешите URL)", GetLastError());
         g_apiErrorCount = 0;
      }
      return;
   }
   if(res != 200)
   {
      PrintFormat("[API] HTTP %d", res);
      return;
   }

   g_apiErrorCount = 0;
   string json = CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8);
   ParseAndEvaluateMarkets(json);
}
