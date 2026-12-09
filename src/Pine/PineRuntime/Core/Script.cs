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
    /// The base of every compiled script. The code generator emits a subclass: the declaration statement goes into
    /// <see cref="Declare"/>, the global scope into <see cref="OnBar"/>, the recording of built-in variables whose
    /// history the script reads into <see cref="EndBar"/>. Every call site's state is allocated when the instance is
    /// created, so a new instance is a fresh run (a request.security() context runs its own instance).
    /// </summary>
    public abstract class PineScript
    {
        public PineContext C = null!;

        public virtual void Declare() { }

        public abstract void OnBar();

        public virtual void EndBar() { }
    }

    /// <summary>A runtime error with the bar it happened on, as TradingView reports "Error on bar N".</summary>
    public sealed class PineRunException : Exception
    {
        public int Bar { get; }

        public PineRunException(int bar, Exception inner) : base($"Error on bar {bar}: {inner.Message}", inner) => Bar = bar;
    }

    public sealed partial class PineContext
    {
        /// <summary>Makes a new instance of the script (for request.security() contexts).</summary>
        public Func<PineScript>? Factory { get; init; }

        /// <summary>The chart type of the bars: "" (candles) or "heikinashi".</summary>
        public string ChartType { get; init; } = "";

        /// <summary>The most loop iterations one bar may run. TradingView stops a loop that runs longer than its time
        /// limit ("Loop takes too long to execute"); this engine counts iterations instead, so the limit is a safety
        /// net against endless loops, not TradingView's rule (not measured yet).</summary>
        public long MaxLoopSteps { get; set; } = 10_000_000;

        /// <summary>When set, a run still going at that time (UTC) stops with <see cref="PineTimeLimitException"/>.</summary>
        public DateTime? Deadline { get; set; }

        private long _loopSteps;

        /// <summary>The start or the step of a `for` loop. An na `to` prevents iteration (user manual v5 and v6,
        /// Language / Loops: "the header's final counter value is na, which prevents iteration", read 09.12.2026; the
        /// generated code compares the counter with it, which is false for na). How many iterations a loop with an na
        /// `from` or `by` runs is not documented and not measured on TradingView yet: such a loop is refused, not run
        /// zero times.</summary>
        public double LoopBound(double value) => double.IsNaN(value)
            ? throw new PineNotSupportedException("a for loop with an na start or step (TradingView's iteration count is not measured yet)")
            : value;

        /// <summary>Called by the generated code at the start of every loop iteration.</summary>
        public void LoopStep()
        {
            if (++_loopSteps > MaxLoopSteps)
                throw new PineRuntimeException($"A loop ran more than {MaxLoopSteps} iterations on one bar.");
            if ((_loopSteps & 0xFFFF) == 0)
                CheckDeadline();
        }

        internal void StartBarSteps()
        {
            _loopSteps = 0;
            CheckDeadline();
        }

        private void CheckDeadline()
        {
            if (Deadline is DateTime d && DateTime.UtcNow > d)
                throw new PineTimeLimitException($"The run passed its time limit on bar {Bar}.");
        }

        // Exchange-session bounds in minutes after local midnight, from syminfo.session hours ("0930-1600").
        internal (int Start, int End) SessionMinutes
        {
            get
            {
                var h = Symbol.SessionHours;
                if (h.Length >= 9 && h[4] == '-'
                    && int.TryParse(h.AsSpan(0, 4), NumberStyles.None, CultureInfo.InvariantCulture, out int a)
                    && int.TryParse(h.AsSpan(5, 4), NumberStyles.None, CultureInfo.InvariantCulture, out int b))
                {
                    int start = a / 100 * 60 + a % 100, end = b / 100 * 60 + b % 100;
                    return (start, end <= start ? end + 1440 : end);
                }
                return (0, 1440);
            }
        }
    }

    /// <summary>Runs a compiled script over bars.</summary>
    public static class PineRunner
    {
        /// <summary>Runs the script from the first to the last bar and returns the context with the outputs and the
        /// strategy's trades. A runtime error stops the run with <see cref="PineRunException"/>.</summary>
        public static PineContext Run(Func<PineScript> factory, PineBars bars, PineSymbol symbol, PineTimeframe? timeframe = null,
            int version = 6, IReadOnlyDictionary<string, object?>? inputs = null, bool recordPlots = true, TimeSpan? timeLimit = null,
            bool skipUnneededRequests = true, PineFeeds? feeds = null, Action<PineContext>? declared = null)
        {
            var tf = timeframe ?? PineTimeframe.Infer(bars);
            var zone = PineContext.FindZone(symbol.Timezone);
            var c = new PineContext(zone) { Bars = bars, Timeframe = tf, Symbol = symbol, Version = version, Factory = factory };
            c.SkipUnneededRequests = skipUnneededRequests;
            c.Feeds = feeds;
            PineCalendar.FillTimeClose(c);
            c.Out.RecordPlots = recordPlots;
            if (timeLimit is TimeSpan limit)
                c.Deadline = DateTime.UtcNow + limit;
            if (inputs is not null)
                foreach (var kv in inputs)
                    c.InputValues[kv.Key] = kv.Value;
            CallState.Restart();
            var script = factory();
            Execute(c, script, s => s.OnBar(), declared);
            return c;
        }

        /// <summary>Declares the script, calls <paramref name="declared"/> (a host attaching itself to the strategy
        /// the declaration made), then runs <paramref name="perBar"/> on every bar with the strategy's fills before and
        /// its bookkeeping after.</summary>
        internal static void Execute(PineContext c, PineScript script, Action<PineScript> perBar, Action<PineContext>? declared = null)
        {
            script.C = c;
            script.Declare();
            declared?.Invoke(c);
            int i = 0;
            try
            {
                for (i = 0; i < c.Bars.Count; i++)
                {
                    c.Bar = i;
                    c.StartBarSteps();
                    c.Out.BeginBar();
                    c.Strategy?.ProcessBar();
                    perBar(script);
                    script.EndBar();
                    c.Strategy?.EndBar();
                }
            }
            catch (PineRuntimeException e)
            {
                throw new PineRunException(i, e);
            }
        }
    }

    /// <summary>Periods of a timeframe in the exchange's time zone: which bars belong to one higher-timeframe bar,
    /// and the close time of each bar.</summary>
    public static class PineCalendar
    {
        private static readonly DateTime Monday = new DateTime(1970, 1, 5);

        /// <summary>
        /// The period of timeframe <paramref name="tf"/> the bar opening at <paramref name="timeMs"/> belongs to.
        /// Days are calendar days in the exchange time zone (the session of an equity lies within one day); weeks
        /// start on Monday; months are calendar months, multiples counted from January (3M = quarters); intraday
        /// periods are counted from the session start of the day, as an equity's 60-minute bars start at 09:30.
        /// </summary>
        public static long PeriodKey(PineContext c, long timeMs, PineTimeframe tf)
        {
            var local = c.Local(timeMs);
            long day = (long)(local.Date - DateTime.UnixEpoch.Date).TotalDays;
            int m = Math.Max(tf.Multiplier, 1);
            switch (tf.Unit)
            {
                case "D":
                    if (m != 1)
                        throw new PineNotSupportedException($"the {m}D timeframe (multi-day periods)");
                    return day;
                case "W":
                    return (long)Math.Floor((local.Date - Monday).TotalDays / 7) / m;
                case "M":
                    return (local.Year * 12L + local.Month - 1) / m;
                case "T":
                    throw new PineNotSupportedException("tick timeframes");
                default:
                    double sinceSession = (local - local.Date).TotalSeconds - c.SessionMinutes.Start * 60.0;
                    return day * 1_000_000 + (long)Math.Floor(sinceSession / tf.Seconds);
            }
        }

        /// <summary>
        /// Fills the close time of bars that do not carry one. Intraday: the next period's start, capped at the
        /// session end. Daily: the session end of the day. Weekly and monthly: the session end of the last weekday of
        /// the period. The close time of a daily bar on TradingView is not measured yet (open point in
        /// src/Pine/README.md).
        /// </summary>
        public static void FillTimeClose(PineContext c)
        {
            var b = c.Bars;
            var tf = c.Timeframe;
            var (start, end) = c.SessionMinutes;
            for (int i = 0; i < b.Count; i++)
            {
                if (b.TimeClose[i] != 0)
                    continue;
                var local = c.Local(b.Time[i]);
                DateTime closeLocal;
                if (tf.IsIntraday)
                {
                    var next = local.AddSeconds(tf.Seconds);
                    var sessionEnd = local.Date.AddMinutes(end);
                    closeLocal = local < sessionEnd && next > sessionEnd ? sessionEnd : next;
                }
                else
                {
                    var last = local.Date;
                    if (tf.IsWeekly)
                    {
                        int toFriday = ((int)DayOfWeek.Friday - (int)last.DayOfWeek + 7) % 7;
                        last = last.AddDays(toFriday + 7 * (Math.Max(tf.Multiplier, 1) - 1));
                    }
                    else if (tf.IsMonthly)
                    {
                        last = new DateTime(last.Year, last.Month, 1).AddMonths(Math.Max(tf.Multiplier, 1)).AddDays(-1);
                        while (last.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday)
                            last = last.AddDays(-1);
                    }
                    closeLocal = last.AddMinutes(end);
                }
                b.TimeClose[i] = ToUtcMs(c, closeLocal);
            }
        }

        public static long ToUtcMs(PineContext c, DateTime local)
        {
            var utc = TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(local, DateTimeKind.Unspecified), c.Zone);
            return (long)(utc - DateTime.UnixEpoch).TotalMilliseconds;
        }

        /// <summary>Bars of a higher timeframe built from the context's bars: open of the first, highest high, lowest
        /// low, close of the last, summed volume; time of the first bar, close time of the last.</summary>
        public static PineBars Aggregate(PineContext c, PineTimeframe tf)
        {
            var src = c.Bars;
            var dst = PineBars.Create(Math.Max(1, src.Count / 4));
            long key = long.MinValue;
            for (int i = 0; i < src.Count; i++)
            {
                long k = PeriodKey(c, src.Time[i], tf);
                if (k != key || dst.Count == 0)
                {
                    dst.Add(src.Time[i], src.TimeClose[i], src.Open[i], src.High[i], src.Low[i], src.Close[i], src.Volume[i]);
                    key = k;
                    continue;
                }
                int j = dst.Count - 1;
                dst.High[j] = Math.Max(dst.High[j], src.High[i]);
                dst.Low[j] = Math.Min(dst.Low[j], src.Low[i]);
                dst.Close[j] = src.Close[i];
                dst.Volume[j] += src.Volume[i];
                dst.TimeClose[j] = src.TimeClose[i];
            }
            return dst;
        }

        /// <summary>Heikin Ashi bars of <paramref name="src"/> by the textbook definition: close = ohlc4, open = the
        /// mean of the previous Heikin Ashi open and close (the first: the mean of open and close), high and low
        /// widened to include them. TradingView's seed of the first bar is not measured yet.</summary>
        public static PineBars HeikinAshi(PineBars src)
        {
            var dst = PineBars.Create(src.Count);
            double prevOpen = double.NaN, prevClose = double.NaN;
            for (int i = 0; i < src.Count; i++)
            {
                double c = (src.Open[i] + src.High[i] + src.Low[i] + src.Close[i]) / 4;
                double o = i == 0 ? (src.Open[i] + src.Close[i]) / 2 : (prevOpen + prevClose) / 2;
                dst.Add(src.Time[i], src.TimeClose[i], o, Math.Max(src.High[i], Math.Max(o, c)), Math.Min(src.Low[i], Math.Min(o, c)), c, src.Volume[i]);
                prevOpen = o;
                prevClose = c;
            }
            return dst;
        }

        /// <summary>The last index j with a[j] &lt;= value, or -1.</summary>
        public static int LastAtOrBefore(long[] a, int count, long value)
        {
            int lo = 0, hi = count - 1, found = -1;
            while (lo <= hi)
            {
                int mid = (lo + hi) >> 1;
                if (a[mid] <= value)
                {
                    found = mid;
                    lo = mid + 1;
                }
                else
                    hi = mid - 1;
            }
            return found;
        }
    }
}
