//+------------------------------------------------------------------+
//|                                                         mini.mq5  |
//|  A minimal Expert Advisor used as the MQL compiler's first        |
//|  end-to-end test: no #include, only a handful of built-ins. It    |
//|  does not trade; it reads the bid on every tick and prints a      |
//|  running average. The compiler turns it into C#, Roslyn compiles  |
//|  it against MqlRuntime, and the run test drives OnInit/OnTick/    |
//|  OnDeinit with synthetic ticks.                                   |
//+------------------------------------------------------------------+
#property copyright "Quantrosoft Pte. Ltd."
#property version   "1.00"

input int    FastPeriod = 5;      // fast moving-average period
input int    SlowPeriod = 20;     // slow moving-average period
input double Lots       = 0.1;    // trade volume (unused in this minimal EA)

int    g_ticks = 0;
double g_sum   = 0.0;

//+------------------------------------------------------------------+
int OnInit()
{
   Print("mini EA init, fast=", FastPeriod, " slow=", SlowPeriod, " lots=", Lots);
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
void OnTick()
{
   g_ticks++;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   g_sum += bid;
   if(g_ticks % 100 == 0)
   {
      double avg = g_sum / g_ticks;
      Print("tick ", g_ticks, " bid=", bid, " avg=", avg);
   }
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   Print("mini EA deinit, ticks=", g_ticks, " reason=", reason);
}
//+------------------------------------------------------------------+
