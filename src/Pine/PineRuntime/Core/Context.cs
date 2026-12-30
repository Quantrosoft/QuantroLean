/*
MIT License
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
using System.Collections.Generic;
using System.Globalization;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// Where a script runs: the bars and the current bar, the symbol and timeframe, the inputs of the run, the
    /// outputs (plots, drawings, alerts, logs) and the strategy's broker emulator. The generated code reads every
    /// built-in variable through it (`close` is <c>C.close</c>, `syminfo.mintick` is <c>C.syminfo_mintick</c>), so a
    /// request.security() evaluation swaps the script's context for the requested one and the same code reads the
    /// other bars.
    /// </summary>
    public sealed partial class PineContext
    {
        public int Version { get; init; } = 6;
        public required PineBars Bars { get => _bars; init => _bars = value; }
        private PineBars _bars = null!;

        /// <summary>The bars the script sees from now on, the last ones of <paramref name="whole"/>: calc_bars_count
        /// (PineRunner.Execute).</summary>
        internal void UseBars(PineBars bars, PineBars? whole) => (_bars, _whole) = (bars, whole);
        private PineBars? _whole;

        /// <summary>All bars of the chart, also when the script calculates only the last ones.</summary>
        internal PineBars WholeChart => _whole ?? _bars;

        /// <summary>On the chart's context: the bars its requested contexts have when calc_bars_count limits them; null = all.</summary>
        internal PineRequestWindows? Windows;

        /// <summary>Set while the script runs on one bar to learn its requests, before the run (calc_bars_count).</summary>
        internal PineRequestWindows? Probe;

        /// <summary>True on that bar: the generated code registers the requests of the calls that stand under a condition.</summary>
        public bool Registers => Probe is not null;

        public void Register(int site, bool lower, string symbol, string timeframe, string currency = null!, double calc_bars_count = double.NaN) =>
            Probe!.Register(this, site, lower, symbol, timeframe, currency, calc_bars_count);

        public required PineTimeframe Timeframe { get; init; }
        public required PineSymbol Symbol { get; init; }
        public TimeZoneInfo Zone { get; }
        /// <summary>The current bar (0 = first).</summary>
        public int Bar;
        /// <summary>Input overrides by the input's key (title, else variable name), as the optimizer sets them.</summary>
        public Dictionary<string, object?> InputValues { get; } = new Dictionary<string, object?>(StringComparer.Ordinal);
        public PineOutput Out { get; set; } = new PineOutput();
        public StrategyEngine? Strategy { get; set; }
        /// <summary>The script's declaration (indicator(), strategy(), library()).</summary>
        public PineDeclaration Declaration { get; set; } = new PineDeclaration();
        /// <summary>The chart's context for a request.security() context, else this context itself.</summary>
        public PineContext Chart { get; set; }

        /// <summary>The context whose bars run on this thread (PineRunner.Execute); null outside a run.</summary>
        [ThreadStatic] internal static PineContext? Current;

        /// <summary>The histories of arrays, matrices and maps that were set on the bar; they take their copies at its
        /// end.</summary>
        internal readonly List<IPineHistory> OpenHistories = new List<IPineHistory>();

        // What PineCalendar and PineSessions looked up last: a trading day's open and close, the run's first bar on it, and
        // the session strings the script reads.
        internal (DateTime Date, long Time) OpenDay, CloseDay, FirstOfDay;
        internal readonly Dictionary<(string Spec, string Zone, bool Daily), PineSessions> Sessions = new();

        /// <summary>A variable or field that lives from bar to bar holds a collection that something else may hold too
        /// (<see cref="PineOwners"/>).</summary>
        internal bool SharedCollections;
        private PineOwners? _owners;

        /// <summary>A `var` or `varip` variable, or a field of an object, takes <paramref name="value"/>.</summary>
        public T Own<T>(T value) where T : class
        {
            if (value is IPineCollection collection && ++collection.Keepers > 1)
                SharedCollections = true;
            return value;
        }

        /// <summary>The bar closes: every variable and field gets its own array.</summary>
        internal void SeparateCollections(PineScript script)
        {
            if (!SharedCollections)
                return;
            SharedCollections = (_owners ??= new PineOwners()).Separate(script.Keep);
        }

        internal void CloseHistories()
        {
            foreach (var history in OpenHistories)
                history.Close();
            OpenHistories.Clear();
        }

        /// <summary>The run's bars besides the chart's (other timeframes, other symbols); null = the chart's only.</summary>
        public PineFeeds? Feeds { get; set; }
        /// <summary>On the chart's context: the feeds the run's requested contexts read.</summary>
        public HashSet<PineFeeds.Feed> FeedsRead { get; } = new HashSet<PineFeeds.Feed>();
        /// <summary>On the chart's context: what the run did without knowing what TradingView would know (a symbol
        /// property the bars file does not name); a run with an entry is not verified.</summary>
        public SortedSet<string> Unverified { get; } = new SortedSet<string>(StringComparer.Ordinal);
        /// <summary>request.security() evaluations suppress the side effects of the requested expression (plots,
        /// drawings, orders).</summary>
        public bool IsSecurity { get; init; }
        /// <summary>How many request.security() contexts this one is nested in (0 = the chart).</summary>
        public int SecurityDepth { get; init; }
        /// <summary>In a request.security() context: where the call sites it evaluates record their expressions'
        /// values, for the context that requested it.</summary>
        internal SecurityRun? Capturing { get; init; }
        /// <summary>On the chart's context: the run's request.security() contexts, by target, group and nesting depth
        /// (see P.Run in Request.cs).</summary>
        internal Dictionary<string, SecurityRun>? SecurityRuns;
        /// <summary>True: a requested context runs the compiler's slice of the call sites of its group, and a request
        /// call site whose value reaches none of their expressions returns na there without a nested request
        /// (TradingView's rule); false: every call site has a requested context of its own that runs every global
        /// statement before the call and every request in it, to check the compiler's analysis against the full
        /// evaluation (the run test's <c>--evaluate-all-requests</c>).</summary>
        public bool SkipUnneededRequests { get; set; } = true;
        /// <summary>[LIVE-REQUESTS] On the chart's context, set before the first bar: a request with lookahead_on of a higher
        /// timeframe reads that timeframe's bar as far as it has come at the close of the chart bar, what the same call
        /// answers in real time, instead of the finished bar that TradingView's history shows in advance (P.ReadLive).</summary>
        public bool LiveRequests { get; set; }
        /// <summary>The compiler's plan of the requested contexts of the running script (set by the runner).</summary>
        internal RequestPlan? Plan;
        /// <summary>In a requested context: the global statements it runs, the call sites whose expressions it records
        /// and the request call sites that reach them (null: all of them).</summary>
        internal bool[]? RunSet, Members, FeedSet;

        /// <summary>Whether the generated code runs global statement <paramref name="statement"/> on this bar: always,
        /// except in a requested context, which runs the statements of its slice.</summary>
        public bool Runs(int statement) => RunSet is null || RunSet[statement];

        /// <summary>Whether this context records the expression of request call site <paramref name="site"/> (a
        /// requested context made for it).</summary>
        public bool Evaluates(int site) => Members is { } m && site >= 0 && site < m.Length && m[site];

        /// <summary>Records the value of a call site's expression, evaluated apart, on this bar.</summary>
        public void Record<T>(CallState cs, T value) => Capturing!.Record(cs.Id, Bar, value, Bars.Count);

        /// <summary>Whether a request call site's value reaches an expression this requested context records.</summary>
        internal bool FeedsSite(int site) => FeedSet is null || site >= 0 && site < FeedSet.Length && FeedSet[site];

        public PineContext(TimeZoneInfo? zone = null)
        {
            Zone = zone ?? TimeZoneInfo.Utc;
            Chart = this;
        }

        public static TimeZoneInfo FindZone(string id)
        {
            try
            {
                return TimeZoneInfo.FindSystemTimeZoneById(id);
            }
            catch (Exception e) when (e is TimeZoneNotFoundException or InvalidTimeZoneException)
            {
                // IANA names .NET does not find on Windows; the tz database links them to these zones. A published
                // strategy filters by time(timeframe.period, session, "CET").
                string? link = id switch
                {
                    "CET" or "MET" => "Europe/Brussels",
                    "EET" => "Europe/Athens",
                    "WET" => "Europe/Lisbon",
                    _ => null,
                };
                if (link is not null)
                    return FindZone(link);
                throw new PineNotSupportedException($"the time zone '{id}' (not known here; TradingView's handling is not measured)");
            }
        }

        // --- the bar store -------------------------------------------------------------------------------------

        private double At(double[] a, double offset)
        {
            int i = Bar - PineHistory.Offset(offset);
            return i < 0 || i >= Bars.Count || i > Bar ? double.NaN : a[i];
        }

        private double AtTime(long[] a, double offset)
        {
            int i = Bar - PineHistory.Offset(offset);
            return i < 0 || i >= Bars.Count || i > Bar ? double.NaN : a[i];
        }

        public double open => Bars.Open[Bar];
        public double high => Bars.High[Bar];
        public double low => Bars.Low[Bar];
        public double close => Bars.Close[Bar];
        public double volume => Bars.Volume[Bar];
        public double hl2 => (high + low) / 2;
        public double hlc3 => (high + low + close) / 3;
        public double ohlc4 => (open + high + low + close) / 4;
        public double hlcc4 => (high + low + close + close) / 4;
        public double time => Bars.Time[Bar];
        public double time_close => Bars.TimeClose[Bar];
        public double bar_index => Bar;

        public double open_h(double k) => At(Bars.Open, k);
        public double high_h(double k) => At(Bars.High, k);
        public double low_h(double k) => At(Bars.Low, k);
        public double close_h(double k) => At(Bars.Close, k);
        public double volume_h(double k) => At(Bars.Volume, k);
        public double hl2_h(double k) => (high_h(k) + low_h(k)) / 2;
        public double hlc3_h(double k) => (high_h(k) + low_h(k) + close_h(k)) / 3;
        public double ohlc4_h(double k) => (open_h(k) + high_h(k) + low_h(k) + close_h(k)) / 4;
        public double hlcc4_h(double k) => (high_h(k) + low_h(k) + 2 * close_h(k)) / 4;

        /// <summary>bid and ask: reference v6, "This information is available only on the "1T" timeframe. On other
        /// timeframes, the variable's value is na" (read 09.12.2026). A 1T chart's bars file has no bid and ask.</summary>
        public double bid => BidAsk("bid");
        public double ask => BidAsk("ask");
        public double bid_h(double k) => BidAsk("bid");
        public double ask_h(double k) => BidAsk("ask");

        private double BidAsk(string name) => Timeframe.IsTicks && Timeframe.Multiplier == 1
            ? throw new PineNotSupportedException($"{name} on a 1T chart (the bars file has no bid and ask)")
            : double.NaN;

        /// <summary>aggressor_side: reference v6 (read 09.12.2026), 1 (aggressor.buy) for a buyer, 2 (aggressor.sell) for
        /// a seller, "or na if the aggressor is unknown"; a bars file names no aggressor, and on a tick chart TradingView
        /// knows it, so a tick chart is refused and every other chart answers na.</summary>
        public double aggressor_side => Timeframe.IsTicks
            ? throw new PineNotSupportedException("aggressor_side on a tick chart (the bars file names no aggressor)")
            : double.NaN;
        public double aggressor_side_h(double k) => aggressor_side;
        public double time_h(double k) => AtTime(Bars.Time, k);
        public double time_close_h(double k) => AtTime(Bars.TimeClose, k);
        public double bar_index_h(double k) => double.IsNaN(k) ? Bar : Bar - (int)k < 0 ? double.NaN : Bar - (int)k;

        public double last_bar_index => Bars.Count - 1;
        public double last_bar_time => Bars.Count == 0 ? double.NaN : Bars.Time[Bars.Count - 1];
        /// <summary>The run is a replay of history: "now" is the close time of the last bar, so a run is
        /// repeatable.</summary>
        public double timenow => Bars.Count == 0 ? double.NaN : Bars.TimeClose[Bars.Count - 1];

        // --- time of the current bar in the exchange time zone ---------------------------------------------------

        public DateTime Local(double ms) => TimeZoneInfo.ConvertTimeFromUtc(DateTime.UnixEpoch.AddMilliseconds(ms), Zone);
        private DateTime LocalBar => Local(Bars.Time[Bar]);

        public double year => LocalBar.Year;
        public double month => LocalBar.Month;
        public double dayofmonth => LocalBar.Day;
        /// <summary>Sunday = 1 ... Saturday = 7 (dayofweek.sunday is 1).</summary>
        public double dayofweek => (int)LocalBar.DayOfWeek + 1;
        public double hour => LocalBar.Hour;
        public double minute => LocalBar.Minute;
        public double second => LocalBar.Second;
        public double weekofyear => ISOWeek.GetWeekOfYear(LocalBar);
        /// <summary>00:00 UTC of the trading day of the bar's session, on weekly and monthly bars of the bar's last one
        /// (user manual, Concepts / Time) [OVERNIGHT-DAYS].</summary>
        public double time_tradingday
        {
            get
            {
                var d = Timeframe.IsWeekly || Timeframe.IsMonthly ? Local(Bars.TimeClose[Bar] - 1).Date : TradingDay(Bar);
                return (d - DateTime.UnixEpoch).TotalMilliseconds;
            }
        }

        public double year_h(double k) => Part(time_h(k), d => d.Year);
        public double month_h(double k) => Part(time_h(k), d => d.Month);
        public double dayofmonth_h(double k) => Part(time_h(k), d => d.Day);
        public double dayofweek_h(double k) => Part(time_h(k), d => (int)d.DayOfWeek + 1);
        public double hour_h(double k) => Part(time_h(k), d => d.Hour);
        public double minute_h(double k) => Part(time_h(k), d => d.Minute);
        public double second_h(double k) => Part(time_h(k), d => d.Second);
        public double weekofyear_h(double k) => Part(time_h(k), d => ISOWeek.GetWeekOfYear(d));
        private double Part(double ms, Func<DateTime, int> part) => double.IsNaN(ms) ? double.NaN : part(Local(ms));

        // --- bar states (every bar of a backtest is a confirmed historical bar, but for a last one known to be open) ---

        private bool OnOpenBar => Bars.LastIsOpen && Bar == Bars.Count - 1;

        public bool barstate_isfirst => Bar == 0;
        public bool barstate_islast => Bar == Bars.Count - 1;
        public bool barstate_ishistory => !OnOpenBar;
        public bool barstate_isrealtime => OnOpenBar;
        public bool barstate_isnew => true;
        public bool barstate_isconfirmed => !OnOpenBar;
        public bool barstate_islastconfirmedhistory => Bar == Bars.Count - (Bars.LastIsOpen ? 2 : 1);

        // --- sessions --------------------------------------------------------------------------------------------

        private DateTime TradingDay(int bar) => PineCalendar.TradingDate(this, Local(Bars.Time[bar]));

        /// <summary>The first bar of a session is the one that holds its open, the last one the one that holds its close;
        /// a day whose bar there is missing has none, and the chart's first and last bar are nothing special. Measured
        /// on TradingView: a stock on 2 minutes whose bar at 15:58 is missing on some days, BINANCE:BTCUSDT 2m,
        /// CAPITALCOM:EURUSD 60m. The close of a shortened day is known only from the bars file's early_closes.</summary>
        public bool session_isfirstbar => Timeframe.IsDwm || Holds(0, SessionMinutes.Start);
        public bool session_islastbar
        {
            get
            {
                if (Timeframe.IsDwm)
                    return true;
                int end = SessionMinutes.End;
                if (Symbol.EarlyCloses.TryGetValue(TradingDay(Bar), out int early))
                    end = early;
                return Holds(1, end % 1440);
            }
        }

        // Whether the bar's time holds the minute of the day: from its open on (after 0), or up to its end (after 1).
        private bool Holds(int after, int minute)
        {
            double open = Local(Bars.Time[Bar]).TimeOfDay.TotalSeconds, mark = minute * 60.0;
            if (after == 0 ? mark < open : mark <= open)
                mark += 86400;
            return after == 0 ? mark < open + Timeframe.Seconds : mark <= open + Timeframe.Seconds;
        }

        /// <summary>The default anchor of ta.vwap: the first bar there is of a trading day, whether or not it holds the
        /// session's open, and bar 0 (measured on TradingView by PyneSys: BINANCE:BTCUSDT 240, 09.02.2018 begins at
        /// 08:00 after an outage).</summary>
        internal bool FirstBarOfDay => Bar == 0 || Timeframe.IsDwm || TradingDay(Bar) != TradingDay(Bar - 1);
        public bool session_isfirstbar_regular => session_isfirstbar;
        public bool session_islastbar_regular => session_islastbar;
        public bool session_ismarket => true;
        public bool session_ispremarket => false;
        public bool session_ispostmarket => false;

        // --- symbol and timeframe --------------------------------------------------------------------------------

        public string syminfo_ticker => Symbol.Ticker;
        public string syminfo_tickerid => Symbol.TickerId;
        /// <summary>syminfo.main_tickerid: reference v6, "A ticker identifier representing the current chart's symbol",
        /// also inside a requested context, where syminfo.tickerid is the requested symbol's.</summary>
        public string syminfo_main_tickerid => Chart.Symbol.TickerId;
        /// <summary>syminfo.current_contract: reference v6, "The ticker identifier of the underlying contract, if the
        /// current symbol is a continuous futures contract; na otherwise"; a bars file does not name the contract.</summary>
        public string syminfo_current_contract => Symbol.Type == "futures" && Symbol.Ticker.EndsWith('!')
            ? throw new PineNotSupportedException($"syminfo.current_contract of the continuous futures {Symbol.TickerId} (the bars file does not name the contract)")
            : "";
        /// <summary>syminfo.isin: the symbol's ISIN, which the bars file does not carry.</summary>
        public string syminfo_isin =>
            throw new PineNotSupportedException("syminfo.isin (the bars file does not carry the ISIN)");
        public string syminfo_prefix => Symbol.Prefix;
        public string syminfo_root => Symbol.Root.Length > 0 ? Symbol.Root : Symbol.Ticker;
        public string syminfo_type => Symbol.Type;
        public string syminfo_currency => Symbol.Currency;
        public string syminfo_basecurrency => Symbol.BaseCurrency;
        public string syminfo_description => Symbol.Description;
        public string syminfo_timezone => Symbol.Timezone;
        public string syminfo_session => Symbol.Session;
        public string syminfo_country => Symbol.Country;
        public string syminfo_volumetype => Symbol.VolumeType;
        public double syminfo_mintick => Symbol.MinTick;
        public double syminfo_pointvalue => Symbol.PointValue;
        public double syminfo_minmove => Symbol.MinMove;
        public double syminfo_pricescale => Symbol.PriceScale;
        /// <summary>syminfo.mincontract: the exchange's smallest tradable amount, from the bars file's JSON.</summary>
        public double syminfo_mincontract => double.IsNaN(Symbol.MinContract)
            ? throw new PineNotSupportedException("syminfo.mincontract (the smallest tradable amount: the bars file does not name it)")
            : Symbol.MinContract;
        public string syminfo_industry => "";
        public string syminfo_sector => "";
        public double syminfo_employees => double.NaN;
        public double syminfo_shareholders => double.NaN;
        public double syminfo_shares_outstanding_float => double.NaN;
        public double syminfo_shares_outstanding_total => double.NaN;
        public double syminfo_expiration_date => double.NaN;
        public double syminfo_recommendations_buy => double.NaN;
        public double syminfo_recommendations_buy_strong => double.NaN;
        public double syminfo_recommendations_date => double.NaN;
        public double syminfo_recommendations_hold => double.NaN;
        public double syminfo_recommendations_sell => double.NaN;
        public double syminfo_recommendations_sell_strong => double.NaN;
        public double syminfo_recommendations_total => double.NaN;
        public double syminfo_target_price_average => double.NaN;
        public double syminfo_target_price_date => double.NaN;
        public double syminfo_target_price_estimates => double.NaN;
        public double syminfo_target_price_high => double.NaN;
        public double syminfo_target_price_low => double.NaN;
        public double syminfo_target_price_median => double.NaN;
        public double earnings_future_eps => double.NaN;
        public double earnings_future_period_end_time => double.NaN;
        public double earnings_future_revenue => double.NaN;
        public double earnings_future_time => double.NaN;

        public string timeframe_period => TimeframePeriod(Version);
        public string timeframe_main_period => MainTimeframePeriod(Version);

        /// <summary>timeframe.period and timeframe.main_period in the form of a Pine version: the code of an imported
        /// library follows its own version, which may differ from the script's.</summary>
        public string TimeframePeriod(int version) => Timeframe.Period(version);
        public string MainTimeframePeriod(int version) => (Chart.ScriptTimeframe ?? Chart.Timeframe).Period(version);

        /// <summary>On the chart's context: the timeframe of indicator(timeframe=...) when it is not the chart's (the
        /// script then runs on its bars, PineRuntime/Library/ScriptTimeframe.cs), else null.</summary>
        public PineTimeframe? ScriptTimeframe { get; set; }
        /// <summary>indicator(timeframe_gaps=...): na on the chart bars where no bar of the script's timeframe
        /// completes.</summary>
        public bool ScriptTimeframeGaps { get; set; } = true;
        public double timeframe_multiplier => Timeframe.Multiplier;
        public bool timeframe_isseconds => Timeframe.IsSeconds;
        public bool timeframe_isminutes => Timeframe.IsMinutes;
        public bool timeframe_isintraday => Timeframe.IsIntraday;
        public bool timeframe_isdaily => Timeframe.IsDaily;
        public bool timeframe_isweekly => Timeframe.IsWeekly;
        public bool timeframe_ismonthly => Timeframe.IsMonthly;
        public bool timeframe_isdwm => Timeframe.IsDwm;
        public bool timeframe_isticks => Timeframe.IsTicks;

        public PineColor chart_bg_color => new PineColor(255, 255, 255, 0);
        public PineColor chart_fg_color => new PineColor(0, 0, 0, 0);
        public bool chart_is_standard => true;
        public bool chart_is_heikinashi => false;
        public bool chart_is_kagi => false;
        public bool chart_is_linebreak => false;
        public bool chart_is_pnf => false;
        public bool chart_is_range => false;
        public bool chart_is_renko => false;
        // The visible range is the user's chart view on TradingView, not a computed value; a run's chart shows every
        // bar (a chart state this engine chooses, the fully zoomed-out view).
        public double chart_left_visible_bar_time => Bars.Count == 0 ? double.NaN : Bars.Time[0];
        public double chart_right_visible_bar_time => last_bar_time;

        // --- drawings ----------------------------------------------------------------------------------------------

        // `line.all` and the rest are what the script has drawn when it reads them, a copy: the reference says "The
        // array is read-only", and its own example for each deletes every object by index over the array it read
        // (`a_allBoxes = box.all`, `for i = 0 to array.size(a_allBoxes) - 1`, `box.delete(array.get(a_allBoxes, i))`),
        // which would run past the end if a deletion shrank that array. What TradingView does when a script modifies
        // such an array is not measured; the copy leaves the drawings untouched.
        public PineArray<PineLine> line_all => new PineArray<PineLine>(Out.Lines);
        public PineArray<PineLabel> label_all => new PineArray<PineLabel>(Out.Labels);
        public PineArray<PineBox> box_all => new PineArray<PineBox>(Out.Boxes);
        public PineArray<PineTable> table_all => new PineArray<PineTable>(Out.Tables);
        public PineArray<PineLinefill> linefill_all => new PineArray<PineLinefill>(Out.Linefills);
        public PineArray<PinePolyline> polyline_all => new PineArray<PinePolyline>(Out.Polylines);

        // --- strategy ----------------------------------------------------------------------------------------------

        // A library may read strategy.* (TradingView's own "Strategy" library does at its top level), but what those values
        // are when the library runs on a chart by itself is not measured yet: refused there, a runtime error elsewhere.
        private StrategyEngine S => StrategyRead();

        /// <summary>The strategy whose values the script reads; refused in a requested context of a strategy with the bar
        /// magnifier, which runs there without it: whether TradingView magnifies a requested context is not measured.</summary>
        internal StrategyEngine StrategyRead(string? fn = null)
        {
            var s = Strategy ?? throw NoStrategy(fn);
            if (s.MagnifierInRequest && !PineAssumptions.Take("the strategy in a requested context fills without the bar magnifier"))
                throw new PineNotSupportedException($"{fn ?? "strategy.*"} read in a requested context of a strategy with use_bar_magnifier=true (whether TradingView magnifies there is not measured)");
            return s;
        }
        internal Exception NoStrategy(string? fn = null) => Declaration.Kind == "library"
            ? new PineNotSupportedException($"{fn ?? "strategy.*"} in a library that runs on its own (TradingView's values there are not measured yet)")
            : new PineRuntimeException(fn is null ? "strategy.* needs a strategy() script" : $"'{fn}' can only be used in a strategy.");
        public double strategy_position_size => S.PositionSize;
        public double strategy_position_avg_price => S.PositionAvgPrice;
        public string? strategy_position_entry_name => S.PositionEntryName;
        public double strategy_equity => S.Equity;
        public double strategy_initial_capital => S.InitialCapital;
        public double strategy_netprofit => S.NetProfit;
        public double strategy_netprofit_percent => S.NetProfit / S.InitialCapital * 100;
        public double strategy_openprofit => S.OpenProfit;
        public double strategy_openprofit_percent => S.OpenProfit / S.InitialCapital * 100;
        public double strategy_grossprofit => S.GrossProfit;
        public double strategy_grossprofit_percent => S.GrossProfit / S.InitialCapital * 100;
        public double strategy_grossloss => S.PublishedGrossLoss;
        public double strategy_grossloss_percent => S.PublishedGrossLoss / S.InitialCapital * 100;
        public double strategy_closedtrades => S.ClosedTrades.Count;
        /// <summary>strategy.closedtrades.first_index: user manual, Concepts / Strategies, "Trade limit" (read 09.12.2026),
        /// "If the strategy simulates fewer than 9000 trades ... the variable's value is 0"; beyond that the trimmed count
        /// depends on whether open trades count, which is not measured (P.TradeLimit).</summary>
        public double strategy_closedtrades_first_index => S.ClosedTrades.Count + S.OpenTrades.Count < P.TradeLimit ? 0
            : throw new PineNotSupportedException($"strategy.closedtrades.first_index with {S.ClosedTrades.Count} closed and {S.OpenTrades.Count} open trades (TradingView trims the oldest beyond {P.TradeLimit}; whether open trades count is not measured)");
        public double strategy_opentrades => S.OpenTrades.Count;
        public double strategy_wintrades => S.WinTrades;
        public double strategy_losstrades => S.LossTrades;
        public double strategy_eventrades => S.EvenTrades;
        public double strategy_max_drawdown => S.MaxDrawdown;
        public double strategy_max_drawdown_percent => S.MaxDrawdownPercent;
        public double strategy_max_runup => S.MaxRunup;
        public double strategy_max_runup_percent => S.MaxRunupPercent;
        public double strategy_max_contracts_held_all => S.MaxContractsHeldAll;
        public double strategy_max_contracts_held_long => S.MaxContractsHeldLong;
        public double strategy_max_contracts_held_short => S.MaxContractsHeldShort;
        public double strategy_margin_liquidation_price => double.NaN;
        public string strategy_account_currency => S.AccountCurrency;
        public double strategy_avg_trade => S.ClosedTrades.Count == 0 ? double.NaN : S.NetProfit / S.ClosedTrades.Count;
        public double strategy_avg_trade_percent => S.AvgTradePercent(t => true);
        public double strategy_avg_winning_trade => S.WinTrades == 0 ? double.NaN : S.GrossProfit / S.WinTrades;
        public double strategy_avg_winning_trade_percent => S.AvgTradePercent(t => t.Profit > 0);
        /// <summary>strategy.avg_losing_trade: the published gross loss (with the open trades' entry fees) per losing
        /// trade, positive (PyneCore lib/strategy avg_losing_trade, measured on BINANCE:BTCUSDT 30m: one losing trade of
        /// 602.31064 and a short open at 186.8205 commission report 789.13114).</summary>
        public double strategy_avg_losing_trade => S.LossTrades == 0 ? double.NaN : S.PublishedGrossLoss / S.LossTrades;
        public double strategy_avg_losing_trade_percent => S.AvgTradePercent(t => t.Profit < 0);
        public double strategy_opentrades_capital_held => S.CapitalHeld;
        public string strategy_long => "long";
        public string strategy_short => "short";
    }

    /// <summary>The arguments of the script's declaration statement.</summary>
    public sealed class PineDeclaration
    {
        public string Kind { get; set; } = "indicator";
        public string Title { get; set; } = "";
        public bool Overlay { get; set; }
        public int MaxBarsBack { get; set; }
        public int MaxLinesCount { get; set; } = 50;
        public int MaxLabelsCount { get; set; } = 50;
        public int MaxBoxesCount { get; set; } = 50;
        public int MaxPolylinesCount { get; set; } = 50;
        /// <summary>calc_bars_count of the declaration: only the last so many bars are calculated; 0 = all.</summary>
        public int CalcBarsCount { get; set; }
    }
}
