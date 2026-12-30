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
using QuantroLean.ProBuilderShim;
using Order = QuantConnect.Orders.Order;

namespace QuantroLean.ProBuilderHost
{
   /// <summary>Lean algorithm that trades one ProRealTime program (ProBuilder, ProOrder) on one symbol of Lean's minute data. The
   /// shim's engine builds the bars, runs the program and decides every fill; each fill reaches Lean as a market order that
   /// Lean books at the engine's price [MIRROR-FILLS].
   ///
   /// Parameters (config.json "parameters"):
   ///   program          the program's file; number: which of its programs, from 0 (a document may hold several)
   ///   include-dir      folder with the indicators it calls, "&lt;name&gt;.itf" or "&lt;name&gt;.txt"
   ///   start, end       yyyy-MM-dd; cash
   ///   symbol           the market to trade (US500, NAS100, GER40, XAUUSD, EURUSD, BTCUSD, SPY ...)
   ///   bar-minutes      1440 = daily bars (default), 10080 = weekly ones
   ///   time-zone        of the chart, a tz database name (default Europe/Paris): what TIME, HOUR and DATE tell and where
   ///                    intraday bars begin
   ///   session          "09:00-17:30": only these hours of the chart's time zone exist for the program (default: the market's own)
   ///   warmup-days      calendar days of history before the start (default 700)
   ///   point, contract  [CONTRACT] PointSize, and the units one contract stands for (defaults per market; crude oil in cents,
   ///                    as the CFD brokers of ProRealTime quote it: one point is one cent)
   ///   volume-dir       [VOLUME-FEED] folder with &lt;symbol&gt;.csv ("unix seconds of the minute,volume") for the markets whose
   ///                    own data have none, as index and metal CFDs: the volume of the future behind them
   ///   v:NAME           value of a variable the program leaves to its user
   /// </summary>
   public class ProBuilderAlgorithm : QCAlgorithm, IPrtHost
   {
      private static readonly Dictionary<string, (SecurityType Type, string Market, string Symbol)> s_names =
         new Dictionary<string, (SecurityType, string, string)>(StringComparer.OrdinalIgnoreCase)
      {
         ["US500"] = (SecurityType.Cfd, Market.Oanda, "SPX500USD"), ["NAS100"] = (SecurityType.Cfd, Market.Oanda, "NAS100USD"),
         ["US30"] = (SecurityType.Cfd, Market.Oanda, "US30USD"), ["GER40"] = (SecurityType.Cfd, Market.Oanda, "DE30EUR"),
         ["UK100"] = (SecurityType.Cfd, Market.Oanda, "UK100GBP"), ["XAUUSD"] = (SecurityType.Cfd, Market.Oanda, "XAUUSD"),
         ["XAGUSD"] = (SecurityType.Cfd, Market.Oanda, "XAGUSD"), ["XAUEUR"] = (SecurityType.Cfd, Market.Oanda, "XAUEUR"),
         ["XAGEUR"] = (SecurityType.Cfd, Market.Oanda, "XAGEUR"), ["FRA40"] = (SecurityType.Cfd, Market.Oanda, "FR40EUR"),
         ["EUSTX50"] = (SecurityType.Cfd, Market.Oanda, "EU50EUR"), ["SPA35"] = (SecurityType.Cfd, Market.FXCM, "ES35EUR"),
         ["JPN225"] = (SecurityType.Cfd, Market.Oanda, "JP225USD"), ["AUS200"] = (SecurityType.Cfd, Market.Oanda, "AU200AUD"),
         ["US2000"] = (SecurityType.Cfd, Market.Oanda, "US2000USD"), ["HK50"] = (SecurityType.Cfd, Market.Oanda, "HK33HKD"),
         ["SPOTCRUDE"] = (SecurityType.Cfd, Market.Oanda, "WTICOUSD"), ["SPOTBRENT"] = (SecurityType.Cfd, Market.Oanda, "BCOUSD"),
         ["BTCUSD"] = (SecurityType.Crypto, Market.Coinbase, "BTCUSD"), ["ETHUSD"] = (SecurityType.Crypto, Market.Coinbase, "ETHUSD"),
      };

