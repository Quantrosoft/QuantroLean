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
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using TradingPlatform.BusinessLayer;

namespace QuantroLean.QuantowerShim
{
   /// <summary>Where the engine's fills go: the host books each one.</summary>
   public interface IQtOrderRouter
   {
      void Route(Symbol symbol, double signedQuantity, double price, string tag);
   }

   /// <summary>The run behind Core: the clock's ticks in, events to the strategy, its orders filled on the price path,
   /// one netted position per symbol and account.
   ///
   /// [EVENT-ORDER] A request (place, modify, cancel, close) returns at once with its result, as a connected platform
   /// does; what follows from it - the order's events, the fill of a market order at the same price - is delivered after
   /// the handler that made the request has returned, before the next tick.
   ///
   /// [PRICE-PATH] With PathTicks the ticks are the path of 1-minute bars (open, two extremes, close). Between two of
   /// them the price moves through every level, so a stop or limit fills at its level, the nearest first; at a minute's
   /// first tick nothing traded between, so everything crossed fills at that price. Without it (recorded trades and
   /// quotes) a stop becomes a market order on the trade that reaches it, a limit fills when the other side reaches it or
   /// a trade goes through it.</summary>
   public sealed class QtEngine
   {
      public static QtEngine Active { get; private set; }

      private readonly IQtOrderRouter _router;
      private readonly Action<string> _output;
      private readonly List<Order> _orders = new List<Order>();
      private readonly List<Order> _placed = new List<Order>();       // placed, not accepted yet
      private readonly List<Position> _positions = new List<Position>();
      private readonly List<ClosedPosition> _closed = new List<ClosedPosition>();
      private readonly Queue<Action> _events = new Queue<Action>();
      private readonly SortedDictionary<string, int> _exceptions = new SortedDictionary<string, int>(StringComparer.Ordinal);
      private readonly SortedDictionary<string, int> _counts = new SortedDictionary<string, int>(StringComparer.Ordinal);
      private Order[] _ordersNow = Array.Empty<Order>();
      private Position[] _positionsNow = Array.Empty<Position>();
      private long _orderId;
      private long _positionId;
      private long _tradeId;
      private long _linkId;

      public QtEngine(IQtOrderRouter router, Action<string> output, IReadOnlyList<QtSymbolSpec> symbols, string accountCurrency, double balance)
      {
         Active = this;
         _router = router;
         _output = output;
         const string connection = "simulated";
         Connections = new ConnectionsManager(new Connection(connection, "Simulated"));
         var currency = new Asset(accountCurrency, connection);
         Symbols = symbols.Select(s => new Symbol(s.Name + "@" + s.Exchange, s.Name, connection, s, new Asset(s.Root, connection), currency)).ToArray();
         Accounts = new[] { new Account("SIM", "SIM", connection, currency, balance) };
         OrderTypes = new[]
         {
            new OrderType(OrderType.Market, OrderTypeBehavior.Market, connection),
            new OrderType(OrderType.Limit, OrderTypeBehavior.Limit, connection),
            new OrderType(OrderType.Stop, OrderTypeBehavior.Stop, connection),
            new OrderType(OrderType.StopLimit, OrderTypeBehavior.StopLimit, connection),
            new OrderType(OrderType.TrailingStop, OrderTypeBehavior.TrailingStop, connection),
         };
         TimeUtils = new TimeUtils();
         Core = new Core();
      }

      public Core Core { get; }
      public Symbol[] Symbols { get; }
      public Account[] Accounts { get; }
      public OrderType[] OrderTypes { get; }
      public ConnectionsManager Connections { get; }
      public IndicatorManager Indicators { get; } = new IndicatorManager();
      public LoggerManager Loggers { get; } = new LoggerManager();
      public TimeUtils TimeUtils { get; }
      public Order[] Orders => _ordersNow;
      public Position[] Positions => _positionsNow;
      public ClosedPosition[] ClosedPositions => _closed.ToArray();
      public List<Trade> Trades { get; } = new List<Trade>();
      public List<OrderHistory> OrdersHistory { get; } = new List<OrderHistory>();

      /// <summary>[PRICE-PATH] the ticks are the paths of 1-minute bars.</summary>
      public bool PathTicks { get; set; }
      /// <summary>[OFFSET-TICKS] a stop loss or take profit given as an offset counts ticks (the platform's unit); false:
      /// a distance in price.</summary>
      public bool OffsetInTicks { get; set; } = true;
      /// <summary>[NO-TIF] what an order request without a time in force is: a day order, or one that stays until it is
      /// cancelled (GTC).</summary>
      public TimeInForce DefaultTimeInForce { get; set; } = TimeInForce.Day;
      /// <summary>[DAILY-START] the strategy is started again at each new trading day of the first symbol.</summary>
      public bool StartDaily { get; set; }
      /// <summary>The trades held one by one for tick and second history.</summary>
      public int TradesKept { get; set; } = 3000000;

