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
using System.Globalization;
using System.Linq;
using QuantroLean.QuantowerShim;

namespace TradingPlatform.BusinessLayer
{
   public delegate void LastHandler(Symbol symbol, Last last);
   public delegate void QuoteHandler(Symbol symbol, Quote quote);
   public delegate void Level2Handler(Symbol symbol, Level2Quote level2, DOMQuote dom);
   public delegate void DayBarHandler(Symbol symbol, DayBar dayBar);
   public delegate void MarkHandler(Symbol symbol, Mark mark);

   /// <summary>What Core.GetSymbol / GetAccount look an object up by.</summary>
   public class BusinessObjectInfo
   {
      public string Id { get; set; }
      public string Name { get; set; }
      public string ConnectionId { get; set; }
   }

   public abstract class BusinessObject
   {
      protected BusinessObject(string id, string connectionId) { Id = id; ConnectionId = connectionId; UniqueId = Guid.NewGuid().ToString("N"); }
      public string Id { get; }
      public string UniqueId { get; }
      public string ConnectionId { get; }
      public Connection Connection => Core.Instance.Connections.Connected.FirstOrDefault();
      public BusinessObjectState State => BusinessObjectState.Normal;
      public List<AdditionalInfoItem> AdditionalInfo { get; } = new List<AdditionalInfoItem>();
      public virtual BusinessObjectInfo CreateInfo() => new BusinessObjectInfo { Id = Id, ConnectionId = ConnectionId };
   }

   public class AdditionalInfoItem
   {
      public string Id { get; set; }
      public string NameKey { get; set; }
      public string GroupInfo { get; set; }
      public object Value { get; set; }
      public string FormattedValue { get; set; }
   }

   public class Asset : BusinessObject
   {
      internal Asset(string name, string connectionId) : base(name, connectionId) { Name = name; }
      public string Name { get; }
      public string Description => Name;
      public string IsoCode => Name;
      public int Precision => 2;
      public double MinimumChange { get; set; } = 0.01;
      public string FormatPrice(double price) => price.ToString("F2", CultureInfo.InvariantCulture);
      public string FormatPriceWithCurrency(double price, bool withAssetName = true) => withAssetName ? FormatPrice(price) + " " + Name : FormatPrice(price);
      public string FormatPriceWithCurrency(double price, int precision, bool withAssetName = true) =>
         price.ToString("F" + precision, CultureInfo.InvariantCulture) + (withAssetName ? " " + Name : "");
      public string FormatWithCurrency(double value) => FormatPriceWithCurrency(value);
      public override string ToString() => Name;
   }

   public class Account : BusinessObject, IEquatable<Account>
   {
      internal Account(string id, string name, string connectionId, Asset currency, double balance) : base(id, connectionId)
      {
         Name = name;
         AccountCurrency = currency;
         Balance = balance;
      }
      public string Name { get; }
      public double Balance { get; internal set; }
      public Asset AccountCurrency { get; }
      public NettingType NettingType { get; set; } = NettingType.OnePosition;
      public event Action<Account> Updated;
      internal void DropHandlers() => Updated = null;
      internal void RaiseUpdated() => QtEngine.Active.Invoke("Account.Updated", Updated, h => h(this));
      public bool Equals(Account other) => ReferenceEquals(this, other);
      public override bool Equals(object obj) => ReferenceEquals(this, obj);
      public override int GetHashCode() => Id.GetHashCode(StringComparison.Ordinal);
      public override string ToString() => Name;
      public override BusinessObjectInfo CreateInfo() => new BusinessObjectInfo { Id = Id, Name = Name, ConnectionId = ConnectionId };
   }

   public abstract class MessageQuote
   {
      protected MessageQuote(string symbolId, DateTime time) { SymbolId = symbolId; Time = time; }
      public string SymbolId { get; }
      public DateTime Time { get; set; }
      public DateTime ReceiptTime => Time;
   }

