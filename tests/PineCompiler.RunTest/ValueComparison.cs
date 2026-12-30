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
using System.Text;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineCompilerRunTest
{
    /// <summary>
    /// A chart export of TradingView (time, open, high, low, close, an optional volume and one column per plot) against
    /// what the run on the same bars plotted. Columns and plots pair by title, titles that occur more than once in their
    /// order. The last line is left out: it can be the bar that was still open at the export. So is a cell that holds a
    /// question mark: bars added before those of an export, so that bar_index counts as it did on the chart.
    /// </summary>
    internal sealed class ValueComparison
    {
        /// <summary>The largest relative difference that counts as equal (--tolerance); TradingView's export rounds.</summary>
        public static double Tolerance { get; set; } = 1e-9;

        private readonly List<(string Title, double[] Values)> _columns = new List<(string, double[])>();
        private readonly long[] _time;

        public int Columns { get; private set; }
        public long Values { get; private set; }
        /// <summary>The largest relative difference of a value counted as equal.</summary>
        public double Worst { get; private set; }
        /// <summary>One CSV line per column that differs or has no plot, without the script: see <see cref="DetailHeader"/>.</summary>
        public List<string> Details { get; } = new List<string>();
        public const string DetailHeader = "script,column,bars,differing,first,last,ours,tradingview";

        public ValueComparison(string csv)
        {
            var lines = File.ReadAllLines(csv, Encoding.UTF8).Where(l => l.Length > 0).ToList();
            var header = Split(lines[0]);
            int first = header.Count > 5 && header[5].Equals("volume", StringComparison.OrdinalIgnoreCase) ? 6 : 5;
            var rows = lines.Skip(1).Select(Split).ToList();
            _time = rows.Select(r => PineBars.ParseTime(r[0])).ToArray();
            for (int c = first; c < header.Count; c++)
                _columns.Add((header[c], rows.Select(r => c < r.Count ? Number(r[c]) : double.NaN).ToArray()));
        }

        /// <summary>Null when every column agrees, else the first difference and how many there are.</summary>
        public string? Compare(PineContext c)
        {
            // The export heads the column of a plot without a title with "Plot", that of a plotarrow with "Arrows"; the
            // runtime numbers it. A title given as "" stays empty in the export (measured, "Pivot Candles" v5).
            bool untitled = _columns.Any(column => column.Title.Length == 0);
            var plots = c.Out.Plots.Select((p, k) => (Title: p.Title.Length == 0 && !untitled || p.Title == "Plot" + k.ToString(CultureInfo.InvariantCulture) ? p.Kind == "plotarrow" ? "Arrows" : "Plot" : p.Title, Plot: p))
                .GroupBy(p => p.Title, StringComparer.Ordinal).ToDictionary(g => g.Key, g => new Queue<PlotRecord>(g.Select(p => p.Plot)), StringComparer.Ordinal);
            var missing = new List<string>();
            string? first = null;
            int differing = 0;
            foreach (var (title, theirs) in _columns)
            {
                if (!plots.TryGetValue(title, out var queue) || queue.Count == 0)
                {
                    missing.Add(title);
                    Details.Add($"{Quote(title)},{theirs.Length - 1},,,,,");
                    continue;
                }
                var ours = queue.Dequeue();
                Columns++;
                int bad = 0, at = -1, last = -1;
                for (int i = 0; i < theirs.Length - 1; i++)
                {
                    if (double.IsPositiveInfinity(theirs[i]))
                        continue;
                    double mine = ours.Shown(i);
                    Values++;
                    if (double.IsNaN(mine) && double.IsNaN(theirs[i]))
                        continue;
                    double off = Math.Abs(mine - theirs[i]) / Math.Max(1, Math.Max(Math.Abs(mine), Math.Abs(theirs[i])));
                    if (off <= Tolerance)
                    {
                        Worst = Math.Max(Worst, off);
                        continue;
                    }
                    if (bad++ == 0)
                        at = i;
                    last = i;
                }
                if (bad == 0)
                    continue;
                differing++;
                double ourFirst = ours.Shown(at);
                Details.Add(string.Format(CultureInfo.InvariantCulture, "{0},{1},{2},{3},{4},{5},{6}", Quote(title), theirs.Length - 1, bad, at, last, ourFirst, theirs[at]));
                first ??= string.Format(CultureInfo.InvariantCulture, "'{0}' differs on {1} of {2} bars, first on bar {3} ({4}): {5}, TradingView {6}",
                    title, bad, theirs.Length - 1, at, _time[at], ourFirst, theirs[at]);
            }
            if (missing.Count > 0)
                return $"no plot '{missing[0]}'" + (missing.Count > 1 ? $" and {missing.Count - 1} more of TradingView's columns" : "") + (first is null ? "" : "; " + first);
            return first is null ? null : first + (differing > 1 ? $"; {differing - 1} more columns differ" : "");
        }

        private static string Quote(string field) => "\"" + field.Replace("\"", "\"\"") + "\"";

        private static double Number(string text) =>
            text.Length == 0 || text == "NaN" ? double.NaN : text == "?" ? double.PositiveInfinity
                : double.Parse(text, NumberStyles.Float, CultureInfo.InvariantCulture);

        /// <summary>The fields of a CSV line; a quoted field may hold commas and doubled quotes.</summary>
        private static List<string> Split(string line)
        {
            var fields = new List<string>();
            var field = new StringBuilder();
            bool quoted = false;
            for (int i = 0; i < line.Length; i++)
            {
                char ch = line[i];
                if (quoted && ch == '"' && i + 1 < line.Length && line[i + 1] == '"')
                {
                    field.Append('"');
                    i++;
                }
                else if (ch == '"')
                    quoted = !quoted;
                else if (ch == ',' && !quoted)
                {
                    fields.Add(field.ToString());
                    field.Clear();
                }
                else
                    field.Append(ch);
            }
            fields.Add(field.ToString());
            return fields;
        }
    }
}
