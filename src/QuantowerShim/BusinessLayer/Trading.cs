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
using System.Threading;
using QuantroLean.QuantowerShim;

namespace TradingPlatform.BusinessLayer
{
   /// <summary>An order type of the connection. Its Id is what an order request carries; the constants are the ids of the
   /// standard types.</summary>
   public class OrderType
   {
      public const string Market = "Market";
      public const string Limit = "Limit";
      public const string Stop = "Stop";
      public const string StopLimit = "Stop Limit";
      public const string TrailingStop = "Trailing stop";
      public const string REDUCE_ONLY = "Reduce only";
      public const string POST_ONLY = "Post only";

      internal OrderType(string id, OrderTypeBehavior behavior, string connectionId) { Id = id; Behavior = behavior; ConnectionId = connectionId; }
      public string Id { get; }
      public string Name => Id;
      public string Abbreviation => Id;
      public string ConnectionId { get; }
      public Connection Connection => Core.Instance.Connections[ConnectionId];
      public OrderTypeBehavior Behavior { get; }
      public OrderTypeUsage Usage => OrderTypeUsage.All;
      public TimeInForce[] AllowedTimeInForce => new[] { TimeInForce.Day, TimeInForce.GTC, TimeInForce.IOC, TimeInForce.FOK };
      /// <summary>The settings a broker adds to the order type: the simulated one has none.</summary>
      public IList<SettingItem> GetOrderSettings(OrderRequestParameters parameters, FormatSettings formatSettings) => new List<SettingItem>();
      public override string ToString() => Name;
   }

   public class FormatSettings
   {
      public bool DisplayQuantityInLots { get; set; }
   }

   public class PnLItem
   {
      public double Value { get; set; }
      public double ValuePercent { get; set; } = double.NaN;
      public string AssetID { get; set; }
      public Asset Asset => QtEngine.Active.Accounts[0].AccountCurrency;
      public override string ToString() => Value.ToString("F2", CultureInfo.InvariantCulture);
   }

   /// <summary>The stop loss or take profit of an order: a price (Absolute) or a distance from the entry in ticks (Offset).</summary>
   public class SlTpHolder
   {
      private SlTpHolder(SlTpHolderType type, double price, PriceMeasurement priceMeasurement, bool isTrailing, double quantity, double quantityPercentage)
      {
         Type = type; Price = price; PriceMeasurement = priceMeasurement; IsTrailing = isTrailing; Quantity = quantity; QuantityPercentage = quantityPercentage;
      }
      public SlTpHolderType Type { get; }
      public double Price { get; set; }
      public PriceMeasurement PriceMeasurement { get; set; }
      public bool IsTrailing { get; set; }
      public double Quantity { get; set; }
      public double QuantityPercentage { get; set; }
      public bool Active { get; set; } = true;
      public static SlTpHolder CreateSL(double price, PriceMeasurement priceMeasurement = PriceMeasurement.Absolute, bool isTrailing = false,
         double quantity = double.NaN, double quantityPercentage = double.NaN) =>
         new SlTpHolder(SlTpHolderType.StopLoss, price, priceMeasurement, isTrailing, quantity, quantityPercentage);
      public static SlTpHolder CreateTP(double price, PriceMeasurement priceMeasurement = PriceMeasurement.Absolute,
         double quantity = double.NaN, double quantityPercentage = double.NaN) =>
         new SlTpHolder(SlTpHolderType.TakeProfit, price, priceMeasurement, false, quantity, quantityPercentage);
   }

   public class TradingOperationResult
   {
      public TradingOperationResultStatus Status { get; private set; }
      public string Message { get; private set; }
      public string OrderId { get; private set; }
      public long RequestId { get; private set; }
      public static TradingOperationResult CreateSuccess(long requestId, string orderId, string message = null) =>
         new TradingOperationResult { Status = TradingOperationResultStatus.Success, RequestId = requestId, OrderId = orderId, Message = message };
      public static TradingOperationResult CreateError(long requestId, string message) =>
         new TradingOperationResult { Status = TradingOperationResultStatus.Failure, RequestId = requestId, Message = message };
   }

   public abstract class RequestParameters
   {
      private static long s_id;
      public long RequestId { get; } = Interlocked.Increment(ref s_id);
      public CancellationToken CancellationToken { get; set; }
      public string SendingSource { get; set; }
   }

   public abstract class TradingRequestParameters : RequestParameters { }

   public abstract class OrderRequestParameters : TradingRequestParameters
   {
      protected OrderRequestParameters()
      {
         StopLossItems = new List<SlTpHolder>();
         TakeProfitItems = new List<SlTpHolder>();
      }

