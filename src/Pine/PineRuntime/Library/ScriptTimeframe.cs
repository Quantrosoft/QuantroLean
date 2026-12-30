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

namespace QuantroLean.Pine.Runtime
{
    // indicator(timeframe=...) (study(resolution=...) in v1-v4): the script does not run on the chart's bars but on
    // the bars of its timeframe, and its plots are mapped back onto the chart. The reference: "Adds multi-timeframe
    // functionality to simple scripts", and of timeframe_gaps: "If true, a value only appears on a chart bar when the
    // higher timeframe value becomes available, otherwise na is returned (thus a 'gap' occurs). With false, what
    // would otherwise be gaps are filled with the latest known value returned". PyneSys measured on TradingView
    // (PyneCore tests t40_security/t90_script_timeframe, core/script_timeframe.py): the body runs once per bar of the
    // script's timeframe, so bar_index, history and the ta.* state advance per such bar; timeframe.period and
    // timeframe.main_period report the script's timeframe (CAPITALCOM:GOLD 60 with timeframe "W": both weekly); a
    // timeframe below the chart's runs the body on every bar of that timeframe and the chart bar shows the last of
    // them (timeframe "15" on a 60-minute chart).
    //
    // So the script runs here as a context of its own, built like a requested one (PineRuntime/Library/Request.cs):
    // the bars of the chart's symbol in that timeframe, from the run's feeds or built from the chart's bars, cut to the
    // chart's span; the chart's context stays the chart (requests inside the script see the chart's bars and feeds).
    // Every plot reads back as request.security() with barmerge.lookahead_off does: on a chart bar, the value of the
    // script's last bar that has closed by the chart bar's close; with timeframe_gaps, na where that bar is the same as
    // on the previous chart bar. That is the reference's rule and PyneCore's mapping; on the chart's last bar a period
    // the bars end in counts as closed, as for request.security() (open point in src/Pine/README.md).
    // Refused: drawings (the reference: "The parameter cannot be used with scripts using Pine Script drawings"),
    // logs and alert() calls (where TradingView places them is not measured), a timeframe the chart's bars do not
    // nest in and one no feed of the run serves.
    public static partial class P
    {
        internal static void RunScriptTimeframe(PineContext C)
        {
            const string fn = "indicator(timeframe=...)";
            var tf = C.ScriptTimeframe!;
            if (C.Factory is null)
                throw new PineNotSupportedException($"{fn} without a script factory");
            var bars = WithinChart(Source(C, new RequestTarget { Symbol = C.Symbol, Timeframe = tf }, fn), C.Bars);
            var child = new PineContext(C.Zone)
            {
                Bars = bars,
                Timeframe = tf,
                Symbol = C.Symbol,
                Version = C.Version,
                Factory = C.Factory,
            };
            child.Chart = C;
            child.Feeds = C.Feeds;
            child.Deadline = C.Deadline;
            child.SkipUnneededRequests = C.SkipUnneededRequests;
            foreach (var kv in C.InputValues)
                child.InputValues[kv.Key] = kv.Value;
            child.Out.RecordPlots = C.Out.RecordPlots;
            CallState.Restart();
            PineRunner.Execute(child, C.Factory(), s => s.OnBar());

            if (child.Out.DrawingsCreated > 0)
                throw new PineNotSupportedException($"{fn} with drawings (the reference: the parameter cannot be used with scripts using drawings)");
            if (child.Out.Logs.Count > 0 || child.Out.Alerts.Count > 0)
                throw new PineNotSupportedException($"{fn} with a log or an alert() call (where TradingView places them on the chart is not measured)");
            foreach (var note in child.Unverified)
                C.Unverified.Add(note);
            C.Out.AlertConditionHits += child.Out.AlertConditionHits;

            int n = C.Bars.Count;
            var source = new int[n];
            for (int i = 0; i < n; i++)
            {
                int j = Lookup(C, child, i, false);
                source[i] = j < 0 || C.ScriptTimeframeGaps && i > 0 && Lookup(C, child, i - 1, false) == j ? -1 : j;
            }
            foreach (var plot in child.Out.Plots)
            {
                var mapped = new PlotRecord { Title = plot.Title, Kind = plot.Kind, Offset = plot.Offset };
                if (C.Out.RecordPlots)
                    for (int i = 0; i < n; i++)
                        mapped.Values.Add(source[i] >= 0 && source[i] < plot.Values.Count ? plot.Values[source[i]] : double.NaN);
                C.Out.Plots.Add(mapped);
            }
        }

        /// <summary>The bars that overlap the chart's span (a feed may reach before or after it).</summary>
        private static PineBars WithinChart(PineBars bars, PineBars chart)
        {
            if (chart.Count == 0)
                return bars;
            long first = chart.Time[0], end = chart.TimeClose[chart.Count - 1];
            int from = 0, to = bars.Count;
            while (from < to && bars.TimeClose[from] <= first)
                from++;
            while (to > from && bars.Time[to - 1] >= end)
                to--;
            if (from == 0 && to == bars.Count)
                return bars;
            var cut = PineBars.Create(to - from);
            for (int k = from; k < to; k++)
                cut.Add(bars.Time[k], bars.TimeClose[k], bars.Open[k], bars.High[k], bars.Low[k], bars.Close[k], bars.Volume[k]);
            return cut;
        }
    }
}
