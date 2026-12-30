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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    // request.*, time(), time_close(), timeframe.change() and the ta.* variables.
    //
    // request.security() evaluates its expression in another context. TradingView evaluates the expression of every
    // call site on every bar of the requested context, with only the code before the call that it depends on, also on
    // the chart's own symbol and timeframe (user manual, Other timeframes and data: "Declared variables", "Dynamic
    // requests"; RequestPlan and RequestFlow in the compiler). So every call site requests a context of its own per
    // target, shared with the call sites of its group: the target's bars (built from the run's feeds, or the
    // requesting context's own bars) and a new instance of the script that runs there only the global statements of
    // the group's slices (PineContext.Runs). Each member records its expression's value per bar under its call
    // site's number (CallState.Id), whatever timeframe its arguments name there: a call site evaluated apart before
    // its statement on every bar (PineContext.Record), any other where its call runs; the requesting context refuses
    // the value of a bar on which such a call did not run (TradingView would have one). To the requested context's
    // own code a call returns, when it names the context's own symbol and timeframe, the value its member recorded
    // (request.security_lower_tf: an array of that one value), else the value of a nested request (user manual,
    // "Nested requests": a nested call "inherits that request.*() call's ticker ID or timeframe information"), and the
    // expression's value in this context when its value reaches no expression the context records: TradingView
    // evaluates nested requests only where "their expression arguments depend on" them, and only code TradingView does
    // not run there reads the value. A statement of the slice runs as a whole with all of its blocks,
    // and every user function as a whole; that gives the same values for the code the expression depends on, because
    // the rest cannot change them - except through side effects, which a requested context does not have here (no
    // plots, drawings, alerts or logs reach the chart; orders go to the context's own emulator, which nothing reads
    // back). A runtime error in a requested context is refused: it may come from the part of such a statement or
    // function the expression does not depend on, which TradingView does not run there. The chart reads the values back:
    // - lookahead_off: the value of the last requested bar that has closed by the close of the chart bar, so a
    //   higher-timeframe value changes on the chart bar that completes the period (historical bars do not repaint);
    // - lookahead_on: the value of the requested bar the chart bar opens in (it sees that bar's close in advance);
    // - gaps_on: na on chart bars where that requested bar is the same as on the previous chart bar.
    // That rule is the documented behaviour of barmerge.lookahead_on/off on historical bars; the exact timing is an
    // open point until it is compared with a TradingView export (src/Pine/README.md).
    // A requested context below the requesting context's timeframe but not below the chart's (the chart's daily bars
    // requested inside a weekly context) is built from the chart's bars like any other; on a requesting bar it reads
    // the first of its bars in that period with lookahead_on and the last with lookahead_off, which is what the two
    // rules above give and what TradingView documents for lower timeframes ("When using barmerge.lookahead_on, it will
    // return the first available intrabar from the chart period. When using barmerge.lookahead_off, it will return
    // the last intrabar", Other timeframes and data, Lower timeframes). Where the requested bars are a lower timeframe
    // than the requesting context's, lookahead_on reads the first of them that opens in the requesting bar (the last
    // one before it when none does; not measured) and lookahead_off the last one that has closed by its close.
    // The bars of a requested symbol and timeframe come from the run's feeds (PineFeeds; the chart's bars are one):
    // the feed of that symbol and timeframe, else built from the feed of that symbol with the highest lower timeframe
    // that builds it, never from another requested context's bars. A symbol, timeframe, session or adjustment modifier
    // or currency conversion no feed serves is refused.
    // request.security_lower_tf() runs the same requested context and returns, per requesting bar, the values of the
    // requested bars that open at or after the bar's open and close by its close (TradingView: "an array containing
    // one element for each intrabar"); TradingView's cap of the intrabars it loads (calc_bars_count, 100,000 by
    // default) is not applied, so the first requesting bars of a long run may get intrabars TradingView would not
    // have.
    public static partial class P
    {
        /// <summary>Contexts nested deeper than this (a request inside a requested context, and so on) are refused:
        /// a chart type that alternates would otherwise nest without end.</summary>
        private const int MaxSecurityDepth = 4;

        /// <param name="site">The call site's number in the compiler's <see cref="RequestPlan"/>.</param>
        /// <param name="evaluated">True when the generated code evaluates the expression apart, before the call's
        /// statement (<see cref="PineContext.Record"/>); the call itself then never evaluates it.</param>
        public static T request_security<T>(PineContext C, CallState cs, string symbol, string timeframe, Func<T> expression,
            string gaps = "gaps_off", string lookahead = "lookahead_off", bool ignore_invalid_symbol = false, string currency = null!,
            double calc_bars_count = double.NaN, int site = -1, bool evaluated = false)
        {
            const string fn = "request.security";
            if (C.Capturing is { } capturing)
            {
                bool member = C.Evaluates(site);
                T value = member ? capturing.Evaluate(cs, C.Bar, C.Bars.Count, expression, evaluated) : default!;
                // A call whose value reaches no expression this context records needs no nested request: it returns
                // the expression's value in this context. Only code TradingView does not run here reads it (code after
                // the call); an na would stop that code on what TradingView never evaluates.
                if (!C.FeedsSite(site))
                    return TryTarget(C, symbol, timeframe, currency, out _, out _)
                        ? member ? value : expression()
                        : Na<T>.Value;
                if (Target(C, symbol, timeframe, currency, fn) is not { } own)
                    return Na<T>.Value;
                if (member && own.IsOwn(C))
                    return value;
                return Read<T>(C, cs, site, own, gaps, lookahead, fn);
            }
            return Target(C, symbol, timeframe, currency, fn) is { } target ? Read<T>(C, cs, site, target, gaps, lookahead, fn) : Na<T>.Value;
        }

        private static T Read<T>(PineContext C, CallState cs, int site, RequestTarget target, string gaps, string lookahead, string fn)
        {
            bool ahead = lookahead == "lookahead_on";
            bool higher = target.Timeframe.Seconds > C.Timeframe.Seconds;
            if (ahead && higher && C.Chart.LiveRequests)
                return ReadLive<T>(C, cs, site, target, gaps, fn);
            var run = Run(C, target, site, fn);
            var child = run.Child;
            int j = Lookup(C, child, C.Bar, ahead);
            if (j < 0)
                return Na<T>.Value;
            if (gaps == "gaps_on" && C.Bar > 0 && Lookup(C, child, C.Bar - 1, ahead) == j)
                return Na<T>.Value;
            return run.Value<T>(cs.Id, j, fn);
        }

        /// <summary>
        /// [LIVE-REQUESTS] lookahead_on of a higher timeframe as real time answers it: the expression's value on the
        /// requested bar as it stands at the close of the chart bar - its open, the highest and lowest price so far, the
        /// chart bar's close - with the bars before it finished. An expression with an offset (close[1]) gives the same as
        /// on history, one without loses the look at a price that is still to come.
        /// </summary>
        private static T ReadLive<T>(PineContext C, CallState cs, int site, RequestTarget target, string gaps, string fn)
        {
            if (!ReferenceEquals(C, C.Chart))
                throw new PineNotSupportedException($"{fn} with lookahead_on inside a requested context, read live");
            var run = Run(C, target, site, fn, live: true);
            int j = Lookup(C, run.Child, C.Bar, ahead: true);
            if (j < 0 || gaps == "gaps_on" && C.Bar > 0 && Lookup(C, run.Child, C.Bar - 1, ahead: true) == j)
                return Na<T>.Value;
            return run.LiveValue<T>(cs.Id, C.Bar, fn);
        }

        /// <summary>The bars that show how far a bar of the target has come at the close of a chart bar: the chart's own for its
        /// symbol, else the feed of that symbol with the highest timeframe that is not above the chart's; null without one.</summary>
        private static PineBars? LiveParts(PineContext C, RequestTarget target)
        {
            if (target.Symbol.TickerId == C.Symbol.TickerId)
                return C.Bars;
            PineFeeds.Feed? best = null;
            if (C.Feeds is { } feeds)
                foreach (var f in feeds.All)
                    if (f.Symbol.TickerId == target.Symbol.TickerId && f.Timeframe.Seconds <= C.Timeframe.Seconds
                        && (best is null || f.Timeframe.Seconds > best.Timeframe.Seconds))
                        best = f;
            return best?.Bars;
        }

        /// <summary>The executions of a requested context on its bar <paramref name="j"/> while that bar is not finished, one
        /// per chart bar that opens in it, from the script's state at the bar's start; the state and the finished bar are
        /// back afterwards. A chart bar before the first trade of the requested bar reads the bar before it.</summary>
        private static void Develop(PineContext C, SecurityRun run, PineScript script, PineBars? parts, bool heikinAshi, int j, ref int bar, ref int part)
        {
            var child = run.Child;
            var b = child.Bars;
            long until = j + 1 < b.Count ? b.Time[j + 1] : long.MaxValue;
            var (open, high, low, close, volume) = (b.Open[j], b.High[j], b.Low[j], b.Close[j], b.Volume[j]);
            double o = double.NaN, h = double.NaN, l = double.NaN, c = double.NaN, v = 0;
            PineStateSnapshot? snapshot = null;
            var outer = PineDrawing.Journal;
            try
            {
                for (; bar < C.Bars.Count && C.Bars.Time[bar] < until; bar++)
                {
                    if (C.Bars.Time[bar] < b.Time[j])
                        continue;   // before the first requested bar: Lookup finds none
                    for (; parts is not null && part < parts.Count && parts.TimeClose[part] <= C.Bars.TimeClose[bar]; part++)
                    {
                        if (parts.Time[part] < b.Time[j])
                            continue;
                        if (double.IsNaN(o))
                            (o, h, l) = (parts.Open[part], parts.High[part], parts.Low[part]);
                        h = Math.Max(h, parts.High[part]);
                        l = Math.Min(l, parts.Low[part]);
                        c = parts.Close[part];
                        v += parts.Volume[part];
                    }
                    if (double.IsNaN(o))
                    {
                        run.CopyLive(bar, j - 1, C.Bars.Count);
                        continue;
                    }
                    if (snapshot is null)
                        PineDrawing.Journal = snapshot = PineStateSnapshot.Save(script, child.Out);
                    else
                        snapshot.Restore();
                    (b.Open[j], b.High[j], b.Low[j], b.Close[j], b.Volume[j]) = (o, h, l, c, v);
                    if (heikinAshi)
                    {
                        b.Close[j] = (o + h + l + c) / 4;
                        b.Open[j] = j == 0 ? (o + c) / 2 : (b.Open[j - 1] + b.Close[j - 1]) / 2;
                        b.High[j] = Math.Max(h, Math.Max(b.Open[j], b.Close[j]));
                        b.Low[j] = Math.Min(l, Math.Min(b.Open[j], b.Close[j]));
                    }
                    child.ForgetTaVariables();
                    child.StartBarSteps();
                    child.Out.BeginBar();
                    (run.LiveBar, run.LiveCount) = (bar, C.Bars.Count);
                    try
                    {
                        script.OnBar();
                    }
                    finally
                    {
                        run.LiveBar = -1;
                    }
                }
                snapshot?.Restore();
            }
            finally
            {
                PineDrawing.Journal = outer;
                (b.Open[j], b.High[j], b.Low[j], b.Close[j], b.Volume[j]) = (open, high, low, close, volume);
                child.ForgetTaVariables();
            }
        }

        /// <summary>The values of the requested bars inside the current bar, one per bar (see the notes above).</summary>
        public static PineArray<T> request_security_lower_tf<T>(PineContext C, CallState cs, string symbol, string timeframe, Func<T> expression,
            bool ignore_invalid_symbol = false, string currency = null!, bool ignore_invalid_timeframe = false,
            double calc_bars_count = double.NaN, int site = -1, bool evaluated = false)
        {
            const string fn = "request.security_lower_tf";
            T value = default!;
            bool member = false;
            if (C.Capturing is { } capturing)
            {
                if (C.Evaluates(site))
                {
                    value = capturing.Evaluate(cs, C.Bar, C.Bars.Count, expression, evaluated);
                    member = true;
                }
                if (!C.FeedsSite(site))
                    return TryTarget(C, symbol, timeframe, currency, out _, out _)
                        ? new PineArray<T>(new[] { member ? value : expression() })
                        : null!;
            }
            if (Target(C, symbol, timeframe, currency, fn) is not { } target)
                return new PineArray<T>();
            if (target.Timeframe.Seconds > C.Timeframe.Seconds)
            {
                if (ignore_invalid_timeframe)
                    return null!;
                throw new PineRuntimeException($"request.security_lower_tf on {target.Timeframe.Period(C.Version)}, a higher timeframe than {C.Timeframe.Period(C.Version)}.");
            }
            if (member && target.IsOwn(C))
                return new PineArray<T>(new[] { value });
            var run = Run(C, target, site, fn);
            var result = new PineArray<T>();
            var bars = run.Child.Bars;
            long open = C.Bars.Time[C.Bar], close = C.Bars.TimeClose[C.Bar];
            for (int k = Math.Max(0, PineCalendar.LastAtOrBefore(bars.Time, bars.Count, open - 1) + 1); k < bars.Count && bars.TimeClose[k] <= close; k++)
                result.Items.Add(run.Value<T>(cs.Id, k, fn));
            return result;
        }

        private static int Lookup(PineContext C, PineContext child, int bar, bool ahead)
        {
            var b = child.Bars;
            long open = C.Bars.Time[bar], close = C.Bars.TimeClose[bar];
            if (C.Capturing is { LiveBar: >= 0 } unfinished && bar == C.Bar)
                close = C.Chart.Bars.TimeClose[unfinished.LiveBar];   // [LIVE-REQUESTS] nothing that closes later than the chart bar
            int last = PineCalendar.LastAtOrBefore(b.TimeClose, b.Count, close);
            if (!ahead)
                return last;
            if (child.Timeframe.Seconds < C.Timeframe.Seconds)
            {
                int first = PineCalendar.LastAtOrBefore(b.Time, b.Count, open - 1) + 1;
                return first < b.Count && first <= last ? first : last;
            }
            return PineCalendar.LastAtOrBefore(b.Time, b.Count, open);
        }

        /// <summary>The requested context of a call site's group on a target, run once per run and nesting depth. What a
        /// requested context computes depends only on the script, its inputs, the run's bars and feeds, the target, the
        /// group and its depth (RunContext; its bars are the target's whoever requests it), so every requesting
        /// context at the same depth reads the same one: nested requests in a function called with several timeframes
        /// ran the same contexts again under each requesting context of a published script.</summary>
        private static SecurityRun Run(PineContext C, RequestTarget target, int site, string fn, bool live = false)
        {
            var plan = C.Plan;
            if (plan is null || site < 0 || site >= plan.Sites)
                throw new PineNotSupportedException($"{fn} without the compiler's plan of its requested context");
            if (plan.Refusal(site) is { } reason)
                throw new PineNotSupportedException($"{fn}: {reason}");
            var (group, runs, members, feeds) = plan.For(site, !C.SkipUnneededRequests);
            string key = target.Symbol.TickerId + "|" + target.Timeframe.Period(6) + "|" + target.ChartType + "|" + group
                + "|" + (C.SecurityDepth + 1).ToString(System.Globalization.CultureInfo.InvariantCulture) + (live ? "|live" : "");
            var all = C.Chart.SecurityRuns ??= new Dictionary<string, SecurityRun>(StringComparer.Ordinal);
            if (!all.TryGetValue(key, out var run))
            {
                run = RunContext(C, target, fn, runs, members, feeds, live);
                all[key] = run;
            }
            return run;
        }

        private static SecurityRun RunContext(PineContext C, RequestTarget target, string fn, bool[] runs, bool[] members, bool[]? feeds, bool live)
        {
            if (C.Factory is null)
                throw new PineNotSupportedException($"{fn} without a script factory");
            if (C.SecurityDepth >= MaxSecurityDepth)
                throw new PineNotSupportedException($"{fn} nested more than {MaxSecurityDepth} contexts deep");
            // The requesting context's own target: its own bars (a requested context of the chart's symbol and
            // timeframe, or of a requested context's).
            var bars = target.IsOwn(C) ? C.Bars : Source(C, target, fn);
            if (!target.IsOwn(C) && target.ChartType == "heikinashi")
                bars = PineCalendar.HeikinAshi(bars);
            if (live)   // its bars take the prices of the unfinished bar for a while, a feed's do not
                bars = new PineBars
                {
                    Time = bars.Time, TimeClose = bars.TimeClose, Count = bars.Count, Open = (double[])bars.Open.Clone(), High = (double[])bars.High.Clone(),
                    Low = (double[])bars.Low.Clone(), Close = (double[])bars.Close.Clone(), Volume = (double[])bars.Volume.Clone(),
                };
            var run = new SecurityRun();
            var child = new PineContext(PineContext.FindZone(target.Symbol.Timezone))
            {
                Bars = bars,
                Timeframe = target.Timeframe,
                Symbol = target.Symbol,
                Version = C.Version,
                Factory = C.Factory,
                ChartType = target.ChartType,
                IsSecurity = true,
                SecurityDepth = C.SecurityDepth + 1,
                Capturing = run,
            };
            child.Chart = C.Chart;
            child.Feeds = C.Feeds;
            child.Deadline = C.Deadline;
            child.SkipUnneededRequests = C.SkipUnneededRequests;
            child.RunSet = runs;
            child.Members = members;
            child.FeedSet = feeds;
            foreach (var kv in C.InputValues)
                child.InputValues[kv.Key] = kv.Value;
            child.Out.RecordPlots = false;
            run.Child = child;
            CallState.Restart();
            try
            {
                var script = C.Factory();
                int bar = 0, part = 0;
                var parts = live ? LiveParts(C, target) : null;
                PineRunner.Execute(child, script, s => s.OnBar(),
                    developing: live ? j => Develop(C, run, script, parts, target.ChartType == "heikinashi", j, ref bar, ref part) : null);
            }
            catch (PineRunException e)
            {
                // The context runs whole statements and whole user functions, also code the requested expressions do
                // not depend on, which TradingView does not run there; a runtime error cannot be told apart.
                throw new PineNotSupportedException(
                    $"{fn}: a runtime error in the requested context on its bar {e.Bar} ({e.InnerException?.Message}); TradingView runs there only the code the requested expression depends on, which is not separated from the rest of its statement or function yet");
            }
            return run;
        }

        /// <summary>The bars of the target: a feed of its symbol and timeframe, else built from the feed of its
        /// symbol with the highest lower timeframe that builds it (the chart's bars count as a feed).</summary>
        private static PineBars Source(PineContext C, RequestTarget target, string fn)
        {
            var chart = C.Chart;
            var candidates = new List<PineFeeds.Feed>();
            if (target.Symbol.TickerId == chart.Symbol.TickerId)
                candidates.Add(new PineFeeds.Feed { Symbol = chart.Symbol, Timeframe = chart.Timeframe, Bars = chart.Bars });
            if (C.Feeds is { } feeds)
                foreach (var f in feeds.All)
                    if (f.Symbol.TickerId == target.Symbol.TickerId)
                        candidates.Add(f);
            foreach (var f in candidates)
                if (PineFeeds.Same(f.Timeframe, target.Timeframe))
                {
                    if (f.Bars != chart.Bars)
                        lock (chart.FeedsRead)
                            chart.FeedsRead.Add(f);
                    return f.Bars;
                }
            PineFeeds.Feed? best = null;
            foreach (var f in candidates)
                if (PineFeeds.Builds(f.Timeframe, target.Timeframe) && (best is null || f.Timeframe.Seconds > best.Timeframe.Seconds))
                    best = f;
            if (best is null)
            {
                string tf = target.Timeframe.Period(C.Version);
                if (target.Symbol.TickerId == chart.Symbol.TickerId && target.Timeframe.Seconds < chart.Timeframe.Seconds
                    && candidates.TrueForAll(f => f.Timeframe.Seconds >= chart.Timeframe.Seconds))
                    throw new PineNotSupportedException(fn == "request.security_lower_tf"
                        ? "request.security_lower_tf (no lower-timeframe bars)"
                        : $"{fn} on {tf}, a lower timeframe than the chart's {chart.Timeframe.Period(C.Version)} (no lower-timeframe bars)");
                throw new PineNotSupportedException($"{fn} on {tf} of {target.Symbol.TickerId} (no bars of it in this run build that timeframe)");
            }
            if (best.Bars != chart.Bars)
                lock (chart.FeedsRead)
                    chart.FeedsRead.Add(best);
            var source = new PineContext(PineContext.FindZone(best.Symbol.Timezone)) { Bars = best.Bars, Timeframe = best.Timeframe, Symbol = best.Symbol };
            return PineCalendar.Aggregate(source, target.Timeframe);
        }

        /// <summary>What a request names: a symbol of the run, a timeframe and a chart type.</summary>
        private sealed class RequestTarget
        {
            public required PineSymbol Symbol { get; init; }
            public required PineTimeframe Timeframe { get; init; }
            public string ChartType { get; init; } = "";

            public bool IsOwn(PineContext C) =>
                Symbol.TickerId == C.Symbol.TickerId && PineFeeds.Same(Timeframe, C.Timeframe) && ChartType == C.ChartType;
        }

        /// <summary>The requested symbol, timeframe and chart type; refuses what the run has no data for. [ASSUME] null = the
        /// run has no bars of the symbol or none that build the timeframe, and the request answers na (what TradingView
        /// answers for a symbol it does not know when the call says ignore_invalid_symbol).</summary>
        private static RequestTarget? Target(PineContext C, string symbol, string timeframe, string currency, string fn)
        {
            if (!TryTarget(C, symbol, timeframe, currency, out var target, out var reason))
                return reason.StartsWith(" of symbol", StringComparison.Ordinal) && PineAssumptions.Take($"na: {fn} of '{symbol}', no bars of it in this run")
                    ? null
                    : throw new PineNotSupportedException(fn + reason);
            if (PineAssumptions.Active && !target.IsOwn(C))
            {
                string of = target.Symbol.TickerId + " on " + target.Timeframe.Period(6);
                if (!PineAssumptions.HasBars(of, () => HasBars(C, target)) && PineAssumptions.Take($"na: {fn} of {of}, no bars in this run build that timeframe"))
                    return null;
            }
            return target;
        }

        private static bool HasBars(PineContext C, RequestTarget target)
        {
            bool Serves(PineSymbol s, PineTimeframe tf) =>
                s.TickerId == target.Symbol.TickerId && (PineFeeds.Same(tf, target.Timeframe) || PineFeeds.Builds(tf, target.Timeframe));
            return Serves(C.Chart.Symbol, C.Chart.Timeframe) || C.Feeds is { } feeds && feeds.All.Any(f => Serves(f.Symbol, f.Timeframe));
        }

        private static bool TryTarget(PineContext C, string symbol, string timeframe, string currency, out RequestTarget target, out string reason)
        {
            target = null!;
            string chartType = "";
            string s = symbol ?? "";
            int colon = s.IndexOf(':');
            if (colon > 0)
            {
                string prefix = s.Substring(0, colon);
                if (prefix is "heikinashi" or "renko" or "linebreak" or "kagi" or "pointfigure")
                {
                    if (prefix != "heikinashi")
                    {
                        reason = $" on {prefix} bars";
                        return false;
                    }
                    chartType = prefix;
                    s = s.Substring(colon + 1);
                }
            }
            var (sym, session, adjustment) = ParseTickerId(s);
            var resolved = Resolve(C, sym);
            if (resolved is null)
            {
                reason = $" of symbol '{sym}' (only the chart's symbol {C.Chart.Symbol.TickerId}{(C.Feeds is { All.Count: > 0 } ? " and the run's feeds" : "")} have bars in this run)";
                return false;
            }
            if (!string.IsNullOrEmpty(session) && session != resolved.Session)
            {
                reason = $" with session '{session}' (the bars of {resolved.TickerId} are '{resolved.Session}')";
                return false;
            }
            if (!string.IsNullOrEmpty(adjustment))
            {
                reason = $" with adjustment '{adjustment}'";
                return false;
            }
            if (!string.IsNullOrEmpty(currency) && currency != resolved.Currency)
            {
                reason = $" converted to {currency}";
                return false;
            }
            var tf = string.IsNullOrEmpty(timeframe) ? C.Timeframe : PineTimeframe.Parse(timeframe);
            target = new RequestTarget { Symbol = resolved, Timeframe = tf, ChartType = chartType };
            reason = "";
            return true;
        }

        /// <summary>The symbol a request names: the requesting context's, the chart's or a feed's.</summary>
        private static PineSymbol? Resolve(PineContext C, string sym)
        {
            if (Names(C.Symbol, sym))
                return C.Symbol;
            if (Names(C.Chart.Symbol, sym) || PineAssumptions.IsOwn(sym))
                return C.Chart.Symbol;
            return C.Feeds is { } feeds && feeds.Of(sym) is { Count: > 0 } found ? found[0].Symbol : null;
        }

        private static bool Names(PineSymbol symbol, string sym) =>
            sym.Length == 0 || sym == symbol.TickerId || sym == symbol.Ticker
            || (symbol.Prefix.Length == 0 && syminfo_ticker(sym) == symbol.Ticker);

        // The other request.* functions need data a run of exported chart bars does not have (TradingView fills
        // them from its own fundamental, corporate-action and economic databases).
        public static double request_dividends(PineContext C, string ticker, string field = "gross", string gaps = "gaps_on",
            string lookahead = "lookahead_off", bool ignore_invalid_symbol = false, string currency = null!) => NoData("request.dividends");
        public static double request_earnings(PineContext C, string ticker, string field = "actual", string gaps = "gaps_on",
            string lookahead = "lookahead_off", bool ignore_invalid_symbol = false, string currency = null!) => NoData("request.earnings");
        public static double request_splits(PineContext C, string ticker, string field, string gaps = "gaps_on",
            string lookahead = "lookahead_off", bool ignore_invalid_symbol = false) => NoData("request.splits");
        public static double request_financial(PineContext C, string symbol, string financial_id, string period, string gaps = "gaps_off",
            bool ignore_invalid_symbol = false, string currency = null!) => NoData("request.financial");
        public static double request_economic(PineContext C, string country_code, string field, string gaps = "gaps_off",
            bool ignore_invalid_symbol = false) => NoData("request.economic");
        public static double request_quandl(PineContext C, string ticker, string gaps = "gaps_off", double index = 0, bool ignore_invalid_symbol = false) =>
            NoData("request.quandl");
        private static double NoData(string fn) => PineAssumptions.Take($"na: {fn}, a series no bars file carries") ? double.NaN : throw new PineNotSupportedException(fn);
        public static T request_seed<T>(PineContext C, string source, string symbol, T expression, bool ignore_invalid_symbol = false,
            double calc_bars_count = double.NaN) =>
            throw new PineNotSupportedException("request.seed");

        // Undocumented built-ins a published script calls with a ticker id (`__dividends_tickerid(syminfo.tickerid)`) to
        // request TradingView's corporate-action and earnings data through request.security(): neither the ticker id
        // they return nor that data is available to a run of exported chart bars, so a call refuses the run.
        public static string __dividends_tickerid(PineContext C, string symbol) =>
            throw new PineNotSupportedException("__dividends_tickerid (a ticker id of TradingView's dividend data, not documented)");
        public static string __earnings_tickerid(PineContext C, string symbol) =>
            throw new PineNotSupportedException("__earnings_tickerid (a ticker id of TradingView's earnings data, not documented)");
        public static string __splits_tickerid(PineContext C, string symbol) =>
            throw new PineNotSupportedException("__splits_tickerid (a ticker id of TradingView's split data, not documented)");

        // Volume footprints (reference v6, read 09.12.2026: request.footprint() and the footprint.* / volume_row.*
        // functions, "Only accounts with Premium or Ultimate plans can use scripts that call this function"): no bars
        // file carries a bar's volume per price row, so request.footprint() refuses the run. A footprint or a row is
        // therefore always na, and what TradingView returns for an na one is not measured: every function refuses too.
        private const string NoFootprint = "(volume footprint data: no bars file carries it)";
        public static PineFootprint request_footprint(PineContext C, double ticks_per_row, double va_percent = 70,
            double imbalance_percent = 300) =>
            throw new PineNotSupportedException("request.footprint() " + NoFootprint);
        public static double footprint_buy_volume(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.buy_volume() " + NoFootprint);
        public static double footprint_sell_volume(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.sell_volume() " + NoFootprint);
        public static double footprint_total_volume(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.total_volume() " + NoFootprint);
        public static double footprint_delta(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.delta() " + NoFootprint);
        public static PineVolumeRow footprint_get_row_by_price(PineContext C, PineFootprint id, double price) =>
            throw new PineNotSupportedException("footprint.get_row_by_price() " + NoFootprint);
        public static PineVolumeRow footprint_poc(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.poc() " + NoFootprint);
        public static PineVolumeRow footprint_vah(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.vah() " + NoFootprint);
        public static PineVolumeRow footprint_val(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.val() " + NoFootprint);
        public static PineArray<PineVolumeRow> footprint_rows(PineContext C, PineFootprint id) => throw new PineNotSupportedException("footprint.rows() " + NoFootprint);
        public static double volume_row_buy_volume(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.buy_volume() " + NoFootprint);
        public static double volume_row_sell_volume(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.sell_volume() " + NoFootprint);
        public static double volume_row_total_volume(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.total_volume() " + NoFootprint);
        public static double volume_row_delta(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.delta() " + NoFootprint);
        public static double volume_row_up_price(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.up_price() " + NoFootprint);
        public static double volume_row_down_price(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.down_price() " + NoFootprint);
        public static bool volume_row_has_buy_imbalance(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.has_buy_imbalance() " + NoFootprint);
        public static bool volume_row_has_sell_imbalance(PineContext C, PineVolumeRow id) => throw new PineNotSupportedException("volume_row.has_sell_imbalance() " + NoFootprint);

        public static double request_currency_rate(PineContext C, string from, string to, bool ignore_invalid_currency = false) =>
            from == to ? 1
            : PineAssumptions.Active && DailyRate(C, from, to) is { } rate && PineAssumptions.Take($"request.currency_rate from {from} to {to} is the close of the last finished day") ? rate
            : throw new PineNotSupportedException($"request.currency_rate from {from} to {to}");

        /// <summary>[ASSUME] The last daily close known at the bar's open, of the pair or of its inverse; null without a daily feed.</summary>
        private static double? DailyRate(PineContext C, string from, string to)
        {
            foreach (var f in C.Feeds?.All ?? Array.Empty<PineFeeds.Feed>())
            {
                bool inverse = f.Symbol.Ticker == to + from;
                if (!f.Timeframe.IsDaily || !inverse && f.Symbol.Ticker != from + to)
                    continue;
                int j = PineCalendar.LastAtOrBefore(f.Bars.TimeClose, f.Bars.Count, C.Bars.Time[C.Bar]);
                return j < 0 ? double.NaN : inverse ? 1 / f.Bars.Close[j] : f.Bars.Close[j];
            }
            return null;
        }

        // ---- time(), time_close(), timeframe.change() ----

        /// <summary>time(timeframe, session, timezone): the open time of the period of <paramref name="timeframe"/>
        /// the bar is in, na when the bar is outside <paramref name="session"/>. The period's open is the first bar
        /// of the run in that period.</summary>
        public static double time(PineContext C, CallState cs, string timeframe, string session = null!, string timezone = null!,
            double bars_back = 0, double timeframe_bars_back = 0)
        {
            int bar = OffsetBar(C, "time", bars_back, timeframe_bars_back);
            var tf = string.IsNullOrEmpty(timeframe) ? C.Timeframe : PineTimeframe.Parse(timeframe);
            if (bars_back <= -1)
                return FutureBar(C, "time", tf, session, bars_back);
            if (bar < 0 || !InSession(C, session, timezone, bar))
                return double.NaN;
            if (bar != C.Bar)
                return tf.Seconds <= C.Timeframe.Seconds ? C.Bars.Time[bar] : PeriodOpen(C, tf, bar);
            if (tf.Seconds <= C.Timeframe.Seconds)
                return C.time;
            var s = cs.Get<PeriodState>();
            Advance(C, s, tf);
            return s.Open;
        }

        /// <summary>The bar time() and time_close() are evaluated on: `bars_back` chart bars before the current one, -1 when the
        /// chart has none there (the result is na). Measured by PyneSys on TradingView (PyneCore lib/__init__.py: time(tf, n) is
        /// time(tf) on the bar n bars back, across weekends and missing bars) and in Tealstreet/tealscript-oracle ("time offset":
        /// 5000 back, na on the first 5000 bars; outside -500..5000 the script stops). `timeframe_bars_back`, which counts bars
        /// of the timeframe, is refused.</summary>
        static int OffsetBar(PineContext C, string fn, double bars_back, double timeframe_bars_back)
        {
            if (bars_back == 0 && timeframe_bars_back == 0)
                return C.Bar;
            if (timeframe_bars_back != 0)
                throw new PineNotSupportedException($"{fn}(timeframe_bars_back=...) (not implemented)");
            if (double.IsNaN(bars_back))
                throw new PineNotSupportedException($"{fn}(bars_back=na) (TradingView's value is not measured yet)");
            double back = Math.Truncate(bars_back);
            if (back < -500 || back > 5000)
                throw new PineRuntimeException($"Invalid value of the 'bars_back' argument ({back.ToString("0", CultureInfo.InvariantCulture)}) in the '{fn}' function. It must be in the range [-500..5000].");
            return C.Bar - (int)back;
        }

        /// <summary>The open (or, for time_close, the close) of a bar that has not come yet: on a symbol trading around the clock
        /// the current bar's time plus whole bars (measured, "time offset -500"). Where a session ends the bars, TradingView walks
        /// the symbol's schedule (PyneCore `_chart_bar_open`): refused, as is another timeframe or a session.</summary>
        static double FutureBar(PineContext C, string fn, PineTimeframe tf, string session, double bars_back)
        {
            if (!C.Timeframe.IsIntraday || tf.Seconds != C.Timeframe.Seconds || !string.IsNullOrEmpty(session) || !AroundTheClock(C))
                throw new PineNotSupportedException($"{fn}(bars_back=...) of a future bar on another timeframe than the chart's, in a session or on a symbol that does not trade around the clock");
            double now = fn == "time" ? C.time : C.time_close;
            return now - Math.Truncate(bars_back) * C.Timeframe.Seconds * 1000;
        }

        private static bool AroundTheClock(PineContext C) =>
            SessionRuns(C.Symbol.SessionHours) is [var all] && all.Start == all.End && all.Days == AllSessionDays;

        /// <summary>The open of the timeframe's period a bar is in: the first bar of the run in that period.</summary>
        private static double PeriodOpen(PineContext C, PineTimeframe tf, int bar)
        {
            long key = PineCalendar.PeriodKey(C, C.Bars.Time[bar], tf);
            int from = 0, to = bar;
            while (from < to)
            {
                int mid = (from + to) / 2;
                if (PineCalendar.PeriodKey(C, C.Bars.Time[mid], tf) < key)
                    from = mid + 1;
                else
                    to = mid;
            }
            return C.Bars.Time[from];
        }

        /// <summary>The close a bar of the timeframe that opens at the given time has.</summary>
        private static double PeriodClose(PineContext C, PineTimeframe tf, double open)
        {
            var probe = new PineContext(C.Zone) { Bars = PineBars.Create(1), Timeframe = tf, Symbol = C.Symbol, Version = C.Version };
            probe.Bars.Add((long)open, 0, 0, 0, 0, 0, 0);
            PineCalendar.FillTimeClose(probe);
            return probe.Bars.TimeClose[0];
        }

        /// <summary>time_close(timeframe, session, timezone): the close time of that period: the chart bar's close time
        /// on the chart's timeframe, else the close time a bar of the period would have (PineCalendar).</summary>
        public static double time_close(PineContext C, CallState cs, string timeframe, string session = null!, string timezone = null!,
            double bars_back = 0, double timeframe_bars_back = 0)
        {
            int bar = OffsetBar(C, "time_close", bars_back, timeframe_bars_back);
            var tf = string.IsNullOrEmpty(timeframe) ? C.Timeframe : PineTimeframe.Parse(timeframe);
            if (bars_back <= -1)
                return FutureBar(C, "time_close", tf, session, bars_back);
            if (bar < 0 || !InSession(C, session, timezone, bar))
                return double.NaN;
            if (bar != C.Bar)
                return tf.Seconds <= C.Timeframe.Seconds ? C.Bars.TimeClose[bar] : PeriodClose(C, tf, PeriodOpen(C, tf, bar));
            if (tf.Seconds <= C.Timeframe.Seconds)
                return C.time_close;
            var s = cs.Get<PeriodState>();
            Advance(C, s, tf);
            if (double.IsNaN(s.Close))
                s.Close = PeriodClose(C, tf, s.Open);
            return s.Close;
        }

        private sealed class PeriodState
        {
            public int Bar = -1;
            public int Started = -1; // the bar of timeframe.change()'s first evaluation
            public long Key = long.MinValue;
            public double Open = double.NaN, Close = double.NaN;
            public bool Changed;
        }

        private static void Advance(PineContext C, PeriodState s, PineTimeframe tf)
        {
            if (s.Bar == C.Bar)
                return;
            long key = PineCalendar.PeriodKey(C, C.Bars.Time[C.Bar], tf);
            s.Changed = key != s.Key;
            if (s.Changed)
            {
                s.Key = key;
                s.Open = C.time;
                s.Close = double.NaN;
            }
            s.Bar = C.Bar;
        }

        /// <summary>timeframe.change(timeframe): true on the first bar of a new period of the timeframe, false on the
        /// call's first evaluation (the period it starts in has no predecessor) and on bar 0. Evidence: PyneCore
        /// lib/_timeframe_change.py (the first call only remembers the period; with the chart's own timeframe every bar
        /// starts a period; without the argument or with "" it is the chart's), and the TradingView-verified script
        /// orb_heikin_ashi_spy_5min_correlation_strategy, whose TradingView/RelativeValue library reads the last value of
        /// an empty array on bar 0 if the call is true there.
        /// A timeframe below the chart's is refused: TradingView's result is not measured.</summary>
        public static bool timeframe_change(PineContext C, CallState cs, string? timeframe = null)
        {
            var tf = string.IsNullOrEmpty(timeframe) ? C.Timeframe : PineTimeframe.Parse(timeframe);
            if (tf.Seconds < C.Timeframe.Seconds)
                throw new PineNotSupportedException(
                    $"timeframe.change(\"{timeframe}\") below the chart's timeframe {C.Timeframe}: TradingView's result is not measured");
            var s = cs.Get<PeriodState>();
            if (s.Started < 0)
                s.Started = C.Bar;
            if (s.Started == C.Bar)
            {
                Advance(C, s, tf);
                return false;
            }
            // Every chart bar starts a period of the chart's own timeframe.
            if (tf.Seconds == C.Timeframe.Seconds)
                return true;
            Advance(C, s, tf);
            return s.Changed;
        }

        /// <summary>
        /// Whether the bar's open time lies in a session string (time(), time_close()), read in the given time zone,
        /// else the exchange's. Evidence: the user manual, Concepts / Sessions (the syntax "HHMM-HHMM:days", days 1 =
        /// Sunday ... 7 = Saturday, "0000-0000" a 24-hour session from midnight, "1700-1700:23456" the Monday session
        /// starting Sunday at 17:00, "24x7"), and PyneCore lib/__init__.py (_parse_session_string,
        /// _parse_session_ranges, _parse_session_days, _session_occurrences_opening_on), measured by PyneSys on
        /// TradingView (CAPITALCOM:AAPL, BTCUSD and GOLD 10m, NASDAQ:AAPL 60m regular and extended, BINANCE:BTCUSDT
        /// 30m and 60m, CAPITALCOM:BTCUSD with "UTC", 2025 and 2026):
        /// - A string that is empty, blank or does not start with a digit ("regular", "invalid", "x", a time zone name)
        ///   is the symbol's own session read in the time zone argument; "regular" names the regular hours and
        ///   "extended" the extended ones. A bar of the chart lies in its own session; the regular hours on a chart of
        ///   the extended ones are the symbol's session hours; the extended hours on a chart of the regular ones and
        ///   the symbol's session read in another time zone are refused (the bars file carries neither).
        /// - Sections joined by "|" (a trailing one ends the list), each "range[,range...][:days]" (a trailing comma
        ///   ends the list). A lone range (no ":", "," or "|") runs every day; otherwise a section without days is the
        ///   default section, which runs on the weekdays (2 to 6) no section names, and a later section naming a day
        ///   replaces the earlier ones on that day. Two default sections, more than one ":" in a section, a range other
        ///   than "DDDD-DDDD" and a day other than 1 to 7 halt the script.
        /// - Both endpoints are minute counts (hours and minutes up to 99) taken modulo a day; a start at 24:00 or
        ///   later is accepted only when, moved back a day, it opens a run of at most a day ending at the given end
        ///   (00:00 read as 24:00).
        /// - A run whose end is at or before its start (also "0000-0000") closes on the next day; its days name the day
        ///   its last minute falls on (a run ending at 00:00 is its opening day's). A bar is in the session when its
        ///   open lies in a run, [open, close).
        /// </summary>
        private static bool InSession(PineContext C, string session, string timezone, int bar)
        {
            string spec = (session ?? "").Trim();
            if (spec.Length == 0 || !char.IsAsciiDigit(spec[0]))
            {
                if (spec == "regular" && C.Symbol.Session == "extended")
                    spec = C.Symbol.SessionHours;
                else if (spec == "extended" && C.Symbol.Session != "extended")
                    throw new PineNotSupportedException("the session \"extended\" on a chart of the regular hours (the run has no extended hours of the symbol)");
                else
                {
                    // A symbol trading around the clock every day is in session in any time zone.
                    if (!string.IsNullOrEmpty(timezone) && !ZoneOf(C, timezone).HasSameRules(C.Zone)
                        && !AroundTheClock(C))
                        throw new PineNotSupportedException($"the symbol's own session read in the time zone \"{timezone}\" (the bars file does not carry the symbol's weekly hours)");
                    return true;
                }
            }
            var runs = SessionRuns(spec);
            var zone = string.IsNullOrEmpty(timezone) ? C.Zone : ZoneOf(C, timezone);
            var local = TimeZoneInfo.ConvertTimeFromUtc(DateTime.UnixEpoch.AddMilliseconds(C.Bars.Time[bar]), zone);
            int minute = local.Hour * 60 + local.Minute;
            int dow = (int)local.DayOfWeek + 1, next = dow % 7 + 1;
            foreach (var r in runs)
            {
                if (r.End > r.Start)
                {
                    if (minute >= r.Start && minute < r.End && r.On(dow))
                        return true;
                }
                // A run past midnight: the one opening today (its day is tomorrow, unless it ends at 00:00) and the
                // one that opened yesterday.
                else if (minute >= r.Start && r.On(r.End == 0 ? dow : next) || minute < r.End && r.On(dow))
                    return true;
            }
            return false;
        }

        private const int AllSessionDays = 0b1111_1110;

        private readonly record struct SessionRun(int Start, int End, int Days)
        {
            public bool On(int day) => (Days & (1 << day)) != 0;
        }

        private static readonly System.Collections.Concurrent.ConcurrentDictionary<string, SessionRun[]> s_sessionRuns = new(StringComparer.Ordinal);

        private static SessionRun[] SessionRuns(string spec)
        {
            if (s_sessionRuns.TryGetValue(spec, out var cached))
                return cached;
            const int allDays = AllSessionDays, weekdays = 0b0111_1100; // bit d = day d (1 Sunday ... 7 Saturday)
            var runs = new List<SessionRun>();
            if (spec == "24x7")
                runs.Add(new SessionRun(0, 0, allDays));
            else if (spec.IndexOfAny(new[] { ':', ',', '|' }) < 0)
            {
                foreach (var (a, b) in SessionRanges(spec, spec))
                    runs.Add(new SessionRun(a, b, allDays));
            }
            else
            {
                var sections = new List<string>(spec.Split('|'));
                if (sections[^1].Length == 0)
                    sections.RemoveAt(sections.Count - 1);
                var parsed = new List<((int, int)[] Ranges, int Days)>();
                bool hasDefault = false;
                foreach (var section in sections)
                {
                    var parts = section.Split(':');
                    if (parts.Length > 2)
                        throw InvalidSession(spec);
                    var ranges = SessionRanges(parts[0], spec);
                    int days = 0;
                    if (parts.Length == 1 || parts[1].Length == 0)
                    {
                        if (hasDefault)
                            throw InvalidSession(spec);
                        hasDefault = true;
                    }
                    else
                    {
                        foreach (char ch in parts[1])
                        {
                            if (ch < '1' || ch > '7')
                                throw InvalidSession(spec);
                            days |= 1 << (ch - '0');
                        }
                    }
                    parsed.Add((ranges, days));
                }
                var own = new int[parsed.Count];
                int claimed = 0;
                for (int i = parsed.Count - 1; i >= 0; i--)
                {
                    if (parsed[i].Days != 0)
                    {
                        own[i] = parsed[i].Days & ~claimed;
                        claimed |= parsed[i].Days;
                    }
                }
                for (int i = 0; i < parsed.Count; i++)
                {
                    if (parsed[i].Days == 0)
                        own[i] = weekdays & ~claimed;
                    if (own[i] != 0)
                        foreach (var (a, b) in parsed[i].Ranges)
                            runs.Add(new SessionRun(a, b, own[i]));
                }
            }
            return s_sessionRuns[spec] = runs.ToArray();
        }

        private static (int Start, int End)[] SessionRanges(string text, string spec)
        {
            if (text.Length == 0)
                return Array.Empty<(int, int)>();
            var entries = new List<string>(text.Split(','));
            if (entries[^1].Length == 0)
                entries.RemoveAt(entries.Count - 1);
            var ranges = new (int, int)[entries.Count];
            for (int i = 0; i < entries.Count; i++)
            {
                var e = entries[i];
                if (e.Length != 9 || e[4] != '-')
                    throw InvalidSession(spec);
                for (int k = 0; k < 9; k++)
                    if (k != 4 && !char.IsAsciiDigit(e[k]))
                        throw InvalidSession(spec);
                int start = (e[0] - '0') * 600 + (e[1] - '0') * 60 + (e[2] - '0') * 10 + (e[3] - '0');
                int end = (e[5] - '0') * 600 + (e[6] - '0') * 60 + (e[7] - '0') * 10 + (e[8] - '0');
                if (start >= 1440)
                {
                    int endOfRun = end == 0 ? 1440 : end;
                    if (!(start - 1440 < endOfRun && endOfRun <= start && start < 2880))
                        throw InvalidSession(spec);
                }
                ranges[i] = (start % 1440, end % 1440);
            }
            return ranges;
        }

        // TradingView halts the script on a malformed session (measured by PyneSys); its message is not recorded.
        private static PineRuntimeException InvalidSession(string spec) => new($"Invalid session specification: \"{spec}\".");
    }

    // The ta.* variables, each computed over all bars when first read (they depend only on the bars).
    public sealed partial class PineContext
    {
        private Dictionary<string, double[]>? _taVars;

        /// <summary>[LIVE-REQUESTS] The bars changed: the variables are computed again at the next read.</summary>
        internal void ForgetTaVariables() => _taVars = null;

        private double[] TaVar(string name, Func<double[]> build)
        {
            _taVars ??= new Dictionary<string, double[]>(StringComparer.Ordinal);
            if (!_taVars.TryGetValue(name, out var a))
                _taVars[name] = a = build();
            return a;
        }

        private double TaAt(double[] a, double k)
        {
            if (double.IsNaN(k))
                return double.NaN;
            int i = Bar - (int)k;
            return i < 0 || i > Bar ? double.NaN : a[i];
        }

        // ta.cum's rule (P.ta_cum): na on a bar whose term is na.
        private double[] Cum(Func<int, double> term)
        {
            var a = new double[Bars.Count];
            double s = double.NaN;
            for (int i = 0; i < Bars.Count; i++)
            {
                double t = term(i);
                s = P.CumStep(s, t);
                a[i] = double.IsFinite(t) ? s : double.NaN;
            }
            return a;
        }

        private double Change(int i) => i == 0 ? double.NaN : Bars.Close[i] - Bars.Close[i - 1];

        // Reference manual: cum(close==high and close==low or high==low ? 0 : ((2*close-low-high)/(high-low))*volume).
        private double[] AccDist() => Cum(AccDistTerm);

        private double AccDistTerm(int i)
        {
            double h = Bars.High[i], l = Bars.Low[i], c = Bars.Close[i];
            // na on a bar without volume, also when the bar has no range (measured, tealscript-oracle, "implicit volume recovery").
            return (h == l ? 0 : (2 * c - l - h) / (h - l)) * Bars.Volume[i];
        }

        // The reference manual has (2 * close - high - low) / ((high - low) * volume); TradingView's values are the
        // quotient times the volume on every bar of the exports in Tealstreet/tealscript-oracle (v6 scripts, December 2026).
        // An export PyneSys keeps (PyneCore t20_ta, FX:EURUSD, version and date not named) shows the manual's quotient.
        private double[] Iii()
        {
            var a = new double[Bars.Count];
            for (int i = 0; i < a.Length; i++)
                a[i] = (2 * Bars.Close[i] - Bars.High[i] - Bars.Low[i]) / (Bars.High[i] - Bars.Low[i]) * Bars.Volume[i];
            return a;
        }

        // Reference manual's f_nvi / f_pvi.
        private double[] VolumeIndex(bool negative)
        {
            var a = new double[Bars.Count];
            for (int i = 0; i < a.Length; i++)
            {
                double prev = i == 0 || P.nz(a[i - 1], 0) == 0 ? 1 : a[i - 1];
                double c = Bars.Close[i], c1 = i == 0 ? double.NaN : Bars.Close[i - 1];
                if (P.nz(c, 0) == 0 || P.nz(c1, 0) == 0)
                    a[i] = prev;
                else
                {
                    double v = Bars.Volume[i], v1 = P.nz(Bars.Volume[i - 1], 0);
                    a[i] = (negative ? v < v1 : v > v1) ? prev + (c - c1) / c1 * prev : prev;
                }
            }
            return a;
        }

        // Reference manual: obv = cum(sign(change(close)) * volume); pvt = cum(change(close) / close[1] * volume).
        private double[] Obv() => Cum(i =>
        {
            double ch = Change(i);
            return double.IsNaN(ch) ? double.NaN : Math.Sign(ch) * Bars.Volume[i];
        });
        private double[] Pvt() => Cum(i => i == 0 ? double.NaN : Change(i) / Bars.Close[i - 1] * Bars.Volume[i]);

        // Reference manual's f_wad: gain = mom > 0 ? close - trueLow : mom < 0 ? close - trueHigh : 0, so 0 on the first
        // bar, where mom = change(close) is na (TradingView's Pine Logs: wad is 0 on bar 0).
        private double[] Wad() => Cum(i =>
        {
            if (i == 0)
                return 0;
            double c1 = Bars.Close[i - 1], c = Bars.Close[i];
            double trueHigh = Math.Max(Bars.High[i], c1), trueLow = Math.Min(Bars.Low[i], c1), mom = c - c1;
            return mom > 0 ? c - trueLow : mom < 0 ? c - trueHigh : 0;
        });

        // Reference manual: (close - open) / (high - low) * volume.
        private double[] Wvad()
        {
            var a = new double[Bars.Count];
            for (int i = 0; i < a.Length; i++)
                a[i] = (Bars.Close[i] - Bars.Open[i]) / (Bars.High[i] - Bars.Low[i]) * Bars.Volume[i];
            return a;
        }

        // ta.tr = ta.tr(false): max(high - low, |high - close[1]|, |low - close[1]|), na on the first bar.
        private double[] Tr()
        {
            var a = new double[Bars.Count];
            for (int i = 0; i < a.Length; i++)
            {
                if (i == 0)
                {
                    a[i] = double.NaN;
                    continue;
                }
                double h = Bars.High[i], l = Bars.Low[i], c1 = Bars.Close[i - 1];
                a[i] = Math.Max(h - l, Math.Max(Math.Abs(h - c1), Math.Abs(l - c1)));
            }
            return a;
        }

        // ta.vwap: hlc3 weighted by volume, restarting at each day's first bar (Ta.cs ta_vwap's anchor).
        private double[] Vwap()
        {
            var a = new double[Bars.Count];
            double pv = 0, v = 0;
            int saved = Bar;
            for (int i = 0; i < a.Length; i++)
            {
                Bar = i;
                if (FirstBarOfDay)
                    pv = v = 0;
                double src = (Bars.High[i] + Bars.Low[i] + Bars.Close[i]) / 3, vol = Bars.Volume[i];
                if (double.IsFinite(src) && double.IsFinite(vol))
                {
                    pv += src * vol;
                    v += vol;
                }
                a[i] = v == 0 ? double.NaN : pv / v;
            }
            Bar = saved;
            return a;
        }

        /// <summary>[OWN-TA-VARIABLE] A ta.* variable that has a state per call site in a function.</summary>
        private sealed class OwnVariable
        {
            public int Bar = -1;
            public bool EveryBar = true;
            public readonly CallState Own = CallState.Inner();
        }

        /// <summary>[OWN-TA-VARIABLE] The value of ta.vwap or ta.accdist read in a function, or of any ta.* variable with a
        /// state read in an exported function (the generated code passes the script's own series as `shared`). PyneSys
        /// measured on TradingView (PyneCore t20_ta test_367, test_368, BINANCE:BTCUSDT 30): a variable is one series of
        /// the script, also where a branch reads it, except here, where each call site has a state that only its calls
        /// feed. Called on every bar it shows the script's series. Otherwise ta.vwap and ta.accdist are what their
        /// function forms give; for ta.nvi, ta.obv, ta.pvi, ta.pvt and ta.wad the values are not known: refused.</summary>
        public double OwnTaVariable(CallState cs, string name, double shared)
        {
            var s = cs.Get<OwnVariable>();
            double own = name == "ta.vwap" ? P.ta_vwap(this, s.Own, hlc3) : name == "ta.accdist" ? P.ta_cum(this, s.Own, AccDistTerm(Bar)) : double.NaN;
            if (OnEveryBar(s))
                return shared;
            return name is "ta.vwap" or "ta.accdist" ? own : throw SkippedVariable(name + " in an exported function");
        }

        /// <summary>[OWN-TA-VARIABLE] The same for its history.</summary>
        public double OwnTaHistory(CallState cs, string name, double shared) =>
            OnEveryBar(cs.Get<OwnVariable>()) ? shared : throw SkippedVariable($"the history of {name} in a function");

        private bool OnEveryBar(OwnVariable s)
        {
            s.EveryBar &= Bar <= s.Bar + 1;
            s.Bar = Bar;
            return s.EveryBar;
        }

        private static PineNotSupportedException SkippedVariable(string what) =>
            new($"{what} that is not called on every bar: it has a state of its own there, whose values are not measured");

        public double ta_accdist => TaVar("accdist", AccDist)[Bar];
        public double ta_iii => TaVar("iii", Iii)[Bar];
        public double ta_nvi => TaVar("nvi", () => VolumeIndex(true))[Bar];
        public double ta_pvi => TaVar("pvi", () => VolumeIndex(false))[Bar];
        public double ta_obv => TaVar("obv", Obv)[Bar];
        public double ta_pvt => TaVar("pvt", Pvt)[Bar];
        public double ta_tr => TaVar("tr", Tr)[Bar];
        public double ta_vwap => TaVar("vwap", Vwap)[Bar];
        public double ta_wad => TaVar("wad", Wad)[Bar];
        public double ta_wvad => TaVar("wvad", Wvad)[Bar];

        public double ta_accdist_h(double k) => TaAt(TaVar("accdist", AccDist), k);
        public double ta_iii_h(double k) => TaAt(TaVar("iii", Iii), k);
        public double ta_nvi_h(double k) => TaAt(TaVar("nvi", () => VolumeIndex(true)), k);
        public double ta_pvi_h(double k) => TaAt(TaVar("pvi", () => VolumeIndex(false)), k);
        public double ta_obv_h(double k) => TaAt(TaVar("obv", Obv), k);
        public double ta_pvt_h(double k) => TaAt(TaVar("pvt", Pvt), k);
        public double ta_tr_h(double k) => TaAt(TaVar("tr", Tr), k);
        public double ta_vwap_h(double k) => TaAt(TaVar("vwap", Vwap), k);
        public double ta_wad_h(double k) => TaAt(TaVar("wad", Wad), k);
        public double ta_wvad_h(double k) => TaAt(TaVar("wvad", Wvad), k);
    }
}

namespace QuantroLean.Pine.Runtime
{
    /// <summary>A request.security() context and the values its call sites recorded, by call site number
    /// (CallState.Id); one array per call site with one entry per bar of the context.</summary>
    internal sealed class SecurityRun
    {
        public PineContext Child = null!;
        private readonly Dictionary<int, Recorded> _values = new Dictionary<int, Recorded>();

        /// <summary>[LIVE-REQUESTS] The chart bar at whose close the context runs on its unfinished bar, -1 on finished bars, and
        /// the number of chart bars; the values of these executions are kept by chart bar, apart from the finished ones.</summary>
        public int LiveBar = -1, LiveCount;
        private readonly Dictionary<int, Recorded> _live = new Dictionary<int, Recorded>();

        private sealed class Recorded
        {
            public required Array Values { get; init; }
            public required bool[] Done { get; init; }
            /// <summary>The first bar without a value, -1 until the context has run.</summary>
            public int Gap = -1;
        }

        public void Record<T>(int id, int bar, T value, int count)
        {
            var values = LiveBar >= 0 ? _live : _values;
            if (LiveBar >= 0)
                (bar, count) = (LiveBar, LiveCount);
            if (!values.TryGetValue(id, out var recorded))
            {
                var fresh = new T[count];
                Array.Fill(fresh, Na<T>.Value);
                values[id] = recorded = new Recorded { Values = fresh, Done = new bool[count] };
            }
            ((T[])recorded.Values)[bar] = value;
            recorded.Done[bar] = true;
        }

        /// <summary>The value of a member's expression on this bar: the one evaluated apart before the call's
        /// statement, else (first call on the bar) the expression evaluated here.</summary>
        public T Evaluate<T>(CallState cs, int bar, int count, Func<T> expression, bool evaluated)
        {
            int at = LiveBar >= 0 ? LiveBar : bar;
            if ((LiveBar >= 0 ? _live : _values).TryGetValue(cs.Id, out var recorded) && recorded.Done[at])
                return ((T[])recorded.Values)[at];
            if (evaluated)
                throw new InvalidOperationException("A request.security() expression evaluated apart has no value on this bar.");
            var value = expression();
            Record(cs.Id, bar, value, count);
            return value;
        }

        /// <summary>The recorded value on <paramref name="bar"/>. A call site that did not run on that bar, or on one
        /// before it, has no value TradingView would have (it evaluates the expression on every bar), so it is
        /// refused.</summary>
        public T Value<T>(int id, int bar, string fn)
        {
            if (!_values.TryGetValue(id, out var recorded))
                throw NotEvaluated(fn, 0);
            if (recorded.Gap < 0)
            {
                int gap = Array.IndexOf(recorded.Done, false);
                recorded.Gap = gap < 0 ? recorded.Done.Length : gap;
            }
            if (bar >= recorded.Gap)
                throw NotEvaluated(fn, recorded.Gap);
            return ((T[])recorded.Values)[bar];
        }

        /// <summary>The value at the close of a chart bar; na before the first requested bar has one.</summary>
        public T LiveValue<T>(int id, int bar, string fn)
        {
            if (_live.TryGetValue(id, out var recorded) && recorded.Done[bar])
                return ((T[])recorded.Values)[bar];
            return _early.Contains(bar) ? Na<T>.Value : throw NotEvaluated(fn, bar);
        }

        private readonly HashSet<int> _early = new HashSet<int>();

        /// <summary>A chart bar that reads the finished requested bar <paramref name="j"/>.</summary>
        public void CopyLive(int bar, int j, int count)
        {
            if (j < 0)
            {
                _early.Add(bar);
                return;
            }
            foreach (var (id, from) in _values)
            {
                if (!from.Done[j])
                    continue;
                if (!_live.TryGetValue(id, out var to))
                    _live[id] = to = new Recorded { Values = Array.CreateInstance(from.Values.GetType().GetElementType()!, count), Done = new bool[count] };
                Array.Copy(from.Values, j, to.Values, bar, 1);
                to.Done[bar] = true;
            }
        }

        private static PineNotSupportedException NotEvaluated(string fn, int bar) => new PineNotSupportedException(
            $"{fn}() at a call site that did not run on bar {bar} of the requested context (TradingView evaluates the requested expression on every bar there; not supported yet)");
    }
}
