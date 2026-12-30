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

namespace QuantroLean.Pine.Runtime
{
    /// <summary>A drawing (line, label, box, table, linefill, polyline): the values scripts read back are fields,
    /// the styling is kept as named properties.</summary>
    public abstract class PineDrawing
    {
        [ThreadStatic] private static long t_made;

        /// <summary>While a bar of a strategy(calc_on_order_fills=true) runs its further executions on this thread: the
        /// snapshot that records a drawing before its first change (<see cref="PineStateSnapshot.Record"/>).</summary>
        [ThreadStatic] internal static PineStateSnapshot? Journal;

        /// <summary>How many drawings this thread has made.</summary>
        internal static long Made => t_made;

        /// <summary>The drawing's number on its thread, in the order drawings are made: a snapshot puts back only the
        /// drawings made before it.</summary>
        internal long Serial = ++t_made;

        public bool Deleted;
        public Dictionary<string, object?>? Props;

        /// <summary>Called before every change of the drawing: a field, a property, a table cell, its deletion.</summary>
        internal void Changing() => Journal?.Record(this);

        public void Set(string name, object? value)
        {
            Changing();
            (Props ??= new Dictionary<string, object?>(StringComparer.Ordinal))[name] = value;
        }

        public object? Get(string name) => Props is not null && Props.TryGetValue(name, out var v) ? v : null;

        public PineDrawing CloneDrawing()
        {
            var c = (PineDrawing)MemberwiseClone();
            c.Serial = ++t_made;
            c.Deleted = false;
            if (Props is not null)
                c.Props = new Dictionary<string, object?>(Props, StringComparer.Ordinal);
            return c;
        }
    }

    public sealed class PineChartPoint
    {
        public double time = double.NaN;
        public double index = double.NaN;
        public double price = double.NaN;
        public PineChartPoint Copy() => (PineChartPoint)MemberwiseClone();
    }

    public sealed class PineLine : PineDrawing
    {
        public double X1, Y1, X2, Y2;
        public string Xloc = "bar_index";
        public string Extend = "none";
    }

    public sealed class PineLabel : PineDrawing
    {
        public double X, Y;
        public string? Text;
        public string Xloc = "bar_index";
        public string Yloc = "price";
    }

    public sealed class PineBox : PineDrawing
    {
        public double Left, Top, Right, Bottom;
        public string Xloc = "bar_index";
    }

    public sealed class PineTable : PineDrawing
    {
        public string Position = "";
        public int Columns, Rows;

        /// <summary>Pine version of the script that made the table.</summary>
        public int Version;

        /// <summary>On the main chart instead of the script's own pane: the positions of the two are not the same.</summary>
        public bool Main;

        /// <summary>Another table took this one's position: the table is gone and its id is na.</summary>
        public bool Replaced;
        public readonly Dictionary<(int, int), Dictionary<string, object?>> Cells = new Dictionary<(int, int), Dictionary<string, object?>>();
    }

    public sealed class PineLinefill : PineDrawing
    {
        public PineLine? Line1, Line2;
    }

    public sealed class PinePolyline : PineDrawing
    {
        public PineArray<PineChartPoint>? Points;
    }

    /// <summary>A plot() handle, used by fill().</summary>
    public sealed class PinePlot
    {
        public required string Title { get; init; }
        public int Index { get; init; }
    }

    /// <summary>An hline() handle, used by fill().</summary>
    public sealed class PineHline
    {
        public required string Title { get; init; }
        public double Price { get; init; }
    }

    /// <summary>The volume footprint of a bar (Pine's `footprint`). No run has its data: request.footprint() refuses
    /// the run, so a value of this type is always na.</summary>
    public sealed class PineFootprint
    {
        private PineFootprint() { }
    }

    /// <summary>A row of a volume footprint (Pine's `volume_row`); always na, see <see cref="PineFootprint"/>.</summary>
    public sealed class PineVolumeRow
    {
        private PineVolumeRow() { }
    }

    /// <summary>The values one plot() call site produced, one per bar.</summary>
    public sealed class PlotRecord
    {
        public required string Title { get; init; }
        public required string Kind { get; init; }
        public readonly List<double> Values = new List<double>();

