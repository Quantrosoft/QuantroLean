/* MIT License
Copyright (c) 2025 Quantrosoft Pte. Ltd.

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

// Shim — NinjaTrader.Cbi namespace.
// Common-business-infrastructure types: Order, Execution, Position, Account,
// Instrument, plus order-related enums (OrderState, OrderAction, OrderType,
// MarketPosition, TimeInForce, ErrorCode, EntryHandling, LogLevel).

using System;

namespace NinjaTrader.Cbi
{
   public enum OrderState { Initialized, Submitted, Accepted, Working, ChangePending,
      CancelPending, CancelSubmitted, ChangeSubmitted, Cancelled, Filled, PartFilled,
      Rejected, TriggerPending, Suspended, AcceptedByRisk, Unknown }

   public enum OrderAction { Buy, Sell, SellShort, BuyToCover }

   public enum OrderType { Market, Limit, MIT, Stop, StopLimit, StopMarket, Unknown }

   public enum MarketPosition { Flat, Long, Short }

   public enum TimeInForce { Day, Gtc }

   public enum ErrorCode
   {
      NoError, LogOnFailed, OrderRejected, UnableToCancelOrder, UnableToChangeOrder,
      UnableToSubmitOrder, UserAbort, OrderRejectedByRisk, LoginExpired, Panic,
      Unknown,
   }

   public enum LogLevel { Information, Warning, Error, Alert }

   /// <summary>The platform's log categories (reflection on its metadata).</summary>
   public enum LogCategories
   {
      Ati, Connection, Default, Execution, NinjaScript, Order, Position, Strategy, Account, LicenseManagement, DB,
      System, User,
   }

   /// <summary>The platform's log (signatures by reflection on its metadata): a run has no log tab, a resource
   /// entry is written to the run log by name with its arguments.</summary>
   public static class Log
   {
      public static void Process(Type resourceType, string name, object[] args, LogLevel logLevel,
                                 LogCategories logCategory)
      {
         var line = "[LOG] " + logLevel + " " + name
                    + (args != null && args.Length > 0 ? ": " + string.Join(" | ", args) : "");
         var runtime = QuantroLean.NinjaShim.ShimRuntime.Current;
         if (runtime?.WriteLine != null) runtime.WriteLine(line);
         else Console.WriteLine(line);
      }

      public static void Process(Type resourceType, string name, object[] args, LogLevel logLevel,
                                 LogCategories logCategory, Account account)
         => Process(resourceType, name, args, logLevel, logCategory);
   }

   // ---- Order / Execution / Position --------------------------------------
   public partial class Order
   {
      public string Name { get; set; }
      public OrderState OrderState { get; set; } = OrderState.Initialized;
      public OrderAction OrderAction { get; set; }
      public OrderType OrderType { get; set; }
      public int Quantity { get; set; }
      public int Filled { get; set; }
      public double LimitPrice { get; set; }
      public double StopPrice { get; set; }
      public double AverageFillPrice { get; set; }
      public DateTime Time { get; set; }
      public string OrderId { get; set; }
      public string Oco { get; set; }
      public Instrument Instrument { get; set; }
      public Account Account { get; set; }
      public TimeInForce TimeInForce { get; set; } = TimeInForce.Gtc;
      public string FromEntrySignal { get; set; }
      public string SignalName { get; set; }
      /// <summary>The platform's Order.IsLiveUntilCancelled (reflection): set from the order method's
      /// isLiveUntilCancelled argument; an unmanaged order carries true, as the shim keeps it until cancelled (the
      /// platform's value for unmanaged orders is not measured).</summary>
      public bool IsLiveUntilCancelled { get; set; }

      public static bool IsTerminalState(OrderState state)
         => state == OrderState.Cancelled || state == OrderState.Filled
         || state == OrderState.Rejected  || state == OrderState.Unknown;
   }

   public partial class Execution
   {
      private static long _nextId;
      private string _orderId;
      /// <summary>A number unique in the run (a long on the platform), so that scripts may key on it.</summary>
      public long Id { get; } = System.Threading.Interlocked.Increment(ref _nextId);
      /// <summary>The id of the order this execution filled.</summary>
      public string OrderId { get => _orderId ?? Order?.OrderId; set => _orderId = value; }
      /// <summary>Exchange fees of the fill; the backtest charges none.</summary>
      public double Fee { get; set; }
      public string ExecutionId { get; set; }
      public Order Order { get; set; }
      public double Price { get; set; }
      public int Quantity { get; set; }
      public DateTime Time { get; set; }
      public MarketPosition MarketPosition { get; set; }
      public Instrument Instrument { get; set; }
      /// <summary>[TRADE-EXECUTIONS] index of the data series the order was submitted to.</summary>
      public int BarsInProgress { get; set; }
      public string Name { get; set; }
      public OrderAction OrderAction { get; set; }
      public Position Position { get; set; }
      public Account Account { get; set; }
      public Commission Commission { get; set; }
   }

   public class Commission
   {
      public double Amount { get; set; }
      public string Currency { get; set; } = "USD";

      public static implicit operator double(Commission c) => c?.Amount ?? 0;

      public string ToString(string format, System.IFormatProvider provider)
         => Amount.ToString(format, provider);
   }

   public partial class Position
   {
      public Instrument Instrument { get; set; }
      public MarketPosition MarketPosition { get; set; } = MarketPosition.Flat;
      public int Quantity { get; set; }
      public double AveragePrice { get; set; }
      public Account Account { get; set; }

      public double GetUnrealizedProfitLoss(PerformanceUnit unit)
         => throw new System.NotSupportedException(
               "[SHIM] Position.GetUnrealizedProfitLoss(unit) without a price: the shim has no live "
               + "mark - call GetUnrealizedProfitLoss(unit, currentPrice). No fallback.");
      /// <summary>[UNREALIZED-UNITS] As measured on a market replay (NQ, tick 0.25, point value 20; long 2 at 26684.375
      /// with the close at 26670: Points -14.375, Ticks -58, Currency -575, Percent -0.000538704766366085, Pips -58; short 1
      /// at 26659.25 with the close at 26658.25: Points 1, Ticks 4, Currency 20). Points is the profit of one contract in
      /// price units, Ticks those points in ticks with an exact half going down (0.5 to 0, -34.5 to -35, -57.5 to -58,
      /// -88.5 to -89, -90.5 to -91), Currency the points times the point value times the quantity, Percent the points over
      /// the average price, Pips the ticks (measured on NQ only).</summary>
      public double GetUnrealizedProfitLoss(PerformanceUnit unit, double currentPrice)
      {
         if (MarketPosition == MarketPosition.Flat || Quantity == 0) return 0;
         double dir = MarketPosition == MarketPosition.Long ? 1.0 : -1.0;
         double points = (currentPrice - AveragePrice) * dir;
         switch (unit)
         {
            case PerformanceUnit.Points:
               return points;
            case PerformanceUnit.Percent:
               return points / AveragePrice;
            case PerformanceUnit.Ticks:
            case PerformanceUnit.Pips:
               double tick = Instrument?.MasterInstrument?.TickSize ?? 0;
               if (!(tick > 0))
                  throw new System.InvalidOperationException(
                     $"[SHIM] Position.GetUnrealizedProfitLoss({unit}): the position has no instrument with a tick size. No fallback.");
               return Math.Ceiling(points / tick - 0.5);
            case PerformanceUnit.Currency:
               double pointValue = Instrument?.MasterInstrument?.PointValue
                  ?? throw new System.InvalidOperationException(
                     "[SHIM] Position.GetUnrealizedProfitLoss(Currency): the position has no instrument "
                     + "with a point value. No fallback.");
               return points * Quantity * pointValue;
            default:
               throw new System.NotSupportedException($"[SHIM] Position.GetUnrealizedProfitLoss({unit}) is not known. No fallback.");
         }
      }
   }

   public enum PerformanceUnit { Points, Ticks, Currency, Percent, Pips }

   public partial class Account
   {
      /// <summary>NT8: every account of the platform. A backtest has only its own accounts (the strategy's
      /// "Backtest" account); each Account registers itself.</summary>
      public static System.Collections.ObjectModel.Collection<Account> All { get; }
         = new System.Collections.ObjectModel.Collection<Account>();

      public Account()
      {
         lock (All) All.Add(this);
      }

      public NinjaTrader.Data.PlaybackConnectionInfo Connection { get; set; }

      /// <summary>[CONNECTION-STATUS] The status of the connection the account sits on (none: disconnected).</summary>
      public ConnectionStatus ConnectionStatus => Connection?.Status ?? ConnectionStatus.Disconnected;

      public string Name { get; set; }
      public string AccountId { get; set; }
      public string DisplayName { get; set; }
      public Currency Denomination { get; set; } = Currency.UsDollar;
      /// <summary>[ACCOUNT-VALUES] the measured account values (Hosting/ShimAccountValues).</summary>
      public double Get(AccountItem item, Currency currency)
         => QuantroLean.NinjaShim.Hosting.ShimAccountValues.For(this).Get(item);

      public System.Collections.ObjectModel.Collection<Order> Orders { get; } = new System.Collections.ObjectModel.Collection<Order>();
      public System.Collections.ObjectModel.Collection<Position> Positions { get; } = new System.Collections.ObjectModel.Collection<Position>();
      // the platform's signature (reflection); like Orders and Positions empty until their backtest values are measured
      public System.Collections.ObjectModel.Collection<Execution> Executions { get; } = new System.Collections.ObjectModel.Collection<Execution>();
      public void Flatten(System.Collections.Generic.ICollection<Instrument> instruments) { }
      /// <summary>The platform's signature (reflection). Closing every position of the account is an order of the
      /// account itself: not routed in a backtest, as Submit [NO-ACCOUNT-ORDERS].</summary>
      public void FlattenEverything() => throw NotRouted("FlattenEverything");
      /// <summary>The platform's signature (reflection): the account value of <paramref name="item"/> in an
      /// AccountItemEventArgs, the same value as Get [ACCOUNT-VALUES].</summary>
      public AccountItemEventArgs GetAccountItem(AccountItem item, Currency currency)
         => new AccountItemEventArgs { AccountItem = item, Currency = currency, Value = Get(item, currency) };

      // ---- [NO-ACCOUNT-ORDERS] the account's own order API (the platform's signatures, read by reflection) ------
      // A script can build orders on an account and submit them itself, outside the strategy's order methods (trade
      // copiers send them to further accounts). Building the order object works; routing it does not: the shim's
      // backtest knows only the strategy's own orders, and how the platform treats account orders of a strategy in a
      // backtest is not measured. Submit, Change, Cancel and CancelAllOrders throw with a clear message instead of
      // doing nothing (the host records it as an exception of the strategy's event handler).

      // Scripts subscribe to the account's update events; the shim never raises them (no account orders are routed).
#pragma warning disable CS0067
      public event EventHandler<OrderEventArgs> OrderUpdate;
      public event EventHandler<ExecutionEventArgs> ExecutionUpdate;
      public event EventHandler<PositionEventArgs> PositionUpdate;
      public event EventHandler<AccountItemEventArgs> AccountItemUpdate;
      public static event EventHandler<AccountStatusEventArgs> AccountStatusUpdate;
#pragma warning restore CS0067

      public Order CreateOrder(Instrument instrument, OrderAction action, OrderType orderType, TimeInForce timeInForce,
         int quantity, double limitPrice, double stopPrice, string oco, string name, CustomOrder customOrder)
         => NewOrder(instrument, action, orderType, timeInForce, quantity, limitPrice, stopPrice, oco, name);

      public Order CreateOrder(Instrument instrument, OrderAction action, OrderType orderType, OrderEntry orderEntry,
         TimeInForce timeInForce, int quantity, double limitPrice, double stopPrice, string oco, string name,
         DateTime gtd, CustomOrder customOrder)
         => NewOrder(instrument, action, orderType, timeInForce, quantity, limitPrice, stopPrice, oco, name);

      public Order CreateOrder(Instrument instrument, OrderAction action, OrderType orderType, OrderEntry orderEntry,
         TimeInForce timeInForce, int quantity, double limitPrice, double stopPrice, int filled, double averageFillPrice,
         OrderState initialOrderState, string initialOrderId, DateTime time, string oco, string name, DateTime gtd,
         string comment, DateTime statementDate, CustomOrder customOrder, bool raiseOrderUpdate, long id = -1)
      {
         var order = NewOrder(instrument, action, orderType, timeInForce, quantity, limitPrice, stopPrice, oco, name);
         order.Filled = filled;
         order.AverageFillPrice = averageFillPrice;
         order.OrderState = initialOrderState;
         order.OrderId = initialOrderId;
         order.Time = time;
         return order;
      }

      public void Submit(System.Collections.Generic.IEnumerable<Order> orders) => throw NotRouted("Submit");
      public void Change(System.Collections.Generic.IEnumerable<Order> orders) => throw NotRouted("Change");
      public void Cancel(System.Collections.Generic.IEnumerable<Order> orders) => throw NotRouted("Cancel");
      public void CancelAllOrders(Instrument instrument) => throw NotRouted("CancelAllOrders");

      private Order NewOrder(Instrument instrument, OrderAction action, OrderType orderType, TimeInForce timeInForce,
         int quantity, double limitPrice, double stopPrice, string oco, string name)
         => new Order
         {
            Instrument = instrument, OrderAction = action, OrderType = orderType, TimeInForce = timeInForce,
            Quantity = quantity, LimitPrice = limitPrice, StopPrice = stopPrice, Oco = oco, Name = name,
            Account = this, OrderState = OrderState.Initialized,
         };

      private static NotSupportedException NotRouted(string method)
         => new NotSupportedException(
            $"[SHIM] Account.{method}: orders a script submits on an account itself, outside the strategy's order "
            + "methods, are not routed in a backtest [NO-ACCOUNT-ORDERS]. No fallback.");
   }

   /// <summary>Whether an order was placed by a script or by hand.</summary>
   public enum OrderEntry { Automated, Manual }

   /// <summary>A broker-specific order type extension; scripts pass null.</summary>
   public class CustomOrder { }

   public class OrderEventArgs : EventArgs
   {
      public double AverageFillPrice { get; set; }
      public string Comment { get; set; }
      public ErrorCode Error { get; set; }
      public int Filled { get; set; }
      public double LimitPrice { get; set; }
      public Order Order { get; set; }
      public string OrderId { get; set; }
      public OrderState OrderState { get; set; }
      public int Quantity { get; set; }
      public double StopPrice { get; set; }
      public DateTime Time { get; set; }
      public string ServerName { get; set; }
      public DateTime StatementDate { get; set; }
   }

   public class ExecutionEventArgs : EventArgs
   {
      public Exchange Exchange { get; set; }
      public Execution Execution { get; set; }
      public string ExecutionId { get; set; }
      public bool IsSod { get; set; }
      public MarketPosition MarketPosition { get; set; }
      public Data.Operation Operation { get; set; }
      public string OrderId { get; set; }
      public double Price { get; set; }
      public int Quantity { get; set; }
      public DateTime StatementDate { get; set; }
      public DateTime Time { get; set; }
   }

   public class PositionEventArgs : EventArgs
   {
      public double AveragePrice { get; set; }
      public MarketPosition MarketPosition { get; set; }
      public Data.Operation Operation { get; set; }
      public Position Position { get; set; }
      public int Quantity { get; set; }
   }

   /// <summary>The platform's account items, its names in its order (reflection on its metadata).</summary>
   /// <summary>The platform's connection modes (reflection on its metadata).</summary>
   public enum Mode { Live, Simulation }

   /// <summary>The platform's connection providers, its names in its order (reflection on its metadata).</summary>
   public enum Provider
   {
      Collective2, CyberTrader, Dtn, ESignal, External, FFastFill, Gain, Hosted, InteractiveBrokers, MBTrading,
      OpenTick, Patsystems, Photon, Playback, RolfeAndNolan, Simulator, Tda, TrackData, TradingTechnologies, Yahoo,
      Provider1, Provider2, Provider3, Provider4, Provider5, Provider6, Provider7, Provider8, Provider9, Provider10,
      Provider11, Provider12, Provider13, Provider14, Provider15, Provider16, Provider17, Provider18, Provider19,
      Provider20, Provider21, Provider22, Provider23, Provider24, Provider25, Provider26, Provider27, Provider28,
      Provider29, Provider30, Provider31, Provider32, Provider33, Provider34, Provider35, Provider36, Provider37,
      Provider38, Provider39, Provider40, Custom0, Custom1, Custom2, Custom3, Custom4, Custom5, Custom6, Custom7,
      Custom8, Custom9, Custom10, Custom11, Custom12, Custom13, Custom14, Custom15, Custom16, Custom17, Custom18,
      Custom19, Custom20, Custom21, Custom22, Custom23, Custom24, Custom25, Custom26, Custom27, Custom28, Custom29,
      Custom30, Custom31, Custom32, Custom33, Custom34, Custom35, Custom36, Custom37, Custom38, Custom39, Custom40,
      Custom41, Custom42, Custom43, Custom44, Custom45, Unknown
   }

   /// <summary>A connection's options (the platform's ConnectOptions: name, provider, mode). [CONNECT-OPTIONS] The
   /// host fills them for the run: a backtest is no live connection (Mode.Simulation); the values a market
   /// replay or backtest account reports on the platform are not measured yet.</summary>
   public class ConnectOptions
   {
      public string Name { get; set; } = "";
      public Provider Provider { get; set; } = Provider.Unknown;
      public Mode Mode { get; set; } = Mode.Simulation;

      /// <summary>A market replay's options: the playback connection's provider, name and mode as for every
      /// non-live run.</summary>
      public static ConnectOptions ForPlayback() => new ConnectOptions { Provider = Provider.Playback };
   }

   public enum AccountItem
   {
      BuyingPower, CashValue, Commission, ExcessIntradayMargin, ExcessInitialMargin, ExcessMaintenanceMargin,
      ExcessPositionMargin, Fee, GrossRealizedProfitLoss, InitialMargin, IntradayMargin, LongOptionValue,
      LookAheadMaintenanceMargin, LongStockValue, MaintenanceMargin, NetLiquidation, NetLiquidationByCurrency,
      PositionMargin, RealizedProfitLoss, ShortOptionValue, ShortStockValue, SodCashValue, SodLiquidatingValue,
      UnrealizedProfitLoss, TotalCashBalance, DailyLossLimit, WeeklyProfitLoss, WeeklyLossLimit, DailyProfitTrigger,
      WeeklyProfitTrigger, TrailingMaxDrawdown,
   }

   public enum Currency
   {
      AustralianDollar, BritishPound, CanadianDollar, Euro, HongKongDollar,
      JapaneseYen, SwissFranc, UsDollar, KoreanWon, IndianRupee, SwedishKrona,
      MexicanPeso, BrazilianReal, SingaporeDollar, ChinaYuan, MalaysiaRinggit,
      ThailandBaht, TaiwanNewDollar, NewZealandDollar, SouthAfricanRand,
      CzechRepublicKoruna, NorwayKrone, DenmarkKrone, HungaryForint,
      PolandZloty, TurkeyLira, IsraeliShekel, RussiaRuble, SaudiRiyal,
   }

   /// <summary>The platform's members (reflection); the shim never raises the event: its one account stays connected.</summary>
   public class AccountStatusEventArgs : EventArgs
   {
      public Account Account { get; set; }
      public string Message { get; set; }
      public ConnectionStatus PreviousStatus { get; set; }
      public ConnectionStatus Status { get; set; }
   }

   public class AccountItemEventArgs : EventArgs
   {
      public AccountItem AccountItem { get; set; }
      public double Value { get; set; }
      public Currency Currency { get; set; }
   }

   // ---- Instrument ---------------------------------------------------------
   public partial class Instrument
   {
      /// <summary>NT8: the expiration month of a futures contract; none for other instruments.</summary>
      public DateTime Expiry { get; set; }
      public string FullName { get; set; }
      public string MasterInstrument_Name { get; set; }
      public MasterInstrument MasterInstrument { get; set; }
      public Exchange Exchange { get; set; }

      /// <summary>[INSTRUMENT-TOSTRING] The full name and the exchange, as measured on a market replay
      /// (SessionInstrumentProbe, NQ: 'NQ ##-## Globex' for FullName 'NQ ##-##' and Exchange Globex). Before, the
      /// shim gave the type name, and a strategy that cuts the name at its first space threw (1 corpus file). Not
      /// measured: an instrument that is not a future.</summary>
      public override string ToString() => FullName + " " + Exchange;
   }

   public class MasterInstrument
   {
      public string Name { get; set; }
      public InstrumentType InstrumentType { get; set; }
      public double TickSize { get; set; } = 0.01;
      public double PointValue { get; set; } = 1;
      /// <summary>The platform's type (reflection): the Currency enum, not an int. The corpus instruments are USD.</summary>
      public Currency Currency { get; set; } = Currency.UsDollar;
      /// <summary>The platform's instrument description (reflection: string). The corpus data carries none: empty,
      /// so a script that prints it does not fail on null.</summary>
      public string Description { get; set; } = "";
      /// <summary>The platform's rollover list (reflection: RolloverCollection of Rollover). The corpus instruments
      /// are not futures: empty.</summary>
      public RolloverCollection RolloverCollection { get; } = new RolloverCollection();

      public double RoundToTickSize(double price) => RoundToTick(price, TickSize);
      /// <summary>The tick at or below a price; a price that is a tick but for the last bits of its number is that tick.</summary>
      public double RoundDownToTickSize(double price) => RoundToTick(Math.Floor(price / TickSize + 1e-6) * TickSize, TickSize);

      /// <summary>[ROUND-TO-TICK] The platform's rule, measured on a market replay (RoundProbe: 6 instruments, tick sizes
      /// 0.25, 0.01, 0.00005 and 0.1, every price on the grid, 0.3 and 0.5 tick either side): the quotient price / tick in
      /// double, rounded half away from zero, and the result is exactly the double of that grid price (696.68 for 696.68
      /// and 696.683, never 696.6800000000001). A midpoint goes by the double quotient: 696.685 / 0.01 is 69668.5 and goes
      /// up to 696.69, 690.56499999999994 / 0.01 is 69056.49999999999 and goes down to 690.56. Before, the shim returned
      /// round(price / tick) * tick in double, one unit off the grid for many prices.</summary>
      internal static double RoundToTick(double price, double tick)
      {
         if (!(tick > 0) || double.IsNaN(price) || double.IsInfinity(price)) return price;
         double ticks = Math.Round(price / tick, MidpointRounding.AwayFromZero);
         // decimal holds the grid price exactly; past 15 digits of ticks the double product is all there is
         return Math.Abs(ticks) < 1e15 ? (double)((decimal)ticks * (decimal)tick) : ticks * tick;
      }

      /// <summary>The platform's signature (reflection): rounded to the tick size unless told otherwise.</summary>
      public string FormatPrice(double price, bool round = true)
      {
         if (round) price = RoundToTickSize(price);
         int decimals = 0;
         double t = TickSize;
         while (decimals < 10 && Math.Abs(t - Math.Round(t)) > 1e-9) { t *= 10; decimals++; }
         return price.ToString("F" + decimals, System.Globalization.CultureInfo.InvariantCulture);
      }

      public int Compare(double price1, double price2)
         => price1 > price2 ? 1 : price1 < price2 ? -1 : 0;
   }

   /// <summary>The platform's rollover entry of a futures instrument (reflection: ContractMonth, Date, Offset).</summary>
   public class Rollover
   {
      public DateTime ContractMonth { get; set; }
      public DateTime Date { get; set; }
      public double Offset { get; set; }
   }

   /// <summary>The platform's list of rollovers (reflection: a Collection of Rollover).</summary>
   public class RolloverCollection : System.Collections.ObjectModel.Collection<Rollover> { }

   public enum InstrumentType { Stock, Future, Option, Forex, Cfd, Cash, Crypto, CryptoCurrency, Index, Unknown, ETF, Index_, Equity }

   public enum Exchange { Default, Globex, Nyse, Nasdaq, Eurex, Liffe, Other }

   /// <summary>[CONNECTION-STATUS] The platform's connection states, in this namespace and with its values (read from
   /// its assembly).</summary>
   public enum ConnectionStatus { Disconnected = 0, Disconnecting = 1, ConnectionLost = 2, Connected = 3, Connecting = 4 }

   public class ConnectionStatusEventArgs : EventArgs
   {
      public ConnectionStatus Status { get; set; }
      public ConnectionStatus PriceStatus { get; set; }
      public ConnectionStatus OrderStatus { get; set; }
      // [MORE-SURFACE] a backtest raises no such event; the names are the platform's
      public ConnectionStatus PreviousStatus { get; set; }
      public ConnectionStatus PreviousPriceStatus { get; set; }
      public NinjaTrader.Data.PlaybackConnectionInfo Connection { get; set; }
      public ErrorCode Error { get; set; }
      public string NativeError { get; set; } = "";
   }
}

// The platform's namespace of one of its data feed adapters (reflection: NinjaTrader.CQG.ProtoBuf, with a Trade type).
// Scripts carry its using line from the editor's suggestions and then name NinjaTrader.Cbi.Trade in full; the shim
// has the namespace so that the using line compiles, and its Trade so that an unqualified Trade is ambiguous there as
// on the platform. The editor also leaves `using static` lines of two of its message types' nested `Types` classes
// (9 corpus files); those classes exist here empty, so the using lines compile; their nested enums (e.g.
// MarketDataSubscription.Types.Level) are not modelled and a script naming one does not compile. No feed types beyond
// that.
namespace NinjaTrader.CQG.ProtoBuf
{
   public class Trade { }
   public class MarketDataSubscription { public static class Types { } }
   public class Quote { public static class Types { } }
}
