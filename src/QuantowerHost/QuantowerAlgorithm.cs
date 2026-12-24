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
using QuantConnect;
using QuantConnect.Algorithm;
using QuantConnect.Data;
using QuantConnect.Data.Market;
using QuantConnect.Orders;
using QuantConnect.Orders.Fees;
using QuantConnect.Orders.Fills;
using QuantConnect.Securities;
using QuantroLean.NinjaHost;
using QuantroLean.QuantowerShim;
using QtSymbol = TradingPlatform.BusinessLayer.Symbol;
using QtStrategy = TradingPlatform.BusinessLayer.Strategy;
using QtSymbolType = TradingPlatform.BusinessLayer.SymbolType;

namespace QuantroLean.QuantowerHost
{
   /// <summary>Lean algorithm that runs one Quantower strategy (a class derived from
   /// TradingPlatform.BusinessLayer.Strategy, compiled into the same assembly as the shim and this host) on Lean's tick
   /// data. The shim's engine decides every fill; each reaches Lean as a market order that Lean books at the engine's
   /// price [MIRROR-FILLS].
   ///
   /// Parameters (config.json "parameters"):
   ///   strategy        class name of the strategy
   ///   symbol, security-type (Future, Equity, Forex, Cfd), market, contract-expiry (futures, yyyy-MM-dd)
   ///   more-symbols    further instruments: symbol,security-type,market[,contract-expiry];...
   ///   symbol-inputs   which Symbol input gets which instrument: member=symbol;... (nothing after the = is no symbol). Every other one gets `symbol`
   ///   start, end (yyyy-MM-dd), cash
   ///   history-days    days at the start whose data is only stored: GetHistory finds them, the strategy starts after
   ///                   them (default 20)
   ///   period          a Period (MIN5, 5m) for the strategy's Period inputs; default: what the strategy sets
   ///   bar-path-ticks  true/false, default false: the ticks are the paths of 1-minute bars [PRICE-PATH]
   ///   platform-time-zone the zone the author's platform is set to (Windows or IANA id)
   ///   offset-in-ticks true/false, default true: a stop loss / take profit given as an offset counts ticks [OFFSET-TICKS]
   ///   default-time-in-force Day/GTC, default Day: what an order request without a time in force is [NO-TIF]
   ///   restart-daily   true/false, default false: the strategy starts again at each new trading day it begins without a
   ///                   position, for authors who start theirs every day [DAILY-START]
   ///   extended-market-hours true/false, default false
   ///   no-buying-power-check true/false, default true: Lean books every fill whatever the account's money
   ///   p_&lt;Input&gt;   value of an input, by the member's name or the name the platform shows
   /// </summary>
   public class QuantowerAlgorithm : QCAlgorithm, IQtOrderRouter
   {
      private const int MaxOutputLines = 3000;

      private sealed class Instrument
      {
         public Security Security;
         public QtSymbol Symbol;
         public double UnitsPerLot;
      }

      private readonly List<Instrument> _instruments = new List<Instrument>();
      private readonly Queue<(QuantConnect.Symbol Symbol, decimal Quantity, decimal Price, string Tag)> _mirror =
         new Queue<(QuantConnect.Symbol, decimal, decimal, string)>();
      private QtEngine _engine;
      private Type _type;
      private Dictionary<string, string> _inputs;
      private Dictionary<string, string> _symbolInputs;
      private string _period;
      private DateTime _strategyStart;
      private bool _started;
      private bool _pathTicks;
      private int _outputLines;
      private long _routed;

