//+------------------------------------------------------------------+
//| btsmoke.mq5 - a trivial EA that always holds one position, to     |
//| exercise the backtest host's broker emulator (open / SL / TP /    |
//| trade list). Not a strategy: it buys after an up bar and sells    |
//| after a down bar, with a fixed stop loss and take profit, and     |
//| opens again as soon as it is flat. MIT, Quantrosoft Pte. Ltd.     |
//+------------------------------------------------------------------+
#include <Trade\Trade.mqh>

input double Lots      = 0.10;
input int    StopPts   = 500;   // stop loss distance in points
input int    TakePts   = 500;   // take profit distance in points

CTrade trade;

int OnInit()
{
   return(INIT_SUCCEEDED);
}

void OnTick()
{
   if(PositionsTotal() > 0)
      return;                     // already in the market

   double c1 = iClose(_Symbol, _Period, 1);
   double c2 = iClose(_Symbol, _Period, 2);
   if(c1 == 0.0 || c2 == 0.0)
      return;                     // not enough history yet

   double pt  = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);

   if(c1 > c2)
      trade.Buy(Lots, _Symbol, ask, bid - StopPts * pt, bid + TakePts * pt);
   else
      trade.Sell(Lots, _Symbol, bid, ask + StopPts * pt, ask - TakePts * pt);
}

void OnDeinit(const int reason)
{
}
