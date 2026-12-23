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
using System.Linq;
using QuantroLean.QuantowerShim;

namespace TradingPlatform.BusinessLayer
{
   /// <summary>The entry point of the platform's API: symbols, account, orders, positions and their events. The run's
   /// engine (QtEngine) holds the state; this class is its face to the strategy.</summary>
   public class Core : IBusinessObjectsProvider
   {
      internal Core() { }
      public static Core Instance => QtEngine.Active.Core;

      private static QtEngine Engine => QtEngine.Active;

      public Symbol[] Symbols => Engine.Symbols;
      public Account[] Accounts => Engine.Accounts;
      public Order[] Orders => Engine.Orders;
      public Position[] Positions => Engine.Positions;
      public ClosedPosition[] ClosedPositions => Engine.ClosedPositions;
      public OrderType[] OrderTypes => Engine.OrderTypes;
      public ConnectionsManager Connections => Engine.Connections;
      public IndicatorManager Indicators => Engine.Indicators;
      public LoggerManager Loggers => Engine.Loggers;
      public TimeUtils TimeUtils => Engine.TimeUtils;
      public VolumeAnalysisManager VolumeAnalysis { get; } = new VolumeAnalysisManager();
      public TradingStatus TradingStatus => TradingStatus.Allowed;

      public Symbol GetSymbol(BusinessObjectInfo businessObjectInfo) =>
         businessObjectInfo == null ? null : Engine.Lookup(businessObjectInfo.Id) ?? Engine.Lookup(businessObjectInfo.Name);
      public Symbol GetSymbol(GetSymbolRequestParameters requestParameters, string connectionId = null) =>
         requestParameters == null ? null : Engine.Lookup(requestParameters.SymbolId);
      public Account GetAccount(BusinessObjectInfo businessObjectInfo) =>
         businessObjectInfo == null ? null : Engine.Accounts.FirstOrDefault(a => a.Id == businessObjectInfo.Id);
      public Order GetOrderById(string orderId, string connectionId = null) => Engine.Orders.FirstOrDefault(o => o.Id == orderId);
      public Position GetPositionById(string positionId, string connectionId = null) => Engine.Positions.FirstOrDefault(p => p.Id == positionId);
      public OrderType GetOrderType(string orderTypeId, string connectionId = null) => Engine.OrderTypes.FirstOrDefault(t => t.Id == orderTypeId);

      public TradingOperationResult PlaceOrder(PlaceOrderRequestParameters request) => Engine.Place(request);

      public TradingOperationResult PlaceOrder(Symbol symbol, Account account, Side side, TimeInForce timeInForce = TimeInForce.Day, double quantity = 1,
         double price = -1, double triggerPrice = -1, double trailOffset = -1)
      {
         var type = trailOffset > 0 ? OrderType.TrailingStop
            : price > 0 && triggerPrice > 0 ? OrderType.StopLimit
            : price > 0 ? OrderType.Limit
            : triggerPrice > 0 ? OrderType.Stop : OrderType.Market;
         return Engine.Place(new PlaceOrderRequestParameters
         {
            Symbol = symbol, Account = account, Side = side, TimeInForce = timeInForce, Quantity = quantity, OrderTypeId = type,
            Price = price > 0 ? price : double.NaN, TriggerPrice = triggerPrice > 0 ? triggerPrice : double.NaN, TrailOffset = trailOffset > 0 ? trailOffset : double.NaN,
         });
      }

      /// <summary>Several orders at once; as an OCO group the first fill cancels the others.</summary>
      public void PlaceOrders(ICollection<PlaceOrderRequestParameters> requests, GroupOrderType groupOrderType = GroupOrderType.None)
      {
         var group = groupOrderType == GroupOrderType.OCO ? Guid.NewGuid().ToString("N") : null;
         foreach (var request in requests)
         {
            if (group != null) request.GroupId = group;
            Engine.Place(request);
         }
      }

      public TradingOperationResult ModifyOrder(ModifyOrderRequestParameters request) => Engine.Modify(request);