      public override void Initialize()
      {
         var parameters = GetParameters();
         string Optional(string key, string defaultValue) =>
            parameters.TryGetValue(key, out var value) && !string.IsNullOrWhiteSpace(value) ? value.Trim() : defaultValue;
         string Required(string key) => Optional(key, null) ?? throw new ArgumentException($"[QTHOST] parameter '{key}' is missing.");
         bool Flag(string key, bool defaultValue)
         {
            var value = Optional(key, null);
            if (value == null) return defaultValue;
            return bool.TryParse(value, out var flag) ? flag : throw new ArgumentException($"[QTHOST] parameter '{key}' = '{value}' is not true/false.");
         }
         DateTime Day(string text) => DateTime.ParseExact(text, "yyyy-MM-dd", CultureInfo.InvariantCulture);

         var zone = Optional("platform-time-zone", null);
         if (zone != null) PlatformClock.Use(zone);   // before anything reads the local zone

         SetStartDate(Day(Required("start")));
         SetEndDate(Day(Required("end")));
         SetCash(decimal.Parse(Required("cash"), NumberStyles.Number, CultureInfo.InvariantCulture));
         _strategyStart = StartDate.AddDays(int.Parse(Optional("history-days", "20"), CultureInfo.InvariantCulture));
         _pathTicks = Flag("bar-path-ticks", false);
         _period = Optional("period", null);

         var extended = Flag("extended-market-hours", false);
         var unchecked_ = Flag("no-buying-power-check", true);
         var specs = new List<QtSymbolSpec>();
         specs.Add(Add(Required("symbol"), Required("security-type"), Required("market"), Optional("contract-expiry", null), extended, unchecked_));
         foreach (var more in Optional("more-symbols", "").Split(';', StringSplitOptions.RemoveEmptyEntries))
         {
            var part = more.Split(',').Select(p => p.Trim()).ToArray();
            if (part.Length < 3) throw new ArgumentException($"[QTHOST] more-symbols '{more}' is not symbol,security-type,market[,contract-expiry].");
            specs.Add(Add(part[0], part[1], part[2], part.Length > 3 ? part[3] : null, extended, unchecked_));
         }
         if (unchecked_) Portfolio.MarginCallModel = MarginCallModel.Null;

         var name = Required("strategy");
         var types = GetType().Assembly.GetTypes()
            .Where(t => !t.IsAbstract && typeof(QtStrategy).IsAssignableFrom(t) && (t.Name == name || t.FullName == name)).ToList();
         if (types.Count != 1)
            throw new ArgumentException($"[QTHOST] strategy '{name}': {types.Count} Strategy classes of that name in the assembly.");
         _type = types[0];
         _inputs = parameters.Where(kv => kv.Key.StartsWith("p_", StringComparison.Ordinal)).ToDictionary(kv => kv.Key.Substring(2), kv => kv.Value);
         _symbolInputs = Optional("symbol-inputs", "").Split(';', StringSplitOptions.RemoveEmptyEntries).Select(p => p.Split('='))
            .ToDictionary(p => p[0].Trim(), p => p[1].Trim());

         _engine = new QtEngine(this, Print, specs, AccountCurrency, (double)Portfolio.Cash)
         {
            PathTicks = _pathTicks,
            OffsetInTicks = Flag("offset-in-ticks", true),
            DefaultTimeInForce = Optional("default-time-in-force", "Day") switch
            {
               "Day" => TradingPlatform.BusinessLayer.TimeInForce.Day, "GTC" => TradingPlatform.BusinessLayer.TimeInForce.GTC,
               var other => throw new ArgumentException($"[QTHOST] parameter 'default-time-in-force' = '{other}' is not Day/GTC."),
            },
            StartDaily = Flag("restart-daily", false),
         };
         for (var i = 0; i < _instruments.Count; i++)
            _instruments[i].Symbol = _engine.Symbols[i];
         Log(string.Format(CultureInfo.InvariantCulture, "[QTHOST] strategy {0} from {1:yyyy-MM-dd}, symbols {2}, period {3}, zone {4}, inputs {5}",
            _type.FullName, _strategyStart, string.Join(" ", specs.Select(s => s.Name)), _period ?? "its own", TimeZoneInfo.Local.Id, _inputs.Count));
      }

