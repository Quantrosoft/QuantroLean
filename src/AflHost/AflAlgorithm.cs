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
using QuantConnect;
using QuantConnect.Algorithm;
using QuantConnect.Data;
using QuantConnect.Data.Market;
using QuantConnect.Orders;
using QuantConnect.Orders.Fees;
using QuantConnect.Orders.Fills;
using QuantConnect.Securities;
using QuantroLean.AflShim;

namespace QuantroLean.AflHost
{
   /// <summary>Lean algorithm that trades one AmiBroker formula (AFL) on one symbol of Lean's minute data. The shim's
   /// engine builds the bars, runs the formula and decides every fill; each fill reaches Lean as a market order that Lean
   /// books at the engine's price [MIRROR-FILLS].
   ///
   /// Parameters (config.json "parameters"):
   ///   formula          the formula file; include-dirs: folders of files it includes, separated by ';'
   ///   start, end       yyyy-MM-dd; cash
   ///   symbol           the market to trade (US500, NAS100, XAUUSD, EURUSD, BTCUSD, SPY ...)
   ///   bar-minutes      1440 = daily bars (default)
   ///   session          "09:30-16:00": only these hours of New York exist for the formula (default: the market's own)
   ///   warmup-days      calendar days of history before the start (default 700)
   ///   foreign          "NAME=FEED;NAME=FEED": the feeds that stand for the symbols the formula reads
   ///   volume-dir       [VOLUME-FEED] folder with &lt;symbol&gt;.csv ("unix seconds of the minute,volume") for the markets whose
   ///                    own data have none, as index and metal CFDs: the volume of the future behind them
   ///   max-bars         bars a formula sees at most (default 4000)
   ///   p:NAME           value of the formula's parameter NAME (Param, Optimize ...)
   /// </summary>
   public class AflAlgorithm : QCAlgorithm, IAflHost
   {
      private sealed class Feed
      {
         public string Name;
         public Security Security;
         public Dictionary<int, float> Volume;                      // by the minute since 1970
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

      // what one unit is traded in: finer than Lean's table, so that a size in money keeps its value
      private const decimal Lot = 0.0001m;

      private AflEngine _engine;
      private readonly List<Feed> _feeds = new List<Feed>();
      private readonly Queue<(decimal Quantity, decimal Price, string Tag)> _mirror = new Queue<(decimal, decimal, string)>();
      private readonly Dictionary<string, AflQuote> _others = new Dictionary<string, AflQuote>(StringComparer.OrdinalIgnoreCase);
      private DateTime _lastMinuteUtc;
      private string _volumeDir;
      private Func<DateTime, DateTime?> _closes;
      private long _routed, _minutes;