      public TradingOperationResult ModifyOrder(Order order, TimeInForce timeInForce = TimeInForce.Default, double quantity = -1, double price = -1,
         double triggerPrice = -1, double trailOffset = -1) =>
         order == null ? TradingOperationResult.CreateError(0, "No order.") : Engine.Modify(new ModifyOrderRequestParameters
         {
            OrderId = order.Id, Symbol = order.Symbol, Account = order.Account, Side = order.Side, OrderTypeId = order.OrderTypeId, TimeInForce = timeInForce,
            Quantity = quantity > 0 ? quantity : double.NaN, Price = price > 0 ? price : double.NaN, TriggerPrice = triggerPrice > 0 ? triggerPrice : double.NaN,
            TrailOffset = trailOffset > 0 ? trailOffset : double.NaN,
         });

      public TradingOperationResult CancelOrder(IOrder order, string sendingSource = null) => Engine.Cancel(order?.Id);
      /// <summary>Linking orders is the one request of its own the simulated connection knows.</summary>
      public void SendCustomRequest(string connectionId, RequestParameters parameters)
      {
         if (parameters is LinkOCORequestParameters link) Engine.Link(link.OrdersToLink);
      }
      public TradingOperationResult CancelOrder(CancelOrderRequestParameters request) => Engine.Cancel(request?.OrderId);
      public TradingOperationResult ClosePosition(Position position, double closeQuantity = -1) => Engine.Close(position, closeQuantity);
      public TradingOperationResult ClosePosition(ClosePositionRequestParameters request) => Engine.Close(request?.Position, request?.CloseQuantity ?? -1);

      public IList<Trade> GetTrades(TradesHistoryRequestParameters requestParameters, string connectionId = null) =>
         Engine.Trades.Where(t => t.DateTime >= QtTime.ToUtc(requestParameters.From) && (requestParameters.To == default || t.DateTime <= QtTime.ToUtc(requestParameters.To))).ToList();
      public IList<OrderHistory> GetOrdersHistory(OrdersHistoryRequestParameters requestParameters, string connectionId = null) =>
         Engine.OrdersHistory.Where(o => o.LastUpdateTime >= QtTime.ToUtc(requestParameters.From) && (requestParameters.To == default || o.LastUpdateTime <= QtTime.ToUtc(requestParameters.To))).ToList();

      public void Alert(string text, string symbolName = null, string connectionId = null, Action action = null, string actionName = null) => Loggers.Log(text);

      public event Action<Account> AccountAdded;
      public event Action<Symbol> SymbolAdded;
      public event Action<Order> OrderAdded;
      public event Action<Order> OrderRemoved;
      public event Action<OrderHistory> OrdersHistoryAdded;
      public event Action<Position> PositionAdded;
      public event Action<Position> PositionRemoved;
      public event Action<ClosedPosition> ClosedPositionAdded;
      public event Action<ClosedPosition> ClosedPositionRemoved;
      public event Action<Trade> TradeAdded;

      internal void DropHandlers()
      {
         AccountAdded = null;
         SymbolAdded = null;
         OrderAdded = OrderRemoved = null;
         OrdersHistoryAdded = null;
         PositionAdded = PositionRemoved = null;
         ClosedPositionAdded = ClosedPositionRemoved = null;
         TradeAdded = null;
      }