      protected OrderRequestParameters(OrderRequestParameters original) : this()
      {
         Account = original.Account; Symbol = original.Symbol; Side = original.Side; Quantity = original.Quantity; OrderTypeId = original.OrderTypeId;
         Price = original.Price; TriggerPrice = original.TriggerPrice; TrailOffset = original.TrailOffset; TimeInForce = original.TimeInForce;
         ExpirationTime = original.ExpirationTime; PositionId = original.PositionId; GroupId = original.GroupId; Comment = original.Comment;
         AdditionalParameters = original.AdditionalParameters?.ToList();
         StopLossItems.AddRange(original.StopLossItems);
         TakeProfitItems.AddRange(original.TakeProfitItems);
      }

      public Account Account { get; set; }
      public string AccountId { get => Account?.Id; set => Account = Core.Instance.Accounts.FirstOrDefault(a => a.Id == value); }
      public Symbol Symbol { get; set; }
      public string SymbolId { get => Symbol?.Id; set => Symbol = Core.Instance.Symbols.FirstOrDefault(s => s.Id == value); }
      public string ConnectionId => Account?.ConnectionId;
      public Side Side { get; set; }
      public double Quantity { get; set; } = 1;
      public string OrderTypeId { get; set; }
      public OrderType OrderType => Core.Instance.GetOrderType(OrderTypeId);
      public double Price { get; set; } = double.NaN;
      public double TriggerPrice { get; set; } = double.NaN;
      public double TrailOffset { get; set; } = double.NaN;
      public double Slippage { get; set; }
      public TimeInForce TimeInForce { get; set; }      // [NO-TIF] not set: QtEngine.DefaultTimeInForce
      public DateTime ExpirationTime { get; set; }
      public string PositionId { get; set; }
      public string GroupId { get; set; }
      public string Comment { get; set; }
      public IList<SettingItem> AdditionalParameters { get; set; }
      public List<SlTpHolder> StopLossItems { get; }
      public List<SlTpHolder> TakeProfitItems { get; }
      public SlTpHolder StopLoss { get => StopLossItems.FirstOrDefault(); set { StopLossItems.Clear(); if (value != null) StopLossItems.Add(value); } }
      public SlTpHolder TakeProfit { get => TakeProfitItems.FirstOrDefault(); set { TakeProfitItems.Clear(); if (value != null) TakeProfitItems.Add(value); } }
   }

   public class PlaceOrderRequestParameters : OrderRequestParameters
   {
      public PlaceOrderRequestParameters() { }
      public PlaceOrderRequestParameters(OrderRequestParameters original) : base(original) { }
   }

   public class ModifyOrderRequestParameters : OrderRequestParameters
   {
      public ModifyOrderRequestParameters() { Quantity = double.NaN; TimeInForce = TimeInForce.Default; }
      public ModifyOrderRequestParameters(ModifyOrderRequestParameters original) : base(original) { OrderId = original.OrderId; }
      public ModifyOrderRequestParameters(IOrder order)
      {
         OrderId = order.Id; Account = order.Account; Symbol = order.Symbol; Side = order.Side; Quantity = order.TotalQuantity; OrderTypeId = order.OrderTypeId;
         Price = order.Price; TriggerPrice = order.TriggerPrice; TrailOffset = order.TrailOffset; TimeInForce = order.TimeInForce; PositionId = order.PositionId;
         GroupId = order.GroupId; Comment = order.Comment;
      }
      public string OrderId { get; set; }
   }

   public class CancelOrderRequestParameters : TradingRequestParameters
   {
      public CancelOrderRequestParameters() { }
      public CancelOrderRequestParameters(CancelOrderRequestParameters original) { Order = original.Order; OrderId = original.OrderId; }
      public IOrder Order { get; set; }
      private string _orderId;
      public string OrderId { get => _orderId ?? Order?.Id; set => _orderId = value; }
   }

   public class ClosePositionRequestParameters : TradingRequestParameters
   {
      public ClosePositionRequestParameters() { }
      public ClosePositionRequestParameters(ClosePositionRequestParameters origin) { Position = origin.Position; CloseQuantity = origin.CloseQuantity; }
      public Position Position { get; set; }
      public double CloseQuantity { get; set; } = -1;
   }

   public class TradesHistoryRequestParameters : RequestParameters
   {
      public DateTime From { get; set; }
      public DateTime To { get; set; }
      public string SymbolId { get; set; }
      public string[] SymbolIds { get; set; }
      public bool ForceReload { get; set; }
   }

   public class OrdersHistoryRequestParameters : RequestParameters
   {
      public DateTime From { get; set; }
      public DateTime To { get; set; }
      public string[] SymbolIds { get; set; }
   }