   public class Quote : MessageQuote
   {
      public Quote(string symbolId, double bid, double bidSize, double ask, double askSize, DateTime time) : base(symbolId, time)
      {
         Bid = bid; BidSize = bidSize; Ask = ask; AskSize = askSize;
      }
      public double Bid { get; set; }
      public double BidSize { get; set; }
      public double Ask { get; set; }
      public double AskSize { get; set; }
      public TickDirection BidTickDirection { get; internal set; }
      public TickDirection AskTickDirection { get; internal set; }
   }

   public class Last : MessageQuote
   {
      public Last(string symbolId, double price, double size, DateTime time) : base(symbolId, time) { Price = price; Size = size; }
      public double Price { get; }
      public double Size { get; set; }
      public double QuoteAssetVolume { get; set; } = double.NaN;
      public double OpenInterest { get; set; } = double.NaN;
      public string TradeId { get; set; }
      public string Buyer { get; set; }
      public string Seller { get; set; }
      public AggressorFlag AggressorFlag { get; set; }
      public TickDirection TickDirection { get; set; }
   }

   public class Mark : MessageQuote
   {
      public Mark(string symbolId, DateTime time, double price) : base(symbolId, time) { Price = price; }
      public double Price { get; }
      public double Size { get; set; }
   }

   public class DayBar : MessageQuote
   {
      public DayBar(string symbolId, DateTime time) : base(symbolId, time) { }
      public double Open { get; set; } = double.NaN;
      public double High { get; set; } = double.NaN;
      public double Low { get; set; } = double.NaN;
      public double PreviousClose { get; set; } = double.NaN;
      public double Last { get; set; } = double.NaN;
      public double LastSize { get; set; } = double.NaN;
      public double Bid { get; set; } = double.NaN;
      public double Ask { get; set; } = double.NaN;
      public double Volume { get; set; } = double.NaN;
      public long Ticks { get; set; }
      public long Trades { get; set; }
      public double Change { get; set; } = double.NaN;
      public double ChangePercentage { get; set; } = double.NaN;
   }

   public class Level2Quote : MessageQuote
   {
      public Level2Quote(QuotePriceType priceType, string symbolId, string id, double price, double size, DateTime time) : base(symbolId, time)
      {
         PriceType = priceType; Id = id; Price = price; Size = size;
      }
      public QuotePriceType PriceType { get; }
      public string Id { get; }
      public double Price { get; }
      public double Size { get; }
      public bool Closed { get; set; }
      public string Broker { get; set; }
      public int NumberOrders { get; set; }
      public double ImpliedSize { get; set; }
      public long Priority { get; set; }
   }

   public class DOMQuote : MessageQuote
   {
      public DOMQuote(string symbolId, DateTime time) : base(symbolId, time) { }
      public List<Level2Quote> Bids { get; set; } = new List<Level2Quote>();
      public List<Level2Quote> Asks { get; set; } = new List<Level2Quote>();
   }

   public class Level2Item
   {
      public double Price { get; set; }
      public double Size { get; set; }
      public double Cumulative { get; set; }
      public int NumberOrders { get; set; }
      public string Id { get; set; }
      public DateTime QuoteTime { get; set; }
      public QuotePriceType PriceType { get; set; }
   }

   public class GetLevel2ItemsParameters
   {
      public int LevelsCount { get; set; }
      public double CustomTickSize { get; set; } = double.NaN;
      public bool CalculateCumulative { get; set; }
      public bool GetMBOItems { get; set; }
      public AggregateMethod AggregateMethod { get; set; }
   }

   public enum AggregateMethod { ByPriceLVL, ByMarketDepth }

   public class GetDepthOfMarketParameters
   {
      public GetLevel2ItemsParameters GetLevel2ItemsParameters { get; set; }
      public bool CalculateImbalancePercent { get; set; }
   }

