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
using System;

namespace TradingPlatform.BusinessLayer
{
   public enum Side { Buy, Sell }

   public enum OrderStatus { Unspecified, Opened, Refused, Cancelled, PartiallyFilled, Filled, Inactive, Working, Modified }

   public enum OrderTypeBehavior { Unspecified, Market, Limit, Stop, StopLimit, TrailingStop }

   [Flags]
   public enum OrderTypeUsage { Order = 1, CloseOrder = 2, All = Order | CloseOrder }

   public enum TimeInForce { Default, Day, GTC, GTD, GTT, FOK, IOC, OPG }

   public enum PriceMeasurement { Absolute = 0, Offset = 1 }

   public enum SlTpHolderType { StopLoss, TakeProfit }

   public enum TradingOperationResultStatus { Success, Failure }

   public enum PositionImpactType { Undefined, Open, Close }

   public enum GroupOrderType { None, OCO }

   public enum TradingStatus { Allowed, Locked }

   public enum NettingType { Undefined, OnePosition, MultiPosition }

   public enum HistoryType { Last, Bid, Ask, BidAsk, Midpoint, Mark }

   public enum PriceType
   {
      Close, Open, High, Low, Typical, Weighted, Volume, Ticks, OpenInterest, Median, QuoteAssetVolume,
      Bid, BidSize, Ask, AskSize, Last, LastSize, Mark, FundingRate,
   }

   public enum BasePeriod { None, Tick, Second, Minute, Hour, Day, Week, Month, Year }

   public enum SeekOriginHistory { Begin, End }

   public enum MaMode { SMA, EMA, SMMA, LWMA }

   public enum RSIMode { Simple, Exponential, Wilder }

   public enum IndicatorCalculationType { AllAvailableData, ByPeriod }

   public enum UpdateReason { Unknown, HistoricalBar, NewTick, NewBar }

   public enum IndicatorUpdateType { OnTick, OnBarClose }

   public enum LineStyle { Solid, Dash, Dot, DashDot, Histogramm, Points, Dots }

   public enum AggressorFlag { NotSet, None, Buy, Sell }

   public enum TickDirection { Undefined, Up, Down, NotChanged }

   public enum QuotePriceType { Bid, Ask }

   public enum DeltaCalculationType { Undefined, AggressorFlag, TickDirection, BidAsk }

   public enum BusinessObjectState { Normal, Fake }

   public enum ConnectionState { Disconnected, Connecting, Connected, ConnectionLost, Fail }

   public enum StrategyState { Created, Working, Stopped, Removed, WaitingForConnection }

   public enum StrategyLoggingLevel { Error, Trading, Info, Warning }

   public enum LoggingLevel { System, Verbose, Error, Trading }

   public enum SymbolType
   {
      Unknown, Forex, Equities, CFD, Indexes, Futures, ETF, Crypto, Spot, Options, Synthetic, Warrants, FuturesContinuous, Swap, Bond,
   }

   public enum VolumeAnalysisCalculationState { NotStarted, Processing, Finished, Aborted }

   public enum VolumeAnalysisField
   {
      Trades, BuyTrades, SellTrades, Volume, BuyVolume, SellVolume, Delta, CumulativeDelta, BuyVolumePercent, SellVolumePercent, DeltaPercent,
      AverageSize, AverageBuySize, AverageSellSize, MaxOneTradeVolume,
   }

   public enum VisibilityMode { Disabled, Visible, Hidden }

   public enum HistoryRequestType { Default, Direct }

   public enum NewBarOnSessionBoundaryType { None, AllSessions, MainSession }

   public enum RenkoStyle { Classic, HighLow, AdvancedClassic, AdvancedHighLow }

   public enum PointsAndFiguresStyle { Classic, HighLow }

   public enum HeikenAshiSource { Close, OHLC4 }
}