      public override void Initialize()
      {
         var parameters = GetParameters();
         string Optional(string key, string defaultValue) =>
            parameters.TryGetValue(key, out var value) && !string.IsNullOrWhiteSpace(value) ? value.Trim() : defaultValue;
         string Required(string key) => Optional(key, null) ?? throw new ArgumentException($"[AHOST] parameter '{key}' is missing.");
         DateTime Day(string key) => DateTime.ParseExact(Required(key), "yyyy-MM-dd", CultureInfo.InvariantCulture);

         SetTimeZone(TimeZones.Utc);
         var start = Day("start");
         SetEndDate(Day("end"));
         SetCash(decimal.Parse(Required("cash"), NumberStyles.Number, CultureInfo.InvariantCulture));
         SetStartDate(start.AddDays(-int.Parse(Optional("warmup-days", "700"), CultureInfo.InvariantCulture)));
         Portfolio.MarginCallModel = MarginCallModel.Null;

         var folders = Optional("include-dirs", "").Split(';', StringSplitOptions.RemoveEmptyEntries);
         var program = AflProgram.Parse(AflProgram.ReadText(Required("formula")), name => Include(folders, name));
         var symbol = Required("symbol");
         var (type, _, _) = Lookup(symbol);
         var minutes = int.Parse(Optional("bar-minutes", "1440"), CultureInfo.InvariantCulture);
         var config = new AflConfig
         {
            Symbol = symbol, Interval = minutes * 60, TradeFrom = start, AroundTheClock = type != SecurityType.Equity,
            MaxBars = int.Parse(Optional("max-bars", "4000"), CultureInfo.InvariantCulture),
         };
         var session = Optional("session", type == SecurityType.Equity ? "09:30-16:00" : null);
         if (session != null)
         {
            var parts = session.Split('-');
            config.SessionStart = TimeSpan.ParseExact(parts[0], "hh\\:mm", CultureInfo.InvariantCulture);
            config.SessionEnd = TimeSpan.ParseExact(parts[1], "hh\\:mm", CultureInfo.InvariantCulture);
            config.AroundTheClock = false;
         }
         foreach (var pair in Optional("foreign", "").Split(';', StringSplitOptions.RemoveEmptyEntries))
         {
            var parts = pair.Split('=');
            config.ForeignNames[parts[0].Trim()] = parts[1].Trim();
         }
         foreach (var p in parameters)
            if (p.Key.StartsWith("p:", StringComparison.Ordinal)) config.Parameters[p.Key.Substring(2)] = p.Value;

         _volumeDir = Optional("volume-dir", null);
         Subscribe(symbol);
         foreach (var name in config.ForeignNames.Values.Distinct(StringComparer.OrdinalIgnoreCase))
            if (!string.Equals(name, symbol, StringComparison.OrdinalIgnoreCase)) Subscribe(name);
         if (type == SecurityType.Equity) config.Closes = day => _closes(day.AddHours(12));
         config.TickSize = (double)_feeds[0].Security.SymbolProperties.MinimumPriceVariation;
         _engine = new AflEngine(program, config, this);
         Log($"[AHOST] symbol {symbol}; bar {minutes} minute(s); session {session ?? "around the clock"}; foreign "
             + (config.ForeignNames.Count == 0 ? "none" : string.Join(", ", config.ForeignNames.Select(f => f.Key + "=" + f.Value)))
             + $"; data from {StartDate:yyyy-MM-dd}");
      }

      private static string Include(string[] folders, string name)
      {
         // the formula names a path of its author's machine: the file's name counts
         var file = name.Replace('\\', '/').Split('/').Last();
         var path = folders.Select(f => Path.Combine(f, file)).FirstOrDefault(File.Exists);
         return path == null ? null : AflProgram.ReadText(path);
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
            throw new AflException("data", $"no data for {name}");
         var table = SymbolPropertiesDatabase.FromDataFolder();
         var p = table.GetSymbolProperties(market, symbol, type, AccountCurrency);
         table.SetEntry(market, symbol, type, new SymbolProperties(p.Description, p.QuoteCurrency, p.ContractMultiplier, p.MinimumPriceVariation,
            Lot, p.MarketTicker));
         var security = AddSecurity(type, symbol, Resolution.Minute, market, fillForward: false, leverage: Security.NullLeverage,
            extendedMarketHours: false, dataNormalizationMode: type == SecurityType.Equity ? DataNormalizationMode.Raw : (DataNormalizationMode?)null);
         security.SetBuyingPowerModel(BuyingPowerModel.Null);
         security.SetFillModel(new MirrorFillModel(this));
         security.SetFeeModel(new ConstantFeeModel(0));
         var hours = security.Exchange.Hours;
         if (_feeds.Count == 0) _closes = noon => hours.IsDateOpen(noon) ? hours.GetNextMarketClose(noon, false) : (DateTime?)null;
         // the last minute before the weekend ends when the market is closed: the engine decides when it trades, Lean books
         security.Exchange = new SecurityExchange(SecurityExchangeHours.AlwaysOpen(security.Exchange.TimeZone));
         _feeds.Add(new Feed { Name = name, Security = security, Volume = Volumes(name) });
      }