      private QtSymbolSpec Add(string symbol, string type, string market, string expiry, bool extended, bool noMargin)
      {
         var securityType = (SecurityType)Enum.Parse(typeof(SecurityType), type, ignoreCase: true);
         Security security;
         var expiryDate = default(DateTime);
         if (securityType == SecurityType.Future)
         {
            // one dated contract, as in the NinjaScript host: 'contract-expiry' is its expiry date
            expiryDate = DateTime.ParseExact(expiry ?? throw new ArgumentException($"[QTHOST] contract-expiry of {symbol} is missing."), "yyyy-MM-dd", CultureInfo.InvariantCulture);
            var contract = QuantConnect.Symbol.CreateFuture(symbol, market, expiryDate);
            security = AddFutureContract(contract, QuantConnect.Resolution.Tick, fillForward: false, extendedMarketHours: extended);
         }
         else if (securityType == SecurityType.Equity || securityType == SecurityType.Forex || securityType == SecurityType.Cfd)
            security = AddSecurity(securityType, symbol, QuantConnect.Resolution.Tick, market, fillForward: false, leverage: Security.NullLeverage,
               extendedMarketHours: extended, dataNormalizationMode: securityType == SecurityType.Equity ? DataNormalizationMode.Raw : null);
         else
            throw new ArgumentException($"[QTHOST] security-type '{securityType}' is not supported (Future, Equity, Forex, Cfd).");
         if (noMargin) security.SetBuyingPowerModel(BuyingPowerModel.Null);
         security.SetFillModel(new MirrorFillModel(this));

         var properties = security.SymbolProperties;
         var tick = (double)properties.MinimumPriceVariation;
         var forex = securityType == SecurityType.Forex;
         var perLot = forex ? 100000.0 : 1.0;   // a forex lot of the platform; Lean counts units
         _instruments.Add(new Instrument { Security = security, UnitsPerLot = perLot });
         var root = symbol.ToUpperInvariant();
         var newYork = TimeZoneInfo.FindSystemTimeZoneById("America/New_York");
         return new QtSymbolSpec
         {
            Root = root,
            Name = securityType == SecurityType.Future ? root + "FGHJKMNQUVXZ"[expiryDate.Month - 1] + (expiryDate.Year % 100).ToString("00", CultureInfo.InvariantCulture) : root,
            Description = properties.Description,
            Exchange = market.ToUpperInvariant(),
            Type = securityType switch
            {
               SecurityType.Future => QtSymbolType.Futures, SecurityType.Forex => QtSymbolType.Forex, SecurityType.Equity => QtSymbolType.Equities, _ => QtSymbolType.CFD,
            },
            TickSize = tick,
            TickCost = tick * (double)properties.ContractMultiplier * perLot,
            LotSize = perLot,
            LotStep = forex ? 0.01 : 1,
            MinLot = forex ? 0.01 : 1,
            Expiry = expiryDate,
            DayZone = newYork,
            DayStart = securityType == SecurityType.Future ? TimeSpan.FromHours(18) : securityType == SecurityType.Equity ? TimeSpan.Zero : TimeSpan.FromHours(17),
         };
      }

      private void Print(string text)
      {
         if (_outputLines >= MaxOutputLines) return;
         if (++_outputLines == MaxOutputLines) text += " [QTHOST] further output lines are not logged";
         Log("[QT] " + text);
      }

      public override void OnData(Slice slice)
      {
         // quotes and trades are separate recordings: inside one time step their order is unknown, the quotes go first;
         // of several instruments the first one (the strategy's own) goes last and finds the others up to date
         if (!_pathTicks)
            for (var i = _instruments.Count - 1; i >= 0; i--)
               if (slice.Ticks.TryGetValue(_instruments[i].Security.Symbol, out var quotes))
                  foreach (var tick in quotes)
                     if (tick.TickType == TickType.Quote)
                     {
                        var utc = Utc(_instruments[i], tick);
                        Begin(utc);
                        _engine.OnQuote(_instruments[i].Symbol, utc.Ticks, (double)tick.BidPrice, (double)tick.BidSize, (double)tick.AskPrice, (double)tick.AskSize);
                     }
         for (var i = _instruments.Count - 1; i >= 0; i--)
            if (slice.Ticks.TryGetValue(_instruments[i].Security.Symbol, out var trades))
               foreach (var tick in trades)
                  if (tick.TickType == TickType.Trade)
                  {
                     var utc = Utc(_instruments[i], tick);
                     Begin(utc);
                     _engine.OnTrade(_instruments[i].Symbol, utc.Ticks, (double)tick.Price, (double)tick.Quantity);
                  }
      }