        /// <summary>The offset of the last bar, which moves the whole plot, also when it is a series (measured on
        /// TradingView, Tealstreet/tealscript-oracle: plot-series-offset, plotshape-series-offset, v3 to v5).</summary>
        public int Offset;

        /// <summary>What the chart shows and exports on a bar: the value <see cref="Offset"/> bars earlier, na when it is
        /// infinite or of 1e100 or more (measured there, plot-magnitude-cutoff; the script's own value stays).</summary>
        public double Shown(int bar)
        {
            int k = bar - Offset;
            return k >= 0 && k < Values.Count && Math.Abs(Values[k]) < 1e100 ? Values[k] : double.NaN;
        }
    }

    /// <summary>What a run produced besides the strategy's trades: plots, drawings, alerts and logs.</summary>
    public sealed class PineOutput
    {
        public readonly List<PlotRecord> Plots = new List<PlotRecord>();
        /// <summary>The plot calls of the current bar, in call order; plot() runs only in global scope, so the k-th
        /// call of a bar is always the same call site.</summary>
        public int PlotCursor;
        public readonly PineArray<PineLine> Lines = new PineArray<PineLine>();
        public readonly PineArray<PineLabel> Labels = new PineArray<PineLabel>();
        public readonly PineArray<PineBox> Boxes = new PineArray<PineBox>();
        public readonly PineArray<PineTable> Tables = new PineArray<PineTable>();
        public readonly PineArray<PineLinefill> Linefills = new PineArray<PineLinefill>();
        public readonly PineArray<PinePolyline> Polylines = new PineArray<PinePolyline>();
        public readonly List<string> Alerts = new List<string>();
        public readonly List<string> Logs = new List<string>();
        public long AlertConditionHits;
        /// <summary>How many drawings the run created (also those deleted since).</summary>
        public int DrawingsCreated;
        public bool RecordPlots { get; set; } = true;
        public Action<string>? LogSink { get; set; }

        public void BeginBar() => PlotCursor = 0;

        public PinePlot Plot(string kind, string? title, double value, int bar, double offset = 0)
        {
            int k = PlotCursor++;
            if (k == Plots.Count)
                Plots.Add(new PlotRecord { Title = title ?? $"Plot{k}", Kind = kind });
            var rec = Plots[k];
            rec.Offset = double.IsNaN(offset) ? 0 : (int)offset;
            if (RecordPlots)
            {
                while (rec.Values.Count < bar)
                    rec.Values.Add(double.NaN);
                if (rec.Values.Count == bar)
                    rec.Values.Add(value);
                else
                    rec.Values[bar] = value;
            }
            return new PinePlot { Title = rec.Title, Index = k };
        }

        /// <summary>How many drawings over the script's limit TradingView keeps before it collects.</summary>
        private const int Slack = 5;

        /// <summary>Adds a new drawing and deletes the oldest ones over the script's limit as TradingView does: nothing
        /// until more than five are over it, then all that are (measured, Tealstreet/tealscript-oracle, drawing-gc and
        /// drawing-cadence: limits 1 to 500, lines, labels, boxes and polylines, also several new ones on one bar, pauses
        /// and deletions between them).</summary>
        public void Track<T>(PineArray<T> all, T drawing, int max) where T : PineDrawing
        {
            DrawingsCreated++;
            all.Items.Add(drawing);
            int over = all.Items.Count - Math.Max(max, 1);
            if (over > Slack)
            {
                for (int i = 0; i < over; i++)
                {
                    all.Items[i].Changing();
                    all.Items[i].Deleted = true;
                }
                all.Items.RemoveRange(0, over);
            }
            all.Wrote();
        }

        /// <summary>Deletes a drawing. A deleted drawing is in no list any more (<see cref="Track{T}"/> and this method
        /// take it out where they mark it, and a state snapshot puts both back together), so its list is not searched
        /// again; the search starts at the newest drawing (a published script deleted the same linefill nine times per
        /// bar while its list grew to tens of thousands).</summary>
        public static void Remove<T>(PineArray<T> all, T? drawing) where T : PineDrawing
        {
            if (drawing is null)
                return;
            if (!drawing.Deleted)
            {
                drawing.Changing();
                drawing.Deleted = true;
                int k = all.Items.LastIndexOf(drawing);
                if (k >= 0)
                    all.Items.RemoveAt(k);
            }
            all.Wrote();
        }
    }
}
