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
using QuantroLean.ZorroShim;

namespace QuantroLean.ZorroHost
{
   /// <summary>Lean algorithm that runs one translated Zorro script (class ZorroStrategy, compiled into the same assembly
   /// as the shim and this host) on Lean's minute data. The shim's engine builds the bars from the minutes, calls the
   /// script and decides every fill; each fill reaches Lean as a market order that Lean books at the engine's price
   /// [MIRROR-FILLS].
   ///
   /// The script says itself which assets it trades and on which bar period: a first pass without data
   /// (ZorroScript.Z_Probe) collects them, then exactly those are subscribed. An asset without data stops the run
   /// ([ZHOST][NO-DATA]) when nothing is left to trade; in a loop over assets the others go on without it and the log
   /// names it. The simulation starts the script's lookback before the start date, as the platform does.
   ///
   /// Parameters (config.json "parameters"):
   ///   start, end (yyyy-MM-dd), cash
   ///   default-asset   the asset of a script that selects none (default EUR/USD)
   ///   min-lookback    the lookback in bars a former run asked for ([ZHOST][LOOKBACK-RERUN])
   /// </summary>
   public class ZorroAlgorithm : QCAlgorithm, IZorroHost
   {
      private sealed class Feed
      {
         public Security Security;
         public AssetData Asset;
      }

      private static readonly Dictionary<string, (SecurityType Type, string Market, string Symbol)> s_names =
         new Dictionary<string, (SecurityType, string, string)>(StringComparer.OrdinalIgnoreCase)
      {
         ["SPX500"] = (SecurityType.Cfd, Market.Oanda, "SPX500USD"), ["US500"] = (SecurityType.Cfd, Market.Oanda, "SPX500USD"),
         ["SPX500USD"] = (SecurityType.Cfd, Market.Oanda, "SPX500USD"), ["NAS100"] = (SecurityType.Cfd, Market.Oanda, "NAS100USD"),
         ["US100"] = (SecurityType.Cfd, Market.Oanda, "NAS100USD"), ["NAS100USD"] = (SecurityType.Cfd, Market.Oanda, "NAS100USD"),
         ["XAUUSD"] = (SecurityType.Cfd, Market.Oanda, "XAUUSD"), ["XAGUSD"] = (SecurityType.Cfd, Market.Oanda, "XAGUSD"),
         ["GOLD"] = (SecurityType.Cfd, Market.Oanda, "XAUUSD"), ["SILVER"] = (SecurityType.Cfd, Market.Oanda, "XAGUSD"),
         ["XAUEUR"] = (SecurityType.Cfd, Market.Oanda, "XAUEUR"), ["XAGEUR"] = (SecurityType.Cfd, Market.Oanda, "XAGEUR"),
         ["US30"] = (SecurityType.Cfd, Market.Oanda, "US30USD"), ["DJI30"] = (SecurityType.Cfd, Market.Oanda, "US30USD"),
         ["GER30"] = (SecurityType.Cfd, Market.Oanda, "DE30EUR"), ["GER40"] = (SecurityType.Cfd, Market.Oanda, "DE30EUR"),
         ["DE30EUR"] = (SecurityType.Cfd, Market.Oanda, "DE30EUR"), ["UK100GBP"] = (SecurityType.Cfd, Market.Oanda, "UK100GBP"), ["US30USD"] = (SecurityType.Cfd, Market.Oanda, "US30USD"),
         // the root of a future stands for the contract for difference on the same index or metal
         ["NQ"] = (SecurityType.Cfd, Market.Oanda, "NAS100USD"), ["MNQ"] = (SecurityType.Cfd, Market.Oanda, "NAS100USD"),
         ["ES"] = (SecurityType.Cfd, Market.Oanda, "SPX500USD"), ["MES"] = (SecurityType.Cfd, Market.Oanda, "SPX500USD"),
         ["YM"] = (SecurityType.Cfd, Market.Oanda, "US30USD"), ["MYM"] = (SecurityType.Cfd, Market.Oanda, "US30USD"),
         ["GC"] = (SecurityType.Cfd, Market.Oanda, "XAUUSD"), ["MGC"] = (SecurityType.Cfd, Market.Oanda, "XAUUSD"),
         ["SI"] = (SecurityType.Cfd, Market.Oanda, "XAGUSD"),
         ["DE30"] = (SecurityType.Cfd, Market.Oanda, "DE30EUR"), ["UK100"] = (SecurityType.Cfd, Market.Oanda, "UK100GBP"),
         ["BTCUSD"] = (SecurityType.Crypto, Market.Coinbase, "BTCUSD"), ["ETHUSD"] = (SecurityType.Crypto, Market.Coinbase, "ETHUSD"),
      };

