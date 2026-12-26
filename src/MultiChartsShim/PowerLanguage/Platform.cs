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
using System.Collections.Generic;

// The parts of the platform a strategy of a live chart names - requests for further data, the trade manager with the
// broker's accounts, orders and positions, the portfolio's shared values - as a backtest of one chart answers them:
// there is no broker, so the lists are empty; a request for further data stops the run with a named error.
namespace PowerLanguage
{
   // ---------------------------------------------------------------------------------------------- symbol and series

   public enum ESymbolCategory
   {
      None = -1, Future = 0, FutureOption, Stock, StockOption, Index, CurrOption, MutualFund, MoneyMarketFund, IndexOption, Cash, Bond,
      Spread, Forex, CPCSymbol, Composites, FutureRoot, FutureOptionRoot, StockOptionRoot, FutureRolover, Commodity, Warrant, Crypto
   }

   /// <summary>Fields of the symbol record, as flags of those a data source does not give.</summary>
   [Flags]
   public enum MTPA_SymbolFields
   {
      eMTPA_SF_None = 0, eMTPA_SF_Root = 1, eMTPA_SF_Expiry = 2, eMTPA_SF_Currency = 4, eMTPA_SF_PriceScale = 8, eMTPA_SF_BigPointValue = 16,
      eMTPA_SF_MinMove = 32, eMTPA_SF_ALL = -1
   }

   public enum MTPA_MCSymbolCurrency { eMTPA_MCSC_None, eMTPA_MCSC_USD, eMTPA_MCSC_EUR, eMTPA_MCSC_GBP, eMTPA_MCSC_JPY, eMTPA_MCSC_CHF, eMTPA_MCSC_AUD, eMTPA_MCSC_CAD }

   /// <summary>The symbol record of the platform's quote manager: the root of a futures symbol, currency, price scale.</summary>
   public struct MTPA_MCSymbolInfo2
   {
      public string SymbolName { get; set; }
      public string SymbolRoot { get; set; }
      public string SymbolExchange { get; set; }
      public MTPA_MCSymbolCurrency SymbolCurrency { get; set; }
      public MTPA_SymbolFields UnsupportedFields { get; set; }
      public double PriceScale { get; set; }
      public double MinMove { get; set; }
      public double BigPointValue { get; set; }
      public DateTime SymbolExpiry { get; set; }
      public override string ToString() => SymbolName;
   }

   public enum BuildVolumeOn { Volume, TickCount }
   public enum RequestTimeZone { Local, Exchange, GMT }
   public enum ChartType { Regular, HeikinAshi, FootPrint }
   public enum CumulativeDeltaChartType { None, ASK_TRADE_BID_TRADE, UP_TICK_DOWN_TICK }
   public enum DeltaType { None, Cumulative, BidAsk }
   public enum FootPrintChartType { BID_ASK_VOL, DELTA_VOL, TOTAL_VOL }

   /// <summary>The bars of the whole chart. A backtest reads them as they come: Count is the bars so far, the last of
   /// them the current one; a bar after it stops the run with a named error.</summary>
   public interface IInstrumentData
   {
      ISeries<double> Open { get; }
      ISeries<double> High { get; }
      ISeries<double> Low { get; }
      ISeries<double> Close { get; }
      ISeries<DateTime> Time { get; }
      ISeries<double> Volume { get; }
      ISeries<double> Ticks { get; }
      ISeries<double> UpTicks { get; }
      ISeries<double> DownTicks { get; }
      ISeries<double> OpenInt { get; }
      int Count { get; }
      int Current { get; }
   }

   /// <summary>A trading session of the symbol: days of the week and times in the exchange's zone.</summary>
   public class SessionObject
   {
      public SessionObject() { }
      public SessionObject(DayOfWeek startDay, TimeSpan startTime, DayOfWeek endDay, TimeSpan endTime)
      { StartDay = startDay; StartTime = startTime; EndDay = endDay; EndTime = endTime; }
      public DayOfWeek StartDay { get; set; }
      public TimeSpan StartTime { get; set; }
      public DayOfWeek EndDay { get; set; }
      public TimeSpan EndTime { get; set; }
   }

   // ---------------------------------------------------------------------------------------------- data requests

   public enum RequestQuoteField { Trade, Bid, Ask }
   public enum DataRequestType { BarsBack, DaysBack, FromTo }
   public enum DataLoadedEvent { History, RTNewBar, RTStatusLine, RTDOM }

   public struct DataRequest
   {
      public DataRequestType RequestType { get; set; }
      public int Count { get; set; }
      public DateTime From { get; set; }
      public DateTime To { get; set; }
      public bool ToAlwaysIsNow { get; set; }
      public static DataRequest CreateFromTo(DateTime from, DateTime to) => new DataRequest { RequestType = DataRequestType.FromTo, From = from, To = to };
      public static DataRequest CreateBarsBack(DateTime to, int count) => new DataRequest { RequestType = DataRequestType.BarsBack, To = to, Count = count };
      public static DataRequest CreateDaysBack(DateTime to, int count) => new DataRequest { RequestType = DataRequestType.DaysBack, To = to, Count = count };
   }

