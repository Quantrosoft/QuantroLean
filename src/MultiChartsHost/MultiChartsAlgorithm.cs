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
using PowerLanguage;
using QuantConnect;
using QuantConnect.Algorithm;
using QuantConnect.Data;
using QuantConnect.Data.Market;
using QuantConnect.Orders;
using QuantConnect.Orders.Fees;
using QuantConnect.Orders.Fills;
using QuantConnect.Securities;
using QuantroLean.MultiChartsShim;

namespace QuantroLean.MultiChartsHost
{
   /// <summary>Lean algorithm that runs one MultiCharts .NET strategy (a SignalObject compiled into the same assembly
   /// as the PowerLanguage shim and this host) on Lean's tick data. The shim's engine builds the bars from the ticks,
   /// calculates the strategy and decides every fill; each fill reaches Lean as a market order that Lean books at the
   /// engine's price [MIRROR-FILLS] (Lean's own fill of a market order would take the tick after it).
   ///
   /// Parameters (config.json "parameters"):
   ///   strategy        class name of the strategy (SignalObject)
   ///   symbol, security-type (Equity, Forex, Cfd, Future), market, start, end (yyyy-MM-dd), cash
   ///   contract-expiry (yyyy-MM-dd), Future only: one dated contract, traded in its whole session, the night included
   ///   bar-time-zone   the zone of the bars' times (IANA name); default the zone of Lean's market hours
   ///   bars            Minute,N: N-minute bars from the session's open (the last one ends at the session close)
   ///   streams         [STREAMS] the chart's further data series, `2=Minute,5;3=Day,1`: the symbol in other resolutions
   ///   stream-bars-back the maximum bars back of them to start with, `3=20` (default 0 each)
   ///   local-bar-times true/false, default false: the bars' times in this PC's time zone; false = the exchange's
   ///   default-lots    contracts of an order with Contracts.Default (default 1)
   ///   max-entries     entries in the direction of a held position (default 1: no second entry)
   ///   max-bars-back   the maximum bars back to start with (default 0); it rises as the strategy references more
   ///   no-buying-power-check true/false, default true: Lean books every fill whatever the account's money
   ///   p_&lt;Input&gt;   value of an [Input] property of the strategy, set after its constructor
   /// </summary>
   public class MultiChartsAlgorithm : QCAlgorithm, IMcOrderRouter
   {
      private const int MaxOutputLines = 2000;
      private Security _security;
      private McEngine _engine;
      private int _barMinutes;
      private readonly List<(int Number, int Minutes)> _streams = new List<(int, int)>();   // minutes 0 = the whole session
      private bool _localTimes;
      private NodaTime.DateTimeZone _barZone;
      private (DateTime Open, DateTime Close) _session;
      private DateTime _formingEndUtc = DateTime.MinValue;
      private long _trades;
      private int _outputLines;
      private DateTime _lastTickUtc;
      private readonly Queue<(decimal Quantity, decimal Price, string Tag)> _mirror = new Queue<(decimal, decimal, string)>();