      private ZorroScript _script;
      private readonly List<Feed> _feeds = new List<Feed>();
      private readonly Dictionary<string, Feed> _byName = new Dictionary<string, Feed>(StringComparer.OrdinalIgnoreCase);
      private readonly Queue<(Symbol Symbol, decimal Quantity, decimal Price, string Tag)> _mirror =
         new Queue<(Symbol, decimal, decimal, string)>();
      private readonly List<(AssetData, MinuteQuote)> _minute = new List<(AssetData, MinuteQuote)>();
      private DateTime _firstTrade, _lastMinuteUtc;
      private long _routed, _minutes;
      private bool _quit;
      private Dictionary<string, string[]> _lists = new Dictionary<string, string[]>();

      public override void Initialize()
      {
         var parameters = GetParameters();
         string Optional(string key, string defaultValue) =>
            parameters.TryGetValue(key, out var value) && !string.IsNullOrWhiteSpace(value) ? value.Trim() : defaultValue;
         string Required(string key) => Optional(key, null) ?? throw new ArgumentException($"[ZHOST] parameter '{key}' is missing.");
         DateTime Day(string key) => DateTime.ParseExact(Required(key), "yyyy-MM-dd", CultureInfo.InvariantCulture);

         SetTimeZone(TimeZones.Utc);
         var start = Day("start");
         SetEndDate(Day("end"));
         SetCash(decimal.Parse(Required("cash"), NumberStyles.Number, CultureInfo.InvariantCulture));
         var minLookBack = int.Parse(Optional("min-lookback", "0"), CultureInfo.InvariantCulture);
         var defaultAsset = Optional("default-asset", "EUR/USD");
         // "NAME=A,B;NAME=A": the asset lists a script's author made
         _lists = Optional("asset-lists", "").Split(';', StringSplitOptions.RemoveEmptyEntries).Select(x => x.Split('='))
            .ToDictionary(x => x[0].Trim().ToUpperInvariant(), x => x[1].Split(','));

         // the first pass: what the script wants
         var probe = Make(defaultAsset, minLookBack);
         probe.Z_Host = new Silent();
         probe.Z_Resolve = name => HasData(name) ? NewAsset(name) : null;
         try { probe.Z_Probe(); }
         catch (ZorroQuitException e) { throw new ZorroScriptException($"[ZHOST][QUIT] in the initial run: {e.Message}"); }
         if (probe.Z_MissingAssets.Count > 0)
            Log("[ZHOST][NO-DATA] " + string.Join(", ", probe.Z_MissingAssets));
         if (probe.Z_AssetNames.Count == 0)
            throw new ZorroScriptException("[ZHOST][NO-DATA] no asset of the script has data: " + string.Join(", ", probe.Z_MissingAssets));

         var barMinutes = probe.Z_BarMinutes;
         // calendar time that holds the lookback: 5 of 7 days trade
         var warm = TimeSpan.FromMinutes((double)probe.Z_LookBackBars * barMinutes * 7 / 5) + TimeSpan.FromDays(4);
         _firstTrade = start;
         SetStartDate(start - TimeSpan.FromDays(Math.Ceiling(warm.TotalDays)));

         Portfolio.MarginCallModel = MarginCallModel.Null;
         foreach (var name in probe.Z_AssetNames)
            Subscribe(name);
         _script = Make(defaultAsset, minLookBack);
         _script.Z_Host = this;
         _script.Z_Resolve = name => _byName.TryGetValue(name, out var feed) ? feed.Asset : null;
         _script.Z_TradeFromUtc = start;
         Log(string.Format(CultureInfo.InvariantCulture, "[ZHOST] assets {0}; bar {1} minute(s), lookback {2} bars, data from {3:yyyy-MM-dd}",
            string.Join(", ", probe.Z_AssetNames), barMinutes, probe.Z_LookBackBars, StartDate));
      }

      private ZorroScript Make(string defaultAsset, int minLookBack)
      {
         var type = typeof(ZorroAlgorithm).Assembly.GetTypes().Single(t => !t.IsAbstract && typeof(ZorroScript).IsAssignableFrom(t));
         var script = (ZorroScript)Activator.CreateInstance(type);
         script.Z_DefaultAsset = defaultAsset;
         script.Z_Panel = NewAsset(defaultAsset);
         script.Z_MinLookBack = minLookBack;
         script.Z_Lists = _lists;
         return script;
      }

      private sealed class Silent : IZorroHost
      {
         public void Route(AssetData asset, double signedUnits, double price, string tag) =>
            throw new InvalidOperationException("[ZHOST] a trade in the initial run. No fallback.");
         public double QuoteRate(AssetData asset) => 1;
         public void Print(string text) { }
      }