      public int DepthReads { get; internal set; }
      public bool VolumeAnalysisUsed { get; internal set; }
      public int ThreadsNotRun { get; internal set; }
      public DateTime? StoppedAt { get; private set; }
      public IReadOnlyDictionary<string, int> Exceptions => _exceptions;
      public IReadOnlyDictionary<string, int> Counts => _counts;
      public Strategy Strategy { get; private set; }

      private void Note(string what) => _counts[what] = _counts.TryGetValue(what, out var n) ? n + 1 : 1;

      // -------------------------------------------------------------------------------------------------- the strategy

      /// <summary>Makes the strategy at the time of the clock: constructor, symbol and account inputs, the inputs of the
      /// run, OnCreated, OnRun.</summary>
      public void Start(Type type, IReadOnlyDictionary<string, string> inputs, IReadOnlyDictionary<string, string> symbolInputs, string period)
      {
         _launch = () => Launch(type, inputs, symbolInputs, period);
         _launch();
      }

      private Action _launch;
      private bool _restarting;

      /// <summary>[DAILY-START] What a user does who stops his strategy in the evening and starts it the next day: a new
      /// instance, nothing left of the old one's handlers, timers, series and working orders. It waits for the first new
      /// day without a position; one that stopped itself starts again too. Static members of the author's classes keep
      /// their values.</summary>
      private void StartAgain()
      {
         _restarting = true;
         Invoke("Strategy.OnStop", (Action)Strategy.Stop, a => a());
         Drain();
         _restarting = false;
         if (_positions.Count > 0) return;
         Core.DropHandlers();
         foreach (var symbol in Symbols) symbol.DropHandlers();
         foreach (var account in Accounts) account.DropHandlers();
         SimClock.DropTimers();
         foreach (var order in _ordersNow) Remove(order);
         _events.Clear();
         Note("strategy started again on a new trading day");
         _launch();
      }

      private void Launch(Type type, IReadOnlyDictionary<string, string> inputs, IReadOnlyDictionary<string, string> symbolInputs, string period)
      {
         var strategy = Strategy = (Strategy)Activator.CreateInstance(type, nonPublic: true);
         strategy.InstanceName ??= type.Name;
         var members = SettingsTools.Inputs(type);
         string NameOf(System.Reflection.MemberInfo member, InputParameterAttribute a) => string.IsNullOrEmpty(a.Name) ? member.Name : a.Name;
         foreach (var (member, attribute) in members)
         {
            var kind = SettingsTools.TypeOf(member);
            if (kind == typeof(Symbol))
               SettingsTools.Set(member, strategy, !symbolInputs.TryGetValue(member.Name, out var root) ? Symbols[0] : root.Length == 0 ? null : FindSymbol(root));
            else if (kind == typeof(Account))
               SettingsTools.Set(member, strategy, Accounts[0]);
            else if (kind == typeof(Period) && !string.IsNullOrEmpty(period))
               SettingsTools.Set(member, strategy, period);
         }
         if (strategy is ICurrentSymbol { CurrentSymbol: null } withSymbol) withSymbol.CurrentSymbol = Symbols[0];
         if (strategy is ICurrentAccount { CurrentAccount: null } withAccount) withAccount.CurrentAccount = Accounts[0];
         var given = new List<SettingItem>();
         foreach (var pair in inputs)
         {
            var found = members.Where(m => m.Member.Name == pair.Key || NameOf(m.Member, m.Attribute) == pair.Key).ToList();
            if (found.Count > 0)
               SettingsTools.Set(found[0].Member, strategy, pair.Value);
            else
               given.Add(new SettingItemString(pair.Key, pair.Value));
         }
         if (given.Count > 0)
         {
            // inputs the strategy adds itself (an overridden Settings)
            var settings = strategy.Settings;
            foreach (var item in given)
            {
               var own = settings.GetItemByName(item.Name) ?? throw new ArgumentException($"[QTSHIM] {type.Name} has no input '{item.Name}'.");
               own.Value = own.Value == null ? item.Value : SettingsTools.Convert(item.Value, own.Value.GetType());
            }
            strategy.Settings = settings;
         }
         Invoke("Strategy.OnCreated", (Action)strategy.Create, a => a());
         Drain();
         Invoke("Strategy.OnRun", (Action)strategy.Run, a => a());
         Drain();
      }

      private Symbol FindSymbol(string root) =>
         Lookup(root) ?? throw new ArgumentException($"[QTSHIM] the run has no symbol '{root}'.");

      /// <summary>A symbol by its id, its name or its root ("MGC"): the run has one contract of a root.</summary>
      internal Symbol Lookup(string text) => string.IsNullOrEmpty(text) ? null
         : Symbols.FirstOrDefault(s => s.Id == text) ?? Symbols.FirstOrDefault(s => s.Name == text)
           ?? Symbols.FirstOrDefault(s => s.Root.Equals(text, StringComparison.OrdinalIgnoreCase));

      /// <summary>The host's clock before the first tick the strategy sees.</summary>
      public void StartClock(long ticks) => SimClock.Advance(ticks);