      // what one unit is traded in: finer than Lean's table, so that a size in money keeps its value
      private const decimal Lot = 0.0001m;

      private PrtEngine _engine;
      private Security _security;
      private Dictionary<int, float> _volume;                      // by the minute since 1970
      private DateTimeZone _zone;
      private readonly Queue<(decimal Quantity, decimal Price, string Tag)> _mirror = new Queue<(decimal, decimal, string)>();
      private DateTime _lastMinuteUtc;
      private long _routed, _minutes;

      public override void Initialize()
      {
         var parameters = GetParameters();
         string Optional(string key, string defaultValue) =>
            parameters.TryGetValue(key, out var value) && !string.IsNullOrWhiteSpace(value) ? value.Trim() : defaultValue;
         string Required(string key) => Optional(key, null) ?? throw new ArgumentException($"[PHOST] parameter '{key}' is missing.");
         DateTime Day(string key) => DateTime.ParseExact(Required(key), "yyyy-MM-dd", CultureInfo.InvariantCulture);
         double Value(string key, double value) => double.Parse(Optional(key, value.ToString("R", CultureInfo.InvariantCulture)), CultureInfo.InvariantCulture);

         SetTimeZone(TimeZones.Utc);
         var start = Day("start");
         SetEndDate(Day("end"));
         SetCash(decimal.Parse(Required("cash"), NumberStyles.Number, CultureInfo.InvariantCulture));
         SetStartDate(start.AddDays(-int.Parse(Optional("warmup-days", "700"), CultureInfo.InvariantCulture)));
         Portfolio.MarginCallModel = MarginCallModel.Null;

         var programs = PrtProgram.Find(PrtProgram.ReadText(Required("program")));
         var program = programs[int.Parse(Optional("number", "0"), CultureInfo.InvariantCulture)];
         var symbol = Required("symbol").Replace("/", "").ToUpperInvariant();
         var (type, _, _) = Lookup(symbol);
         var minutes = int.Parse(Optional("bar-minutes", "1440"), CultureInfo.InvariantCulture);
         var zone = Optional("time-zone", "Europe/Paris");
         _zone = DateTimeZoneProviders.Tzdb[zone];
         var session = Optional("session", null);
         if (session == null && type == SecurityType.Equity)
         {
            var shift = start.ConvertTo(TimeZones.NewYork, _zone) - start;
            string Clock(int hour, int minute) => (new DateTime(2000, 1, 2, hour, minute, 0) + shift).ToString("HH:mm", CultureInfo.InvariantCulture);
            session = $"{Clock(9, 30)}-{Clock(16, 0)}";
         }
         // [CONTRACT] one point: 1.0 of an index, of gold and of a coin, 0.01 of silver and a stock, a pip of a currency pair
         var yen = symbol.EndsWith("JPY", StringComparison.Ordinal);
         var (point, contract) = type == SecurityType.Forex ? (yen ? 0.01 : 0.0001, 100000.0) : symbol.StartsWith("XAU", StringComparison.Ordinal) ? (1.0, 100.0)
            : symbol.StartsWith("XAG", StringComparison.Ordinal) ? (0.01, 5000.0) : type == SecurityType.Equity ? (0.01, 1.0) : (1.0, 1.0);
         Subscribe(symbol);
         var config = new PrtConfig
         {
            Interval = minutes * 60, TradeFrom = start, AroundTheClock = session == null, TickSize = (double)_security.SymbolProperties.MinimumPriceVariation,
            PointSize = Value("point", point), ContractUnits = Value("contract", contract), Indicator = name => Indicator(Optional("include-dir", null), name),
            AccountPerQuote = AccountPerQuote,
         };
         if (session != null)
         {
            var hours = session.Split('-').Select(h => TimeSpan.ParseExact(h, "hh\\:mm", CultureInfo.InvariantCulture)).ToArray();
            (config.SessionStart, config.SessionEnd) = (hours[0], hours[1] == TimeSpan.Zero ? TimeSpan.FromDays(1) : hours[1]);
         }
         foreach (var p in parameters)
            if (p.Key.StartsWith("v:", StringComparison.Ordinal)) config.Variables[p.Key.Substring(2)] = double.Parse(p.Value, CultureInfo.InvariantCulture);
         _volume = Volumes(Optional("volume-dir", null), symbol);
         _engine = new PrtEngine(program, config, this);
         Log(string.Format(CultureInfo.InvariantCulture, "[PHOST] symbol {0}; bar {1} minute(s); session {2} {3}; point {4}; contract {5}; data from {6:yyyy-MM-dd}",
            symbol, minutes, session ?? "around the clock", zone, config.PointSize, config.ContractUnits, StartDate));
      }