      private Dictionary<int, float> Volumes(string name)
      {
         var path = _volumeDir == null ? null : Path.Combine(_volumeDir, name.Replace("/", "").ToUpperInvariant() + ".csv");
         if (path == null || !File.Exists(path)) return null;
         var r = new Dictionary<int, float>();
         foreach (var line in File.ReadLines(path))
         {
            var comma = line.IndexOf(',');
            r[(int)(long.Parse(line.AsSpan(0, comma), NumberStyles.Integer, CultureInfo.InvariantCulture) / 60)] =
               float.Parse(line.AsSpan(comma + 1), NumberStyles.Float, CultureInfo.InvariantCulture);
         }
         return r;
      }

      private static bool Quote(Slice slice, Feed feed, out AflQuote q, out DateTime startUtc, out DateTime endUtc)
      {
         if (!Read(slice, feed, out q, out startUtc, out endUtc)) return false;
         if (feed.Volume != null)
            q.Volume = feed.Volume.TryGetValue((int)((startUtc - DateTime.UnixEpoch).Ticks / TimeSpan.TicksPerMinute), out var v) ? v : 0;
         return true;
      }

      private static bool Read(Slice slice, Feed feed, out AflQuote q, out DateTime startUtc, out DateTime endUtc)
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
         if (!Quote(slice, _feeds[0], out var q, out var startUtc, out var endUtc)) return;
         _others.Clear();
         _others[_feeds[0].Name] = q;
         for (var i = 1; i < _feeds.Count; i++)
            if (Quote(slice, _feeds[i], out var other, out _, out _)) _others[_feeds[i].Name] = other;
         _minutes++;
         _lastMinuteUtc = endUtc;
         _engine.Minute(startUtc.ConvertFromUtc(TimeZones.NewYork), endUtc.ConvertFromUtc(TimeZones.NewYork), q, _others);
      }

      public void Trade(double signedUnits, double price, string tag)
      {
         var security = _feeds[0].Security;
         if (double.IsNaN(price) || double.IsInfinity(price) || price <= 0)
            throw new InvalidOperationException($"[AHOST] fill at price {price} ({tag}). No fallback.");
         var quantity = Math.Round((decimal)signedUnits, 4);
         if (quantity == 0) throw new InvalidOperationException($"[AHOST] fill of zero units ({tag}). No fallback.");
         // Lean cuts an order's tag at OrderRequest.MaxTagLength characters; the queue holds the tag the order will carry
         tag = tag?.Truncate(QuantConnect.Orders.OrderRequest.MaxTagLength);
         _mirror.Enqueue((quantity, (decimal)price, tag));
         var ticket = MarketOrder(security.Symbol, quantity, asynchronous: false, tag: tag);
         if (ticket.Status != OrderStatus.Filled)
            throw new InvalidOperationException($"[AHOST] Lean did not fill the order {quantity} ({tag}), status {ticket.Status}: "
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
         private readonly AflAlgorithm _host;
         public MirrorFillModel(AflAlgorithm host) { _host = host; }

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
         var platform = _engine.Finish();
         if (_engine.VolumeMissing) Log("[AHOST][NOTE] [NO-VOLUME] the formula reads the volume, the market's data have none");
         foreach (var note in _engine.Notes)
            Log("[AHOST][NOTE] " + note);
         if (platform != null)
            Log(string.Format(CultureInfo.InvariantCulture, "[AHOST][PLATFORM] trades {0}, net {1:0.00}", platform.Value.Trades, platform.Value.Net));
         Log(string.Format(CultureInfo.InvariantCulture,
            "[AHOST][END] bars {0}, passes {1}, minutes {2}, trades {3}, look-ahead {4}, best-price {5}, same-bar {6}, late-close {7}, orders routed {8}, last minute {9:yyyy-MM-dd HH:mm}Z",
            _engine.BarsSeen, _engine.Passes, _minutes, _engine.Trades, _engine.LookAhead, _engine.BestPrice, _engine.SameBar, _engine.LateClose,
            _routed, _lastMinuteUtc));
      }
   }
}