      /// <summary>The run in one line: what happened, what the strategy asked for that the run does not have.</summary>
      public string EndLine(bool started, long routed)
      {
         var main = Symbols[0].Feed;
         var parts = new List<string>
         {
            started ? "strategy started" : "strategy NOT started (the data ends inside the history days)",
            $"trades of the data {main.TradesSeen}", $"orders placed {_orderId}", $"fills {routed}", $"positions closed {_closed.Count}",
            $"open {_positions.Count}", $"working orders {_orders.Count}", $"timer events {SimClock.Fired}",
         };
         if (StoppedAt != null) parts.Add($"stopped itself at {StoppedAt.Value.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture)}Z");
         foreach (var symbol in Symbols)
         {
            if (symbol.Feed.ShortHistory > 0)
               parts.Add($"{symbol.Name}: {symbol.Feed.ShortHistory} history requests from {symbol.Feed.FirstWanted:yyyy-MM-dd}, the data starts {symbol.Feed.FirstTime:yyyy-MM-dd}");
            if (symbol.Feed.CutTickHistory > 0) parts.Add($"{symbol.Name}: {symbol.Feed.CutTickHistory} tick histories cut");
         }
         if (DepthReads > 0) parts.Add($"reads of an empty order book {DepthReads}");
         if (VolumeAnalysisUsed) parts.Add("volume analysis used");
         if (ThreadsNotRun > 0) parts.Add($"threads not run {ThreadsNotRun}");
         if (_exceptions.Count > 0) parts.Add($"exceptions {_exceptions.Values.Sum()}");
         return "[QTHOST][END] " + string.Join(", ", parts);
      }

      /// <summary>End of the run: OnStop; what it orders cannot be filled any more.</summary>
      public void Finish()
      {
         if (Strategy == null) return;
         _ended = true;
         Invoke("Strategy.OnStop", (Action)Strategy.Stop, a => a());
         _events.Clear();
      }

      private bool _ended;

      internal void StrategyStopped()
      {
         if (!_ended && !_restarting) StoppedAt ??= SimClock.UtcNow;
      }

      internal void StrategyLog(StrategyLoggingLevel level, string message) => Output($"[{level}] {message}");

      internal void Output(string text) => _output($"{SimClock.UtcNow.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture)}Z {text}");

      // ------------------------------------------------------------------------------------------------------- events

      /// <summary>Calls every handler; one that throws is counted and does not stop the others.</summary>
      internal void Invoke<T>(string what, T handlers, Action<T> call) where T : Delegate
      {
         if (handlers == null) return;
         if (handlers.HasSingleTarget)
         {
            try { call(handlers); }
            catch (Exception e) { Failed(what, e); }
            return;
         }
         foreach (var handler in handlers.GetInvocationList())
         {
            try { call((T)handler); }
            catch (Exception e) { Failed(what, e); }
         }
      }

      internal void Failed(string where, Exception e)
      {
         if (e is AggregateException { InnerException: not null } many) e = many.InnerException;
         var frame = new StackTrace(e, false).GetFrames().Select(f => f.GetMethod())
            .FirstOrDefault(m => m?.DeclaringType != null && !m.DeclaringType.FullName.StartsWith("System.", StringComparison.Ordinal));
         var key = $"{where}: {e.GetType().Name} in {frame?.DeclaringType?.Name}.{frame?.Name}";
         var count = _exceptions[key] = _exceptions.TryGetValue(key, out var n) ? n + 1 : 1;
         if (count == 1)
            _output($"[SHIM] EXCEPTION {key} at {SimClock.UtcNow.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture)}Z: {e.Message}");
      }

      internal void Post(Action action) => _events.Enqueue(action);

      /// <summary>Delivers what is pending, and what the handlers of it ask for, until nothing is left.</summary>
      internal void Drain()
      {
         var steps = 0;
         while (_events.TryDequeue(out var next))
         {
            if (++steps > 100000)
            {
               _events.Clear();
               Failed("Events", new InvalidOperationException("the strategy's handlers order without end at one price; their pending requests are dropped."));
               return;
            }
            next();
         }
      }

      // -------------------------------------------------------------------------------------------------------- market

      /// <summary>A quote. Every time of the host is UTC ticks, in order.</summary>
      public void OnQuote(Symbol symbol, long ticks, double bid, double bidSize, double ask, double askSize)
      {
         SimClock.Advance(ticks);
         symbol.Bid = bid;
         symbol.BidSize = bidSize;
         symbol.Ask = ask;
         symbol.AskSize = askSize;
         symbol.QuoteDateTime = SimClock.UtcNow;
         symbol.Feed.PriceTicks = ticks;
         if (_ordersNow.Length > 0) FillOnTick(symbol, double.NaN);
         if (symbol.HasQuoteReader)
         {
            symbol.RaiseQuote(new Quote(symbol.Id, bid, bidSize, ask, askSize, SimClock.UtcNow));
            Drain();
         }
         if (symbol.HasUpdateReader)
         {
            symbol.RaiseUpdated();
            Drain();
         }
      }