      private static PrtProgram Indicator(string folder, string name)
      {
         if (folder == null || !Directory.Exists(folder)) return null;
         var path = Directory.EnumerateFiles(folder).FirstOrDefault(f => string.Equals(Path.GetFileNameWithoutExtension(f), name, StringComparison.OrdinalIgnoreCase));
         return path == null ? null : PrtProgram.Parse(PrtProgram.ReadText(path));
      }

      private static (SecurityType Type, string Market, string Symbol) Lookup(string name)
      {
         if (s_names.TryGetValue(name, out var known)) return known;
         if (name.Length == 6 && Currencies.CurrencySymbols.ContainsKey(name.Substring(0, 3)) && Currencies.CurrencySymbols.ContainsKey(name.Substring(3)))
            return (SecurityType.Forex, Market.Oanda, name);
         return (SecurityType.Equity, Market.USA, name);
      }

      private void Subscribe(string name)
      {
         var (type, market, symbol) = Lookup(name);
         var folder = Path.Combine(Globals.DataFolder, type.ToString().ToLowerInvariant(), market, "minute", symbol.ToLowerInvariant());
         if (!Directory.Exists(folder) || !Directory.EnumerateFiles(folder).Any())
            throw new PrtException("data", $"no data for {name}");
         var table = SymbolPropertiesDatabase.FromDataFolder();
         var p = table.GetSymbolProperties(market, symbol, type, AccountCurrency);
         // the engine counts units of the underlying, so one unit of a CFD is worth its price whatever contract the table names
         table.SetEntry(market, symbol, type, new SymbolProperties(p.Description, p.QuoteCurrency, type == SecurityType.Cfd ? 1 : p.ContractMultiplier,
            p.MinimumPriceVariation, Lot, p.MarketTicker));
         _security = AddSecurity(type, symbol, Resolution.Minute, market, fillForward: false, leverage: Security.NullLeverage,
            extendedMarketHours: false, dataNormalizationMode: type == SecurityType.Equity ? DataNormalizationMode.Raw : (DataNormalizationMode?)null);
         _security.SetBuyingPowerModel(BuyingPowerModel.Null);
         _security.SetFillModel(new MirrorFillModel(this));
         _security.SetFeeModel(new ConstantFeeModel(0));
         // the last minute before the weekend ends when the market is closed: the engine decides when it trades, Lean books
         _security.Exchange = new SecurityExchange(SecurityExchangeHours.AlwaysOpen(_security.Exchange.TimeZone));
      }

      private static Dictionary<int, float> Volumes(string folder, string name)
      {
         var path = folder == null ? null : Path.Combine(folder, name + ".csv");
         if (path == null || !File.Exists(path)) return null;
         var r = new Dictionary<int, float>();
         foreach (var line in File.ReadLines(path))
         {
            var c = line.Split(',');
            r[(int)(long.Parse(c[0], NumberStyles.Integer, CultureInfo.InvariantCulture) / 60)] = float.Parse(c[1], NumberStyles.Float, CultureInfo.InvariantCulture);
         }
         return r;
      }

