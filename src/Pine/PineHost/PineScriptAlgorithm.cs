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
using System.IO;
using System.Linq;
using System.Text;
using QuantConnect;
using QuantConnect.Algorithm;
using QuantConnect.Data;
using QuantConnect.Orders;
using QuantConnect.Orders.Fees;
using QuantConnect.Orders.Fills;
using QuantConnect.Securities;
using QuantroLean.NinjaHost;
using QuantroLean.Pine.Binding;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Pine.Host
{
    /// <summary>
    /// Lean algorithm that runs one Pine Script strategy. Initialize compiles the script (src/Pine/PineCompiler) and runs
    /// it with TradingView's broker emulator on the chart's bars (src/Pine/PineRuntime); Lean then gets the same bars as
    /// custom data (<see cref="TradingViewBar"/>) and, at the end of each bar, every fill the emulator made in that bar
    /// as a market order that a mirror fill model fills at the emulator's price and a mirror fee model charges the
    /// emulator's commission. So Lean's portfolio, equity curve, trades and statistics are the emulator's; after every
    /// bar the host compares Lean's position with the emulator's and Lean's equity with the emulator's equity at the
    /// close, and a difference stops the run. The equity drawdown is measured by the host on the emulator's intrabar
    /// path (open, the nearer extreme, the other extreme, close: <see cref="StrategyEngine.EquityPath"/>), and the
    /// emulator's trade list is written next to Lean's results as <c>&lt;script&gt;-&lt;ticker&gt;-trades.csv</c>.
    ///
    /// Parameters (config.json "parameters"):
    ///   script               the .pine file
    ///   bars                 the chart's bars, a CSV of time (UNIX seconds UTC or ISO-8601 with offset), open, high,
    ///                        low, close and volume; the symbol from &lt;bars&gt;.json (src/Pine/README.md), else
    ///   ticker, prefix       the chart symbol's ticker and exchange prefix (the other symbol fields take their defaults)
    ///   feeds                further bars for request.security(), CSV files separated by ';', each with its .json
    ///   libraries            folders of imported libraries (&lt;user&gt;/&lt;library&gt;/&lt;version&gt;.pine), separated by ';'
    ///   any-library-version  true/false, default false: also take &lt;user&gt;/&lt;library&gt;.pine of unknown version
    ///   start, end           optional, yyyy-MM-dd: the chart keeps only the bars that open from start (00:00 UTC) to the
    ///                        end of end (UTC), as a chart with fewer bars - the windows of an optimization or walk-forward
    ///   time-limit           optional, seconds of CPU time the Pine run's thread may use
    ///   sizes-proportional   optional true/false: whether the script's order sizes grow with the equity, which decides
    ///                        the equity drawdown of Calmar (on the start balance in percent, else in currency); default
    ///                        true for default_qty_type=strategy.percent_of_equity, else false
    ///   input:&lt;key&gt;          the value of the script's input &lt;key&gt; (the inputs manifest's key: the title, else the
    ///                        variable, else input&lt;N&gt;); an unknown key stops the run
    ///   input-&lt;N&gt;            the value of the script's N-th input (1 = the first in source order): a name without ':',
    ///                        ',' or spaces, which Lean's --parameters option splits on (the optimizer passes parameters
    ///                        that way); an input set both ways stops the run
    ///   report-json          optional: a file the run's result is written to as Quantrosoft's backtest report (main,
    ///                        tradeStatistics, equity, parameters, history; <see cref="PineReport"/>), the file a
    ///                        walk-forward child delivers (tools/PineLeanHost)
    ///
    /// Calmar, Sharpe and Sortino are CoFu's and the goal fitness is QuantroFitness' (Quantrosoft TdsCommons, linked at
    /// build time when its sources are found, see src/Pine/README.md), on the emulator's intrabar equity path and its
    /// closed trades; they are logged and set as Lean summary statistics "CoFu Calmar", "CoFu Sharpe", "CoFu Sortino",
    /// "Evenness", "Winners Per Month" and "Goal Fitness", so an optimizer can target them. A run with fewer than one
    /// closed trade per month of its trading days gets no goal fitness (left out, so an optimizer does not rank it).
    /// </summary>
    public class PineScriptAlgorithm : QCAlgorithm
    {
        /// <summary>One fill of the emulator, as Lean gets it.</summary>
        internal sealed record PineFill(int Bar, double TimeMs, decimal Quantity, decimal Price, decimal Commission, string What);

        private const string TagPrefix = "pine-fill ";
        private readonly List<PineFill> _fills = new List<PineFill>();
        private readonly Dictionary<int, List<int>> _fillsOfBar = new Dictionary<int, List<int>>();
        private readonly EquityWatermark _watermark = new EquityWatermark();
#if TDSCOMMONS_COFU
        private readonly TdsCommons.EquityDrawdownWatermark _cofu = new TdsCommons.EquityDrawdownWatermark();
#endif
        private bool? _sizesProportional;
        private PineBars _bars = null!;
        private PineContext _run = null!;
        private StrategyEngine _strategy = null!;
        private double[] _closeEquity = Array.Empty<double>();
        private double[] _barMinEquity = Array.Empty<double>(), _barMaxEquity = Array.Empty<double>();
        private readonly List<RunInput> _runInputs = new List<RunInput>();
        private RunRatios _ratios = RunRatios.None;
        private string _reportPath = "", _scriptPath = "", _barsPath = "", _period = "";
        private Symbol _symbol = null!;
        private string _scriptName = "";
        private decimal _position;
        private int _nextBar;
        private double _maxEquityDifference;

        public override void Initialize()
        {
            var parameters = GetParameters();
            string Required(string key) =>
                parameters.TryGetValue(key, out var v) && !string.IsNullOrWhiteSpace(v) ? v.Trim()
                    : throw new ArgumentException($"[PINEHOST] parameter '{key}' is missing.");
            string Optional(string key) => parameters.TryGetValue(key, out var v) && v is not null ? v.Trim() : "";
            bool Flag(string key)
            {
                string v = Optional(key);
                if (v.Length == 0)
                    return false;
                return bool.TryParse(v, out bool flag) ? flag
                    : throw new ArgumentException($"[PINEHOST] parameter '{key}' = '{v}' is not true/false.");
            }
            IEnumerable<string> List(string key) => Optional(key).Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            DateTime? Day(string key) => Optional(key).Length == 0 ? null
                : DateTime.ParseExact(Optional(key), "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal);

            string scriptPath = Required("script"), barsPath = Required("bars");
            _sizesProportional = Optional("sizes-proportional").Length > 0 ? Flag("sizes-proportional") : null;
            _reportPath = Optional("report-json").Length > 0 ? Path.GetFullPath(Optional("report-json")) : "";
            (_scriptPath, _barsPath) = (Path.GetFullPath(scriptPath), Path.GetFullPath(barsPath));
            _scriptName = Path.GetFileNameWithoutExtension(scriptPath);

            // --- the chart, its symbol and the other bars ---
            PineSymbol symbol;
            string chartSource = "";
            if (PineBarsFile.TryLoadSidecar(barsPath) is { } chart)
                (symbol, chartSource) = (chart.Symbol, chart.Source);
            else
                symbol = new PineSymbol { Prefix = Optional("prefix"), Ticker = Required("ticker"), Description = Required("ticker") };
            _bars = Window(PineBars.LoadCsv(barsPath), Day("start"), Day("end"));
            PineFeeds? feeds = null;
            foreach (var feed in List("feeds"))
            {
                feeds ??= new PineFeeds();
                var added = PineBarsFile.AddFeed(feeds, feed);
                Log($"[PINEHOST] feed {added.Symbol.TickerId} {added.Timeframe.Period(6)}: {added.Bars.Count} bars from {feed} ({(added.Source.Length > 0 ? added.Source : "source not named")})");
            }
            var libraryRoots = List("libraries").ToList();
            var libraries = libraryRoots.Count > 0 ? new PineLibraryFolder(libraryRoots, Flag("any-library-version")) : null;

            // --- compile ---
            var compiled = PineScriptCompiler.Compile(File.ReadAllText(scriptPath, Encoding.UTF8), scriptPath, libraries: libraries);
            if (!compiled.Success)
                throw new ArgumentException("[PINEHOST] the script does not compile: "
                    + string.Join(" | ", compiled.Diagnostics.Where(d => d.Severity != DiagnosticSeverity.Warning).Take(5)));
            foreach (var warning in compiled.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Warning))
                Log($"[PINEHOST][UNVERIFIED] {warning}");
            if (chartSource.Length > 0 && chartSource != "TradingView")
                Log($"[PINEHOST][UNVERIFIED] the chart's bars come from {chartSource}, not from TradingView");

            // --- inputs ---
            var manifest = compiled.Bound!.Inputs;
            var inputs = new Dictionary<string, object?>(StringComparer.Ordinal);
            foreach (var kv in parameters.Where(kv => kv.Key.StartsWith("input:", StringComparison.Ordinal)))
            {
                string key = kv.Key.Substring("input:".Length);
                if (!manifest.Any(i => i.Key == key))
                    throw new ArgumentException($"[PINEHOST] the script has no input '{key}'; its inputs: "
                        + string.Join(", ", manifest.Select(i => "'" + i.Key + "'")));
                inputs[key] = InputValue(manifest.First(i => i.Key == key), kv.Value);
            }
            foreach (var kv in parameters.Where(kv => kv.Key.StartsWith("input-", StringComparison.Ordinal)))
            {
                string number = kv.Key.Substring("input-".Length);
                if (!int.TryParse(number, NumberStyles.None, CultureInfo.InvariantCulture, out int n) || n < 1 || n > manifest.Count)
                    throw new ArgumentException($"[PINEHOST] parameter '{kv.Key}': the script has the inputs input-1 to input-{manifest.Count}.");
                var input = manifest.First(i => i.Index == n - 1);
                if (inputs.ContainsKey(input.Key))
                    throw new ArgumentException($"[PINEHOST] input '{input.Key}' is set twice: as 'input:{input.Key}' and as '{kv.Key}'.");
                inputs[input.Key] = InputValue(input, kv.Value);
            }
            foreach (var input in manifest)
            {
                Log($"[PINEHOST] input-{input.Index + 1} '{input.Key}' = {(inputs.TryGetValue(input.Key, out var v) ? v : input.DefaultText + " (default)")}");
                bool set = inputs.TryGetValue(input.Key, out var value);
                _runInputs.Add(new RunInput($"input-{input.Index + 1}", input.Key, set ? value : input.Default, !set));
            }

            // --- the Pine run ---
            double timeLimit = Optional("time-limit").Length > 0 ? double.Parse(Optional("time-limit"), CultureInfo.InvariantCulture) : double.NaN;
            _closeEquity = Enumerable.Repeat(double.NaN, _bars.Count).ToArray();
            _barMinEquity = Enumerable.Repeat(double.NaN, _bars.Count).ToArray();
            _barMaxEquity = Enumerable.Repeat(double.NaN, _bars.Count).ToArray();
            try
            {
                _run = PineRunner.Run(compiled.Factory!, _bars, symbol, version: compiled.Version, inputs: inputs, recordPlots: false,
                    timeLimit: double.IsNaN(timeLimit) ? null : TimeSpan.FromSeconds(timeLimit), feeds: feeds,
                    declared: c =>
                    {
                        if (c.Strategy is { } engine)
                            engine.EquityPath = Sample;
                    });
            }
            catch (Exception e)
            {
                var inner = e is PineRunException r ? r.InnerException ?? e : e;
                string bar = e is PineRunException run ? $" on bar {run.Bar}" : "";
                throw new InvalidOperationException($"[PINEHOST] the Pine run stopped{bar}: {inner.GetType().Name}: {inner.Message}", e);
            }
            _strategy = _run.Strategy ?? throw new ArgumentException($"[PINEHOST] {scriptPath} is not a strategy (the host runs strategy() scripts).");
            foreach (var read in _run.FeedsRead.Where(f => f.Source != "TradingView"))
                Log($"[PINEHOST][UNVERIFIED] the script read {read.Symbol.TickerId} {read.Timeframe.Period(6)} from {(read.Source.Length > 0 ? read.Source : "an unnamed source")}");
            foreach (var what in _run.Unverified)
                Log($"[PINEHOST][UNVERIFIED] {what}");
            CollectFills();

            // --- Lean: account, the chart as custom data, the mirror models ---
            string currency = _strategy.AccountCurrency;
            SetTimeZone(TimeZones.Utc);
            SetAccountCurrency(currency);
            SetCash(TradingViewBar.Exact(_strategy.Settings.InitialCapital));
            SetStartDate(TradingViewBar.Utc(_bars.Time[0]).Date);
            SetEndDate(TradingViewBar.Utc(_bars.TimeClose[_bars.Count - 1]).Date);
            TradingViewBar.Register(symbol.Ticker, barsPath, _bars, symbol.MinTick);
            var properties = new SymbolProperties(symbol.Description.Length > 0 ? symbol.Description : symbol.Ticker, currency,
                TradingViewBar.Exact(symbol.PointValue), TradingViewBar.Exact(symbol.MinTick), LotSizeOfFills(), symbol.TickerId, null, 1m, 1m);
            var security = AddData<TradingViewBar>(symbol.Ticker, properties, SecurityExchangeHours.AlwaysOpen(TimeZones.Utc),
                _run.Timeframe.IsSeconds ? Resolution.Second : Resolution.Minute, fillForward: false, leverage: 1m);
            _symbol = security.Symbol;
            _period = _run.Timeframe.Period(6);
            security.SetFillModel(new MirrorFillModel(this));
            security.SetFeeModel(new MirrorFeeModel(this));
            security.SetBuyingPowerModel(BuyingPowerModel.Null);
            Portfolio.MarginCallModel = MarginCallModel.Null;
            SetBenchmark(_symbol);
            Log(string.Format(CultureInfo.InvariantCulture,
                "[PINEHOST] {0} on {1} {2}: {3} bars {4:yyyy-MM-dd HH:mm}Z to {5:yyyy-MM-dd HH:mm}Z, {6} fills to mirror, initial capital {7} {8}",
                _scriptName, symbol.TickerId, _run.Timeframe.Period(6), _bars.Count, TradingViewBar.Utc(_bars.Time[0]),
                TradingViewBar.Utc(_bars.TimeClose[_bars.Count - 1]), _fills.Count, _strategy.Settings.InitialCapital, currency));
        }

        /// <summary>
        /// A parameter's text as the value of a script input: a number for int and float inputs (an int input takes a
        /// whole number only), true/false for a bool input, the text itself for the others (string, symbol, timeframe,
        /// session, source: the series name, color: the hex literal). A value TradingView's input dialog would not take
        /// (outside minval/maxval, not one of the options) runs, but is logged as not settable on TradingView.
        /// </summary>
        private object InputValue(PineInput input, string text)
        {
            text = text.Trim();
            object value;
            switch (input.Type.Kind)
            {
                case TypeKind.Int:
                case TypeKind.Float:
                    if (!double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out double number) || double.IsNaN(number)
                        || (input.Type.Kind == TypeKind.Int && number != Math.Floor(number)))
                        throw new ArgumentException($"[PINEHOST] input '{input.Key}' ({input.Type.Name}) = '{text}' is not a{(input.Type.Kind == TypeKind.Int ? " whole" : "")} number.");
                    if (input.MinValue is { } min && number < min || input.MaxValue is { } max && number > max)
                        Log($"[PINEHOST][UNVERIFIED] input '{input.Key}' = {text} is outside the script's minval/maxval: TradingView's input dialog would not take it");
                    value = number;
                    break;
                case TypeKind.Bool:
                    value = bool.TryParse(text, out bool flag) ? flag
                        : throw new ArgumentException($"[PINEHOST] input '{input.Key}' (bool) = '{text}' is not true/false.");
                    break;
                default:
                    value = text;
                    break;
            }
            if (input.Options is { Count: > 0 } options && !options.Any(o => Equals(o, value) || o is long l && value is double d && l == d))
                Log($"[PINEHOST][UNVERIFIED] input '{input.Key}' = {text} is not one of its options: TradingView's input dialog would not take it");
            return value;
        }

        /// <summary>Lean's lot size for the chart symbol: 10^-s, s the most decimals of a mirrored fill's quantity (the
        /// emulator's double as its shortest round-trip text), so every quantity is a whole number of lots. Lean cuts an
        /// order towards zero to a multiple of the lot (its BrokerageTransactionHandler.RoundOffOrder): a fixed lot of
        /// 1e-12 cut TurnOfTheMonth's 417.7314392153951 shares (stake 10000 USD on adjusted SPY bars without a lot) to
        /// 417.731439215395 (measured 12.12.2026). Lean also divides positions by the lot (its PositionGroup), so a
        /// quantity that needs more lots than a decimal holds stops the run.</summary>
        private decimal LotSizeOfFills()
        {
            int scale = 0;
            decimal position = 0, largest = 0;
            foreach (var f in _fills)
            {
                scale = Math.Max(scale, f.Quantity.Scale);
                position += f.Quantity;
                largest = Math.Max(largest, Math.Max(Math.Abs(f.Quantity), Math.Abs(position)));
            }
            var lot = new decimal(1, 0, 0, false, (byte)scale);
            if (largest >= 1e27m * lot)
                throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
                    "[PINEHOST] the emulator trades quantities of {0} decimals up to {1}: more lots of {2} than Lean's decimal holds. No fallback.",
                    scale, largest, lot));
            return lot;
        }

        /// <summary>The bars that open in [start 00:00 UTC, end + 1 day 00:00 UTC); all bars without a window.</summary>
        private static PineBars Window(PineBars all, DateTime? start, DateTime? end)
        {
            if (start is null && end is null)
                return all;
            long from = start is { } s ? (long)(s - DateTime.UnixEpoch).TotalMilliseconds : long.MinValue;
            long to = end is { } e ? (long)(e.AddDays(1) - DateTime.UnixEpoch).TotalMilliseconds : long.MaxValue;
            var bars = new PineBars();
            for (int i = 0; i < all.Count; i++)
                if (all.Time[i] >= from && all.Time[i] < to)
                    bars.Add(all.Time[i], all.TimeClose[i], all.Open[i], all.High[i], all.Low[i], all.Close[i], all.Volume[i]);
            if (bars.Count == 0)
                throw new ArgumentException($"[PINEHOST] no bar of the chart opens between {start:yyyy-MM-dd} and {end:yyyy-MM-dd}.");
            return bars;
        }

        /// <summary>The emulator's equity on its intrabar path (open, the two extremes, the close, the close after the
        /// script's fills). The open and the extremes carry the bar's open time, the close points its close time.</summary>
        private void Sample(int bar, int point, double price, double equity)
        {
            long ms = point <= 2 ? _bars.Time[bar] : _bars.TimeClose[bar];
            _watermark.Sample(equity, TradingViewBar.Utc(ms));
#if TDSCOMMONS_COFU
            _cofu.Sample(equity, TradingViewBar.Utc(ms));
#endif
            _closeEquity[bar] = equity;
            if (!(equity >= _barMinEquity[bar]))
                _barMinEquity[bar] = equity;
            if (!(equity <= _barMaxEquity[bar]))
                _barMaxEquity[bar] = equity;
        }

        /// <summary>Every entry and exit of the emulator's trades as a fill. A partly closed trade is split into a closed
        /// and an open trade with the same entry, so their entries add up to the entry fill.</summary>
        private void CollectFills()
        {
            var fills = new List<PineFill>();
            foreach (var t in _strategy.ClosedTrades.Concat(_strategy.OpenTrades))
            {
                fills.Add(new PineFill(t.EntryBar, t.EntryTime, TradingViewBar.Exact(t.Size), TradingViewBar.Exact(t.EntryPrice),
                    TradingViewBar.Exact(t.EntryCommission), "entry " + t.EntryId));
                if (t.ExitBar >= 0)
                    fills.Add(new PineFill(t.ExitBar, t.ExitTime, -TradingViewBar.Exact(t.Size), TradingViewBar.Exact(t.ExitPrice),
                        TradingViewBar.Exact(t.ExitCommission), "exit " + t.ExitId));
            }
            foreach (var f in fills.Where(f => f.Quantity != 0).OrderBy(f => f.Bar).ThenBy(f => f.TimeMs))
            {
                if (!_fillsOfBar.TryGetValue(f.Bar, out var list))
                    _fillsOfBar[f.Bar] = list = new List<int>();
                list.Add(_fills.Count);
                _fills.Add(f);
            }
        }

        /// <summary>The emulator's fill a mirrored order stands for, from its tag; null for an order without such a tag.</summary>
        private PineFill? TryFillOf(Order order)
        {
            string tag = order.Tag ?? "";
            if (!tag.StartsWith(TagPrefix, StringComparison.Ordinal))
                return null;
            int space = tag.IndexOf(' ', TagPrefix.Length);
            return int.TryParse(tag.AsSpan(TagPrefix.Length, (space < 0 ? tag.Length : space) - TagPrefix.Length), NumberStyles.None,
                    CultureInfo.InvariantCulture, out int n) && n >= 0 && n < _fills.Count ? _fills[n] : null;
        }

        /// <summary>The emulator's fill a mirrored order stands for; any other order placed is a fault of the host.</summary>
        internal PineFill FillOf(Order order) => TryFillOf(order)
            ?? throw new InvalidOperationException($"[PINEHOST] order {order.Id} '{order.Tag}' is not a mirrored fill; the host places no other orders.");

        /// <summary>
        /// The fee of an order: a mirrored fill's commission as the emulator charged it. Lean also asks for the fee of
        /// orders it never places (id 0: the estimated cost of closing the holdings in its unrealized profit); those
        /// get the strategy's commission rule at the order's quantity and the security's price. TradingView's open
        /// profit and equity leave the exit commission out until the exit, and so does Lean's portfolio value.
        /// </summary>
        internal decimal FeeOf(Order order, Security security)
        {
            if (TryFillOf(order) is { } fill)
                return fill.Commission;
            if (order.Id == 0)
                return TradingViewBar.Exact(_strategy.Commission((double)order.Quantity, (double)security.Price));
            throw new InvalidOperationException($"[PINEHOST] order {order.Id} '{order.Tag}' is not a mirrored fill; the host places no other orders.");
        }

        public override void OnData(Slice slice)
        {
            if (!slice.Get<TradingViewBar>().TryGetValue(_symbol, out var bar))
                return;
            int i = bar.BarIndex;
            if (i != _nextBar)
                throw new InvalidOperationException($"[PINEHOST] Lean delivered bar {i} (opening {bar.OpenTime:yyyy-MM-dd HH:mm}Z) where bar {_nextBar} was due. No fallback.");
            var close = TradingViewBar.Utc(_bars.TimeClose[i]);
            if (bar.Time != close || bar.OpenTime != TradingViewBar.Utc(_bars.Time[i]) || UtcTime != close)
                throw new InvalidOperationException($"[PINEHOST] bar {i} came as {bar.OpenTime:yyyy-MM-dd HH:mm}-{bar.Time:yyyy-MM-dd HH:mm}Z at "
                    + $"{UtcTime:yyyy-MM-dd HH:mm}Z, not as the run's {_bars.Time[i]}-{_bars.TimeClose[i]} at its close. No fallback.");
            _nextBar++;
            if (_fillsOfBar.TryGetValue(i, out var fills))
                foreach (int n in fills)
                {
                    var f = _fills[n];
                    var ticket = MarketOrder(_symbol, f.Quantity, asynchronous: false, tag: $"{TagPrefix}{n} {f.What}");
                    if (ticket.Status != OrderStatus.Filled)
                        throw new InvalidOperationException($"[PINEHOST] the mirrored fill {n} ({f.What}, {f.Quantity} at {f.Price}) on bar {i} "
                            + $"ended {ticket.Status}: {ticket.SubmitRequest.Response.ErrorMessage}. No fallback.");
                    _position += f.Quantity;
                }
            var holding = Portfolio[_symbol].Quantity;
            if (holding != _position)
                throw new InvalidOperationException($"[PINEHOST] bar {i} ({bar.EndTime:yyyy-MM-dd HH:mm}Z): Lean holds {holding}, the emulator {_position}. No fallback.");
            double lean = (double)Portfolio.TotalPortfolioValue, emulator = _closeEquity[i];
            double difference = Math.Abs(lean - emulator);
            _maxEquityDifference = Math.Max(_maxEquityDifference, difference);
            if (!(difference <= 1e-6 * Math.Max(1, Math.Abs(emulator))))
                throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
                    "[PINEHOST] bar {0} ({1:yyyy-MM-dd HH:mm}Z): Lean's equity {2} differs from the emulator's {3} by {4}. No fallback.",
                    i, bar.EndTime, lean, emulator, difference));
        }

        public override void OnEndOfAlgorithm()
        {
            if (_nextBar != _bars.Count)
                throw new InvalidOperationException($"[PINEHOST] Lean delivered {_nextBar} of the chart's {_bars.Count} bars. No fallback.");
            string currency = _strategy.AccountCurrency;
            var folder = QuantConnect.Configuration.Config.Get("results-destination-folder", Directory.GetCurrentDirectory());
            Directory.CreateDirectory(folder);
            var path = Path.Combine(folder, $"{_scriptName}-{_symbol.Value}-trades.csv");
            var tmp = path + ".tmp";
            File.WriteAllText(tmp, _strategy.TradeListCsv());
            File.Move(tmp, path, overwrite: true);
            var ic = CultureInfo.InvariantCulture;
            Log(string.Format(ic, "[PINEHOST] {0} closed and {1} open trades, {2} fills mirrored; net profit {3} {4}; equity {5} {4} "
                + "(Lean {6}, largest difference over the bars {7})", _strategy.ClosedTrades.Count, _strategy.OpenTrades.Count, _fills.Count,
                _strategy.NetProfit, currency, _strategy.Equity, Portfolio.TotalPortfolioValue, _maxEquityDifference));
            Log("[PINEHOST] " + _watermark.Summary(currency) + " (on the emulator's intrabar path)");
            Log(string.Format(ic, "[PINEHOST] TradingView's max drawdown {0} {1} ({2} %), max run-up {3} {1}", _strategy.MaxDrawdown, currency,
                _strategy.MaxDrawdownPercent, _strategy.MaxRunup));
            Ratios(currency);
            Log($"[PINEHOST] trade list: {path}");
            if (_reportPath.Length > 0)
            {
                PineReport.Write(_reportPath, _scriptPath, _barsPath, _scriptName, _run.Symbol.TickerId, _period, currency, _bars, _strategy,
                    _watermark, _ratios, _runInputs, _closeEquity, _barMinEquity, _barMaxEquity);
                Log($"[PINEHOST] report: {_reportPath}");
            }
        }

        /// <summary>Calmar, Sharpe, Sortino and the goal fitness of the run: TdsCommons' formulas (CoFu.Ratios.cs, the equity
        /// watermark's daily return series and QuantroFitness.cs, linked, never copied) on the emulator's intrabar equity
        /// path and its closed trades.</summary>
        private void Ratios(string currency)
        {
#if TDSCOMMONS_COFU
            var ic = CultureInfo.InvariantCulture;
            bool proportional = _sizesProportional ?? _strategy.Settings.DefaultQtyType == "percent_of_equity";
            double drawdown = _cofu.DrawdownOnStart(proportional);
            double calmar = TdsCommons.CoFu.Calmar(_strategy.NetProfit, _cofu.TradingDays, drawdown);
            var daily = _cofu.DailyRatios();
            Log(string.Format(ic, "[PINEHOST] Calmar {0}, Sharpe {1}, Sortino {2} (CoFu: net profit {3} {4} over {5} trading days of "
                + "{6:F2} a year, equity drawdown on the start balance {7} {4} with sizes {8}; Sharpe and Sortino of the daily equity "
                + "P&L, Mon-Fri cuts at 17:00 New York, x sqrt({6:F2}))", Text(calmar), Text(daily.Sharpe), Text(daily.Sortino),
                _strategy.NetProfit, currency, _cofu.TradingDays, TdsCommons.CoFu.TradingDaysPerYear, drawdown,
                proportional ? "proportional to the equity" : "fixed"));
            Log("[PINEHOST] " + _cofu.CalmarLine(proportional, currency));
            Log("[PINEHOST] " + _cofu.RatiosLine());
            Statistic("CoFu Calmar", calmar);
            Statistic("CoFu Sharpe", daily.Sharpe);
            Statistic("CoFu Sortino", daily.Sortino);

            // QuantroFitness' goal fitness: the evenness of the balance curve plus smaller terms for Calmar and winners per month
            var trades = _strategy.ClosedTrades;
            var entries = trades.Select(t => TradingViewBar.Utc((long)t.EntryTime)).ToArray();
            var exits = trades.Select(t => TradingViewBar.Utc((long)t.ExitTime)).ToArray();
            var profits = trades.Select(t => t.Profit).ToArray();
            double evenness = TdsCommons.QuantroFitness.EvennessPearson(entries, exits, profits, _strategy.Settings.InitialCapital);
            double winners = TdsCommons.QuantroFitness.WinnersPerMonth(entries, exits, profits);
            double goal = TdsCommons.QuantroFitness.GoalFitness(evenness, calmar, winners, trades.Count, _cofu.TradingDays);
            Log(string.Format(ic, "[PINEHOST] goal fitness {0} (QuantroFitness.GoalFitness: evenness {1}, Calmar {2}, winners per month {3}; "
                + "{4} closed trades in {5} trading days, at least {6} needed, a verdict on one set needs {7})", Text(goal), Text(evenness),
                Text(calmar), Text(winners), trades.Count, _cofu.TradingDays, TdsCommons.QuantroFitness.MinTrades(_cofu.TradingDays),
                TdsCommons.QuantroFitness.MinVerdictTrades));
            if (!TdsCommons.QuantroFitness.HasMinTrades(trades.Count, _cofu.TradingDays))
                Log("[PINEHOST] " + TdsCommons.QuantroFitness.MinTradesLine(trades.Count, _cofu.TradingDays));
            Statistic("Evenness", evenness);
            Statistic("Winners Per Month", winners);
            Statistic("Goal Fitness", goal);
            // the daily equity P&L with each period's cut, for a reader that joins the test windows of a walk-forward
            var periods = _cofu.Returns.DailyPeriodList()
                .Select(p => new RunPeriod((long)(p.EndUtc - DateTime.UnixEpoch).TotalMilliseconds, p.Pnl, p.Open)).ToList();
            _ratios = new RunRatios(true, proportional, drawdown, calmar, daily.Sharpe, daily.Sortino, evenness, winners, goal,
                _cofu.TradingDays, periods);
#else
            Log("[PINEHOST] Calmar, Sharpe, Sortino and the goal fitness: not available, the host was built without TdsCommons (src/Pine/README.md, Lean host)");
#endif
        }

        private static string Text(double value) => double.IsNaN(value) ? "not defined" : value.ToString("R", CultureInfo.InvariantCulture);

        /// <summary>A ratio as a Lean summary statistic; a ratio that is not defined (NaN) is left out, so an optimizer
        /// that targets it does not rank the run.</summary>
        private void Statistic(string name, double value)
        {
            if (double.IsNaN(value) || double.IsInfinity(value))
                Log($"[PINEHOST] summary statistic '{name}' left out: not defined");
            else
                SetSummaryStatistic(name, value);
        }

        /// <summary>Fills a mirrored market order at the emulator's price, completely, at the time Lean places it.</summary>
        private sealed class MirrorFillModel : FillModel
        {
            private readonly PineScriptAlgorithm _host;

            public MirrorFillModel(PineScriptAlgorithm host) => _host = host;

            public override OrderEvent MarketFill(Security asset, MarketOrder order)
            {
                var fill = _host.FillOf(order);
                var utc = asset.LocalTime.ConvertToUtc(asset.Exchange.TimeZone);
                return new OrderEvent(order, utc, OrderFee.Zero)
                {
                    FillPrice = fill.Price,
                    FillQuantity = order.Quantity,
                    Status = OrderStatus.Filled,
                };
            }
        }

        /// <summary>Charges a mirrored order the emulator's commission of that fill.</summary>
        private sealed class MirrorFeeModel : FeeModel
        {
            private readonly PineScriptAlgorithm _host;

            public MirrorFeeModel(PineScriptAlgorithm host) => _host = host;

            public override OrderFee GetOrderFee(OrderFeeParameters parameters) =>
                new OrderFee(new CashAmount(_host.FeeOf(parameters.Order, parameters.Security), _host.AccountCurrency));
        }
    }
}