   public abstract class TradingObject : BusinessObject
   {
      private protected TradingObject(string id, Symbol symbol, Account account, Side side) : base(id, account.ConnectionId)
      {
         Symbol = symbol; Account = account; Side = side;
      }
      public Symbol Symbol { get; }
      public Account Account { get; }
      public Side Side { get; internal set; }
      public string Comment { get; internal set; }
   }

   /// <summary>Links working orders: the fill of one cancels the others.</summary>
   public class LinkOCORequestParameters : RequestParameters
   {
      public List<IOrder> OrdersToLink { get; set; } = new List<IOrder>();
   }

   public enum CloseOrderType { StopLoss, TakeProfit }

   public interface IOrder
   {
      string Id { get; }
      Symbol Symbol { get; }
      Account Account { get; }
      Side Side { get; }
      string OrderTypeId { get; }
      double TotalQuantity { get; }
      double FilledQuantity { get; }
      double RemainingQuantity { get; }
      double AverageFillPrice { get; }
      DateTime LastUpdateTime { get; }
      OrderType OrderType { get; }
      double Price { get; }
      double TriggerPrice { get; }
      double TrailOffset { get; }
      TimeInForce TimeInForce { get; }
      OrderStatus Status { get; }
      string PositionId { get; }
      string GroupId { get; }
      string Comment { get; }
      string ConnectionId { get; }
      TradingOperationResult Cancel(string sendingSource = null);
   }

   public class Order : TradingObject, IOrder, IEquatable<Order>
   {
      internal Order(string id, Symbol symbol, Account account, Side side, OrderType type) : base(id, symbol, account, side) { OrderType = type; }
      public OrderType OrderType { get; }
      public string OrderTypeId => OrderType.Id;
      public double TotalQuantity { get; internal set; }
      public double FilledQuantity { get; internal set; }
      public double RemainingQuantity => QtMath.Round8(TotalQuantity - FilledQuantity);
      public double AverageFillPrice { get; internal set; } = double.NaN;
      public double Price { get; internal set; } = double.NaN;
      public double TriggerPrice { get; internal set; } = double.NaN;
      public double TrailOffset { get; internal set; } = double.NaN;
      public TimeInForce TimeInForce { get; internal set; }
      public DateTime ExpirationTime { get; internal set; }
      public DateTime LastUpdateTime { get; internal set; }
      public OrderStatus Status { get; internal set; }
      public string OriginalStatus => Status.ToString();
      public string PositionId { get; internal set; }
      public string GroupId { get; internal set; }
      public string Remarks { get; internal set; }
      public SlTpHolder[] StopLossItems { get; internal set; } = Array.Empty<SlTpHolder>();
      public SlTpHolder[] TakeProfitItems { get; internal set; } = Array.Empty<SlTpHolder>();
      public SlTpHolder StopLoss => StopLossItems.FirstOrDefault();
      public SlTpHolder TakeProfit => TakeProfitItems.FirstOrDefault();

      internal bool ReduceOnly;
      internal bool Protective;        // the stop loss or take profit of a position
      internal bool Trailing;          // a stop that follows the price at a fixed distance
      internal double TrailDistance;   // in price
      internal bool Triggered;         // a stop limit whose stop was reached
      internal Order Partner;          // the other side of a stop loss / take profit pair

      public event Action<Order> Updated;
      internal void RaiseUpdated() => QtEngine.Active.Invoke("Order.Updated", Updated, h => h(this));
      public virtual TradingOperationResult Cancel(string sendingSource = null) => Core.Instance.CancelOrder(this);
      public bool Equals(Order other) => ReferenceEquals(this, other);
      public override bool Equals(object obj) => ReferenceEquals(this, obj);
      public override int GetHashCode() => Id.GetHashCode(StringComparison.Ordinal);
      public override string ToString() => $"{Side} {TotalQuantity.ToString(CultureInfo.InvariantCulture)} {Symbol.Name} {OrderTypeId}";
   }

   /// <summary>An order as it was when its status changed.</summary>
   public class OrderHistory : Order
   {
      internal OrderHistory(Order order, OrderStatus status) : base(order.Id, order.Symbol, order.Account, order.Side, order.OrderType)
      {
         TotalQuantity = order.TotalQuantity; FilledQuantity = order.FilledQuantity; AverageFillPrice = order.AverageFillPrice;
         Price = order.Price; TriggerPrice = order.TriggerPrice; TrailOffset = order.TrailOffset; TimeInForce = order.TimeInForce; Status = status;
         ExpirationTime = order.ExpirationTime; PositionId = order.PositionId; GroupId = order.GroupId; Comment = order.Comment; LastUpdateTime = SimClock.UtcNow;
         StopLossItems = order.StopLossItems; TakeProfitItems = order.TakeProfitItems;
      }
      public override TradingOperationResult Cancel(string sendingSource = null) => TradingOperationResult.CreateError(0, "The order is history.");
   }