      internal void RaiseAccountAdded(Account account) => Engine.Invoke("Core.AccountAdded", AccountAdded, h => h(account));
      internal void RaiseSymbolAdded(Symbol symbol) => Engine.Invoke("Core.SymbolAdded", SymbolAdded, h => h(symbol));
      internal void RaiseOrderAdded(Order order) => Engine.Invoke("Core.OrderAdded", OrderAdded, h => h(order));
      internal void RaiseOrderRemoved(Order order) => Engine.Invoke("Core.OrderRemoved", OrderRemoved, h => h(order));
      internal void RaiseOrdersHistoryAdded(OrderHistory history) => Engine.Invoke("Core.OrdersHistoryAdded", OrdersHistoryAdded, h => h(history));
      internal void RaisePositionAdded(Position position) => Engine.Invoke("Core.PositionAdded", PositionAdded, h => h(position));
      internal void RaisePositionRemoved(Position position) => Engine.Invoke("Core.PositionRemoved", PositionRemoved, h => h(position));
      internal void RaiseClosedPositionAdded(ClosedPosition position) => Engine.Invoke("Core.ClosedPositionAdded", ClosedPositionAdded, h => h(position));
      internal void RaiseClosedPositionRemoved(ClosedPosition position) => Engine.Invoke("Core.ClosedPositionRemoved", ClosedPositionRemoved, h => h(position));
      internal void RaiseTradeAdded(Trade trade) => Engine.Invoke("Core.TradeAdded", TradeAdded, h => h(trade));
   }

   public class GetSymbolRequestParameters
   {
      public string SymbolId { get; set; }
   }

   public class LoggerManager
   {
      public void Log(string message, LoggingLevel loggingLevel = LoggingLevel.System, string connectionName = null) => QtEngine.Active.Output($"[{loggingLevel}] {message}");
      public void Log(Exception ex, string message = null, LoggingLevel loggingLevel = LoggingLevel.Error, string connectionName = null) =>
         QtEngine.Active.Output($"[{loggingLevel}] {message} {ex?.GetType().Name}: {ex?.Message}");
      public void Log(Exception ex, LoggingLevel loggingLevel) => Log(ex, null, loggingLevel);
   }

   /// <summary>The platform's clock and time zone. SelectedTimeZone is the zone set in the platform (the run's parameter).</summary>
   public class TimeUtils
   {
      public DateTime DateTimeUtcNow => SimClock.UtcNow;
      public TimeZone SelectedTimeZone { get; } = new TimeZone(TimeZoneInfo.Local);
      public DateTime ConvertFromUTCToTimeZone(DateTime dateTime, TimeZone timeZone) => TimeZoneInfo.ConvertTimeFromUtc(AsUtc(dateTime), timeZone.TimeZoneInfo);
      public DateTime ConvertFromUTCToTimeZone(DateTime dateTime, TimeZoneInfo timeZone) => TimeZoneInfo.ConvertTimeFromUtc(AsUtc(dateTime), timeZone);
      public DateTime ConvertFromUTCToSelectedTimeZone(DateTime dateTime) => ConvertFromUTCToTimeZone(dateTime, SelectedTimeZone);
      public DateTime ConvertFromTimeZoneToUTC(DateTime dateTime, TimeZone timeZone) => ConvertFromTimeZoneToUTC(dateTime, timeZone.TimeZoneInfo);
      public DateTime ConvertFromTimeZoneToUTC(DateTime dateTime, TimeZoneInfo timeZone) =>
         TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(dateTime, DateTimeKind.Unspecified), timeZone);
      public DateTime ConvertFromSelectedTimeZoneToUTC(DateTime dateTime) => ConvertFromTimeZoneToUTC(dateTime, SelectedTimeZone);
      private static DateTime AsUtc(DateTime t) => t.Kind == DateTimeKind.Local ? t.ToUniversalTime() : DateTime.SpecifyKind(t, DateTimeKind.Utc);
   }

   /// <summary>A time zone as the platform hands it out; converts to TimeZoneInfo.</summary>
   public class TimeZone
   {
      public TimeZone(TimeZoneInfo zone) { TimeZoneInfo = zone; }
      public TimeZoneInfo TimeZoneInfo { get; }
      public string Id => TimeZoneInfo.Id;
      public string Name => TimeZoneInfo.DisplayName;
      public static implicit operator TimeZoneInfo(TimeZone zone) => zone?.TimeZoneInfo;
      public override string ToString() => Name;
   }
}

// namespaces of the platform the corpus files import and take no type of the shim from
namespace TradingPlatform.BusinessLayer.Utils { internal static class Marker { } }
namespace TradingPlatform.BusinessLayer.Integration { internal static class Marker { } }
namespace TradingPlatform.BusinessLayer.Modules { internal static class Marker { } }