      public override void Initialize()
      {
         var parameters = GetParameters();
         string Required(string key)
         {
            if (!parameters.TryGetValue(key, out var value) || string.IsNullOrWhiteSpace(value))
               throw new ArgumentException($"[MCHOST] parameter '{key}' is missing.");
            return value.Trim();
         }
         string Optional(string key, string defaultValue) =>
            parameters.TryGetValue(key, out var value) && !string.IsNullOrWhiteSpace(value) ? value.Trim() : defaultValue;
         bool Flag(string key, bool defaultValue)
         {
            var value = Optional(key, null);
            if (value == null) return defaultValue;
            if (!bool.TryParse(value, out var flag))
               throw new ArgumentException($"[MCHOST] parameter '{key}' = '{value}' is not true/false.");
            return flag;
         }
         int Int(string key, int defaultValue) => int.Parse(Optional(key, defaultValue.ToString(CultureInfo.InvariantCulture)), CultureInfo.InvariantCulture);
         DateTime Day(string key) => DateTime.ParseExact(Required(key), "yyyy-MM-dd", CultureInfo.InvariantCulture);

         // [US-CULTURE] dates and numbers in a strategy's texts are written as on an English platform ("11/29/2023")
         CultureInfo.DefaultThreadCurrentCulture = CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("en-US");
         SetStartDate(Day("start"));
         SetEndDate(Day("end"));
         SetCash(decimal.Parse(Required("cash"), NumberStyles.Number, CultureInfo.InvariantCulture));
         var securityType = (SecurityType)Enum.Parse(typeof(SecurityType), Required("security-type"), ignoreCase: true);
         if (securityType == SecurityType.Future)
            // [FUTURE] one dated contract in its whole session: the data folder holds a price series under that contract's name
            _security = AddFutureContract(QuantConnect.Symbol.CreateFuture(Required("symbol"), Required("market"), Day("contract-expiry")),
               QuantConnect.Resolution.Tick, fillForward: false, extendedMarketHours: true);
         else if (securityType == SecurityType.Equity || securityType == SecurityType.Forex || securityType == SecurityType.Cfd)
            _security = AddSecurity(securityType, Required("symbol"), QuantConnect.Resolution.Tick, Required("market"), fillForward: false,
               leverage: Security.NullLeverage, extendedMarketHours: false,
               dataNormalizationMode: securityType == SecurityType.Equity ? DataNormalizationMode.Raw : null);
         else
            throw new ArgumentException($"[MCHOST] security-type '{securityType}' is not supported (Equity, Forex, Cfd, Future).");
         if (Flag("no-buying-power-check", true))
         {
            _security.SetBuyingPowerModel(BuyingPowerModel.Null);
            Portfolio.MarginCallModel = MarginCallModel.Null;
         }
         _security.SetFillModel(new MirrorFillModel(this));

         var bars = Required("bars").Split(',');
         if (bars.Length != 2 || !bars[0].Trim().Equals("Minute", StringComparison.OrdinalIgnoreCase)
             || !int.TryParse(bars[1].Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out _barMinutes) || _barMinutes <= 0)
            throw new ArgumentException($"[MCHOST] bars '{Required("bars")}' is not Minute,N.");
         var back = Optional("stream-bars-back", "").Split(';', StringSplitOptions.RemoveEmptyEntries).Select(x => x.Split('='))
            .ToDictionary(x => int.Parse(x[0], CultureInfo.InvariantCulture), x => int.Parse(x[1], CultureInfo.InvariantCulture));
         var streams = new List<McStream>();
         foreach (var item in Optional("streams", "").Split(';', StringSplitOptions.RemoveEmptyEntries))
         {
            var x = item.Split('=', ',');
            if (x.Length != 3 || !Enum.TryParse<EResolution>(x[1].Trim(), true, out var kind) || kind != EResolution.Minute && kind != EResolution.Day
                || !int.TryParse(x[2], NumberStyles.Integer, CultureInfo.InvariantCulture, out var size) || size <= 0 || kind == EResolution.Day && size != 1)
               throw new ArgumentException($"[MCHOST] streams '{item}' is not <number>=Minute,N or <number>=Day,1.");
            var number = int.Parse(x[0], CultureInfo.InvariantCulture);
            _streams.Add((number, kind == EResolution.Day ? 0 : size));
            streams.Add(new McStream(number, kind, size, back.TryGetValue(number, out var b) ? b : 0));
         }
         _localTimes = Flag("local-bar-times", false);
         var exchangeZone = _security.Exchange.TimeZone;
         var barZone = Optional("bar-time-zone", null);
         _barZone = barZone == null ? exchangeZone : NodaTime.DateTimeZoneProviders.Tzdb[barZone];
         DateTime Shown(DateTime exchangeTime) => exchangeTime.ConvertTo(exchangeZone, _barZone);

         var name = Required("strategy");
         var type = GetType().Assembly.GetTypes()
            .Where(t => !t.IsAbstract && typeof(SignalObject).IsAssignableFrom(t) && (t.Name == name || t.FullName == name))
            .ToList();
         if (type.Count != 1)
            throw new ArgumentException($"[MCHOST] strategy '{name}': {type.Count} SignalObject classes of that name in the assembly.");

         var props = _security.SymbolProperties;
         var tick = (double)props.MinimumPriceVariation;
         var scale = tick > 0 ? Math.Round(1 / tick) : 100;
         // the close of the last session that opens on or before the end date: Bars.LastBarOnChart on its last bar
         var lastClose = SessionAt(EndDate.Date.AddDays(1).AddTicks(-1)).Close;
         var market = _security.Symbol.ID.Market;
         // the week's sessions, from a week without a holiday
         var week = Enumerable.Range(0, 5).Select(i => SessionAt(new DateTime(2024, 6, 10, 12, 0, 0).AddDays(i))).Distinct().ToList();
         var settings = new McSettings
         {
            DefaultLots = Int("default-lots", 1),
            InitialCapital = (double)Portfolio.Cash,
            MaxEntriesSameDirection = Int("max-entries", 1),
            MaxBarsBack = Int("max-bars-back", 0),
            SymbolName = securityType == SecurityType.Future ? _security.Symbol.ID.Symbol : _security.Symbol.Value,
            SymbolRoot = securityType == SecurityType.Future ? _security.Symbol.ID.Symbol : "",
            Expiry = securityType == SecurityType.Future ? _security.Symbol.ID.Date : default(DateTime),
            Exchange = securityType == SecurityType.Equity ? "NYSE" : market.ToUpperInvariant(),
            Category = securityType == SecurityType.Future ? ESymbolCategory.Future : securityType == SecurityType.Equity ? ESymbolCategory.Stock
               : securityType == SecurityType.Forex ? ESymbolCategory.Forex : ESymbolCategory.Index,
            TimeZone = _localTimes ? RequestTimeZone.Local : RequestTimeZone.Exchange,
            Sessions = week.Select(s => (Open: Shown(s.Open), Close: Shown(s.Close)))
               .Select(s => new SessionObject(s.Open.DayOfWeek, s.Open.TimeOfDay, s.Close.DayOfWeek, s.Close.TimeOfDay)).ToList(),
            Streams = streams,
            FirstDay = StartDate,
            LastDay = EndDate,
            MinMove = 1,
            PriceScale = scale,
            BigPointValue = (double)props.ContractMultiplier,
            ResolutionType = EResolution.Minute,
            ResolutionSize = _barMinutes,
            LastBarEndUtc = lastClose.ConvertToUtc(_security.Exchange.TimeZone),
            Output = Print,
         };
         var inputs = parameters.Where(kv => kv.Key.StartsWith("p_", StringComparison.Ordinal))
            .ToDictionary(kv => kv.Key.Substring(2), kv => kv.Value);
         _engine = new McEngine(type[0], inputs, settings, this);
         Log(string.Format(CultureInfo.InvariantCulture, "[MCHOST] strategy {0}, bars {1} minute(s), {2} time, inputs {3}",
            type[0].FullName, _barMinutes, _localTimes ? "local" : "exchange", inputs.Count));
      }