      private static DateTime Utc(Instrument instrument, Tick tick) => tick.EndTime.ConvertToUtc(instrument.Security.Exchange.TimeZone);

      /// <summary>Starts the strategy once the history days are over and every instrument has a price.</summary>
      private void Begin(DateTime utc)
      {
         if (_started || utc < _strategyStart || _instruments.Any(i => double.IsNaN(i.Symbol.Last))) return;
         _started = true;
         _engine.StartClock(utc.Ticks);
         _engine.Start(_type, _inputs, _symbolInputs, _period);
      }

      public void Route(QtSymbol symbol, double signedQuantity, double price, string tag)
      {
         var instrument = _instruments.First(i => i.Symbol == symbol);
         var quantity = (decimal)Math.Round(signedQuantity * instrument.UnitsPerLot, 6);
         if (quantity == 0) throw new InvalidOperationException($"[QTHOST] fill with quantity 0 ({tag}). No fallback.");
         if (double.IsNaN(price) || double.IsInfinity(price)) throw new InvalidOperationException($"[QTHOST] fill at price {price} ({tag}). No fallback.");
         var leanSymbol = instrument.Security.Symbol;
         // Lean cuts an order's tag at OrderRequest.MaxTagLength characters; the queue holds the tag the order will carry
         tag = tag?.Truncate(QuantConnect.Orders.OrderRequest.MaxTagLength);
         _mirror.Enqueue((leanSymbol, quantity, (decimal)price, tag));
         var ticket = MarketOrder(leanSymbol, quantity, asynchronous: false, tag: tag);
         if (ticket.Status == QuantConnect.Orders.OrderStatus.Invalid)
            throw new InvalidOperationException($"[QTHOST] Lean rejected the order {quantity} ({tag}): {ticket.SubmitRequest?.Response?.ErrorMessage}. No fallback.");
         _routed++;
      }

      private decimal MirrorPrice(Order order)
      {
         if (_mirror.Count == 0)
            throw new InvalidOperationException($"[MIRROR-FILLS] Lean fills order {order.Id} '{order.Tag}' that the engine did not route. No fallback.");
         var next = _mirror.Dequeue();
         if (next.Quantity != order.Quantity || next.Tag != order.Tag || next.Symbol != order.Symbol)
            throw new InvalidOperationException($"[MIRROR-FILLS] Lean fills order {order.Id} '{order.Tag}' ({order.Quantity}), "
                                                + $"the engine routed '{next.Tag}' ({next.Quantity}) next. No fallback.");
         return next.Price;
      }

      private sealed class MirrorFillModel : FillModel
      {
         private readonly QuantowerAlgorithm _host;
         public MirrorFillModel(QuantowerAlgorithm host) { _host = host; }

         public override OrderEvent MarketFill(Security asset, MarketOrder order)
         {
            var utc = asset.LocalTime.ConvertToUtc(asset.Exchange.TimeZone);
            return new OrderEvent(order, utc, OrderFee.Zero)
            {
               FillPrice = _host.MirrorPrice(order),
               FillQuantity = order.Quantity,
               Status = QuantConnect.Orders.OrderStatus.Filled,
            };
         }
      }

      public override void OnEndOfAlgorithm()
      {
         _engine.Finish();
         var main = _instruments[0].Symbol;
         Log(_engine.EndLine(_started, _routed));
         foreach (var pair in _engine.Exceptions)
            Log($"[SHIM] EXCEPTIONS {pair.Value} x {pair.Key}");
         foreach (var pair in _engine.Counts)
            Log($"[QTHOST][COUNT] {pair.Value} x {pair.Key}");
      }
   }
}