      /// <summary>A trade.</summary>
      public void OnTrade(Symbol symbol, long ticks, double price, double size)
      {
         SimClock.Advance(ticks);
         var feed = symbol.Feed;
         feed.PriceTicks = ticks;
         if (PathTicks)
         {
            var before = feed.LastPrice;
            var jump = double.IsNaN(before) || ticks % TimeSpan.TicksPerMinute == 0 || ticks - feed.LastTicks > TimeSpan.TicksPerMinute;
            if (_ordersNow.Length > 0) FillOnPath(symbol, jump ? price : before, price, jump);
            Quote(symbol, price, size);
         }
         else if (_ordersNow.Length > 0)
         {
            symbol.Last = price;
            FillOnTick(symbol, price);
         }

         var newDay = feed.Take(ticks, price, size, out var aggressor, out var direction);
         if (newDay && _ordersNow.Length > 0) ExpireOrders(symbol);
         if (newDay && StartDaily && symbol == Symbols[0] && Strategy != null && _positions.Count == 0) StartAgain();

         if (PathTicks && symbol.HasQuoteReader)
         {
            symbol.RaiseQuote(new Quote(symbol.Id, price, size, price, size, SimClock.UtcNow));
            Drain();
         }
         if (symbol.HasLastReader)
         {
            symbol.RaiseLast(new Last(symbol.Id, price, size, SimClock.UtcNow) { AggressorFlag = aggressor, TickDirection = direction, TradeId = feed.TradesSeen.ToString(CultureInfo.InvariantCulture) });
            Drain();
         }
         feed.Publish();
         Drain();
         if (symbol.HasUpdateReader)
         {
            symbol.RaiseUpdated();
            Drain();
         }
         foreach (var position in _positionsNow)
            if (position.Symbol == symbol && position.HasReader)
            {
               position.RaiseUpdated();
               Drain();
            }
      }

      private static void Quote(Symbol symbol, double price, double size)
      {
         symbol.Bid = symbol.Ask = price;
         symbol.BidSize = symbol.AskSize = size;
         symbol.QuoteDateTime = SimClock.UtcNow;
      }

      // -------------------------------------------------------------------------------------------------------- orders

      private const long PriceAge = 90 * TimeSpan.TicksPerSecond;
      private static readonly TradingOperationResult NoOrder = TradingOperationResult.CreateError(0, "The order is not working.");

      internal TradingOperationResult Place(PlaceOrderRequestParameters request)
      {
         var problem = Check(request, out var type);
         if (problem != null)
         {
            Note("refused: " + problem);
            Output("[QTSHIM] order refused: " + problem);
            return TradingOperationResult.CreateError(request?.RequestId ?? 0, problem);
         }
         var symbol = request.Symbol;
         var force = request.TimeInForce;
         if (force == TimeInForce.Default)
         {
            force = DefaultTimeInForce;
            if (type.Behavior != OrderTypeBehavior.Market) Note("resting orders without a time in force (taken as " + force + ")");
         }
         var order = new Order((++_orderId).ToString(CultureInfo.InvariantCulture), symbol, request.Account, request.Side, type)
         {
            TotalQuantity = QtMath.Round8(request.Quantity), Price = Level(symbol, request.Price), TriggerPrice = Level(symbol, request.TriggerPrice),
            TrailOffset = request.TrailOffset, TimeInForce = force, ExpirationTime = QtTime.ToUtc(request.ExpirationTime),
            PositionId = request.PositionId, GroupId = request.GroupId, Comment = request.Comment, LastUpdateTime = SimClock.UtcNow,
            StopLossItems = request.StopLossItems.Where(i => i != null && i.Active).ToArray(),
            TakeProfitItems = request.TakeProfitItems.Where(i => i != null && i.Active).ToArray(),
            ReduceOnly = !string.IsNullOrEmpty(request.PositionId) || request.AdditionalParameters.GetItemByName(OrderType.REDUCE_ONLY)?.Value is true,
         };
         if (type.Behavior == OrderTypeBehavior.TrailingStop)
         {
            order.Trailing = true;
            order.TrailDistance = Distance(symbol, request.TrailOffset);
         }
         _placed.Add(order);
         Post(() => Accept(order));
         return TradingOperationResult.CreateSuccess(request.RequestId, order.Id);
      }

      private string Check(PlaceOrderRequestParameters request, out OrderType type)
      {
         type = null;
         if (request == null) return "no request";
         if (request.Symbol == null) return "no symbol";
         if (request.Account == null) return "no account";
         type = OrderTypes.FirstOrDefault(t => t.Id == request.OrderTypeId);
         if (type == null) return $"order type '{request.OrderTypeId}' is unknown";
         var quantity = request.Quantity;
         var spec = request.Symbol.Spec;
         if (double.IsNaN(quantity) || quantity <= 0) return "quantity " + quantity.ToString(CultureInfo.InvariantCulture);
         if (quantity < spec.MinLot - 1e-9) return "quantity below the smallest lot";
         if (Math.Abs(QtMath.RoundToStep(quantity, spec.LotStep) - quantity) > 1e-7) return "quantity off the lot step";
         var limit = type.Behavior is OrderTypeBehavior.Limit or OrderTypeBehavior.StopLimit;
         var stop = type.Behavior is OrderTypeBehavior.Stop or OrderTypeBehavior.StopLimit;
         if (limit && !(request.Price > 0)) return "no limit price";
         if (stop && !(request.TriggerPrice > 0)) return "no trigger price";
         if (type.Behavior == OrderTypeBehavior.TrailingStop && !(request.TrailOffset > 0)) return "no trail offset";
         return null;
      }

