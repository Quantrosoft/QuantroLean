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

using System;
using System.Globalization;
using System.Linq;
using QuantConnect;
using QuantConnect.Algorithm;
using QuantConnect.Data;
using QuantConnect.Data.Market;
using QuantConnect.Orders;
using QuantConnect.Securities;

namespace QuantroLean.NinjaHost
{
   /// <summary>Lean algorithm that runs one NinjaTrader 8 strategy on Lean's tick data. The strategy's NinjaScript
   /// source is compiled into the same assembly as QuantroLean.NinjaShim and this host (see src/NinjaHost/NinjaHost.props).
   ///
   /// Parameters (config.json "parameters"):
   ///   strategy           class name of the NinjaScript strategy
   ///   symbol             ticker, e.g. SPY or NQ
   ///   security-type      Equity, Forex, Cfd or Future
   ///   market             Lean market, e.g. usa, oanda, cme
   ///   contract-expiry    futures only: the dated contract's expiry, yyyy-MM-dd (e.g. 2025-09-19 for NQU25)
   ///   start, end         first and last day, yyyy-MM-dd
   ///   cash               starting cash in account currency
   ///   bars               primary series of the strategy: Minute,N | Second,N | Tick,N | Range,N | Renko,N
   ///                      (Range/Renko are hosted NT8 bars types: build the NinjaShim with NINJASHIM_NT8_BARSTYPES)
   ///   reset-on-new-day   true/false, default false: hosted bars (Tick/Range/Renko) restart each trading day
   ///   fill-at-next-tick  true/false, default false: a market order fills on the tick after the one it was sent on
   ///   local-bar-times    true/false, default true: the strategy's Time[] in the time zone of this PC, as NinjaTrader shows it
   ///   platform-time-zone time zone id, default empty = this PC's zone: the zone the platform's options are set to; bar
   ///                      times and every other local time of the strategy are in it [PLATFORM-TIME-ZONE]
   ///   verify-bars        true/false, default false: compare every primary bar with Lean's own consolidation of the ticks
   ///   extended-market-hours true/false, default false: also the data outside the regular session (a futures
   ///                      exchange's overnight session, as NinjaTrader's trading hours of the instrument include it)
   ///   trading-hours      HH:mm-HH:mm in exchange time, default empty = the instrument's own trading day: the strategy
   ///                      gets only the data of this daily window and its sessions are the window's [TRADING-HOURS]
   ///   market-replay      true/false, default false (backtests only): run the strategy as NinjaTrader's Market Replay
   ///                      runs it - the playback connection is connected (IsPlayback), the strategy is no Strategy
   ///                      Analyzer run, and it goes through Transition to State.Realtime at the first tick
   ///   market-replay-start yyyy-MM-dd (needs market-replay): the replay starts that day (exchange time); the ticks
   ///                      before it run as State.Historical, the history the platform loads and processes before it
   ///                      plays back, so the strategy reaches State.Realtime with bars [REPLAY-HISTORY]
   ///   forming-bar        true/false, default false: NinjaTrader's view for a Calculate.OnEachTick strategy - [0] is the
   ///                      bar that is forming, the strategy and its hosted indicators are driven on every tick of it, for
   ///                      Calculate.OnPriceChange on every tick at another price than the tick before [ON-PRICE-CHANGE]
   ///   nt8-second-grid    true/false, default false: NinjaTrader Market Replay's order timing - orders become marketable at
   ///                      the next whole second and fill on the next event of their side
   ///   nt8-second-grid-entry-at-grid-book true/false, default false (needs nt8-second-grid): a market entry fills at the
   ///                      book of its submit second, stamped at the submit
   ///   nt8-second-grid-stop-fill-worst    true/false, default false (needs nt8-second-grid): a triggered stop fills at the
   ///                      worse of its level, the next event and that event's book side
   ///   nt8-second-grid-strategy-book-at-batch-end true/false, default true (with nt8-second-grid): the strategy's
   ///                      GetCurrentBid/Ask answer the book at the end of the second's batch; false = the book of the
   ///                      event being dispatched
   ///   quotes-update-book-only true/false, default false: a quote tick only updates the book the next trade tick carries
   ///                      and is no event of its own - for data whose quotes are the book of each trade print (a trade
   ///                      tape with its book), so that one print is one event as in the tape
   ///   exit-on-session-close true/false, default false: a strategy with IsExitOnSessionCloseStrategy closes its positions
   ///                      from ExitOnSessionCloseSeconds before the session end on, as NinjaTrader does (otherwise the
   ///                      first tick after the end closes them at the last price before it)
   ///   book-managed-trades true/false, default false: the strategy's SystemPerformance (AllTrades, TradesPerformance)
   ///                      holds its managed trades too, as the platform keeps it for every strategy [BOOK-MANAGED-TRADES]
   ///   no-buying-power-check true/false, default false: Lean fills every order whatever the account's money and makes
   ///                      no margin call, as the platform does in a replay run (measured: a market entry of 100000
   ///                      contracts on an account of 100000 filled in full) [NO-BUYING-POWER-CHECK]
   ///   instrument-stand-in comma-separated names, default unset: AddDataSeries gives every instrument name the hosted
   ///                      instrument's data. Set (also empty): the names the hosted data stands for besides its own
   ///                      (first word of a name, case ignored); a series of any other instrument stops the run
   ///                      [OTHER-INSTRUMENT-SERIES]
   ///   round-order-prices true/false, default false: true puts the price of a managed order on the tick grid when it
   ///                      is submitted, as the platform does [ORDER-PRICE-TICK-GRID]
   ///   fill-entries-in-call true/false, default false: in State.Realtime a market entry fills inside its EnterLong /
   ///                      EnterShort call, as on the platform [FILL-IN-CALL]
   ///   duplicate-series   true/false, default false: AddDataSeries with a period added before (also the primary's) is a
   ///                      series of its own, as on the platform [DUPLICATE-SERIES]
   ///   volumetric-bars    true/false, default false: the primary series also keeps the volume of its bars by price, as a
   ///                      chart set to the platform's Volumetric bars does; as fine as the ticks of the run [ORDER-FLOW]
   ///   bar-path-ticks     true/false, default false: the ticks are the paths of 1-minute bars (tools/BotCorpus/
   ///                      lean_ticks.py: each bar's open at the minute's first millisecond); an order the open jumps
   ///                      across fills at the open [BAR-OPEN-FILL]
   ///   tick-replay-order  true/false, default false: the platform's event order with Tick Replay - per trade the bars
   ///                      take the trade and OnBarUpdate runs first, then OnMarketData (Last), then OnMarketData
   ///                      (DailyVolume), from the first trade of the run on [TICK-REPLAY-ORDER]
   ///   limit-queue        true/false, default false: in State.Realtime a resting limit (an entry limit, a position's
   ///                      target) fills by its place in the queue at its level, as the platform's market replay does;
   ///                      needs data with every L1 event and its sizes [LIMIT-QUEUE]
   ///   quote-row-events   true/false, default false: in State.Realtime every quote row raises the platform's
   ///                      OnMarketData Bid or Ask event (price and size of that side) for every hosted strategy;
   ///                      needs data with every L1 event and its sizes [QUOTE-ROW-EVENTS]
   ///   pause-quotes       true/false, default false, futures only: the rows stamped while the exchange is closed
   ///                      (the daily pause of the session) reach the strategies' OnMarketData and nothing else; a
   ///                      market call made there fills at the first trade after the reopen. Lean's market hours of
   ///                      the instrument still decide what is closed; needs quote-row-events [PAUSE-QUOTES]
   ///   unmanaged-net      true/false, default false: the orders of an unmanaged strategy net into one position, as
   ///                      on the platform (a Sell while flat opens a short, a Buy beyond a short reverses, the oldest
   ///                      lot closes first, EntriesPerDirection does not limit them) [UNMANAGED-NET]
   ///   managed-order-rules true/false, default false: the platform's Internal Order Handling Rules of the managed
   ///                      approach - priced entries against a position with a working stop, target or exit, priced
   ///                      entries on both sides while flat and priced exits beside a Set order are ignored
   ///                      [MANAGED-ORDER-RULES]
   ///   session-bars       true/false, default false: the minute, second and day series cut their bars as the platform
   ///                      does - counted from the session begin, the last one ending with the session, a day being
   ///                      one session - and SessionIterator.ActualSessionBegin is the session's begin. Off: slices of
   ///                      the UTC clock. Not with verify-bars [SESSION-BARS]
   ///   protection-at-fill true/false, default false: a position takes the stop and target its signal name has when
   ///                      the entry fills, as on the platform, also when the strategy sets them after the entry call
   ///                      [PROTECTION-AT-FILL]
   ///   p_&lt;Property&gt;    value for a public property of the strategy, set after State.SetDefaults
   /// </summary>
   public class NinjaScriptAlgorithm : QCAlgorithm
   {
      private LeanNinjaHost _host;
      private Security _security;
      private TradingWindow _window;
      private SecurityExchangeHours _sessionHours;   // [PAUSE-QUOTES] the instrument's market hours (null: switch off)
      private bool _extendedMarketHours;