      /// <summary>An asset's name as the script writes it (EUR/USD, EURUSD, SPX500, SPY) as Lean's symbol.</summary>
      private static (SecurityType Type, string Market, string Symbol) Lookup(string name)
      {
         var plain = name.Replace("/", "").Replace("_", "").Trim().ToUpperInvariant();
         if (s_names.TryGetValue(plain, out var known)) return known;
         if (plain.Length == 6 && Currencies.CurrencySymbols.ContainsKey(plain.Substring(0, 3)) && Currencies.CurrencySymbols.ContainsKey(plain.Substring(3)))
            return (SecurityType.Forex, Market.Oanda, plain);
         return (SecurityType.Equity, Market.USA, plain);
      }

      private static bool HasData(string name)
      {
         var (type, market, symbol) = Lookup(name);
         var folder = Path.Combine(Globals.DataFolder, type.ToString().ToLowerInvariant(), market, "minute", symbol.ToLowerInvariant());
         return Directory.Exists(folder) && Directory.EnumerateFiles(folder).Any();
      }

      /// <summary>[ASSET-VALUES] contract values as the platform's default asset list holds them: 1000 units a lot and a pip
      /// of 0.0001 (0.01 for quotes in JPY) for currency pairs, one unit a lot for the others.</summary>
      private static AssetData NewAsset(string name)
      {
         var (type, _, symbol) = Lookup(name);
         var asset = new AssetData { Name = name };
         switch (type)
         {
            case SecurityType.Forex:
               asset.Pip = symbol.EndsWith("JPY", StringComparison.Ordinal) ? 0.01 : 0.0001;
               asset.LotAmount = 1000;
               asset.Leverage = 100;
               break;
            case SecurityType.Cfd:
               asset.Pip = symbol.StartsWith("XAU", StringComparison.Ordinal) ? 0.1 : symbol.StartsWith("XAG", StringComparison.Ordinal) ? 0.01 : 1;
               asset.LotAmount = 1;
               asset.Leverage = 50;
               break;
            case SecurityType.Crypto:
               asset.Pip = 1;
               asset.LotAmount = 0.01;
               asset.Leverage = 2;
               break;
            default:
               asset.Pip = 0.01;
               asset.LotAmount = 1;
               asset.Leverage = 2;
               break;
         }
         return asset;
      }

      private void Subscribe(string name)
      {
         var (type, market, symbol) = Lookup(name);
         var security = AddSecurity(type, symbol, Resolution.Minute, market, fillForward: false, leverage: Security.NullLeverage,
            extendedMarketHours: false, dataNormalizationMode: type == SecurityType.Equity ? DataNormalizationMode.Raw : (DataNormalizationMode?)null);
         security.SetBuyingPowerModel(BuyingPowerModel.Null);
         security.SetFillModel(new MirrorFillModel(this));
         security.SetFeeModel(new ConstantFeeModel(0));
         // the last minute before the weekend ends when the market is closed: the engine decides when it trades, Lean books
         security.Exchange = new SecurityExchange(SecurityExchangeHours.AlwaysOpen(security.Exchange.TimeZone));
         if (_feeds.FirstOrDefault(f => f.Security.Symbol == security.Symbol) is Feed twin)
            throw new ZorroScriptException($"[ZHOST] {name} and {twin.Asset.Name} are the same symbol under two names");
         var feed = new Feed { Security = security, Asset = NewAsset(name) };
         feed.Asset.Tag = feed;
         _feeds.Add(feed);
         _byName[name] = feed;
      }

      public override void OnData(Slice slice)
      {
         _minute.Clear();
         DateTime startUtc = default, endUtc = default;
         foreach (var feed in _feeds)
         {
            var tz = feed.Security.Exchange.TimeZone;
            var q = new MinuteQuote();
            if (slice.QuoteBars.TryGetValue(feed.Security.Symbol, out var bar) && bar.Ask != null && bar.Bid != null)
            {
               (q.AskO, q.AskH, q.AskL, q.AskC) = ((double)bar.Ask.Open, (double)bar.Ask.High, (double)bar.Ask.Low, (double)bar.Ask.Close);
               (q.BidO, q.BidH, q.BidL, q.BidC) = ((double)bar.Bid.Open, (double)bar.Bid.High, (double)bar.Bid.Low, (double)bar.Bid.Close);
               startUtc = bar.Time.ConvertToUtc(tz);
               endUtc = bar.EndTime.ConvertToUtc(tz);
               if (slice.Bars.TryGetValue(feed.Security.Symbol, out var volume)) q.Volume = (double)volume.Volume;
            }
            else if (slice.Bars.TryGetValue(feed.Security.Symbol, out var trades))
            {
               (q.AskO, q.AskH, q.AskL, q.AskC) = ((double)trades.Open, (double)trades.High, (double)trades.Low, (double)trades.Close);
               (q.BidO, q.BidH, q.BidL, q.BidC) = (q.AskO, q.AskH, q.AskL, q.AskC);
               q.Volume = (double)trades.Volume;
               startUtc = trades.Time.ConvertToUtc(tz);
               endUtc = trades.EndTime.ConvertToUtc(tz);
            }
            else
               continue;
            _minute.Add((feed.Asset, q));
         }
         if (_minute.Count == 0 || _quit) return;
         _minutes++;
         _lastMinuteUtc = endUtc;
         try { _script.Z_Minute(startUtc, endUtc, _minute); }
         catch (ZorroQuitException e)
         {
            // quit() of the script ends the simulation: the open trades are closed, the last run follows
            _quit = true;
            Log("[ZHOST][QUIT] " + e.Message);
            Quit();
         }
      }

