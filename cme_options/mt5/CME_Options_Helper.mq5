//+------------------------------------------------------------------+
//|                                           CME_Options_Helper.mq5 |
//|     CME option levels helper — research only, no trade requests   |
//+------------------------------------------------------------------+
#property copyright "CME Options Helper"
#property version   "1.11"
#property strict
#property indicator_chart_window
#property indicator_plots 0

input color InpCallColor    = clrTomato;
input color InpPutColor     = clrMediumSeaGreen;
input color InpMaxPainColor = clrGold;
input bool  InpShowPanel    = true;
input int   InpMaxDataAgeMinutes = 90;
input int   InpServerUtcOffsetHours = 0;

void DeleteLevel(string name)
{
   ObjectDelete(0, name);
   ObjectDelete(0, name + "_LBL");
}

void ClearCme()
{
   ObjectsDeleteAll(0, "CME_");
   Comment("");
}

string CleanSymbol(string sym)
{
   string s = sym;
   StringToUpper(s);
   if(StringFind(s, "EURUSD") >= 0 || StringFind(s, "6E") >= 0) return "EURUSD";
   if(StringFind(s, "GBPUSD") >= 0 || StringFind(s, "6B") >= 0) return "GBPUSD";
   if(StringFind(s, "USDCAD") >= 0 || StringFind(s, "6C") >= 0) return "USDCAD";
   if(StringFind(s, "XAUUSD") >= 0 || StringFind(s, "GOLD") >= 0 || StringFind(s, "GC") >= 0) return "XAUUSD";
   return s;
}

bool SourceAllowed(string source)
{
   return StringFind(source, "CME_PUBLIC") == 0 || StringFind(source, "CME_LIVE") == 0 || StringFind(source, "YAHOO_ETF") == 0;
}

void DrawLevel(string name, double price, color clr, ENUM_LINE_STYLE style, int width, string label_text)
{
   if(price <= 0.0)
   {
      DeleteLevel(name);
      return;
   }
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_HLINE, 0, 0, price);
   ObjectSetDouble(0, name, OBJPROP_PRICE, price);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_STYLE, style);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, width);
   ObjectSetInteger(0, name, OBJPROP_BACK, true);
   ObjectSetString(0, name, OBJPROP_TOOLTIP, label_text);

   string lbl = name + "_LBL";
   datetime t = iTime(_Symbol, _Period, 0) + PeriodSeconds(_Period) * 3;
   if(ObjectFind(0, lbl) < 0)
      ObjectCreate(0, lbl, OBJ_TEXT, 0, t, price);
   ObjectMove(0, lbl, 0, t, price);
   ObjectSetString(0, lbl, OBJPROP_TEXT, "  " + label_text);
   ObjectSetInteger(0, lbl, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, lbl, OBJPROP_FONTSIZE, 9);
}

void UpdateCME()
{
   int h = FileOpen("cme_levels.csv", FILE_READ | FILE_CSV | FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_ANSI, ';');
   if(h == INVALID_HANDLE)
   {
      ClearCme();
      if(InpShowPanel) Comment("CME: cme_levels.csv not found; run cme_options_fetcher.py first");
      ChartRedraw(0);
      return;
   }

   string target_sym = CleanSymbol(_Symbol);
   bool header = true;
   bool found = false;
   while(!FileIsEnding(h))
   {
      string updated  = FileReadString(h);
      string sym      = FileReadString(h);
      string cme_code = FileReadString(h);
      string s_call   = FileReadString(h);
      string s_put    = FileReadString(h);
      string s_mp     = FileReadString(h);
      string s_coi    = FileReadString(h);
      string s_poi    = FileReadString(h);
      string bias     = FileReadString(h);
      string source   = FileReadString(h);
      if(header)
      {
         header = false;
         continue;
      }
      if(sym == "" || sym != target_sym) continue;
      found = true;

      double call_wall = StringToDouble(s_call);
      double put_wall  = StringToDouble(s_put);
      double max_pain  = StringToDouble(s_mp);
      double bid       = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double pt        = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
      datetime updated_time = StringToTime(updated);
      datetime now_utc = TimeCurrent() - InpServerUtcOffsetHours * 3600;
      bool stale = updated_time <= 0 || now_utc - updated_time > InpMaxDataAgeMinutes * 60 || updated_time > now_utc + 300;
      if(!SourceAllowed(source) || call_wall <= 0.0 || put_wall <= 0.0 || stale)
      {
         FileClose(h);
         ClearCme();
         if(InpShowPanel) Comment("CME: missing, error, or stale data; levels cleared");
         ChartRedraw(0);
         return;
      }

      DrawLevel("CME_CALL_WALL", call_wall, InpCallColor, STYLE_SOLID, 2,
                StringFormat("CALL WALL (CME): %.*f", _Digits, call_wall));
      DrawLevel("CME_PUT_WALL", put_wall, InpPutColor, STYLE_SOLID, 2,
                StringFormat("PUT WALL (CME): %.*f", _Digits, put_wall));
      if(max_pain > 0.0)
         DrawLevel("CME_MAX_PAIN", max_pain, InpMaxPainColor, STYLE_DASH, 1,
                   StringFormat("MAX PAIN (theoretical): %.*f", _Digits, max_pain));
      else
         DeleteLevel("CME_MAX_PAIN");

      if(InpShowPanel && pt > 0.0 && bid > 0.0)
      {
         int dist_call = (int)MathRound(MathAbs(call_wall - bid) / pt);
         int dist_put  = (int)MathRound(MathAbs(bid - put_wall) / pt);
         string mp_text = max_pain > 0.0 ? DoubleToString(max_pain, _Digits) : "n/a";
         string msg = StringFormat(
            "=== CME OPTIONS (%s / %s) ===\n"
            "Updated UTC: %s\nSource: %s\n"
            "CALL wall: %.*f  (%d pts)\n"
            "PUT wall:  %.*f  (%d pts)\n"
            "MAX PAIN: %s\nCall/Put OI: %s\n"
            "Theoretical levels only; no buy/sell recommendation.",
            target_sym, cme_code, updated, source,
            _Digits, call_wall, dist_call,
            _Digits, put_wall, dist_put,
            mp_text, bias);
         Comment(msg);
      }
      break;
   }
   FileClose(h);
   if(!found)
   {
      ClearCme();
      if(InpShowPanel) Comment("CME: no row for " + target_sym);
   }
   ChartRedraw(0);
}

int OnInit()
{
   if(InpMaxDataAgeMinutes < 1 || InpServerUtcOffsetHours < -12 || InpServerUtcOffsetHours > 14)
   {
      Print("CME Options Helper: invalid time inputs");
      return INIT_PARAMETERS_INCORRECT;
   }
   EventSetTimer(15);
   UpdateCME();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   ClearCme();
}

void OnTimer()
{
   UpdateCME();
}

int OnCalculate(const int rates_total, const int prev_calculated, const datetime &time[],
                const double &open[], const double &high[], const double &low[], const double &close[],
                const long &tick_volume[], const long &volume[], const int &spread[])
{
   return rates_total;
}