      private void Print(string text)
      {
         if (_outputLines >= MaxOutputLines)
            return;
         if (++_outputLines == MaxOutputLines)
            text += " [MCHOST] further output lines are not logged";
         Log("[MC] " + text);
      }

      public override void OnData(Slice slice)
      {
         if (!slice.Ticks.TryGetValue(_security.Symbol, out var ticks))
            return;
         foreach (var tick in ticks)
         {
            if (tick.TickType != TickType.Trade)
               continue;   // the corpus quotes are the trade prices again: the trades are the path
            OnTrade(tick);
         }
      }

      /// <summary>The session of an exchange time. A future's is its whole trading day, the evening before included: Lean's
      /// hours cut it at midnight and at the day session's edges, so pieces that touch are put together.</summary>
      private (DateTime Open, DateTime Close) SessionAt(DateTime local)
      {
         if (local >= _session.Open && local < _session.Close)
            return _session;
         var hours = _security.Exchange.Hours;
         if (_security.Type != SecurityType.Future)
         {
            var open = hours.GetPreviousMarketOpen(local.AddTicks(1), false);
            return _session = (open, hours.GetNextMarketClose(open, false));
         }
         var found = default((DateTime Open, DateTime Close));
         for (var day = local.Date.AddDays(-10); day <= local.Date.AddDays(2); day = day.AddDays(1))
         {
            foreach (var piece in hours.GetMarketHours(day).Segments)
            {
               if (piece.State == MarketHoursState.Closed)
                  continue;
               var from = day + piece.Start;
               if (from != found.Close || found.Close == default(DateTime))
               {
                  if (from > local && found.Close != default(DateTime))
                     return _session = found;
                  found.Open = from;
               }
               found.Close = day + piece.End;
            }
         }
         return _session = found;
      }