      private double Level(Symbol symbol, double price)
      {
         if (double.IsNaN(price)) return price;
         var rounded = symbol.RoundPriceToTickSize(price);
         if (Math.Abs(rounded - price) > symbol.TickSize * 1e-3) Note("order prices rounded to the tick");
         return rounded;
      }

      private double Distance(Symbol symbol, double offset) => OffsetInTicks ? offset * symbol.TickSize : offset;

      private void Accept(Order order)
      {
         _placed.Remove(order);
         if (order.Status == OrderStatus.Cancelled) return;
         order.Status = OrderStatus.Opened;
         _orders.Add(order);
         _ordersNow = _orders.ToArray();
         History(order, OrderStatus.Opened);
         Core.RaiseOrderAdded(order);
         Work(order);
         if (order.Status == OrderStatus.Opened && order.TimeInForce is TimeInForce.IOC or TimeInForce.FOK && order.RemainingQuantity > 0)
            Remove(order);
      }

      private void History(Order order, OrderStatus status)
      {
         var history = new OrderHistory(order, status);
         OrdersHistory.Add(history);
         Core.RaiseOrdersHistoryAdded(history);
      }

      private static double Bid(Symbol s) => QtMath.Or(s.Bid, s.Last);
      private static double Ask(Symbol s) => QtMath.Or(s.Ask, s.Last);
      private static double MarketPrice(Order order) => order.Side == Side.Buy ? Ask(order.Symbol) : Bid(order.Symbol);

      /// <summary>An order that is new or was changed, at the present price: a market order fills, a stop already passed
      /// becomes a market order, a limit the market is through fills at the market.</summary>
      private void Work(Order order)
      {
         if (order.Status != OrderStatus.Opened) return;
         // [MARKET-CLOSED] no price for a while (a timer that fires in the daily pause or at the weekend): the order
         // waits for the next one
         if (SimClock.Ticks - order.Symbol.Feed.PriceTicks > PriceAge)
         {
            Note("orders placed without a present price (they wait for the next one)");
            return;
         }
         var market = MarketPrice(order);
         if (double.IsNaN(market)) return;
         var buy = order.Side == Side.Buy;
         switch (Kind(order))
         {
            case OrderTypeBehavior.Market:
               Fill(order, market);
               break;
            case OrderTypeBehavior.TrailingStop:
               if (double.IsNaN(order.TriggerPrice))
                  order.TriggerPrice = order.Symbol.RoundPriceToTickSize(buy ? market + order.TrailDistance : market - order.TrailDistance);
               break;
            case OrderTypeBehavior.Stop:
               if (buy ? market >= order.TriggerPrice : market <= order.TriggerPrice)
               {
                  Note("stops already passed when placed (filled at the market)");
                  Reached(order, market);
               }
               break;
            case OrderTypeBehavior.Limit:
               if (buy ? market <= order.Price : market >= order.Price) Fill(order, market);
               break;
         }
      }

      /// <summary>What the order works as now: a triggered stop limit is a limit, a stop loss that trails a stop.</summary>
      private static OrderTypeBehavior Kind(Order order) => order.OrderType.Behavior switch
      {
         OrderTypeBehavior.StopLimit => order.Triggered ? OrderTypeBehavior.Limit : OrderTypeBehavior.Stop,
         OrderTypeBehavior.TrailingStop => double.IsNaN(order.TriggerPrice) ? OrderTypeBehavior.TrailingStop : OrderTypeBehavior.Stop,
         var behavior => behavior,
      };

      private void Reached(Order order, double price)
      {
         if (order.OrderType.Behavior == OrderTypeBehavior.StopLimit)
         {
            order.Triggered = true;
            Work(order);
         }
         else
            Fill(order, price);
      }

      /// <summary>[PRICE-PATH] the price moves from one tick to the next through every level between.</summary>
      private void FillOnPath(Symbol symbol, double from, double to, bool jump)
      {
         var at = from;
         for (var guard = 0; guard < 10000; guard++)
         {
            Order next = null;
            double level = 0, nearest = double.PositiveInfinity;
            foreach (var order in _ordersNow)
            {
               if (order.Symbol != symbol || order.Status != OrderStatus.Opened) continue;
               var reached = Crossed(order, at, to, jump);
               if (double.IsNaN(reached) || Math.Abs(reached - at) >= nearest) continue;
               nearest = Math.Abs(reached - at);
               next = order;
               level = reached;
            }
            if (next == null) break;
            Quote(symbol, level, symbol.LastSize);
            symbol.Last = level;
            if (Kind(next) == OrderTypeBehavior.Stop) Reached(next, level);
            else Fill(next, level);
            Drain();
            at = level;
         }
         Quote(symbol, to, symbol.LastSize);
         symbol.Last = to;
         Trail(symbol, to);
         Drain();
      }

