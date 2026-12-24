/*
MIT License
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
using System.IO;
using System.Linq;
using NodaTime;
using QuantConnect;
using QuantConnect.Algorithm;
using QuantConnect.Data;
using QuantConnect.Data.Market;
using QuantConnect.Orders;
using QuantConnect.Orders.Fees;
using QuantConnect.Orders.Fills;
using QuantConnect.Securities;
using QuantroLean.SierraShim;
using Order = QuantConnect.Orders.Order;
using OrderStatus = QuantConnect.Orders.OrderStatus;

namespace QuantroLean.SierraHost
{
   /// <summary>Lean algorithm that trades one Sierra Chart study (ACSIL) on one symbol of Lean's minute data. The shim's engine
   /// builds the chart, interprets the study and decides every fill; each fill reaches Lean as a market order that Lean books
   /// at the engine's price [MIRROR-FILLS].
   ///
   /// Parameters (config.json "parameters"):
   ///   tree             the syntax tree clang wrote of the study's file; study: the name of the exported function
   ///   start, end       yyyy-MM-dd; cash
   ///   symbol           the market to trade (US500, NAS100, XAUUSD, EURUSD, BTCUSD, SPY ...)
   ///   bar-minutes      of the chart's bars (default 5; 1440 = one bar per trading day)
   ///   time-zone        [CHART-ZONE] of the chart, a tz database name (default America/New_York): every time a study sees or
   ///                    compares with is in it
   ///   session          "18:00-17:00", in the chart's time zone: the chart's session, over midnight if it ends earlier than it
   ///                    begins. Only these hours exist (default: 18:00-17:00 New York, shares 09:30-16:00, crypto the whole day)
   ///   warmup-days      calendar days of history before the start (default 60)
   ///   tick, contract   tick size and what a move of 1.0 is worth for one contract (default: those of the future behind the
   ///                    index, metal or currency; 100 shares)
   ///   quantity         contracts in the platform's trade window (default 1)
   ///   volume-dir       [VOLUME-FEED] folder with &lt;symbol&gt;.csv ("unix seconds of the minute,volume[,at bid,at ask]") for the
   ///                    markets whose own data have none, as index and metal CFDs: the volume of the future behind them
   ///   attach           [TRADE-WINDOW] "8/16": target and stop in ticks the user has set up in the trade window, for studies that
   ///                    leave their exits to it (SupportAttachedOrdersForTrading)
   ///   buttons          [BUTTONS] "1+2": the tools of the platform's bar its user switches on before the study trades
   ///   calls            [MINUTE-ENDS] "ends": the study is called with the open and the close of a minute, not on its high and low
   ///                    (default "path": with all four prices)
   ///   i:N              value of the study's input N
   ///   s:N              [OTHER-STUDY] what stands for study N of the chart, "sma:20", "ema:9", "vwap" ...; N.K its subgraph K
   /// </summary>
   public class SierraAlgorithm : QCAlgorithm
   {
      private sealed class Feed
      {
         public string Name;
         public Security Security;
         public Dictionary<int, (float All, float Bid, float Ask)> Volume;   // by the minute since 1970
      }

      private static readonly Dictionary<string, (SecurityType Type, string Market, string Symbol)> s_names =
         new Dictionary<string, (SecurityType, string, string)>(StringComparer.OrdinalIgnoreCase)
      {
         ["US500"] = (SecurityType.Cfd, Market.Oanda, "SPX500USD"), ["NAS100"] = (SecurityType.Cfd, Market.Oanda, "NAS100USD"),
         ["US30"] = (SecurityType.Cfd, Market.Oanda, "US30USD"), ["GER40"] = (SecurityType.Cfd, Market.Oanda, "DE30EUR"),
         ["UK100"] = (SecurityType.Cfd, Market.Oanda, "UK100GBP"), ["XAUUSD"] = (SecurityType.Cfd, Market.Oanda, "XAUUSD"),
         ["XAGUSD"] = (SecurityType.Cfd, Market.Oanda, "XAGUSD"), ["XAUEUR"] = (SecurityType.Cfd, Market.Oanda, "XAUEUR"),
         ["XAGEUR"] = (SecurityType.Cfd, Market.Oanda, "XAGEUR"),
         ["BTCUSD"] = (SecurityType.Crypto, Market.Coinbase, "BTCUSD"), ["ETHUSD"] = (SecurityType.Crypto, Market.Coinbase, "ETHUSD"),
      };

      // tick size and value of a point of the futures the studies are written for
      private static readonly Dictionary<string, (double Tick, double Contract)> s_futures = new Dictionary<string, (double, double)>
      {
         ["US500"] = (0.25, 50), ["NAS100"] = (0.25, 20), ["US30"] = (1, 5), ["GER40"] = (1, 25), ["UK100"] = (0.5, 10), ["XAUUSD"] = (0.1, 100),
         ["XAGUSD"] = (0.005, 5000), ["BTCUSD"] = (5, 5), ["ETHUSD"] = (0.5, 50), ["EURUSD"] = (0.00005, 125000), ["GBPUSD"] = (0.0001, 62500),
      };

      // what one unit is traded in: finer than Lean's table, so that a size in money keeps its value
      private const decimal Lot = 0.0001m;

      private SierraEngine _engine;
      private Feed _feed;
      private DateTimeZone _zone;
      private readonly Queue<(decimal Quantity, decimal Price, string Tag)> _mirror = new Queue<(decimal, decimal, string)>();
      private DateTime _lastMinuteUtc;
      private string _volumeDir;
      private long _routed, _minutes;

      public override void Initialize()
      {
         var parameters = GetParameters();
         string Optional(string key, string defaultValue) =>
            parameters.TryGetValue(key, out var value) && !string.IsNullOrWhiteSpace(value) ? value.Trim() : defaultValue;
         string Required(string key) => Optional(key, null) ?? throw new ArgumentException($"[SHOST] parameter '{key}' is missing.");
         DateTime Day(string key) => DateTime.ParseExact(Required(key), "yyyy-MM-dd", CultureInfo.InvariantCulture);

         SetTimeZone(TimeZones.Utc);
         var start = Day("start");
         SetEndDate(Day("end"));
         SetCash(decimal.Parse(Required("cash"), NumberStyles.Number, CultureInfo.InvariantCulture));
         SetStartDate(start.AddDays(-int.Parse(Optional("warmup-days", "60"), CultureInfo.InvariantCulture)));
         Portfolio.MarginCallModel = MarginCallModel.Null;

         var symbol = Required("symbol").Replace("/", "").ToUpperInvariant();
         var (type, _, _) = Lookup(symbol);
         var (tick, contract) = s_futures.TryGetValue(symbol, out var known) ? known : type == SecurityType.Equity ? (0.01, 100)
            : symbol.EndsWith("JPY", StringComparison.Ordinal) ? (0.005, 100000) : (0.00005, 100000);
         double Value(string key, double value) => double.Parse(Optional(key, value.ToString("R", CultureInfo.InvariantCulture)), CultureInfo.InvariantCulture);
         var minutes = int.Parse(Optional("bar-minutes", "5"), CultureInfo.InvariantCulture);
         var zone = Optional("time-zone", "America/New_York");
         _zone = DateTimeZoneProviders.Tzdb[zone];
         var session = Optional("session", null);
         if (session == null)
         {
            var shift = start.ConvertTo(TimeZones.NewYork, _zone) - start;
            string Clock(int hour, int minute) => (new DateTime(2000, 1, 2, hour, minute, 0) + shift).ToString("HH:mm", CultureInfo.InvariantCulture);
            session = type == SecurityType.Equity ? $"{Clock(9, 30)}-{Clock(16, 0)}" : type == SecurityType.Crypto ? "00:00-00:00" : $"{Clock(18, 0)}-{Clock(17, 0)}";
         }
         var hours = session.Split('-').Select(h => TimeSpan.ParseExact(h, "hh\\:mm", CultureInfo.InvariantCulture)).ToArray();
         var config = new SierraConfig
         {
            Symbol = symbol, Zone = zone, Minutes = minutes, TradeFrom = start, SessionStart = hours[0], SessionEnd = hours[1],
            TickSize = Value("tick", tick), Contract = Value("contract", contract), OrderQuantity = Value("quantity", 1),
         };
         foreach (var p in parameters)
         {
            if (p.Key.StartsWith("i:", StringComparison.Ordinal)) config.Inputs[int.Parse(p.Key.AsSpan(2), CultureInfo.InvariantCulture)] = p.Value;
            if (!p.Key.StartsWith("s:", StringComparison.Ordinal)) continue;
            var id = p.Key.Substring(2).Split('.');
            config.Studies[int.Parse(id[0], CultureInfo.InvariantCulture) * 100 + (id.Length > 1 ? int.Parse(id[1], CultureInfo.InvariantCulture) + 1 : 0)] = p.Value;
         }

         if (Optional("attach", null) is { } attach)
         {
            var ticks = attach.Split('/').Select(v => double.Parse(v, CultureInfo.InvariantCulture)).ToArray();
            (config.WindowTarget, config.WindowStop) = (ticks[0], ticks[1]);
         }
         var calls = Optional("calls", "path");
         if (calls != "path" && calls != "ends") throw new ArgumentException($"[SHOST] calls '{calls}': path or ends");
         config.MinuteEnds = calls == "ends";
         foreach (var button in Optional("buttons", "").Split('+', StringSplitOptions.RemoveEmptyEntries)) config.Buttons.Add(int.Parse(button, CultureInfo.InvariantCulture));
         _volumeDir = Optional("volume-dir", null);
         Subscribe(symbol);
         var unit = new Unit(Required("tree"));
         var study = Required("study");
         var entry = unit.Studies.FirstOrDefault(s => Unit.Str(unit.Functions[s], "name") == study) ?? throw new ArgumentException($"[SHOST] no study {study}");
         _engine = new SierraEngine(unit, entry, config, Trade);
         Log(string.Format(CultureInfo.InvariantCulture, "[SHOST] study {0}; symbol {1}; bar {2} minute(s); session {3} {7}; tick {4}; contract {5}; data from {6:yyyy-MM-dd}",
            study, symbol, minutes, session, config.TickSize, config.Contract, StartDate, zone));
      }

      private static (SecurityType Type, string Market, string Symbol) Lookup(string name)
      {
         var plain = name.Replace("/", "").Trim().ToUpperInvariant();
         if (s_names.TryGetValue(plain, out var known)) return known;
         if (plain.Length == 6 && Currencies.CurrencySymbols.ContainsKey(plain.Substring(0, 3)) && Currencies.CurrencySymbols.ContainsKey(plain.Substring(3)))
            return (SecurityType.Forex, Market.Oanda, plain);
         return (SecurityType.Equity, Market.USA, plain);
      }

      private void Subscribe(string name)
      {
         var (type, market, symbol) = Lookup(name);
         var folder = Path.Combine(Globals.DataFolder, type.ToString().ToLowerInvariant(), market, "minute", symbol.ToLowerInvariant());
         if (!Directory.Exists(folder) || !Directory.EnumerateFiles(folder).Any())
            throw new SierraException("data", $"no data for {name}");
         var table = SymbolPropertiesDatabase.FromDataFolder();
         var p = table.GetSymbolProperties(market, symbol, type, AccountCurrency);
         table.SetEntry(market, symbol, type, new SymbolProperties(p.Description, p.QuoteCurrency, p.ContractMultiplier, p.MinimumPriceVariation,
            Lot, p.MarketTicker));
         var security = AddSecurity(type, symbol, Resolution.Minute, market, fillForward: false, leverage: Security.NullLeverage,
            extendedMarketHours: false, dataNormalizationMode: type == SecurityType.Equity ? DataNormalizationMode.Raw : (DataNormalizationMode?)null);
         security.SetBuyingPowerModel(BuyingPowerModel.Null);
         security.SetFillModel(new MirrorFillModel(this));
         security.SetFeeModel(new ConstantFeeModel(0));
         // the last minute before the weekend ends when the market is closed: the engine decides when it trades, Lean books
         security.Exchange = new SecurityExchange(SecurityExchangeHours.AlwaysOpen(security.Exchange.TimeZone));
         _feed = new Feed { Name = name, Security = security, Volume = Volumes(name) };
      }

      private Dictionary<int, (float, float, float)> Volumes(string name)
      {
         var path = _volumeDir == null ? null : Path.Combine(_volumeDir, name.Replace("/", "").ToUpperInvariant() + ".csv");
         if (path == null || !File.Exists(path)) return null;
         var r = new Dictionary<int, (float, float, float)>();
         foreach (var line in File.ReadLines(path))
         {
            var c = line.Split(',');
            float Number(int i) => i < c.Length ? float.Parse(c[i], NumberStyles.Float, CultureInfo.InvariantCulture) : 0;
            r[(int)(long.Parse(c[0], NumberStyles.Integer, CultureInfo.InvariantCulture) / 60)] = (Number(1), Number(2), Number(3));
         }
         return r;
      }

      private static bool Quote(Slice slice, Feed feed, out SierraQuote q, out DateTime startUtc, out DateTime endUtc)
      {
         if (!Read(slice, feed, out q, out startUtc, out endUtc)) return false;
         if (feed.Volume != null)
         {
            feed.Volume.TryGetValue((int)((startUtc - DateTime.UnixEpoch).Ticks / TimeSpan.TicksPerMinute), out var v);
            (q.Volume, q.BidVolume, q.AskVolume) = v;
         }
         return true;
      }

      private static bool Read(Slice slice, Feed feed, out SierraQuote q, out DateTime startUtc, out DateTime endUtc)
      {
         var tz = feed.Security.Exchange.TimeZone;
         q = default;
         startUtc = endUtc = default;
         if (slice.QuoteBars.TryGetValue(feed.Security.Symbol, out var bar) && bar.Ask != null && bar.Bid != null)
         {
            (q.AskO, q.AskH, q.AskL, q.AskC) = ((double)bar.Ask.Open, (double)bar.Ask.High, (double)bar.Ask.Low, (double)bar.Ask.Close);
            (q.BidO, q.BidH, q.BidL, q.BidC) = ((double)bar.Bid.Open, (double)bar.Bid.High, (double)bar.Bid.Low, (double)bar.Bid.Close);
            startUtc = bar.Time.ConvertToUtc(tz);
            endUtc = bar.EndTime.ConvertToUtc(tz);
            if (slice.Bars.TryGetValue(feed.Security.Symbol, out var volume)) q.Volume = (double)volume.Volume;
            return true;
         }
         if (!slice.Bars.TryGetValue(feed.Security.Symbol, out var trades)) return false;
         (q.AskO, q.AskH, q.AskL, q.AskC) = ((double)trades.Open, (double)trades.High, (double)trades.Low, (double)trades.Close);
         (q.BidO, q.BidH, q.BidL, q.BidC) = (q.AskO, q.AskH, q.AskL, q.AskC);
         q.Volume = (double)trades.Volume;
         startUtc = trades.Time.ConvertToUtc(tz);
         endUtc = trades.EndTime.ConvertToUtc(tz);
         return true;
      }

      public override void OnData(Slice slice)
      {
         if (!Quote(slice, _feed, out var q, out var startUtc, out var endUtc)) return;
         _minutes++;
         _lastMinuteUtc = endUtc;
         _engine.Minute(startUtc.ConvertFromUtc(_zone), endUtc.ConvertFromUtc(_zone), q);
      }

      private void Trade(double signedUnits, double price, string tag)
      {
         var security = _feed.Security;
         if (double.IsNaN(price) || double.IsInfinity(price) || price <= 0)
            throw new InvalidOperationException($"[SHOST] fill at price {price} ({tag}). No fallback.");
         var quantity = Math.Round((decimal)signedUnits, 4);
         if (quantity == 0) throw new InvalidOperationException($"[SHOST] fill of zero units ({tag}). No fallback.");
         // Lean cuts an order's tag at OrderRequest.MaxTagLength characters; the queue holds the tag the order will carry
         tag = tag?.Truncate(QuantConnect.Orders.OrderRequest.MaxTagLength);
         _mirror.Enqueue((quantity, (decimal)price, tag));
         var ticket = MarketOrder(security.Symbol, quantity, asynchronous: false, tag: tag);
         if (ticket.Status != OrderStatus.Filled)
            throw new InvalidOperationException($"[SHOST] Lean did not fill the order {quantity} ({tag}), status {ticket.Status}: "
                                                + $"{ticket.SubmitRequest?.Response?.ErrorMessage}. No fallback.");
         _routed++;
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
         private readonly SierraAlgorithm _host;
         public MirrorFillModel(SierraAlgorithm host) { _host = host; }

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
         if (_engine == null) return;
         if (_feed.Volume == null) Log("[SHOST][NOTE] [NO-VOLUME] the market's data have no volume");
         foreach (var note in _engine.Notes) Log("[SHOST][NOTE] " + note);
         foreach (var (why, n) in _engine.Refused) Log($"[SHOST][REFUSED] {n} {why}");
         foreach (var line in _engine.Said) Log("[SHOST][LOG] " + line.Replace("\r", " ").Replace("\n", " "));
         Log(string.Format(CultureInfo.InvariantCulture,
            "[SHOST][END] bars {0}, calls {1}, minutes {2}, orders {3}, fills {4}, trades {5}, orders routed {6}, last minute {7:yyyy-MM-dd HH:mm}Z",
            _engine.BarsSeen, _engine.Calls, _minutes, _engine.OrdersAccepted, _engine.Fills, _engine.Trades, _routed, _lastMinuteUtc));
      }
   }
}