      public override void Initialize()
      {
         var parameters = GetParameters();

         string Required(string key)
         {
            if (!parameters.TryGetValue(key, out var value) || string.IsNullOrWhiteSpace(value))
               throw new ArgumentException($"[NINJAHOST] parameter '{key}' is missing.");
            return value.Trim();
         }

         bool Flag(string key, bool defaultValue)
         {
            if (!parameters.TryGetValue(key, out var value) || string.IsNullOrWhiteSpace(value)) return defaultValue;
            if (!bool.TryParse(value.Trim(), out var flag))
               throw new ArgumentException($"[NINJAHOST] parameter '{key}' = '{value}' is not true/false.");
            return flag;
         }

         DateTime Day(string key) => DateTime.ParseExact(Required(key), "yyyy-MM-dd", CultureInfo.InvariantCulture);

         if (parameters.TryGetValue("platform-time-zone", out var zoneId) && !string.IsNullOrWhiteSpace(zoneId))
            PlatformClock.Use(zoneId.Trim());   // [PLATFORM-TIME-ZONE] before anything reads the local zone

         SetStartDate(Day("start"));
         SetEndDate(Day("end"));
         SetCash(decimal.Parse(Required("cash"), NumberStyles.Number, CultureInfo.InvariantCulture));

         var securityType = (SecurityType)Enum.Parse(typeof(SecurityType), Required("security-type"), ignoreCase: true);
         _extendedMarketHours = Flag("extended-market-hours", false);
         bool pauseQuotes = Flag("pause-quotes", false);   // [PAUSE-QUOTES]
         if (pauseQuotes && securityType != SecurityType.Future)
            throw new ArgumentException("[PAUSE-QUOTES] pause-quotes is built for futures only.");
         if (pauseQuotes && !Flag("quote-row-events", false))
            throw new ArgumentException("[PAUSE-QUOTES] pause-quotes needs quote-row-events=true: the pause rows reach "
               + "the strategies as the quote row events of the session do.");
         if (securityType == SecurityType.Future)
         {
            // One dated futures contract (e.g. NQ Sep-2025 = NQU25, expiry 2025-09-19). A benchmark window that
            // sits inside a single contract needs no continuous-contract roll; when a window crosses NT8's roll
            // date, run it per contract. 'contract-expiry' = the contract's expiry date, yyyy-MM-dd.
            var contract = QuantConnect.Symbol.CreateFuture(Required("symbol"), Required("market"), Day("contract-expiry"));
            if (pauseQuotes)
            {
               // [PAUSE-QUOTES] Lean's data feed drops every row outside the instrument's market hours. The entry is
               // set always open BEFORE the contract is added (the security takes its hours from it), so every row
               // arrives; the hours kept here sort them in Forward: what Lean dropped goes to the pause pump.
               var mhdb = MarketHoursDatabase.FromDataFolder();
               var entry = mhdb.GetEntry(contract.ID.Market, contract, SecurityType.Future);
               _sessionHours = entry.ExchangeHours;
               mhdb.SetEntry(contract.ID.Market, contract.ID.Symbol, SecurityType.Future,
                  SecurityExchangeHours.AlwaysOpen(_sessionHours.TimeZone), entry.DataTimeZone);
            }
            _security = AddFutureContract(contract, Resolution.Tick, fillForward: false,
               extendedMarketHours: _extendedMarketHours);
            if (pauseQuotes && !_security.Exchange.Hours.IsMarketAlwaysOpen)
               throw new InvalidOperationException("[PAUSE-QUOTES] the contract did not take the always-open market hours.");
         }
         else if (securityType == SecurityType.Equity || securityType == SecurityType.Forex || securityType == SecurityType.Cfd)
         {
            _security = AddSecurity(securityType, Required("symbol"), Resolution.Tick, Required("market"),
               fillForward: false, leverage: Security.NullLeverage, extendedMarketHours: Flag("extended-market-hours", false),
               dataNormalizationMode: securityType == SecurityType.Equity ? DataNormalizationMode.Raw : null);
         }
         else
            throw new ArgumentException($"[NINJAHOST] security-type '{securityType}' is not supported (Equity, Forex, Cfd, Future).");

         if (Flag("no-buying-power-check", false))   // [NO-BUYING-POWER-CHECK]
         {
            _security.SetBuyingPowerModel(BuyingPowerModel.Null);
            Portfolio.MarginCallModel = MarginCallModel.Null;
         }

         _window = TradingWindow.Parse(parameters.TryGetValue("trading-hours", out var hours) ? hours : null);   // [TRADING-HOURS]
         var overrides = parameters.Where(kv => kv.Key.StartsWith("p_", StringComparison.Ordinal)).ToList();
         _host = new LeanNinjaHost(this, _security, Required("strategy"), PrimarySeriesSpec.Parse(Required("bars")),
            overrides, Flag("fill-at-next-tick", false), Flag("local-bar-times", true), Flag("verify-bars", false),
            Flag("reset-on-new-day", false), Flag("market-replay", false),
            Flag("forming-bar", false), Flag("nt8-second-grid", false), Flag("nt8-second-grid-entry-at-grid-book", false),
            Flag("nt8-second-grid-stop-fill-worst", false), Flag("exit-on-session-close", false),
            Flag("nt8-second-grid-strategy-book-at-batch-end", true), Flag("quotes-update-book-only", false),
            Flag("book-managed-trades", false),
            parameters.TryGetValue("market-replay-start", out var replayStart) && !string.IsNullOrWhiteSpace(replayStart)
               ? Day("market-replay-start") : (DateTime?)null,
            parameters.TryGetValue("instrument-stand-in", out var standIn) && standIn != null
               ? standIn.Split(',').Select(s => s.Trim()).Where(s => s.Length > 0).ToArray() : null,
            Flag("round-order-prices", false), Flag("fill-entries-in-call", false), Flag("duplicate-series", false),
            Flag("mirror-strategy-fills", false),   // [MIRROR-FILLS]
            Flag("bar-path-ticks", false),          // [BAR-OPEN-FILL]
            _window,
            Flag("tick-replay-order", false),       // [TICK-REPLAY-ORDER]
            Flag("limit-queue", false),             // [LIMIT-QUEUE]
            Flag("quote-row-events", false),        // [QUOTE-ROW-EVENTS]
            _sessionHours,                          // [PAUSE-QUOTES]
            Flag("unmanaged-net", false),           // [UNMANAGED-NET]
            Flag("managed-order-rules", false),     // [MANAGED-ORDER-RULES]
            Flag("session-bars", false),            // [SESSION-BARS]
            Flag("protection-at-fill", false),      // [PROTECTION-AT-FILL]
            Flag("volumetric-bars", false));        // [ORDER-FLOW]
      }