      private static double Crossed(Order order, double at, double to, bool jump)
      {
         var buy = order.Side == Side.Buy;
         switch (Kind(order))
         {
            case OrderTypeBehavior.Stop:
            {
               var trigger = order.TriggerPrice;
               if (buy ? at >= trigger : at <= trigger) return at;
               if (buy ? to >= trigger : to <= trigger) return jump ? to : trigger;
               return double.NaN;
            }
            case OrderTypeBehavior.Limit:
            {
               var limit = order.Price;
               if (buy ? at <= limit : at >= limit) return at;
               if (buy ? to <= limit : to >= limit) return jump ? to : limit;
               return double.NaN;
            }
            case OrderTypeBehavior.Market:
               return at;
            default:
               return double.NaN;
         }
      }

      /// <summary>Recorded quotes and trades: `trade` is NaN on a quote.</summary>
      private void FillOnTick(Symbol symbol, double trade)
      {
         foreach (var order in _ordersNow)
         {
            if (order.Symbol != symbol || order.Status != OrderStatus.Opened) continue;
            var buy = order.Side == Side.Buy;
            var market = MarketPrice(order);
            if (double.IsNaN(market)) continue;
            switch (Kind(order))
            {
               case OrderTypeBehavior.Market:
                  Fill(order, market);
                  break;
               case OrderTypeBehavior.TrailingStop:
                  Work(order);
                  break;
               case OrderTypeBehavior.Stop:
                  // trades trigger; an instrument without trades (forex) triggers on the side the order fills on
                  var reference = double.IsNaN(trade) ? (double.IsNaN(symbol.Last) ? market : double.NaN) : trade;
                  if (buy ? reference >= order.TriggerPrice : reference <= order.TriggerPrice) Reached(order, market);
                  break;
               case OrderTypeBehavior.Limit:
                  if (buy ? market <= order.Price || trade < order.Price : market >= order.Price || trade > order.Price) Fill(order, order.Price);
                  break;
            }
            Drain();
         }
         Trail(symbol, double.IsNaN(trade) ? (Bid(symbol) + Ask(symbol)) / 2 : trade);
      }

      private void Trail(Symbol symbol, double price)
      {
         foreach (var order in _ordersNow)
         {
            if (!order.Trailing || order.Symbol != symbol || order.Status != OrderStatus.Opened || double.IsNaN(order.TriggerPrice)) continue;
            var trigger = symbol.RoundPriceToTickSize(order.Side == Side.Buy ? price + order.TrailDistance : price - order.TrailDistance);
            if (order.Side == Side.Buy ? trigger >= order.TriggerPrice : trigger <= order.TriggerPrice) continue;
            order.TriggerPrice = order.Price = trigger;
            order.LastUpdateTime = SimClock.UtcNow;
            Post(order.RaiseUpdated);
         }
      }

      /// <summary>A new trading day: orders for the day end (a position's stop loss and take profit stay).</summary>
      private void ExpireOrders(Symbol symbol)
      {
         foreach (var order in _ordersNow)
         {
            if (order.Symbol != symbol || order.Protective || order.Status != OrderStatus.Opened) continue;
            if (order.TimeInForce == TimeInForce.Day)
            {
               Note("day orders ended with their trading day");
               Remove(order);
            }
            else if (order.TimeInForce is TimeInForce.GTD or TimeInForce.GTT && order.ExpirationTime != default && order.ExpirationTime <= SimClock.UtcNow)
               Remove(order);
         }
         Drain();
      }

      internal TradingOperationResult Cancel(string orderId)
      {
         var order = FindOrder(orderId);
         if (order == null) return NoOrder;
         Post(() => Remove(order));
         return TradingOperationResult.CreateSuccess(0, order.Id);
      }

      internal void Link(IEnumerable<IOrder> orders)
      {
         var group = "OCO" + (++_linkId).ToString(CultureInfo.InvariantCulture);
         foreach (var order in orders)
            if (FindOrder(order?.Id) is { } own) own.GroupId = group;
      }

      private Order FindOrder(string id) => id == null ? null : _orders.FirstOrDefault(o => o.Id == id) ?? _placed.FirstOrDefault(o => o.Id == id);

      private void Remove(Order order)
      {
         if (order.Status is OrderStatus.Cancelled or OrderStatus.Filled) return;
         order.Status = OrderStatus.Cancelled;
         order.LastUpdateTime = SimClock.UtcNow;
         if (!_orders.Remove(order)) return;
         _ordersNow = _orders.ToArray();
         History(order, OrderStatus.Cancelled);
         Core.RaiseOrderRemoved(order);
      }