   public class DepthOfMarketAggregatedCollections
   {
      public Level2Item[] Bids { get; internal set; } = Array.Empty<Level2Item>();
      public Level2Item[] Asks { get; internal set; } = Array.Empty<Level2Item>();
   }

   /// <summary>[NO-DEPTH] The run's data has the best bid and ask, not the book: every read is counted (the host's end
   /// line names it) and returns an empty book, NewLevel2 never fires.</summary>
   public class DepthOfMarket
   {
      public DepthOfMarketAggregatedCollections GetDepthOfMarketAggregatedCollections(GetDepthOfMarketParameters parameters = null)
      {
         QtEngine.Active.DepthReads++;
         return new DepthOfMarketAggregatedCollections();
      }
      public DepthOfMarketAggregatedCollections GetDepthOfMarketAggregatedCollections(GetLevel2ItemsParameters parameters)
      {
         QtEngine.Active.DepthReads++;
         return new DepthOfMarketAggregatedCollections();
      }
   }

   public interface ISessionsContainer
   {
      string Name { get; }
   }

   public class DefaultSessionsContainer : ISessionsContainer
   {
      public static DefaultSessionsContainer Instance { get; } = new DefaultSessionsContainer();
      public string Name => "Default";
   }

   public class SessionsContainer : ISessionsContainer
   {
      public string Name { get; set; }
      public TimeZoneInfo TimeZone { get; set; }
   }

   public class SymbolGroup
   {
      public string Id { get; internal set; }
      public string GroupName { get; internal set; }
   }

   public class Exchange
   {
      public string Id { get; internal set; }
      public string ExchangeName { get; internal set; }
      public override string ToString() => ExchangeName;
   }

   public class VariableTick
   {
      public VariableTick(double tickSize, double tickCost) { TickSize = tickSize; TickCost = tickCost; }
      public double TickSize { get; }
      public double TickCost { get; }
      public int Precision => QtMath.Decimals(TickSize);
   }

   public class Symbol : BusinessObject, IEquatable<Symbol>
   {
      internal readonly QtFeed Feed;

      internal Symbol(string id, string name, string connectionId, QtSymbolSpec spec, Asset product, Asset quoting) : base(id, connectionId)
      {
         Name = name;
         Spec = spec;
         Product = product;
         QuotingCurrency = quoting;
         Feed = new QtFeed(this);
         VariableTickList = new List<VariableTick> { new VariableTick(spec.TickSize, spec.TickCost) };
      }

      internal QtSymbolSpec Spec { get; }
      public string Name { get; }
      public string Description => Spec.Description;
      public SymbolType SymbolType => Spec.Type;
      public Asset Product { get; }
      public Asset QuotingCurrency { get; }
      public string Root => Spec.Root;
      public string ExchangeId => Spec.Exchange;
      public Exchange Exchange => new Exchange { Id = Spec.Exchange, ExchangeName = Spec.Exchange };
      public SymbolGroup Group => new SymbolGroup { Id = Spec.Type.ToString(), GroupName = Spec.Type.ToString() };
      public DateTime ExpirationDate => Spec.Expiry;
      public DateTime LastTradingDate => Spec.Expiry;
      public DateTime MaturityDate => Spec.Expiry;
      public Symbol Underlier => null;
      public string UnderlierId => null;
      public double StrikePrice => 0;
      public HistoryType HistoryType => HistoryType.Last;
      public DeltaCalculationType DeltaCalculationType => DeltaCalculationType.AggressorFlag;
      public NettingType NettingType => NettingType.OnePosition;
      public List<VariableTick> VariableTickList { get; }
      public double TickSize => Spec.TickSize;
      public double LotSize => Spec.LotSize;
      public double LotStep => Spec.LotStep;
      public double MinLot => Spec.MinLot;
      public double MaxLot => Spec.MaxLot;
      public double NotionalValueStep => double.NaN;
      public TimeSpan QuoteDelay => TimeSpan.Zero;
      public ISessionsContainer FindSessionsContainer() => DefaultSessionsContainer.Instance;
      public ISessionsContainer CurrentSessionsInfo => DefaultSessionsContainer.Instance;

