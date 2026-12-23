/* MIT License
Copyright (c) 2026 Quantrosoft Pte. Ltd.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/
// Studies for test_studies.py: the calculations of the platform, and its rules for orders. What each must do is written
// down there.
#include "sierrachart.h"
SCDLLName("QuantroLean tests")

SCSFExport scsf_Averages(SCStudyInterfaceRef sc)
{
   SCInputRef Length = sc.Input[0];
   if (sc.SetDefaults)
   {
      sc.GraphName = "Averages";
      sc.AutoLoop = 1;
      Length.Name = "Length";
      Length.SetInt(5);
      return;
   }
   int n = Length.GetInt();
   sc.SimpleMovAvg(sc.Close, sc.Subgraph[0], n);
   sc.ExponentialMovAvg(sc.Close, sc.Subgraph[1], n);
   sc.WeightedMovingAverage(sc.Close, sc.Subgraph[2], n);
   sc.WildersMovingAverage(sc.Close, sc.Subgraph[3], n);
   sc.SmoothedMovingAverage(sc.Close, sc.Subgraph[4], n);
   sc.LinearRegressionIndicator(sc.Close, sc.Subgraph[5], n);
   sc.StdDeviation(sc.Close, sc.Subgraph[6], n);
   sc.RSI(sc.Close, sc.Subgraph[7], MOVAVGTYPE_WILDERS, n);
   sc.ADX(sc.BaseDataIn, sc.Subgraph[8], n, n);
   sc.ATR(sc.BaseDataIn, sc.Subgraph[9], n, MOVAVGTYPE_SIMPLE);
   sc.Subgraph[10][sc.Index] = sc.CrossOver(sc.Close, sc.Subgraph[0]);
   sc.Subgraph[11][sc.Index] = sc.GetHighest(sc.High, n) - sc.GetLowest(sc.Low, n);
}

static void Settings(SCStudyInterfaceRef sc, const char* name, float maximum)
{
   sc.GraphName = name;
   sc.AutoLoop = 1;
   sc.MaximumPositionAllowed = maximum;
   sc.MaintainTradeStatisticsAndTradesData = true;
}

static bool At(SCStudyInterfaceRef sc, int bar)
{
   return sc.Index == bar && sc.GetBarHasClosedStatus() == BHCS_BAR_HAS_CLOSED;
}

SCSFExport scsf_Bracket(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults) { Settings(sc, "Bracket", 4); return; }
   s_SCNewOrder order;
   order.OrderQuantity = 2;
   order.OrderType = SCT_ORDERTYPE_MARKET;
   order.Target1Offset = 2;
   order.Stop1Offset = 1;
   int& target = sc.GetPersistentInt(1);
   if (At(sc, 2))
   {
      sc.BuyEntry(order);
      target = order.Target1InternalOrderID;
      sc.BuyEntry(order);                                            // refused: one order per bar
   }
   if (At(sc, 3))
   {
      sc.BuyEntry(order);                                            // refused: a position in this direction
      s_SCTradeOrder is;
      if (sc.GetOrderByOrderID(target, is) == 1 && is.OrderStatusCode == SCT_OSC_OPEN && is.Price1 == 104.25 && is.IsAttachedOrder())
         sc.AddMessageToLog("the target works at its price", 0);
      s_SCPositionData p;
      sc.GetTradePosition(p);
      SCString text;
      text.Format("position %d at %.2f, with orders %d", (int)p.PositionQuantity, p.AveragePrice, (int)p.PositionQuantityWithAllWorkingOrders);
      sc.AddMessageToLog(text, 0);
   }
   if (At(sc, 6))
   {
      sc.SellExit(order);                                            // refused: no position
      s_SCPositionData p;
      sc.GetTradePosition(p);
      SCString text;
      text.Format("last trade %.2f, today %.2f, flat %d", p.LastTradeProfitLoss, p.DailyProfitLoss, p.PositionQuantity == 0 && !p.WorkingOrdersExist);
      sc.AddMessageToLog(text, 0);
   }
}

// sells as soon as the forming bar trades at 104, stop 1.00 above
SCSFExport scsf_Fade(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults) { Settings(sc, "Fade", 1); return; }
   s_SCNewOrder order;
   order.OrderQuantity = 1;
   order.OrderType = SCT_ORDERTYPE_MARKET;
   order.Stop1Offset = 1;
   if (sc.Close[sc.Index] >= 104) sc.SellEntry(order);
}

// leaves its exits to the trade window, waits for a button
SCSFExport scsf_Window(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults) { Settings(sc, "Window", 1); sc.SupportAttachedOrdersForTrading = true; return; }
   int& on = sc.GetPersistentInt(1);
   if (sc.MenuEventID == SC_ACS_TOOL2 && sc.MouseEventType == SC_ACS_TOOL_ON) on = 1;
   s_SCNewOrder order;
   order.OrderQuantity = 1;
   order.OrderType = SCT_ORDERTYPE_MARKET;
   if (on && At(sc, 3)) sc.SellEntry(order);
}

SCSFExport scsf_Groups(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults) { Settings(sc, "Groups", 10); return; }
   s_SCNewOrder order;
   order.OrderQuantity = 3;
   order.OrderType = SCT_ORDERTYPE_MARKET;
   order.Target1Offset = 1;
   order.Target2Offset = 5;
   order.Target3Offset = 9;
   order.StopAllOffset = 2;
   order.MoveToBreakEven.Type = MOVETO_BE_ACTION_TYPE_OCO_GROUP_TRIGGERED;
   order.MoveToBreakEven.TriggerOCOGroup = OCO_GROUP_1;
   order.MoveToBreakEven.BreakEvenLevelOffsetInTicks = 1;
   if (At(sc, 2)) sc.BuyEntry(order);
}

SCSFExport scsf_Reversal(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults)
   {
      Settings(sc, "Reversal", 2);
      sc.SupportReversals = true;
      sc.AllowEntryWithWorkingOrders = true;
      sc.CancelAllOrdersOnEntriesAndReversals = true;
      return;
   }
   s_SCNewOrder order;
   order.OrderQuantity = 2;
   order.OrderType = SCT_ORDERTYPE_MARKET;
   order.Stop1Offset = 8;
   if (At(sc, 1))
   {
      order.Symbol = "ANOTHER";
      sc.BuyEntry(order);                                            // refused: not the chart's symbol
      order.Symbol = sc.Symbol;
   }
   if (At(sc, 2)) sc.BuyEntry(order);
   if (At(sc, 4)) sc.SellEntry(order);
   if (At(sc, 6)) sc.FlattenAndCancelAllOrders();
   if (At(sc, 7))
   {
      n_ACSIL::s_TradeStatistics all, today;
      sc.GetTradeStatisticsForSymbolV2(n_ACSIL::STATS_TYPE_ALL_TRADES, all);
      sc.GetTradeStatisticsForSymbolV2(n_ACSIL::STATS_TYPE_DAILY_ALL_TRADES, today);
      s_SCPositionData p;
      sc.GetTradePosition(p);
      SCString text;
      text.Format("trades %d won %.2f lost %.2f drawdown %.2f worst day %.2f today %d filled %d", all.TotalTrades, all.ClosedTradesTotalProfit,
         all.ClosedTradesTotalLoss, all.MaximumDrawdown, all.MaximumDailyLoss, today.TotalTrades, (int)p.DailyTotalQuantityFilled);
      sc.AddMessageToLog(text, 0);
   }
}

SCSFExport scsf_Oco(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults) { Settings(sc, "Oco", 10); return; }
   if (!At(sc, 2)) return;
   s_SCNewOrder order;
   order.OrderQuantity = 1;
   order.OrderType = SCT_ORDERTYPE_OCO_BUY_STOP_SELL_STOP;
   order.TimeInForce = SCT_TIF_GOOD_TILL_CANCELED;
   order.Price1 = 103;
   order.Price2 = 99;
   order.Target1Offset = 2;
   order.Stop1Offset = 4;
   order.Target1Offset_2 = 3;
   order.Stop1Offset_2 = 1;
   sc.SubmitOCOOrder(order);
}

SCSFExport scsf_Trailing(SCStudyInterfaceRef sc)
{
   SCInputRef Type = sc.Input[0];
   if (sc.SetDefaults)
   {
      Settings(sc, "Trailing", 10);
      Type.Name = "Kind";
      Type.SetInt(0);
      return;
   }
   if (!At(sc, 2)) return;
   s_SCNewOrder order;
   order.OrderQuantity = 1;
   order.OrderType = SCT_ORDERTYPE_MARKET;
   order.Stop1Offset = 2;
   if (Type.GetInt() == 0) order.AttachedOrderStop1Type = SCT_ORDERTYPE_TRAILING_STOP;
   else if (Type.GetInt() == 1)
   {
      order.AttachedOrderStop1Type = SCT_ORDERTYPE_TRIGGERED_TRAILING_STOP_3_OFFSETS;
      order.TriggeredTrailStopTriggerPriceOffset = 3;
      order.TriggeredTrailStopTrailPriceOffset = 1;
   }
   else
   {
      order.AttachedOrderStop1Type = SCT_ORDERTYPE_STEP_TRAILING_STOP;
      order.TrailStopStepPriceAmount = 2;
   }
   sc.BuyEntry(order);
}

// limit orders: one that waits a day, one that is changed, an exit of a part
SCSFExport scsf_Resting(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults)
   {
      Settings(sc, "Resting", 10);
      sc.AllowEntryWithWorkingOrders = true;
      sc.AllowMultipleEntriesInSameDirection = true;
      return;
   }
   int& id = sc.GetPersistentInt(1);
   s_SCNewOrder order;
   order.OrderQuantity = 3;
   order.OrderType = SCT_ORDERTYPE_LIMIT;
   order.Price1 = 90;
   if (At(sc, 1)) sc.BuyEntry(order);                                // TIF day: gone in the next session
   if (At(sc, 2))
   {
      order.TimeInForce = SCT_TIF_GTC;
      order.Price1 = 95;
      sc.BuyEntry(order);
      id = order.InternalOrderID;
   }
   if (At(sc, 3))
   {
      s_SCNewOrder change;
      change.InternalOrderID = id;
      change.Price1 = 99;
      sc.ModifyOrder(change);
   }
   s_SCPositionData p;
   sc.GetTradePosition(p);
   if (p.PositionQuantity == 3 && sc.GetBarHasClosedStatus() == BHCS_BAR_HAS_CLOSED && sc.Index >= 5)
   {
      s_SCNewOrder out;
      out.OrderQuantity = 1;
      out.OrderType = SCT_ORDERTYPE_MARKET;
      sc.BuyExit(out);
   }
}

// without AutoLoop: the loop starts where the platform says
SCSFExport scsf_Manual(SCStudyInterfaceRef sc)
{
   if (sc.SetDefaults) { sc.GraphName = "Manual"; sc.AutoLoop = 0; return; }
   for (int i = sc.UpdateStartIndex; i < sc.ArraySize; i++)
   {
      sc.Subgraph[0][i] = sc.Close[i] - sc.Close[i - 1];
      sc.Subgraph[1][i]++;
      sc.Subgraph[2][i] = sc.IsFullRecalculation;
      sc.Subgraph[3][i] = sc.BaseDateTimeIn[i].GetTime();
      sc.Subgraph[4][i] = sc.GetTradingDayDate(sc.BaseDateTimeIn[i]) - sc.BaseDateTimeIn[i].GetDate();
      sc.Subgraph[5][i] = sc.GetFirstIndexForDate(sc.ChartNumber, sc.GetTradingDayDate(sc.BaseDateTimeIn[i]));
      SCDateTime start = sc.GetStartOfPeriodForDateTime(sc.BaseDateTimeIn[i], TIME_PERIOD_LENGTH_UNIT_MINUTES, 15, 0);
      sc.Subgraph[6][i] = sc.GetContainingIndexForSCDateTime(sc.ChartNumber, start);
      sc.Subgraph[7][i] = sc.Volume[i];
      sc.Subgraph[8][i] = sc.ConvertDateTimeFromChartTimeZone(sc.BaseDateTimeIn[i], TIMEZONE_NEW_YORK).GetTime();
   }
}
