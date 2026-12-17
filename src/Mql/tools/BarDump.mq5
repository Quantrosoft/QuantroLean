//+------------------------------------------------------------------+
//| BarDump.mq5 - a probe EA for the MQL differential test. It places |
//| no trades; at the end of a MetaTrader 5 tester pass it writes the |
//| tester symbol's bars to <DumpPrefix>_bars.csv in the agent's      |
//| MQL5\Files, in the column layout our MQL backtest host reads       |
//| (idx,endUtc,open,high,low,close,volume; endUtc = bar open time +   |
//| one period, UTC). Run it once per symbol/period/range so the bars  |
//| MetaTrader 5 used can be fed to MqlCompiler.RunTest --backtest and |
//| the two sides compared on identical bars. MIT, Quantrosoft Pte Ltd |
//+------------------------------------------------------------------+
#property copyright "Copyright 2025, Quantrosoft Pte. Ltd."
#property version   "1.00"

input string DumpPrefix = "bardump";   // output file prefix in the agent's MQL5\Files

int OnInit()
{
   return(INIT_SUCCEEDED);
}

void OnTick()
{
   // no trading: this EA only records the bars the tester fed it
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
   FileWriteString(h, "idx,endUtc,open,high,low,close,volume\r\n");
   for(int i = 0; i < got; i++)
   {
      datetime end = (datetime)((long)rt[i].time + secs);
      FileWriteString(h, StringFormat("%d,%s.000,%s,%s,%s,%s,%I64d\r\n",
                      i, TimeToString(end, TIME_DATE | TIME_SECONDS),
                      DoubleToString(rt[i].open,  digits),
                      DoubleToString(rt[i].high,  digits),
                      DoubleToString(rt[i].low,   digits),
                      DoubleToString(rt[i].close, digits),
                      rt[i].tick_volume));
   }
   FileClose(h);

   int e = FileOpen(DumpPrefix + "_end.txt", FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(e != INVALID_HANDLE)
   {
      FileWriteString(e, StringFormat("symbol %s period M%d bars %d DONE\r\n", _Symbol, _Period, got));
      FileClose(e);
   }
}
