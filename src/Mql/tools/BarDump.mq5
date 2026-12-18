//+------------------------------------------------------------------+
//| BarDump.mq5 - a probe EA for the MQL differential test. It places |
//| no trades; at the end of a MetaTrader 5 tester pass it writes the |
//| tester symbol's bars to <DumpPrefix>_bars.csv in the agent's      |
//| MQL5\Files, in the column layout our MQL backtest host reads       |
//| (idx,endUtc,open,high,low,close,volume,tickutc):                   |
//|  endUtc  = bar open time + one period, in the tester's clock (the  |
//|            broker's server time, measured in MQL reference case 1; |
//|            the name is the host's column name);                    |
//|  tickutc = the time of the bar's first tick in the pass (its first |
//|            OnTick), same clock and format as endUtc, with the      |
//|            milliseconds of MqlTick.time_msc. MT5 "Open prices only"|
//|            stamps some bars' open tick at bar open + 30 s; the     |
//|            host takes this column for TimeCurrent and              |
//|            POSITION_TIME. Empty for bars before the tester range   |
//|            (warm-up history: no OnTick).                           |
//| Run it once per symbol/period/range so the bars MetaTrader 5 used  |
//| can be fed to MqlCompiler.RunTest --backtest and the two sides     |
//| compared on identical bars. MIT, Quantrosoft Pte Ltd               |
//+------------------------------------------------------------------+
#property copyright "Copyright 2025, Quantrosoft Pte. Ltd."
#property version   "1.10"

input string DumpPrefix = "bardump";   // output file prefix in the agent's MQL5\Files

datetime g_barTime[];                  // open time of each bar that got a tick, ascending
long     g_tickMsc[];                  // time_msc of that bar's first tick
int      g_ticked = 0;

int OnInit()
{
   return(INIT_SUCCEEDED);
}

void OnTick()
{
   // no trading: this EA records the first tick time of every bar and, at the end, the bars the tester fed it
   datetime bar = iTime(_Symbol, _Period, 0);
   if(g_ticked > 0 && g_barTime[g_ticked - 1] == bar)
      return;
   MqlTick t;
   if(!SymbolInfoTick(_Symbol, t))
      return;
   if(g_ticked >= ArraySize(g_barTime))
   {
      ArrayResize(g_barTime, g_ticked + 4096);
      ArrayResize(g_tickMsc, g_ticked + 4096);
   }
   g_barTime[g_ticked] = bar;
   g_tickMsc[g_ticked] = t.time_msc;
   g_ticked++;
}

string MscToString(const long msc)
{
   return TimeToString((datetime)(msc / 1000), TIME_DATE | TIME_SECONDS) + StringFormat(".%03d", (int)(msc % 1000));
}

void OnDeinit(const int reason)
{
   int digits = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   int secs   = PeriodSeconds(_Period);

   MqlRates rt[];
   ArraySetAsSeries(rt, false);          // rt[0] oldest, chronological
   int total = Bars(_Symbol, _Period);
   int got   = CopyRates(_Symbol, _Period, 0, total, rt);

   int h = FileOpen(DumpPrefix + "_bars.csv", FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE)
   {
      Print("BarDump: cannot create ", DumpPrefix, "_bars.csv, error ", GetLastError());
      return;
   }
   FileWriteString(h, "idx,endUtc,open,high,low,close,volume,tickutc\r\n");
   int k = 0, matched = 0;
   for(int i = 0; i < got; i++)
   {
      datetime end = (datetime)((long)rt[i].time + secs);
      while(k < g_ticked && g_barTime[k] < rt[i].time)
         k++;
      string tick = "";
      if(k < g_ticked && g_barTime[k] == rt[i].time)
      {
         tick = MscToString(g_tickMsc[k]);
         matched++;
      }
      FileWriteString(h, StringFormat("%d,%s.000,%s,%s,%s,%s,%I64d,%s\r\n",
                      i, TimeToString(end, TIME_DATE | TIME_SECONDS),
                      DoubleToString(rt[i].open,  digits),
                      DoubleToString(rt[i].high,  digits),
                      DoubleToString(rt[i].low,   digits),
                      DoubleToString(rt[i].close, digits),
                      rt[i].tick_volume, tick));
   }
   FileClose(h);

   int e = FileOpen(DumpPrefix + "_end.txt", FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(e != INVALID_HANDLE)
   {
      FileWriteString(e, StringFormat("symbol %s period M%d bars %d ticked bars %d with tickutc %d DONE\r\n",
                      _Symbol, _Period, got, g_ticked, matched));
      FileClose(e);
   }
}