      public override void OnData(Slice slice)
      {
         if (!slice.Ticks.TryGetValue(_security.Symbol, out var ticks)) return;
         // Trades and quotes come from separate recordings: inside one time step their order is unknown. The quotes of
         // the step go first, so the strategy's fills see the book at the end of the step - the book Lean fills the
         // mirrored orders against.
         foreach (var tick in ticks)
            if (tick.TickType == TickType.Quote) Forward(tick, slice);
         foreach (var tick in ticks)
            if (tick.TickType != TickType.Quote) Forward(tick, slice);
      }

      private void Forward(Tick tick, Slice slice)
      {
         // a tick's time is in the exchange time zone; every tick of a slice carries the slice's time
         var utc = tick.EndTime.ConvertToUtc(_security.Exchange.TimeZone);
         if (utc != slice.UtcTime)
            throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
               "[NINJAHOST] tick time {0:yyyy-MM-dd HH:mm:ss.fff} ({1}) = {2:yyyy-MM-dd HH:mm:ss.fff}Z differs from the "
               + "slice time {3:yyyy-MM-dd HH:mm:ss.fff}Z. No fallback.", tick.EndTime, _security.Exchange.TimeZone.Id, utc,
               slice.UtcTime));
         if (_window != null && !_window.Contains(tick.EndTime)) return;
         // [PAUSE-QUOTES] the rows Lean's filter would have dropped (the same test as its SubscriptionFilterEnumerator)
         if (_sessionHours != null && !_sessionHours.IsOpen(tick.Time, tick.EndTime, _extendedMarketHours))
            _host.OnPauseTick(tick, utc);
         else
            _host.OnTick(tick, utc);
      }

      public override void OnOrderEvent(OrderEvent orderEvent) => _host.OnOrderEvent(orderEvent);

      public override void OnEndOfAlgorithm() => _host.Finish();
   }
}