      private bool Read(Slice slice, out PrtQuote q, out DateTime startUtc)
      {
         var tz = _security.Exchange.TimeZone;
         q = default;
         startUtc = default;
         if (slice.QuoteBars.TryGetValue(_security.Symbol, out var bar) && bar.Ask != null && bar.Bid != null)
         {
            (q.AskO, q.AskH, q.AskL, q.AskC) = ((double)bar.Ask.Open, (double)bar.Ask.High, (double)bar.Ask.Low, (double)bar.Ask.Close);
            (q.BidO, q.BidH, q.BidL, q.BidC) = ((double)bar.Bid.Open, (double)bar.Bid.High, (double)bar.Bid.Low, (double)bar.Bid.Close);
            startUtc = bar.Time.ConvertToUtc(tz);
            if (slice.Bars.TryGetValue(_security.Symbol, out var volume)) q.Volume = (double)volume.Volume;
         }
         else
         {
            if (!slice.Bars.TryGetValue(_security.Symbol, out var trades)) return false;
            (q.AskO, q.AskH, q.AskL, q.AskC) = ((double)trades.Open, (double)trades.High, (double)trades.Low, (double)trades.Close);
            (q.BidO, q.BidH, q.BidL, q.BidC) = (q.AskO, q.AskH, q.AskL, q.AskC);
            q.Volume = (double)trades.Volume;
            startUtc = trades.Time.ConvertToUtc(tz);
         }
         if (_volume != null) q.Volume = _volume.TryGetValue((int)((startUtc - DateTime.UnixEpoch).Ticks / TimeSpan.TicksPerMinute), out var v) ? v : 0;
         return true;
      }

      private double AccountPerQuote()
      {
         var cash = _security.QuoteCurrency;
         if (cash.ConversionRate <= 0) throw new PrtException("data", "no rate of " + cash.Symbol + " for the account");
         return (double)cash.ConversionRate;
      }

      public override void OnData(Slice slice)
      {
         if (!Read(slice, out var q, out var startUtc)) return;
         _minutes++;
         _lastMinuteUtc = startUtc.AddMinutes(1);
         _engine.Minute(startUtc.ConvertFromUtc(_zone), startUtc.ConvertFromUtc(TimeZones.NewYork), q);
      }

      public void Trade(double signedUnits, double price, string tag)
      {
         if (double.IsNaN(price) || double.IsInfinity(price) || price <= 0)
            throw new InvalidOperationException($"[PHOST] fill at price {price} ({tag}). No fallback.");
         var quantity = Math.Round((decimal)signedUnits, 4);
         if (quantity == 0) throw new InvalidOperationException($"[PHOST] fill of zero units ({tag}). No fallback.");
         // Lean cuts an order's tag at OrderRequest.MaxTagLength characters; the queue holds the tag the order will carry
         tag = tag?.Truncate(QuantConnect.Orders.OrderRequest.MaxTagLength);
         _mirror.Enqueue((quantity, (decimal)price, tag));
         var ticket = MarketOrder(_security.Symbol, quantity, asynchronous: false, tag: tag);
         if (ticket.Status != OrderStatus.Filled)
            throw new InvalidOperationException($"[PHOST] Lean did not fill the order {quantity} ({tag}), status {ticket.Status}: "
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
         private readonly ProBuilderAlgorithm _host;
         public MirrorFillModel(ProBuilderAlgorithm host) { _host = host; }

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
         _engine.Finish();
         if (_engine.VolumeMissing) Log("[PHOST][NOTE] [NO-VOLUME] the program reads the volume, the market's data have none");
         foreach (var note in _engine.Notes) Log("[PHOST][NOTE] " + note);
         Log(string.Format(CultureInfo.InvariantCulture,
            "[PHOST][END] bars {0}, minutes {1}, orders {2}, trades {3}, in one minute {4}, orders routed {5}, last minute {6:yyyy-MM-dd HH:mm}Z",
            _engine.BarsSeen, _minutes, _engine.Orders, _engine.Trades, _engine.BothInMinute, _routed, _lastMinuteUtc));
      }
   }
}