      private void OnTrade(Tick tick)
      {
         var tz = _security.Exchange.TimeZone;
         var local = tick.EndTime;                  // exchange time
         var utc = local.ConvertToUtc(tz);
         var (open, close) = SessionAt(local);
         var minutes = (int)Math.Floor((local - open).TotalMinutes);
         DateTime EndOf(int size)
         {
            var last = size == 0 ? close : open.AddMinutes(minutes - minutes % size + size);
            return last > close ? close : last;
         }
         DateTime ShownTime(DateTime at, DateTime atUtc) => _localTimes ? atUtc.ToLocalTime() : _barZone == tz ? at : at.ConvertTo(tz, _barZone);
         foreach (var (number, size) in _streams)      // before data 1: its bar sees every bar of them that ends with it
         {
            var at = EndOf(size);
            var atUtc = at.ConvertToUtc(tz);
            _engine.OnStreamTick(number, (double)tick.Price, (double)tick.Quantity, ShownTime(at, atUtc), atUtc, at >= close);
         }
         var end = EndOf(_barMinutes);
         var endUtc = end.ConvertToUtc(tz);
         if (_formingEndUtc != DateTime.MinValue && endUtc != _formingEndUtc && utc >= _formingEndUtc)
            _engine.CloseFormingBar();
         _engine.OnTick(utc, (double)tick.Price, (double)tick.Quantity, ShownTime(end, endUtc), endUtc, end >= close);
         _formingEndUtc = endUtc;
         _lastTickUtc = utc;
         // the bar's last tick: the corpus ticks put each minute's close at its last millisecond
         if (utc >= endUtc.AddMilliseconds(-1))
         {
            _engine.CloseFormingBar();
            _formingEndUtc = DateTime.MinValue;
         }
      }

      public void Route(int signedQuantity, double price, string tag)
      {
         if (signedQuantity == 0)
            throw new InvalidOperationException($"[MCHOST] fill with quantity 0 ({tag}). No fallback.");
         if (double.IsNaN(price) || double.IsInfinity(price) || price <= 0)
            throw new InvalidOperationException($"[MCHOST] fill at price {price} ({tag}). No fallback.");
         // Lean cuts an order's tag at OrderRequest.MaxTagLength characters; the queue holds the tag the order will carry
         tag = tag?.Truncate(QuantConnect.Orders.OrderRequest.MaxTagLength);
         _mirror.Enqueue((signedQuantity, (decimal)price, tag));
         var ticket = MarketOrder(_security.Symbol, signedQuantity, asynchronous: false, tag: tag);
         if (ticket.Status == OrderStatus.Invalid)
            throw new InvalidOperationException($"[MCHOST] Lean rejected the order {signedQuantity} ({tag}): "
                                                + $"{ticket.SubmitRequest?.Response?.ErrorMessage}. No fallback.");
         _trades++;
      }

      private decimal MirrorPrice(Order order)
      {
         if (_mirror.Count == 0)
            throw new InvalidOperationException($"[MIRROR-FILLS] Lean fills order {order.Id} '{order.Tag}' that the engine did not route. No fallback.");
         var next = _mirror.Dequeue();
         if (next.Quantity != order.Quantity || next.Tag != order.Tag)
            throw new InvalidOperationException($"[MIRROR-FILLS] Lean fills order {order.Id} '{order.Tag}' ({order.Quantity}), "
                                                + $"the engine routed '{next.Tag}' ({next.Quantity}) next. No fallback.");
         return next.Price;
      }

      private sealed class MirrorFillModel : FillModel
      {
         private readonly MultiChartsAlgorithm _host;
         public MirrorFillModel(MultiChartsAlgorithm host) { _host = host; }

         public override OrderEvent MarketFill(Security asset, MarketOrder order)
         {
            var utc = asset.LocalTime.ConvertToUtc(asset.Exchange.TimeZone);
            return new OrderEvent(order, utc, OrderFee.Zero)
            {
               FillPrice = _host.MirrorPrice(order),
               FillQuantity = order.Quantity,
               Status = OrderStatus.Filled,
            };
         }
      }

      public override void OnEndOfAlgorithm()
      {
         _engine.CloseFormingBar();
         Log(string.Format(CultureInfo.InvariantCulture,
            "[MCHOST][END] bars {0}, max bars back {1}, restarts {2}, orders routed {3}, last tick {4:yyyy-MM-dd HH:mm:ss.fff}Z, strategy trades {5}",
            _engine.BarsProcessed, _engine.MaxBarsBack, _engine.Restarts, _trades, _lastTickUtc, _engine.StrategyTrades));
      }
   }
}