      public double Bid { get; internal set; } = double.NaN;
      public double BidSize { get; internal set; } = double.NaN;
      public double Ask { get; internal set; } = double.NaN;
      public double AskSize { get; internal set; } = double.NaN;
      public double Last { get; internal set; } = double.NaN;
      public double LastSize { get; internal set; } = double.NaN;
      public DateTime LastDateTime { get; internal set; }
      public DateTime QuoteDateTime { get; internal set; }
      public double Mark => double.NaN;
      public double MarkSize => double.NaN;
      public double Open { get; internal set; } = double.NaN;
      public double High { get; internal set; } = double.NaN;
      public double Low { get; internal set; } = double.NaN;
      public double PrevClose { get; internal set; } = double.NaN;
      public double Volume { get; internal set; }
      public long Ticks { get; internal set; }
      public long Trades { get; internal set; }
      public double Change => Last - PrevClose;
      public double ChangePercentage => (Last - PrevClose) / PrevClose * 100;
      public double Spread => Ask - Bid;
      public double SpreadPercentage => (Ask - Bid) / Ask * 100;
      public DepthOfMarket DepthOfMarket { get; } = new DepthOfMarket();

      public event LastHandler NewLast;
      public event QuoteHandler NewQuote;
      public event DayBarHandler NewDayBar;
      public event Action<Symbol> Updated;
#pragma warning disable CS0067 // [NO-DEPTH] never raised: the data has no book; no mark prices either
      public event Level2Handler NewLevel2;
      public event MarkHandler NewMark;
#pragma warning restore CS0067

      internal void DropHandlers()
      {
         NewLast = null;
         NewQuote = null;
         NewDayBar = null;
         Updated = null;
         NewLevel2 = null;
         NewMark = null;
         Feed.DropSeries();
      }

      internal void RaiseLast(Last last) => QtEngine.Active.Invoke("Symbol.NewLast", NewLast, h => h(this, last));
      internal void RaiseQuote(Quote quote) => QtEngine.Active.Invoke("Symbol.NewQuote", NewQuote, h => h(this, quote));
      internal void RaiseDayBar(DayBar bar) => QtEngine.Active.Invoke("Symbol.NewDayBar", NewDayBar, h => h(this, bar));
      internal void RaiseUpdated() => QtEngine.Active.Invoke("Symbol.Updated", Updated, h => h(this));
      internal bool HasQuoteReader => NewQuote != null;
      internal bool HasLastReader => NewLast != null;
      internal bool HasUpdateReader => Updated != null;

      public double GetTickSize(double price = double.NaN) => TickSize;
      public double GetTickCost(double price = double.NaN) => Spec.TickCost;
      public VariableTick FindVariableTick(double price) => VariableTickList[0];
      /// <summary>The price a number of ticks away.</summary>
      public double CalculatePrice(double price, double ticks) => RoundPriceToTickSize(price + ticks * TickSize);
      /// <summary>The ticks between two prices.</summary>
      public double CalculateTicks(double price1, double price2) => Math.Round((price2 - price1) / TickSize, 6);
      public double RoundPriceToTickSize(double price, double tickSize = double.NaN)
      {
         var tick = double.IsNaN(tickSize) || tickSize <= 0 ? TickSize : tickSize;
         return QtMath.RoundToStep(price, tick);
      }
      public string FormatPrice(double price) => price.ToString("F" + QtMath.Decimals(TickSize), CultureInfo.InvariantCulture);
      public string FormatPrice(double price, VariableTick variableTick) => FormatPrice(price);
      public string FormatPriceWithMaxPrecision(double price) => FormatPrice(price);
      public string FormatOffset(double offset, string format = null) => offset.ToString(format ?? "0.##", CultureInfo.InvariantCulture);
      public string FormatQuantity(double quantity, bool inLots = true, bool abbreviate = false) => quantity.ToString("0.########", CultureInfo.InvariantCulture);
      public double RoundQuantity(double quantity) => QtMath.RoundToStep(quantity, LotStep);