   public class Position : TradingObject, IEquatable<Position>
   {
      internal Position(string id, Symbol symbol, Account account, Side side) : base(id, symbol, account, side) { }
      public double Quantity { get; internal set; }
      public double OpenPrice { get; internal set; }
      public DateTime OpenTime { get; internal set; }
      public double CurrentPrice => _closed ? _closePrice : Side == Side.Buy ? QtMath.Or(Symbol.Bid, Symbol.Last) : QtMath.Or(Symbol.Ask, Symbol.Last);
      public double LiquidationPrice => double.NaN;
      public PnLItem GrossPnL => new PnLItem { Value = GrossValue(CurrentPrice, Quantity), AssetID = Symbol.QuotingCurrency.Id };
      public PnLItem NetPnL => GrossPnL;
      public PnLItem Fee => new PnLItem { AssetID = Symbol.QuotingCurrency.Id };
      public PnLItem Swaps => new PnLItem { AssetID = Symbol.QuotingCurrency.Id };
      public double GrossPnLTicks => Math.Round((Side == Side.Buy ? CurrentPrice - OpenPrice : OpenPrice - CurrentPrice) / Symbol.TickSize, 6);
      /// <summary>The working stop loss order of the position, or null.</summary>
      public Order StopLoss => Core.Instance.Orders.FirstOrDefault(o => o.Protective && o.PositionId == Id && o.OrderType.Behavior == OrderTypeBehavior.Stop);
      public Order TakeProfit => Core.Instance.Orders.FirstOrDefault(o => o.Protective && o.PositionId == Id && o.OrderType.Behavior == OrderTypeBehavior.Limit);

      private bool _closed;
      private double _closePrice;
      internal void Freeze(double price) { _closed = true; _closePrice = price; }
      internal double GrossValue(double price, double quantity) =>
         (Side == Side.Buy ? price - OpenPrice : OpenPrice - price) / Symbol.TickSize * Symbol.GetTickCost() * quantity;

      public event Action<Position> Updated;
      internal bool HasReader => Updated != null;
      internal void RaiseUpdated() => QtEngine.Active.Invoke("Position.Updated", Updated, h => h(this));
      public virtual TradingOperationResult Close(double closeQuantity = -1) => Core.Instance.ClosePosition(this, closeQuantity);
      public bool Equals(Position other) => ReferenceEquals(this, other);
      public override bool Equals(object obj) => ReferenceEquals(this, obj);
      public override int GetHashCode() => Id.GetHashCode(StringComparison.Ordinal);
      public override string ToString() => $"{Side} {Quantity.ToString(CultureInfo.InvariantCulture)} {Symbol.Name} at {OpenPrice.ToString(CultureInfo.InvariantCulture)}";
   }

   /// <summary>What a fill closed of a position, at the closing price; a Position to handlers that take one.</summary>
   public class ClosedPosition : Position
   {
      internal ClosedPosition(Position position, double quantity, double closePrice) : base(position.Id, position.Symbol, position.Account, position.Side)
      {
         Quantity = quantity; OpenPrice = position.OpenPrice; OpenTime = position.OpenTime; Comment = position.Comment;
         ClosePrice = closePrice; CloseTime = SimClock.UtcNow;
         Freeze(closePrice);
      }
      public string PositionId => Id;
      public double ClosePrice { get; }
      public DateTime CloseTime { get; }
      public override TradingOperationResult Close(double closeQuantity = -1) => TradingOperationResult.CreateError(0, "The position is closed.");
   }

   /// <summary>One fill. GrossPnl and NetPnl are the result of what it closed; null when it only opened.</summary>
   public class Trade : TradingObject
   {
      internal Trade(string id, Order order, double quantity, double price, PnLItem pnl, PositionImpactType impact, string positionId)
         : base(id, order.Symbol, order.Account, order.Side)
      {
         OrderId = order.Id; OrderTypeId = order.OrderTypeId; Quantity = quantity; Price = price; GrossPnl = pnl; PositionImpactType = impact;
         PositionId = positionId; DateTime = SimClock.UtcNow; Comment = order.Comment;
      }
      public DateTime DateTime { get; }
      public string OrderId { get; }
      public string OrderTypeId { get; }
      public string PositionId { get; }
      public double Quantity { get; }
      public double Price { get; }
      public PnLItem GrossPnl { get; }
      public PnLItem NetPnl => GrossPnl;
      public PnLItem Fee => new PnLItem { AssetID = Symbol.QuotingCurrency.Id };
      public PositionImpactType PositionImpactType { get; }
      public override string ToString() => $"{Side} {Quantity.ToString(CultureInfo.InvariantCulture)} {Symbol.Name} at {Price.ToString(CultureInfo.InvariantCulture)}";
   }
}