      public double QuoteRate(AssetData asset)
      {
         if (asset.Tag == null) return 1;              // the initial run before the script selected an asset
         var cash = ((Feed)asset.Tag).Security.QuoteCurrency;
         if (cash.ConversionRate <= 0)
            throw new ZorroScriptException($"[ZHOST][NO-RATE] no rate of {cash.Symbol} to {AccountCurrency} for {asset.Name}");
         return (double)cash.ConversionRate;
      }

      public void Print(string text) => Log("[Z] " + text);

      public void Route(AssetData asset, double signedUnits, double price, string tag)
      {
         var security = ((Feed)asset.Tag).Security;
         if (double.IsNaN(price) || double.IsInfinity(price) || price <= 0)
            throw new InvalidOperationException($"[ZHOST] fill at price {price} ({tag}). No fallback.");
         var quantity = Math.Round((decimal)signedUnits, 8);
         var lot = security.SymbolProperties.LotSize;
         if (quantity == 0 || quantity % lot != 0)
            throw new InvalidOperationException($"[ZHOST] fill of {quantity} {asset.Name} ({tag}): Lean's lot is {lot}. No fallback.");
         // Lean cuts an order's tag at OrderRequest.MaxTagLength characters; the queue holds the tag the order will carry
         tag = tag?.Truncate(QuantConnect.Orders.OrderRequest.MaxTagLength);
         _mirror.Enqueue((security.Symbol, quantity, (decimal)price, tag));
         var ticket = MarketOrder(security.Symbol, quantity, asynchronous: false, tag: tag);
         if (ticket.Status != OrderStatus.Filled)
            throw new InvalidOperationException($"[ZHOST] Lean did not fill the order {quantity} {asset.Name} ({tag}), status {ticket.Status}: "
                                                + $"{ticket.SubmitRequest?.Response?.ErrorMessage}. No fallback.");
         _routed++;
      }

      private decimal MirrorPrice(Order order)
      {
         if (_mirror.Count == 0)
            throw new InvalidOperationException($"[MIRROR-FILLS] Lean fills order {order.Id} '{order.Tag}' that the engine did not route. No fallback.");
         var next = _mirror.Dequeue();
         if (next.Symbol != order.Symbol || next.Quantity != order.Quantity || next.Tag != order.Tag)
            throw new InvalidOperationException($"[MIRROR-FILLS] Lean fills order {order.Id} '{order.Tag}' ({order.Quantity}), "
                                                + $"the engine routed '{next.Tag}' ({next.Quantity}) next. No fallback.");
         return next.Price;
      }

      private sealed class MirrorFillModel : FillModel
      {
         private readonly ZorroAlgorithm _host;
         public MirrorFillModel(ZorroAlgorithm host) { _host = host; }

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
         if (_script == null) return;
         try { _script.Z_Finish(); }
         catch (ZorroQuitException e) { Log("[ZHOST][QUIT] in the exit run: " + e.Message); }
         foreach (var note in _script.Z_Notes)
            Log("[ZHOST][NOTE] " + note);
         Log(string.Format(CultureInfo.InvariantCulture,
            "[ZHOST][END] bars {0}, bar {1} min, lookback {2}, minutes {3}, trades {4}, skipped {5}, orders routed {6}, trading from {7:yyyy-MM-dd}, last minute {8:yyyy-MM-dd HH:mm}Z",
            _script.Z_Bars, _script.Z_BarMinutes, _script.Z_LookBackBars, _minutes, _script.Z_TradeCount, _script.Z_SkippedTrades, _routed,
            _firstTrade, _lastMinuteUtc));
      }
   }
}
