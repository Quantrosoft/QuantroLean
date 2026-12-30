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
    // line.*, label.*, box.*, table.*, linefill.*, polyline.* and chart.point.*. Drawings do not change a strategy's
    // trades; they are kept so scripts that read them back (line.get_price, label.get_text, the *.all arrays) see
    // the values TradingView documents. Styling is stored by name and not interpreted.
    //
    // Semantics with evidence:
    // - Over max_lines_count / max_labels_count / max_boxes_count / max_polylines_count (default 50) the oldest
    //   drawings are deleted (the declaration statements' documented garbage collection).
    // - The x coordinates of lines, labels and boxes are whole: a fraction is cut (measured on TradingView,
    //   Tealstreet/tealscript-oracle, "Inherited box split alias v1").
    // - line.get_price treats the line as extend.both (documented remark of line.get_price); a vertical line has no price
    //   (measured, "line-price-vertical", v5 and v6).
    // - A pair of lines has one linefill: linefill.new with the same two lines gives the linefill there is the new color
    //   (measured, "linefill-sloped", v5 and v6: both ids stay valid, one delete removes both).
    // - A position holds one table: a table made or moved there replaces the one before it, whose id is na from then on
    //   (measured, "table-relocation" and "table-survival", v5 and v6).
    // - chart.point.now records the bar's time and index (documented remark of chart.point.now).
    // - polyline.new with na points creates one polyline without points (OpenPineScript's TradingView probe
    //   tests/v6/runtime/array_some_abs_polyline_tv.test.ts).
    // Not measured yet: setters and getters on an na id (setters do nothing, getters return na here).
    public static partial class P
    {
        static double X(double x) => Math.Truncate(x);

        /// <summary>An x coordinate as it is set: whole, and for xloc.bar_index at most 500 bars after the chart's last bar and
        /// 10,000 bars before the current one, else the script stops. Both limits are measured on TradingView
        /// (Tealstreet/tealscript-oracle): `bar_index + 501` stops on the chart's last bar and `last_bar_index + 501` on bar 0
        /// ("V3-DRAWING-01" to "-11", v6), and box.new(left = 0) on every bar stops on bar 10001 ("box-local", v5 and
        /// v6).</summary>
        static double Place(double x, string? xloc, string fn, string name)
        {
            x = Math.Truncate(x);
            if (xloc != "bar_time" && PineContext.Current is { } C)
            {
                if (x > C.last_bar_index + 500 && !PineAssumptions.Take("a drawing more than 500 bars after the last bar stays"))
                    throw new PineRuntimeException("Objects positioned using xloc.bar_index cannot be drawn further than 500 bars into the future.");
                if (x < C.Bar - 10000)
                    throw new PineRuntimeException($"Bar index value of the `{name}` argument ({x.ToString("0", CultureInfo.InvariantCulture)}) in `{fn}()` is too far from the current bar index. Try using `time` instead.");
            }
            return x;
        }

        static double Place(PineChartPoint p, string? xloc, string fn) => Place(X(p, xloc), xloc, fn, "point");

        /// <summary>The time or the index of a point. A drawing at an undefined point stops the script, one set to it too, also
        /// when the drawing itself is na (measured on TradingView, helenananaa/pine-compat-runtime, MIT, docs/evidence, "point"
        /// 41, v5 and v6).</summary>
        static double X(PineChartPoint p, string? xloc) => xloc == "bar_time" ? G.Obj(p, "time").time : G.Obj(p, "index").index;

        /// <summary>The value of an `extend` argument; any other text than those of the constants stops the script (measured,
        /// the same source, "extend" 40, v5 and v6).</summary>
        static string Extended(string? extend, string fn) => extend is "n" or "r" or "l" or "b" ? extend
            : throw new PineRuntimeException($"Invalid value of the 'extend' argument ('{extend}') in the '{fn}' function.");

        /// <summary>A size in points is at least 0 (measured on TradingView for label.set_size, v6).</summary>
        static object? Points(PineSize size, string defaultSize, string fn, string name)
        {
            object? value = size.Or(defaultSize);
            if (value is double points && points < 0)
                throw new PineRuntimeException($"Invalid value of the '{name}' argument ({((int)points).ToString(CultureInfo.InvariantCulture)}) in the '{fn}' function. It must be >= 0.");
            return value;
        }

        // ---- chart.point ----

        public static PineChartPoint chart_point_new(double time, double index, double price) => new() { time = time, index = index, price = price };
        public static PineChartPoint chart_point_from_index(double index, double price) => new() { index = index, price = price };
        public static PineChartPoint chart_point_from_time(double time, double price) => new() { time = time, price = price };
        public static PineChartPoint chart_point_now(PineContext C, double price = double.NaN) =>
            new() { time = C.time, index = C.bar_index, price = double.IsNaN(price) ? C.close : price };
        public static PineChartPoint chart_point_copy(PineChartPoint id) => G.Obj(id, "index").Copy();

        // ---- line ----

        public static PineLine line_new(PineContext C, double x1, double y1, double x2, double y2, string xloc = "bar_index",
            string extend = "n", PineColor color = default, string style = "style_solid", double width = 1, bool force_overlay = false)
        {
            var l = new PineLine { X1 = Place(x1, xloc, "line.new", "x1"), Y1 = y1, X2 = Place(x2, xloc, "line.new", "x2"), Y2 = y2, Xloc = xloc ?? "bar_index", Extend = Extended(extend, "line.new") };
            l.Set("color", color);
            l.Set("style", style);
            l.Set("width", width);
            C.Out.Track(C.Out.Lines, l, C.Declaration.MaxLinesCount);
            return l;
        }

        public static PineLine line_new(PineContext C, PineChartPoint first_point, PineChartPoint second_point, string xloc = "bar_index",
            string extend = "n", PineColor color = default, string style = "style_solid", double width = 1, bool force_overlay = false) =>
            line_new(C, X(first_point, xloc), first_point.price, X(second_point, xloc), second_point.price,
                xloc, extend, color, style, width);

        public static PineLine line_copy(PineContext C, PineLine id)
        {
            if (id is null)
                return null!;
            var c = (PineLine)id.CloneDrawing();
            C.Out.Track(C.Out.Lines, c, C.Declaration.MaxLinesCount);
            return c;
        }

        public static void line_delete(PineContext C, PineLine id) => PineOutput.Remove(C.Out.Lines, id);

        public static double line_get_x1(PineLine id) => id?.X1 ?? double.NaN;
        public static double line_get_x2(PineLine id) => id?.X2 ?? double.NaN;
        public static double line_get_y1(PineLine id) => id?.Y1 ?? double.NaN;
        public static double line_get_y2(PineLine id) => id?.Y2 ?? double.NaN;

        public static double line_get_price(PineLine id, double x)
        {
            if (id is null)
                return double.NaN;
            if (id.Xloc != "bar_index")
                throw new PineRuntimeException("'line.get_price' must be used with lines created using 'xloc=xloc.bar_index'.");
            if (id.X2 == id.X1)
                return double.NaN;
            return id.Y1 + (x - id.X1) * (id.Y2 - id.Y1) / (id.X2 - id.X1);
        }

        /// <summary>A setter: a deleted drawing is only off the chart, its fields still take values and read back
        /// (TradingView's list of the pineforge probe drawing-delete-halt, whose level is read from a deleted line, 2522
        /// trades; PyneCore lib/line.py, label.py, box.py delete() only drop the object from the chart's list).</summary>
        static void Edit<T>(T id, Action<T> set) where T : PineDrawing
        {
            if (id is not null)
            {
                id.Changing();
                set(id);
            }
        }

        public static void line_set_x1(PineLine id, double x) => Edit(id, l => l.X1 = Place(x, l.Xloc, "line.set_x1", "x"));
        public static void line_set_x2(PineLine id, double x) => Edit(id, l => l.X2 = Place(x, l.Xloc, "line.set_x2", "x"));
        public static void line_set_y1(PineLine id, double y) => Edit(id, l => l.Y1 = y);
        public static void line_set_y2(PineLine id, double y) => Edit(id, l => l.Y2 = y);
        public static void line_set_xy1(PineLine id, double x, double y) => Edit(id, l => (l.X1, l.Y1) = (Place(x, l.Xloc, "line.set_xy1", "x"), y));
        public static void line_set_xy2(PineLine id, double x, double y) => Edit(id, l => (l.X2, l.Y2) = (Place(x, l.Xloc, "line.set_xy2", "x"), y));
        public static void line_set_xloc(PineLine id, double x1, double x2, string xloc) => Edit(id, l => (l.X1, l.X2, l.Xloc) = (Place(x1, xloc, "line.set_xloc", "x1"), Place(x2, xloc, "line.set_xloc", "x2"), xloc));
        public static void line_set_extend(PineLine id, string extend) => Edit(id, l => l.Extend = Extended(extend, "line.set_extend"));
        public static void line_set_color(PineLine id, PineColor color) => Edit(id, l => l.Set("color", color));
        public static void line_set_style(PineLine id, string style) => Edit(id, l => l.Set("style", style));
        public static void line_set_width(PineLine id, double width) => Edit(id, l => l.Set("width", width));
        public static void line_set_first_point(PineLine id, PineChartPoint point)
        {
            X(point, id?.Xloc);
            Edit(id, l => (l.X1, l.Y1) = (Place(point, l.Xloc, "line.set_first_point"), point.price));
        }
        public static void line_set_second_point(PineLine id, PineChartPoint point)
        {
            X(point, id?.Xloc);
            Edit(id, l => (l.X2, l.Y2) = (Place(point, l.Xloc, "line.set_second_point"), point.price));
        }

        // ---- label ----

        public static PineLabel label_new(PineContext C, double x, double y, string text = "", string xloc = "bar_index", string yloc = "price",
            PineColor color = default, string style = "style_label_down", PineColor textcolor = default, PineSize size = default,
            string textalign = "center", string tooltip = null!, string text_font_family = "default", bool force_overlay = false,
            double text_formatting = 0)
        {
            var l = new PineLabel { X = Place(x, xloc, "label.new", "x"), Y = y, Text = text, Xloc = xloc ?? "bar_index", Yloc = yloc ?? "price" };
            l.Set("color", color);
            l.Set("style", style);
            l.Set("textcolor", textcolor);
            l.Set("size", Points(size, "normal", "label.new", "size"));
            l.Set("textalign", textalign);
            l.Set("tooltip", tooltip);
            l.Set("text_font_family", text_font_family);
            C.Out.Track(C.Out.Labels, l, C.Declaration.MaxLabelsCount);
            return l;
        }

        public static PineLabel label_new(PineContext C, PineChartPoint point, string text = "", string xloc = "bar_index", string yloc = "price",
            PineColor color = default, string style = "style_label_down", PineColor textcolor = default, PineSize size = default,
            string textalign = "center", string tooltip = null!, string text_font_family = "default", bool force_overlay = false,
            double text_formatting = 0) =>
            label_new(C, X(point, xloc), point.price, text, xloc, yloc, color, style, textcolor, size, textalign, tooltip, text_font_family);

        public static PineLabel label_copy(PineContext C, PineLabel id)
        {
            if (id is null)
                return null!;
            var c = (PineLabel)id.CloneDrawing();
            C.Out.Track(C.Out.Labels, c, C.Declaration.MaxLabelsCount);
            return c;
        }

        public static void label_delete(PineContext C, PineLabel id) => PineOutput.Remove(C.Out.Labels, id);
        public static double label_get_x(PineLabel id) => id?.X ?? double.NaN;
        public static double label_get_y(PineLabel id) => id?.Y ?? double.NaN;
        public static string label_get_text(PineLabel id) => id?.Text!;

        public static void label_set_x(PineLabel id, double x) => Edit(id, l => l.X = Place(x, l.Xloc, "label.set_x", "x"));
        public static void label_set_y(PineLabel id, double y) => Edit(id, l => l.Y = y);
        public static void label_set_xy(PineLabel id, double x, double y) => Edit(id, l => (l.X, l.Y) = (Place(x, l.Xloc, "label.set_xy", "x"), y));
        public static void label_set_xloc(PineLabel id, double x, string xloc) => Edit(id, l => (l.X, l.Xloc) = (Place(x, xloc, "label.set_xloc", "x"), xloc));
        public static void label_set_yloc(PineLabel id, string yloc) => Edit(id, l => l.Yloc = yloc);
        public static void label_set_point(PineLabel id, PineChartPoint point)
        {
            X(point, id?.Xloc);
            Edit(id, l => (l.X, l.Y) = (Place(point, l.Xloc, "label.set_point"), point.price));
        }
        public static void label_set_text(PineLabel id, string text) => Edit(id, l => l.Text = text);
        public static void label_set_color(PineLabel id, PineColor color) => Edit(id, l => l.Set("color", color));
        public static void label_set_textcolor(PineLabel id, PineColor textcolor) => Edit(id, l => l.Set("textcolor", textcolor));
        public static void label_set_style(PineLabel id, string style) => Edit(id, l => l.Set("style", style));
        public static void label_set_size(PineLabel id, PineSize size = default) => Edit(id, l => l.Set("size", Points(size, "normal", "label.set_size", "size")));
        public static void label_set_textalign(PineLabel id, string textalign) => Edit(id, l => l.Set("textalign", textalign));
        public static void label_set_tooltip(PineLabel id, string tooltip = null!) => Edit(id, l => l.Set("tooltip", tooltip));
        public static void label_set_text_font_family(PineLabel id, string text_font_family) => Edit(id, l => l.Set("text_font_family", text_font_family));
        public static void label_set_text_formatting(PineLabel id, double text_formatting) => Edit(id, l => l.Set("text_formatting", text_formatting));

        // ---- box ----

        public static PineBox box_new(PineContext C, double left, double top, double right, double bottom, PineColor border_color = default,
            double border_width = 1, string border_style = "style_solid", string extend = "n", string xloc = "bar_index",
            PineColor bgcolor = default, string text = "", PineSize text_size = default, PineColor text_color = default,
            string text_halign = "center", string text_valign = "center", string text_wrap = "none", string text_font_family = "default",
            bool force_overlay = false, double text_formatting = 0)
        {
            var b = new PineBox { Left = Place(left, xloc, "box.new", "left"), Top = top, Right = Place(right, xloc, "box.new", "right"), Bottom = bottom, Xloc = xloc ?? "bar_index" };
            b.Set("border_color", border_color);
            b.Set("border_width", border_width);
            b.Set("border_style", border_style);
            b.Set("extend", Extended(extend, "box.new"));
            b.Set("bgcolor", bgcolor);
            b.Set("text", text);
            b.Set("text_size", Points(text_size, "auto", "box.new", "text_size"));
            b.Set("text_color", text_color);
            b.Set("text_halign", text_halign);
            b.Set("text_valign", text_valign);
            b.Set("text_wrap", text_wrap);
            b.Set("text_font_family", text_font_family);
            C.Out.Track(C.Out.Boxes, b, C.Declaration.MaxBoxesCount);
            return b;
        }

        public static PineBox box_new(PineContext C, PineChartPoint top_left, PineChartPoint bottom_right, PineColor border_color = default,
            double border_width = 1, string border_style = "style_solid", string extend = "n", string xloc = "bar_index",
            PineColor bgcolor = default, string text = "", PineSize text_size = default, PineColor text_color = default,
            string text_halign = "center", string text_valign = "center", string text_wrap = "none", string text_font_family = "default",
            bool force_overlay = false, double text_formatting = 0) =>
            box_new(C, X(top_left, xloc), top_left.price, X(bottom_right, xloc), bottom_right.price,
                border_color, border_width, border_style, extend, xloc, bgcolor, text, text_size, text_color, text_halign, text_valign,
                text_wrap, text_font_family);

        public static PineBox box_copy(PineContext C, PineBox id)
        {
            if (id is null)
                return null!;
            var c = (PineBox)id.CloneDrawing();
            C.Out.Track(C.Out.Boxes, c, C.Declaration.MaxBoxesCount);
            return c;
        }

        public static void box_delete(PineContext C, PineBox id) => PineOutput.Remove(C.Out.Boxes, id);
        public static double box_get_left(PineBox id) => id?.Left ?? double.NaN;
        public static double box_get_right(PineBox id) => id?.Right ?? double.NaN;
        public static double box_get_top(PineBox id) => id?.Top ?? double.NaN;
        public static double box_get_bottom(PineBox id) => id?.Bottom ?? double.NaN;

        public static void box_set_left(PineBox id, double left) => Edit(id, b => b.Left = Place(left, b.Xloc, "box.set_left", "left"));
        public static void box_set_right(PineBox id, double right) => Edit(id, b => b.Right = Place(right, b.Xloc, "box.set_right", "right"));
        public static void box_set_top(PineBox id, double top) => Edit(id, b => b.Top = top);
        public static void box_set_bottom(PineBox id, double bottom) => Edit(id, b => b.Bottom = bottom);
        public static void box_set_lefttop(PineBox id, double left, double top) => Edit(id, b => (b.Left, b.Top) = (Place(left, b.Xloc, "box.set_lefttop", "left"), top));
        public static void box_set_rightbottom(PineBox id, double right, double bottom) => Edit(id, b => (b.Right, b.Bottom) = (Place(right, b.Xloc, "box.set_rightbottom", "right"), bottom));
        public static void box_set_top_left_point(PineBox id, PineChartPoint point)
        {
            X(point, id?.Xloc);
            Edit(id, b => (b.Left, b.Top) = (Place(point, b.Xloc, "box.set_top_left_point"), point.price));
        }
        public static void box_set_bottom_right_point(PineBox id, PineChartPoint point)
        {
            X(point, id?.Xloc);
            Edit(id, b => (b.Right, b.Bottom) = (Place(point, b.Xloc, "box.set_bottom_right_point"), point.price));
        }
        public static void box_set_xloc(PineBox id, double left, double right, string xloc) => Edit(id, b => (b.Left, b.Right, b.Xloc) = (Place(left, xloc, "box.set_xloc", "left"), Place(right, xloc, "box.set_xloc", "right"), xloc));
        public static void box_set_bgcolor(PineBox id, PineColor color) => Edit(id, b => b.Set("bgcolor", color));
        public static void box_set_border_color(PineBox id, PineColor color) => Edit(id, b => b.Set("border_color", color));
        public static void box_set_border_style(PineBox id, string style) => Edit(id, b => b.Set("border_style", style));
        public static void box_set_border_width(PineBox id, double width) => Edit(id, b => b.Set("border_width", width));
        public static void box_set_extend(PineBox id, string extend) => Edit(id, b => b.Set("extend", Extended(extend, "box.set_extend")));
        public static void box_set_text(PineBox id, string text) => Edit(id, b => b.Set("text", text));
        public static void box_set_text_color(PineBox id, PineColor text_color) => Edit(id, b => b.Set("text_color", text_color));
        public static void box_set_text_size(PineBox id, PineSize text_size) => Edit(id, b => b.Set("text_size", Points(text_size, "auto", "box.set_text_size", "text_size")));
        public static void box_set_text_halign(PineBox id, string text_halign) => Edit(id, b => b.Set("text_halign", text_halign));
        public static void box_set_text_valign(PineBox id, string text_valign) => Edit(id, b => b.Set("text_valign", text_valign));
        public static void box_set_text_wrap(PineBox id, string text_wrap) => Edit(id, b => b.Set("text_wrap", text_wrap));
        public static void box_set_text_font_family(PineBox id, string text_font_family) => Edit(id, b => b.Set("text_font_family", text_font_family));
        public static void box_set_text_formatting(PineBox id, double text_formatting) => Edit(id, b => b.Set("text_formatting", text_formatting));

        // ---- table ----

        public static PineTable table_new(PineContext C, string position, double columns, double rows, PineColor bgcolor = default,
            PineColor frame_color = default, double frame_width = 0, PineColor border_color = default, double border_width = 0,
            bool force_overlay = false)
        {
            foreach (var (name, value) in new[] { ("columns", columns), ("rows", rows) })
                if (value <= -1)
                    throw new PineRuntimeException($"Invalid value of the '{name}' argument ({((int)value).ToString(CultureInfo.InvariantCulture)}) in the 'table.new' function. It must be >= 0.");
            var t = new PineTable { Position = position, Columns = Size(columns), Rows = Size(rows), Main = force_overlay || C.Declaration.Overlay };
            TakePosition(C, t);
            t.Set("bgcolor", bgcolor);
            t.Set("frame_color", frame_color);
            t.Set("frame_width", frame_width);
            t.Set("border_color", border_color);
            t.Set("border_width", border_width);
            C.Out.DrawingsCreated++;
            C.Out.Tables.Items.Add(t);
            C.Out.Tables.Wrote();
            return t;
        }

        /// <summary>Removes the table that holds the position of this one.</summary>
        static void TakePosition(PineContext C, PineTable t)
        {
            var other = C.Out.Tables.Items.Find(o => o != t && o.Position == t.Position && o.Main == t.Main);
            if (other is null)
                return;
            PineOutput.Remove(C.Out.Tables, other);
            other.Replaced = true;
        }

        // An na column or row is the first one (measured on TradingView: PyneCore t10_drawing test_012, and "table na row" of
        // Tealstreet/tealscript-oracle, which stops nothing).
        static int Coordinate(double value) => double.IsNaN(value) ? 0 : (int)value;

        static Dictionary<string, object?>? Cell(PineTable t, double column, double row)
        {
            if (t is null || t.Deleted)
                return null;
            int c = Coordinate(column), r = Coordinate(row);
            if (c < 0 || c >= t.Columns)
                throw new PineRuntimeException($"Column {c} is out of table bounds, number of columns is {t.Columns}.");
            if (r < 0 || r >= t.Rows)
                throw new PineRuntimeException($"Row {r} is out of table bounds, number of rows is {t.Rows}.");
            // Every caller changes the cell it gets.
            t.Changing();
            if (!t.Cells.TryGetValue((c, r), out var cell))
                t.Cells[(c, r)] = cell = new Dictionary<string, object?>(StringComparer.Ordinal);
            return cell;
        }

        public static void table_cell(PineTable table_id, double column, double row, string text = "", double width = 0, double height = 0,
            PineColor text_color = default, string text_halign = "center", string text_valign = "center", PineSize text_size = default,
            PineColor bgcolor = default, string tooltip = null!, string text_font_family = "default", double text_formatting = 0)
        {
            var cell = Cell(table_id, column, row);
            if (cell is null)
                return;
            cell["text"] = text;
            cell["width"] = width;
            cell["height"] = height;
            cell["text_color"] = text_color;
            cell["text_halign"] = text_halign;
            cell["text_valign"] = text_valign;
            cell["text_size"] = Points(text_size, "normal", "table.cell", "text_size");
            cell["bgcolor"] = bgcolor;
            cell["tooltip"] = tooltip;
            cell["text_font_family"] = text_font_family;
        }

        static void SetCell(PineTable t, double column, double row, string name, object? value)
        {
            var cell = Cell(t, column, row);
            if (cell is not null)
                cell[name] = value;
        }

        public static void table_cell_set_text(PineTable table_id, double column, double row, string text) => SetCell(table_id, column, row, "text", text);
        public static void table_cell_set_bgcolor(PineTable table_id, double column, double row, PineColor bgcolor = default) => SetCell(table_id, column, row, "bgcolor", bgcolor);
        public static void table_cell_set_text_color(PineTable table_id, double column, double row, PineColor text_color) => SetCell(table_id, column, row, "text_color", text_color);
        public static void table_cell_set_width(PineTable table_id, double column, double row, double width = 0) => SetCell(table_id, column, row, "width", width);
        public static void table_cell_set_height(PineTable table_id, double column, double row, double height = 0) => SetCell(table_id, column, row, "height", height);
        public static void table_cell_set_text_halign(PineTable table_id, double column, double row, string text_halign) => SetCell(table_id, column, row, "text_halign", text_halign);
        public static void table_cell_set_text_valign(PineTable table_id, double column, double row, string text_valign) => SetCell(table_id, column, row, "text_valign", text_valign);
        public static void table_cell_set_text_size(PineTable table_id, double column, double row, PineSize text_size = default) => SetCell(table_id, column, row, "text_size", Points(text_size, "normal", "table.cell_set_text_size", "text_size"));
        public static void table_cell_set_tooltip(PineTable table_id, double column, double row, string tooltip = null!) => SetCell(table_id, column, row, "tooltip", tooltip);
        public static void table_cell_set_text_font_family(PineTable table_id, double column, double row, string text_font_family) => SetCell(table_id, column, row, "text_font_family", text_font_family);
        public static void table_cell_set_text_formatting(PineTable table_id, double column, double row, double text_formatting) => SetCell(table_id, column, row, "text_formatting", text_formatting);

        public static void table_clear(PineTable table_id, double start_column, double start_row, double end_column = double.NaN, double end_row = double.NaN)
        {
            if (table_id is null)
                return;
            table_id.Changing();
            int c0 = Coordinate(start_column), r0 = Coordinate(start_row);
            int c1 = double.IsNaN(end_column) ? c0 : (int)end_column, r1 = double.IsNaN(end_row) ? r0 : (int)end_row;
            for (int c = c0; c <= c1; c++)
                for (int r = r0; r <= r1; r++)
                    table_id.Cells.Remove((c, r));
        }

        public static void table_merge_cells(PineTable table_id, double start_column, double start_row, double end_column, double end_row)
        {
            // Measured on TradingView, Tealstreet/tealscript-oracle, v6 ("merge reversed corners").
            if (table_id is not null && (start_column > end_column || start_row > end_row))
                throw new PineRuntimeException($"Start cell in [{(int)start_column}, {(int)start_row}] cannot be below or to the right of the end cell [{(int)end_column}, {(int)end_row}].");
            table_id?.Set($"merge_{Coordinate(start_column)}_{Coordinate(start_row)}", (Coordinate(end_column), Coordinate(end_row)));
        }

        public static void table_delete(PineContext C, PineTable table_id) => PineOutput.Remove(C.Out.Tables, table_id);
        public static void table_set_position(PineContext C, PineTable table_id, string position) => Edit(table_id, t =>
        {
            t.Position = position;
            if (!t.Deleted)
                TakePosition(C, t);
        });
        public static void table_set_bgcolor(PineTable table_id, PineColor bgcolor = default) => Edit(table_id, t => t.Set("bgcolor", bgcolor));
        public static void table_set_border_color(PineTable table_id, PineColor border_color = default) => Edit(table_id, t => t.Set("border_color", border_color));
        public static void table_set_border_width(PineTable table_id, double border_width = 0) => Edit(table_id, t => t.Set("border_width", border_width));
        public static void table_set_frame_color(PineTable table_id, PineColor frame_color = default) => Edit(table_id, t => t.Set("frame_color", frame_color));
        public static void table_set_frame_width(PineTable table_id, double frame_width = 0) => Edit(table_id, t => t.Set("frame_width", frame_width));

        // ---- linefill ----

        public static PineLinefill linefill_new(PineContext C, PineLine line1, PineLine line2, PineColor color)
        {
            // The linefills are in the order they were made, and one of these two lines is younger than both of them.
            var fills = C.Out.Linefills.Items;
            for (int i = fills.Count - 1; i >= 0 && line1 is not null && line2 is not null && fills[i].Serial > Math.Max(line1.Serial, line2.Serial); i--)
                if (fills[i].Line1 == line1 && fills[i].Line2 == line2)
                {
                    fills[i].Set("color", color);
                    return fills[i];
                }
            var f = new PineLinefill { Line1 = line1, Line2 = line2 };
            f.Set("color", color);
            C.Out.DrawingsCreated++;
            C.Out.Linefills.Items.Add(f);
            C.Out.Linefills.Wrote();
            return f;
        }

        public static void linefill_delete(PineContext C, PineLinefill id) => PineOutput.Remove(C.Out.Linefills, id);
        public static PineLine linefill_get_line1(PineLinefill id) => id?.Line1!;
        public static PineLine linefill_get_line2(PineLinefill id) => id?.Line2!;
        public static void linefill_set_color(PineLinefill id, PineColor color) => Edit(id, f => f.Set("color", color));

        // ---- polyline ----

        public static PinePolyline polyline_new(PineContext C, PineArray<PineChartPoint> points, bool curved = false, bool closed = false,
            string xloc = "bar_index", PineColor line_color = default, PineColor fill_color = default, string line_style = "style_solid",
            double line_width = 1, bool force_overlay = false)
        {
            var p = new PinePolyline { Points = points is null ? new PineArray<PineChartPoint>() : new PineArray<PineChartPoint>(points.Items) };
            p.Set("curved", curved);
            p.Set("closed", closed);
            p.Set("xloc", xloc);
            p.Set("line_color", line_color);
            p.Set("fill_color", fill_color);
            p.Set("line_style", line_style);
            p.Set("line_width", line_width);
            C.Out.Track(C.Out.Polylines, p, C.Declaration.MaxPolylinesCount);
            return p;
        }

        public static void polyline_delete(PineContext C, PinePolyline id) => PineOutput.Remove(C.Out.Polylines, id);
    }
}