   public struct InstrumentDataRequest
   {
      public string Name { get; set; }
      public string DataFeed { get; set; }
      public string Exchange { get; set; }
      public string SessionName { get; set; }
      public ESymbolCategory Category { get; set; }
      public RequestQuoteField QuoteField { get; set; }
      public RequestTimeZone TimeZone { get; set; }
      public Resolution Resolution { get; set; }
      public DataRequest Range { get; set; }
      public DateTime From { get; set; }
      public DateTime To { get; set; }
      public bool Subscribe2RT { get; set; }
      public bool RequestAllToEnd { get; set; }
   }

   public struct Bar
   {
      public DateTime Time { get; set; }
      public double Open { get; set; }
      public double High { get; set; }
      public double Low { get; set; }
      public double Close { get; set; }
      public long UpVolume { get; set; }
      public long DownVolume { get; set; }
      public float TotalVolume { get; set; }
      public long Ticks { get; set; }
   }

   public struct PriceLevel
   {
      public double Price { get; set; }
      public long UpVolume { get; set; }
      public long DownVolume { get; set; }
      public long TotalVolume { get; set; }
   }

   public struct BarPriceLevels
   {
      public DateTime Time { get; set; }
      public PriceLevel[] Levels { get; set; }
   }

   public interface IDataLoaderResult
   {
      object State { get; }
      DataLoadedEvent Event { get; }
      bool IsCompleted { get; }
      Bar[] Data { get; }
      Bar? RTData { get; }
      BarPriceLevels[] Data2 { get; }
      BarPriceLevels? RTData2 { get; }
      InstrumentDataRequest Request { get; }
      IInstrumentSettings SymbolInfo { get; }
   }

   public delegate void LoadDataCallback(IDataLoaderResult result);

   public interface IDataLoader
   {
      IDataLoaderResult BeginLoadData(InstrumentDataRequest request, LoadDataCallback callback, object state);
      void EndLoadData(IDataLoaderResult result);
   }

   internal sealed class McDataLoader : IDataLoader
   {
      public static readonly McDataLoader One = new McDataLoader();
      public IDataLoaderResult BeginLoadData(InstrumentDataRequest request, LoadDataCallback callback, object state) =>
         throw new NotSupportedException("[MCSHIM] DataLoader.BeginLoadData: the run has the bars of data 1 only, no further data of "
                                         + (request.Name ?? "a symbol") + " (" + request.Resolution.Type + " " + request.Resolution.Size + ").");
      public void EndLoadData(IDataLoaderResult result) { }
   }

   // ---------------------------------------------------------------------------------------------- portfolio

   /// <summary>Values the strategies of a portfolio leave for each other, by name; null for a name nobody set.</summary>
   public interface IPortfolioData
   {
      object this[string key] { get; set; }
      IEnumerable<string> Keys { get; }
      bool ContainsKey(string key);
   }

   internal sealed class McPortfolioData : IPortfolioData
   {
      private readonly Dictionary<string, object> _values = new Dictionary<string, object>(StringComparer.Ordinal);
      public object this[string key]
      {
         get => _values.TryGetValue(key, out var v) ? v : null;
         set => _values[key] = value;
      }
      public IEnumerable<string> Keys => _values.Keys;
      public bool ContainsKey(string key) => _values.ContainsKey(key);
   }
}

namespace PowerLanguage.TradeManager
{
   public enum ETM_OrderState
   {
      eTM_OS_None, eTM_OS_Saved, eTM_OS_PreSubmitted, eTM_OS_Submitted, eTM_OS_PartiallyFilled, eTM_OS_Filled, eTM_OS_PreCancelled,
      eTM_OS_Cancelled, eTM_OS_Rejected, eTM_OS_Ignored
   }
   public enum ETM_OrderAction { eTM_OA_Buy, eTM_OA_Sell, eTM_OA_SellShort, eTM_OA_BuyToCover }
   public enum ETM_OrderCategory { eTM_OC_Market, eTM_OC_Stop, eTM_OC_Limit, eTM_OC_StopLimit }
   public enum ETM_OrderType { eTM_OT_Entry, eTM_OT_Exit }
   public enum ETM_OrderTIF { eTM_TIF_DAY, eTM_TIF_GTC, eTM_TIF_GTD, eTM_TIF_IOC, eTM_TIF_FOK, eTM_TIF_AON }
   public enum ETM_ConnectionChanged { eTM_CC_Disconnected, eTM_CC_Connected }