      internal TradingOperationResult Modify(ModifyOrderRequestParameters request)
      {
         var order = FindOrder(request?.OrderId);
         if (order == null) return NoOrder;
         var symbol = order.Symbol;
         double quantity = request.Quantity, trigger = Level(symbol, request.TriggerPrice), price = Level(symbol, request.Price), trail = request.TrailOffset;
         var force = request.TimeInForce;
         Post(() =>
         {
            if (order.Status is OrderStatus.Cancelled or OrderStatus.Filled) return;
            if (quantity > 0) order.TotalQuantity = Math.Max(QtMath.Round8(quantity), order.FilledQuantity);
            if (force != TimeInForce.Default) order.TimeInForce = force;
            if (order.OrderType.Behavior == OrderTypeBehavior.Stop)
            {
               // the level of a stop order is its trigger; a request that moves only Price means it too
               var level = trigger > 0 && trigger != order.TriggerPrice ? trigger : price > 0 ? price : order.TriggerPrice;
               order.TriggerPrice = order.Price = level;
            }
            else
            {
               if (price > 0) order.Price = price;
               if (trigger > 0) order.TriggerPrice = trigger;
            }
            if (trail > 0 && order.Trailing)
            {
               order.TrailOffset = trail;
               order.TrailDistance = Distance(symbol, trail);
            }
            order.LastUpdateTime = SimClock.UtcNow;
            order.RaiseUpdated();
            Work(order);
         });
         return TradingOperationResult.CreateSuccess(request.RequestId, order.Id);
      }

      /// <summary>The closing order carries the comment of its position: strategies that count their trades by their own
      /// comment find it on both sides (assumed; the platform's documents do not say what it writes there).</summary>
      internal TradingOperationResult Close(Position position, double quantity)
      {
         if (position == null || !_positions.Contains(position)) return TradingOperationResult.CreateError(0, "The position is not open.");
         return Place(new PlaceOrderRequestParameters
         {
            Symbol = position.Symbol, Account = position.Account, Side = position.Side == Side.Buy ? Side.Sell : Side.Buy, OrderTypeId = OrderType.Market,
            Quantity = quantity > 0 ? Math.Min(quantity, position.Quantity) : position.Quantity, PositionId = position.Id,
            Comment = string.IsNullOrEmpty(position.Comment) ? "close" : position.Comment,
         });
      }

      // --------------------------------------------------------------------------------------------------------- fills

      private void Fill(Order order, double price)
      {
         var symbol = order.Symbol;
         var position = _positions.FirstOrDefault(p => p.Symbol == symbol && p.Account == order.Account);
         var closes = position != null && position.Side != order.Side;
         var quantity = order.RemainingQuantity;
         if (order.ReduceOnly || order.Protective)
         {
            if (!closes)
            {
               Remove(order);
               return;
            }
            quantity = Math.Min(quantity, position.Quantity);
         }
         var closing = closes ? Math.Min(quantity, position.Quantity) : 0;
         var opening = QtMath.Round8(quantity - closing);

         order.FilledQuantity = QtMath.Round8(order.FilledQuantity + quantity);
         order.TotalQuantity = order.FilledQuantity;
         order.AverageFillPrice = price;
         order.Status = OrderStatus.Filled;
         order.LastUpdateTime = SimClock.UtcNow;
         _orders.Remove(order);
         _ordersNow = _orders.ToArray();

         PnLItem result = null;
         ClosedPosition closed = null;
         Position removed = null, reduced = null, added = null, raised = null;
         if (closing > 0)
         {
            result = new PnLItem { Value = position.GrossValue(price, closing), AssetID = symbol.QuotingCurrency.Id };
            order.Account.Balance += result.Value;
            closed = new ClosedPosition(position, closing, price);
            _closed.Add(closed);
            var left = QtMath.Round8(position.Quantity - closing);
            if (left > 0)
            {
               position.Quantity = left;
               reduced = position;
            }
            else
            {
               position.Freeze(price);      // keeps its quantity: a PositionRemoved handler reads the result from it
               _positions.Remove(position);
               removed = position;
            }
         }
         if (opening > 0)
         {
            var same = _positions.FirstOrDefault(p => p.Symbol == symbol && p.Account == order.Account);
            if (same != null)
            {
               same.OpenPrice = (same.OpenPrice * same.Quantity + price * opening) / (same.Quantity + opening);
               same.Quantity = QtMath.Round8(same.Quantity + opening);
               raised = same;
            }
            else
            {
               added = new Position("P" + (++_positionId).ToString(CultureInfo.InvariantCulture), symbol, order.Account, order.Side)
               {
                  Quantity = opening, OpenPrice = price, OpenTime = SimClock.UtcNow, Comment = order.Comment,
               };
               _positions.Add(added);
            }
         }
         _positionsNow = _positions.ToArray();
         var now = added ?? raised ?? removed ?? reduced;
         order.PositionId ??= now.Id;
         _router.Route(symbol, order.Side == Side.Buy ? quantity : -quantity, price, Tag(order));

         var trade = new Trade("T" + (++_tradeId).ToString(CultureInfo.InvariantCulture), order, quantity, price, result,
            closing > 0 ? PositionImpactType.Close : PositionImpactType.Open, now.Id);
         Trades.Add(trade);
         History(order, OrderStatus.Filled);
         Core.RaiseOrderRemoved(order);
         Core.RaiseTradeAdded(trade);
         if (removed != null) Core.RaisePositionRemoved(removed);
         if (closed != null) Core.RaiseClosedPositionAdded(closed);
         reduced?.RaiseUpdated();
         if (added != null) Core.RaisePositionAdded(added);
         raised?.RaiseUpdated();
         if (result != null) order.Account.RaiseUpdated();

         if (order.Partner != null) Remove(order.Partner);
         if (!string.IsNullOrEmpty(order.GroupId))
            foreach (var other in _ordersNow.Where(o => o != order && o.GroupId == order.GroupId).ToList())
               Remove(other);
         if (removed != null)
            foreach (var other in _ordersNow.Where(o => o.PositionId == removed.Id || (o.ReduceOnly && o.Symbol == symbol && string.IsNullOrEmpty(o.PositionId))).ToList())
               Remove(other);
         else if (reduced != null)
            Trim(reduced);
         if (opening > 0 && (order.StopLossItems.Length > 0 || order.TakeProfitItems.Length > 0))
            Protect(order, added ?? raised, opening, price);
      }