      public HistoricalData GetHistory(Period period, DateTime fromTime, DateTime toTime = default) => GetHistory(period, HistoryType, fromTime, toTime);
      public HistoricalData GetHistory(Period period, HistoryType historyType, DateTime fromTime, DateTime toTime = default) =>
         GetHistory(new HistoryAggregationTime(period, historyType), fromTime, toTime);
      public HistoricalData GetHistory(HistoryAggregation aggregation, DateTime fromTime, DateTime toTime = default) =>
         GetHistory(new HistoryRequestParameters { Aggregation = aggregation, FromTime = fromTime, ToTime = toTime });
      public HistoricalData GetHistory(HistoryRequestParameters historyRequestParameters) => Feed.CreateHistory(historyRequestParameters);
      public HistoricalData GetTickHistory(HistoryType historyType, DateTime fromTime, DateTime toTime = default) =>
         GetHistory(new HistoryAggregationTime(Period.TICK1, historyType), fromTime, toTime);

      public Account GetDefaultAccount() => Core.Instance.Accounts.FirstOrDefault();
      public List<OrderType> GetAlowedOrderTypes(OrderTypeUsage orderTypeUsage) =>
         Core.Instance.OrderTypes.Where(t => (t.Usage & orderTypeUsage) != 0).ToList();
      public bool IsTradingAllowed(Account account) => true;

      public bool Equals(Symbol other) => ReferenceEquals(this, other);
      public override bool Equals(object obj) => ReferenceEquals(this, obj);
      public override int GetHashCode() => Id.GetHashCode(StringComparison.Ordinal);
      public override string ToString() => Name;
      public override BusinessObjectInfo CreateInfo() => new BusinessObjectInfo { Id = Id, Name = Name, ConnectionId = ConnectionId };
   }

   public class ConnectionInfo
   {
      public string Name { get; internal set; }
      public string VendorName { get; internal set; }
   }

   public class Connection
   {
      internal Connection(string id, string name) { Id = id; Name = name; Info = new ConnectionInfo { Name = name, VendorName = name }; }
      public string Id { get; }
      public string Name { get; set; }
      public string VendorName => Name;
      public ConnectionInfo Info { get; }
      public ConnectionState State => ConnectionState.Connected;
      public bool Connected => true;
      public DateTime ServerTime => SimClock.UtcNow;
      public DateTime DateTimeUtcNow => SimClock.UtcNow;
      public TimeSpan? PingTime => TimeSpan.Zero;
      public TimeSpan? RoundTripTime => TimeSpan.Zero;
      public TimeSpan Uptime => TimeSpan.Zero;
      public IBusinessObjectsProvider BusinessObjects => Core.Instance;
#pragma warning disable CS0067 // the connection of a run never changes its state
      public event EventHandler<ConnectionStateChangedEventArgs> StateChanged;
#pragma warning restore CS0067
      public override string ToString() => Name;
   }

   public class ConnectionStateChangedEventArgs : EventArgs
   {
      public ConnectionState OldState { get; internal set; }
      public ConnectionState NewState { get; internal set; }
   }

   public interface IBusinessObjectsProvider
   {
      Symbol[] Symbols { get; }
      Account[] Accounts { get; }
      Order[] Orders { get; }
      Position[] Positions { get; }
   }

   public class ConnectionsManager
   {
      private readonly Connection[] _all;
      internal ConnectionsManager(Connection connection) { _all = new[] { connection }; }
      public Connection[] All => _all;
      public Connection[] Connected => _all;
      public Connection this[string connectionId] => _all.FirstOrDefault(c => c.Id == connectionId);
   }
}