   public struct Account
   {
      public string ID { get; set; }
      public string Name { get; set; }
      public string Profile { get; set; }
      public string Currency { get; set; }
      public double? Balance { get; set; }
      public double? Equity { get; set; }
      public double? OpenPL { get; set; }
      public double? MarginReserved { get; set; }
      public double? AvailableToTrade { get; set; }
   }

   public struct Order
   {
      public string ID { get; set; }
      public long GeneratedID { get; set; }
      public string Name { get; set; }
      public string Profile { get; set; }
      public string Account { get; set; }
      public string SymbolStr { get; set; }
      public string StrategyName { get; set; }
      public int StrategyID { get; set; }
      public ETM_OrderAction Action { get; set; }
      public ETM_OrderCategory Category { get; set; }
      public ETM_OrderState State { get; set; }
      public ETM_OrderType Type { get; set; }
      public ETM_OrderTIF TIF { get; set; }
      public int Contracts { get; set; }
      public int FilledContracts { get; set; }
      public int LeftContracts { get; set; }
      public double? LimitPrice { get; set; }
      public double? StopPrice { get; set; }
      public double? AvgFillPrice { get; set; }
      public DateTime GeneratedDT { get; set; }
      public DateTime? FinalDT { get; set; }
   }

   public struct Position
   {
      public string Profile { get; set; }
      public string Account { get; set; }
      public string Symbol { get; set; }
      public int Value { get; set; }
      public double? AvgPrice { get; set; }
      public double? OpenPL { get; set; }
   }

   public interface IFilter<T>
   {
      T CurrentValue { get; set; }
      T[] Values { get; }
   }

   public interface IIntervalFilter
   {
      DateTime From { get; set; }
      DateTime To { get; set; }
      void Set(DateTime from, DateTime to);
   }

   public interface ITMCollection<T>
   {
      T[] Items { get; }
      int Count { get; }
      T this[int index] { get; }
      event Action<T> Added;
      event Action<T> Changed;
      event Action<T> Deleted;
      event Action DeletedAll;
      event Action ReloadStarted;
      event Action ReloadFinished;
   }

   public interface IAccounts : ITMCollection<Account> { }
   public interface IPositions : ITMCollection<Position> { }
   public interface IOrders : ITMCollection<Order>
   {
      IFilter<string> ProfileFltr { get; }
      IFilter<string> AccountFltr { get; }
      IFilter<string> SymbolFltr { get; }
      IFilter<int> StrategyIDFltr { get; }
      IIntervalFilter IntervalFltr { get; }
   }

   public interface ITradingData
   {
      IAccounts Accounts { get; }
      IOrders Orders { get; }
      IPositions Positions { get; }
   }

   public interface ITradingProfile
   {
      string Name { get; }
      bool IsBrokerPlugin { get; }
   }

   public interface ITradeManager
   {
      ITradingData TradingData { get; }
      ITradingProfile[] TradingProfiles { get; }
      void ProcessEvents();
   }

   internal sealed class McFilter<T> : IFilter<T>
   {
      public T CurrentValue { get; set; }
      public T[] Values => Array.Empty<T>();
   }

   internal sealed class McInterval : IIntervalFilter
   {
      public DateTime From { get; set; }
      public DateTime To { get; set; }
      public void Set(DateTime from, DateTime to) { From = from; To = to; }
   }

   internal class McNothing<T> : ITMCollection<T>
   {
      public T[] Items => Array.Empty<T>();
      public int Count => 0;
      public T this[int index] => throw new ArgumentOutOfRangeException(nameof(index));
      public event Action<T> Added { add { } remove { } }
      public event Action<T> Changed { add { } remove { } }
      public event Action<T> Deleted { add { } remove { } }
      public event Action DeletedAll { add { } remove { } }
      public event Action ReloadStarted { add { } remove { } }
      public event Action ReloadFinished { add { } remove { } }
   }

   internal sealed class McAccounts : McNothing<Account>, IAccounts { }
   internal sealed class McPositions : McNothing<Position>, IPositions { }
   internal sealed class McOrders : McNothing<Order>, IOrders
   {
      public IFilter<string> ProfileFltr { get; } = new McFilter<string>();
      public IFilter<string> AccountFltr { get; } = new McFilter<string>();
      public IFilter<string> SymbolFltr { get; } = new McFilter<string>();
      public IFilter<int> StrategyIDFltr { get; } = new McFilter<int>();
      public IIntervalFilter IntervalFltr { get; } = new McInterval();
   }

   /// <summary>[NO-BROKER] The trade manager of a backtest: no accounts, no broker orders, no broker positions.</summary>
   internal sealed class McTradeManager : ITradeManager, ITradingData
   {
      public ITradingData TradingData => this;
      public ITradingProfile[] TradingProfiles => Array.Empty<ITradingProfile>();
      public void ProcessEvents() { }
      public IAccounts Accounts { get; } = new McAccounts();
      public IOrders Orders { get; } = new McOrders();
      public IPositions Positions { get; } = new McPositions();
   }
}