      private static string Tag(Order order) =>
         (order.Protective ? (order.OrderType.Behavior == OrderTypeBehavior.Limit ? "take profit" : "stop loss")
            : string.IsNullOrWhiteSpace(order.Comment) ? order.OrderTypeId : order.Comment.Length > 60 ? order.Comment.Substring(0, 60) : order.Comment)
         + " #" + order.Id;

      /// <summary>[SL-TP] The stop losses and take profits of a filled entry as orders of its position; with as many of one
      /// kind as of the other they are pairs, and one side's fill cancels its partner.</summary>
      private void Protect(Order entry, Position position, double quantity, double price)
      {
         var stops = entry.StopLossItems.Select(i => Protection(entry, position, i, quantity, price)).ToList();
         var targets = entry.TakeProfitItems.Select(i => Protection(entry, position, i, quantity, price)).ToList();
         if (stops.Count == targets.Count)
            for (var i = 0; i < stops.Count; i++)
            {
               if (stops[i] == null || targets[i] == null) continue;
               stops[i].Partner = targets[i];
               targets[i].Partner = stops[i];
            }
         foreach (var order in stops.Concat(targets))
         {
            if (order == null || !_positions.Contains(position) || order.Status == OrderStatus.Cancelled) continue;
            Accept(order);
         }
      }

      private Order Protection(Order entry, Position position, SlTpHolder item, double quantity, double price)
      {
         var stop = item.Type == SlTpHolderType.StopLoss;
         var symbol = entry.Symbol;
         var below = (position.Side == Side.Buy) == stop;
         var offset = item.PriceMeasurement == PriceMeasurement.Offset;
         var distance = offset ? Distance(symbol, item.Price) : Math.Abs(price - item.Price);
         var level = offset ? (below ? price - distance : price + distance) : item.Price;
         if (double.IsNaN(level) || level <= 0 || (offset && distance <= 0))
         {
            Note(stop ? "stop losses without a usable price (not placed)" : "take profits without a usable price (not placed)");
            return null;
         }
         var size = item.Quantity > 0 ? item.Quantity : item.QuantityPercentage > 0 ? item.QuantityPercentage / 100 * quantity : quantity;
         size = Math.Min(QtMath.RoundToStep(size, symbol.LotStep), quantity);
         if (size <= 0) return null;
         level = Level(symbol, level);
         var type = OrderTypes.First(t => t.Behavior == (stop ? OrderTypeBehavior.Stop : OrderTypeBehavior.Limit));
         return new Order((++_orderId).ToString(CultureInfo.InvariantCulture), symbol, entry.Account, position.Side == Side.Buy ? Side.Sell : Side.Buy, type)
         {
            TotalQuantity = size, Price = level, TriggerPrice = stop ? level : double.NaN, TimeInForce = TimeInForce.GTC, PositionId = position.Id,
            Comment = entry.Comment, LastUpdateTime = SimClock.UtcNow, Protective = true, Trailing = stop && item.IsTrailing, TrailDistance = distance,
         };
      }

      /// <summary>The position got smaller: its stop losses and its take profits together are not larger than it.</summary>
      private void Trim(Position position)
      {
         foreach (var behavior in new[] { OrderTypeBehavior.Stop, OrderTypeBehavior.Limit })
         {
            var orders = _ordersNow.Where(o => o.Protective && o.PositionId == position.Id && o.OrderType.Behavior == behavior).ToList();
            var over = QtMath.Round8(orders.Sum(o => o.RemainingQuantity) - position.Quantity);
            for (var i = orders.Count - 1; i >= 0 && over > 0; i--)
            {
               var cut = Math.Min(over, orders[i].RemainingQuantity);
               over = QtMath.Round8(over - cut);
               if (cut >= orders[i].RemainingQuantity)
                  Remove(orders[i]);
               else
               {
                  orders[i].TotalQuantity = QtMath.Round8(orders[i].TotalQuantity - cut);
                  orders[i].RaiseUpdated();
               }
            }
         }
      }
   }
}
