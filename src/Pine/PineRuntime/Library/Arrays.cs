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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    // array.*, map.* and matrix.*. Parameter names are the catalog's (the code generator passes named arguments by
    // them). int and float elements are both double; na of a reference (array, map, matrix) is null.
    //
    // Semantics with evidence (facts recorded by OpenPineScript's TradingView probe tests, only the facts used):
    // - array.get with an na index returns na (tests/common/array_get_na_tv.test.ts, a TradingView capture of get
    //   only). An na index of any other array function is refused: the test's "set still rejects an na index" is
    //   OpenPineScript's own engine, not a capture; a script published on TradingView calls array.set with an na
    //   index on its first bar (25b3d4ebfd7a, with its exact library version), so an error is not established either.
    // - The out-of-bounds message is "In 'array.get()' function. Index 5 is out of bounds, array size is 3."
    //   (tests/v5/runtime/array_get_out_of_bounds_tv.test.ts).
    // - array.some / array.every of an EMPTY array are both false; array.abs returns a new array and keeps na
    //   (tests/v6/runtime/array_some_abs_polyline_tv.test.ts).
    // - variance = sum(x^2)/d - mean*(sum(x)/d) with d = n (biased, the default) or n - 1, not clamped at 0, and
    //   stdev = sqrt(variance) (na below 0); covariance is two-pass sum((x - mx)(y - my))/d
    //   (tests/common/array_variance_formula_tv.test.ts, tests/common/array_dispersion_tv.test.ts).
    // Not measured yet: how na elements take part in sum/avg/min/max/median/sort (IEEE propagation here, na sorted
    // last), and the string sort order (ordinal here).
    public static partial class P
    {
        static int Size(double size) => double.IsNaN(size) ? 0 : Math.Max(0, (int)size);

        static int At<T>(PineArray<T> id, double index, string fn)
        {
            if (id is null)
                throw new PineRuntimeException($"In '{fn}()' function. Cannot call methods on an na array.");
            int n = id.Items.Count;
            if (double.IsNaN(index))
                throw new PineNotSupportedException($"{fn}() with an na index (TradingView's handling is not measured yet)");
            int i = (int)index;
            int j = i < 0 ? FromEnd(i, n) : i;
            if (j < 0 || j >= n)
                throw new PineRuntimeException(
                    $"In '{fn}()' function. Index {i} is out of bounds, array size is {n}.");
            return j;
        }

        /// <summary>A negative index counts from the end since v6; before it is out of bounds (TradingView's migration guide to
        /// v6, "Negative indices in arrays"; measured in v5 for array.get).</summary>
        static int FromEnd(int index, int size) => PineContext.Current is { Version: < 6 } ? index : index + size;

        static PineArray<T> Need<T>(PineArray<T> id, string fn) =>
            id ?? throw new PineRuntimeException($"In '{fn}()' function. Cannot call methods on an na array.");

        // ---- construction ----

        // "Initial value of all array elements. Optional. The default is 'na'." (reference, array.new<type>)
        public static PineArray<T> array_new<T>(double size = 0) => new PineArray<T>(Size(size), Na<T>.Value);
        public static PineArray<T> array_new<T>(double size, T initial_value) => new PineArray<T>(Size(size), initial_value);
        public static PineArray<double> array_new_float(double size = 0, double initial_value = double.NaN) => new(Size(size), initial_value);
        public static PineArray<double> array_new_int(double size = 0, double initial_value = double.NaN) => new(Size(size), initial_value);
        /// <summary>array.new_bool() where a bool can be na (<see cref="PineBool"/>): na is the default of its elements.</summary>
        public static PineArray<PineBool> array_new_bool_na(double size = 0, PineBool initial_value = default) => new(Size(size), initial_value);
        public static PineArray<bool> array_new_bool(double size = 0, bool initial_value = false) => new(Size(size), initial_value);
        public static PineArray<string> array_new_string(double size = 0, string initial_value = null!) => new(Size(size), initial_value);
        public static PineArray<PineColor> array_new_color(double size = 0, PineColor initial_value = default) => new(Size(size), initial_value);
        public static PineArray<PineLine> array_new_line(double size = 0, PineLine initial_value = null!) => new(Size(size), initial_value);
        public static PineArray<PineLabel> array_new_label(double size = 0, PineLabel initial_value = null!) => new(Size(size), initial_value);
        public static PineArray<PineBox> array_new_box(double size = 0, PineBox initial_value = null!) => new(Size(size), initial_value);
        public static PineArray<PineTable> array_new_table(double size = 0, PineTable initial_value = null!) => new(Size(size), initial_value);
        public static PineArray<PineLinefill> array_new_linefill(double size = 0, PineLinefill initial_value = null!) => new(Size(size), initial_value);
        public static PineArray<T> array_from<T>(params T[] element) => new PineArray<T>(element);
        public static PineArray<T> array_copy<T>(PineArray<T> id) => new PineArray<T>(Need(id, "array.copy").Items);

        // ---- element access ----

        public static T array_get<T>(PineArray<T> id, double index)
        {
            if (double.IsNaN(index) && id is not null)
                return Na<T>.Value;
            // At() first: it reports an na array; `id.Items[At(...)]` would read id.Items before the call.
            int i = At(id!, index, "array.get");
            return id!.Items[i];
        }

        /// <summary>array.set; an na index is a no-op, on an empty array too (measured on TradingView by PyneSys,
        /// PyneCore lib/array.py set(): "set([10, 20, 30, 40], na, 99) -> 10,20,30,40").</summary>
        public static void array_set<T>(PineArray<T> id, double index, T value)
        {
            if (double.IsNaN(index) && id is not null)
                return;
            int i = At(id!, index, "array.set");
            id!.Items[i] = value;
            id.Wrote();
        }

        public static T array_first<T>(PineArray<T> id)
        {
            if (Need(id, "array.first").Items.Count == 0)
                throw new PineRuntimeException("In 'array.first()' function. Cannot get the first element of an empty array.");
            return id.Items[0];
        }

        public static T array_last<T>(PineArray<T> id)
        {
            if (Need(id, "array.last").Items.Count == 0)
                throw new PineRuntimeException("In 'array.last()' function. Cannot get the last element of an empty array.");
            return id.Items[^1];
        }

        public static double array_size<T>(PineArray<T> id) => id is null ? double.NaN : id.Items.Count;

        // ---- modification ----

        public static void array_push<T>(PineArray<T> id, T value)
        {
            Need(id, "array.push").Items.Add(value);
            id.Wrote();
        }

        public static void array_unshift<T>(PineArray<T> id, T value)
        {
            Need(id, "array.unshift").Items.Insert(0, value);
            id.Wrote();
        }

        public static void array_insert<T>(PineArray<T> id, double index, T value)
        {
            Need(id, "array.insert");
            int n = id.Items.Count;
            // An na index appends (measured on TradingView by PyneSys, PyneCore lib/array.py insert():
            // "insert([10, 20, 30, 40], na, 77) -> 10,20,30,40,77", "insert(array.new_int(), na, 77) -> 77").
            if (double.IsNaN(index))
            {
                id.Items.Add(value);
                id.Wrote();
                return;
            }
            int i = (int)index;
            int j = i < 0 ? FromEnd(i, n) : i;
            if (j < 0 || j > n)
                throw new PineRuntimeException($"In 'array.insert()' function. Index {i} is out of bounds, array size is {n}.");
            id.Items.Insert(j, value);
            id.Wrote();
        }

        public static T array_pop<T>(PineArray<T> id)
        {
            if (Need(id, "array.pop").Items.Count == 0)
                throw new PineRuntimeException("In 'array.pop()' function. Cannot remove an element from an empty array.");
            var v = id.Items[^1];
            id.Items.RemoveAt(id.Items.Count - 1);
            id.Wrote();
            return v;
        }

        public static T array_shift<T>(PineArray<T> id)
        {
            if (Need(id, "array.shift").Items.Count == 0)
                throw new PineRuntimeException("In 'array.shift()' function. Cannot remove an element from an empty array.");
            var v = id.Items[0];
            id.Items.RemoveAt(0);
            id.Wrote();
            return v;
        }

        /// <summary>array.remove. An na index, as PyneSys measured it on TradingView (PyneCore lib/array.py remove()):
        /// on a number array it removes nothing and returns na ("remove([10, 20, 30, 40], na) -> NaN, array
        /// unchanged"), on a string or user-defined-type array it is index 0 and removes the head. Other element types
        /// with an na index are refused (not measured).</summary>
        public static T array_remove<T>(PineArray<T> id, double index)
        {
            if (double.IsNaN(index) && id is not null)
            {
                if (typeof(T) == typeof(double))
                    return Na<T>.Value;
                if (typeof(T) == typeof(string) || IsUserType(typeof(T)))
                    index = 0;
                else
                    throw new PineNotSupportedException($"array.remove() with an na index on an array of {typeof(T).Name} (not measured on TradingView)");
            }
            int i = At(id!, index, "array.remove");
            var v = id!.Items[i];
            id.Items.RemoveAt(i);
            id.Wrote();
            return v;
        }

        public static void array_clear<T>(PineArray<T> id)
        {
            Need(id, "array.clear").Items.Clear();
            id.Wrote();
        }

        /// <summary>A class the code generator made for a user-defined type (it has the generated copy method).</summary>
        private static bool IsUserType(Type t) => t.IsClass && t.GetMethod("__Copy") is not null;

        /// <summary>array.fill with the bounds PyneSys measured on TradingView (PyneCore lib/array.py fill(), array [10,
        /// 20, 30, 40]): an na index_from is 0 and an na index_to the size; index_from must address an element and
        /// index_to lie in 0..size, else the script halts ("fill(a, 5, 0, 99)", "fill(a, 5, 4, 4)", an empty array);
        /// a negative bound is not counted from the end; reversed bounds are a silent no-op.</summary>
        public static void array_fill<T>(PineArray<T> id, T value, double index_from = 0, double index_to = double.NaN)
        {
            int n = Need(id, "array.fill").Items.Count;
            int from = double.IsNaN(index_from) ? 0 : (int)index_from;
            int to = double.IsNaN(index_to) ? n : (int)index_to;
            if (from < 0 || from >= n)
                throw new PineRuntimeException($"In 'array.fill()' function. Index {from} is out of bounds, array size is {n}.");
            if (to < 0 || to > n)
                throw new PineRuntimeException($"In 'array.fill()' function. Index {to} is out of bounds, array size is {n}.");
            for (int i = from; i < to; i++)
                id.Items[i] = value;
            id.Wrote();
        }

        public static void array_reverse<T>(PineArray<T> id)
        {
            Need(id, "array.reverse").Items.Reverse();
            id.Wrote();
        }

        public static PineArray<T> array_concat<T>(PineArray<T> id1, PineArray<T> id2)
        {
            Need(id1, "array.concat").Items.AddRange(Need(id2, "array.concat").Items.ToList());
            id1.Wrote();
            return id1;
        }

        /// <summary>array.slice with the bounds PyneSys measured on TradingView (PyneCore lib/array.py slice(), array
        /// [10, 20, 30, 40]): an na index_from is 0 and an na index_to the size; index_from must address an element and
        /// index_to lie in 0..size ("slice(a, 4, 4)" and an empty array halt, "slice(a, 1, 1)" is empty); index_to
        /// below index_from halts with its own error.</summary>
        public static PineArray<T> array_slice<T>(PineContext C, PineArray<T> id, double index_from, double index_to)
        {
            int n = Need(id, "array.slice").Items.Count;
            int from = double.IsNaN(index_from) ? 0 : (int)index_from;
            int to = double.IsNaN(index_to) ? n : (int)index_to;
            if (from < 0 || from >= n)
                throw new PineRuntimeException($"In 'array.slice()' function. Index {from} is out of bounds, array size is {n}.");
            if (to < 0 || to > n)
                throw new PineRuntimeException($"In 'array.slice()' function. Index {to} is out of bounds, array size is {n}.");
            if (to < from)
                throw new PineRuntimeException($"In 'array.slice()' function. Index 'from' should be less than index 'to'.");
            // A view of the source (PineArray: changes go both ways).
            return PineArray<T>.Slice(id, from, to, C.Version);
        }

        // ---- search ----

        /// <summary>The equality of array.includes / indexof / lastindexof: numbers under Pine's comparison tolerance,
        /// so na and an infinity are never found (measured on TradingView by PyneSys, PyneCore lib/array.py, probes
        /// m548/m551, and core/pine_compare.py equal()).</summary>
        static bool Same<T>(T a, T b) => a is double x && b is double y
            ? G.Eq(x, y)
            : EqualityComparer<T>.Default.Equals(a, b);

        public static bool array_includes<T>(PineArray<T> id, T value) => IndexOf(Need(id, "array.includes"), value) >= 0;

        public static double array_indexof<T>(PineArray<T> id, T value) => IndexOf(Need(id, "array.indexof"), value);

        // Over the list's span: a published script searched a growing array of up to 100,000 prices for every price
        // step of every lower-timeframe bar.
        static int IndexOf<T>(PineArray<T> id, T value)
        {
            var items = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(id.Items);
            for (int i = 0; i < items.Length; i++)
                if (Same(items[i], value))
                    return i;
            return -1;
        }

        public static double array_lastindexof<T>(PineArray<T> id, T value)
        {
            var items = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(Need(id, "array.lastindexof").Items);
            for (int i = items.Length - 1; i >= 0; i--)
                if (Same(items[i], value))
                    return i;
            return -1;
        }

        public static double array_binary_search(PineArray<double> id, double val)
        {
            var a = Need(id, "array.binary_search").Items;
            int lo = 0, hi = a.Count - 1;
            while (lo <= hi)
            {
                int mid = (lo + hi) / 2;
                if (a[mid] == val)
                    return mid;
                if (a[mid] < val)
                    lo = mid + 1;
                else
                    hi = mid - 1;
            }
            return -1;
        }

        // The documented contract: the index of the value if found, else of the next smaller element on the left
        // (leftmost) or the next larger on the right (rightmost). A value below every element gives 0 on the left, not -1,
        // one above every element the size on the right (PyneCore t06_array test_014, measured on TradingView).
        public static double array_binary_search_leftmost(PineArray<double> id, double val)
        {
            var a = Need(id, "array.binary_search_leftmost").Items;
            int lo = 0, hi = a.Count;
            while (lo < hi)
            {
                int mid = (lo + hi) / 2;
                if (a[mid] < val)
                    lo = mid + 1;
                else
                    hi = mid;
            }
            return lo < a.Count && a[lo] == val ? lo : Math.Max(lo - 1, 0);
        }

        public static double array_binary_search_rightmost(PineArray<double> id, double val)
        {
            var a = Need(id, "array.binary_search_rightmost").Items;
            int lo = 0, hi = a.Count;
            while (lo < hi)
            {
                int mid = (lo + hi) / 2;
                if (a[mid] <= val)
                    lo = mid + 1;
                else
                    hi = mid;
            }
            return lo > 0 && a[lo - 1] == val ? lo - 1 : lo;
        }

        // By a field of the elements, objects of a user-defined type: the field's values are searched as an array of numbers
        // is. A string field is searched by the order array.sort() gives strings.
        public static double array_binary_search_by<T>(PineArray<T> id, double val, Func<T, double> sort_field) =>
            array_binary_search(new PineArray<double>(FieldValues(Need(id, "array.binary_search").Items, sort_field, "array.binary_search")), val);

        public static double array_binary_search_leftmost_by<T>(PineArray<T> id, double val, Func<T, double> sort_field) =>
            array_binary_search_leftmost(new PineArray<double>(FieldValues(Need(id, "array.binary_search_leftmost").Items, sort_field, "array.binary_search_leftmost")), val);

        public static double array_binary_search_rightmost_by<T>(PineArray<T> id, double val, Func<T, double> sort_field) =>
            array_binary_search_rightmost(new PineArray<double>(FieldValues(Need(id, "array.binary_search_rightmost").Items, sort_field, "array.binary_search_rightmost")), val);

        public static double array_binary_search_by<T>(PineArray<T> id, string val, Func<T, string> sort_field)
        {
            var ranks = Ranks(FieldValues(Need(id, "array.binary_search").Items, sort_field, "array.binary_search"), val);
            return array_binary_search(ranks, 0);
        }

        public static double array_binary_search_leftmost_by<T>(PineArray<T> id, string val, Func<T, string> sort_field)
        {
            var ranks = Ranks(FieldValues(Need(id, "array.binary_search_leftmost").Items, sort_field, "array.binary_search_leftmost"), val);
            return array_binary_search_leftmost(ranks, 0);
        }

        public static double array_binary_search_rightmost_by<T>(PineArray<T> id, string val, Func<T, string> sort_field)
        {
            var ranks = Ranks(FieldValues(Need(id, "array.binary_search_rightmost").Items, sort_field, "array.binary_search_rightmost"), val);
            return array_binary_search_rightmost(ranks, 0);
        }

        /// <summary>Each string's place against `val`: -1 before it, 0 equal, 1 after it.</summary>
        static PineArray<double> Ranks(string[] values, string val) => new PineArray<double>(values.Select(v => (double)Math.Sign(Compare(v, val))));

        /// <summary>The compared field of every element of an array or matrix of objects.</summary>
        static K[] FieldValues<T, K>(IReadOnlyList<T> items, Func<T, K> field, string fn)
        {
            var values = new K[items.Count];
            for (int i = 0; i < values.Length; i++)
                values[i] = items[i] is null
                    ? throw new PineNotSupportedException($"{fn}() by a field with an na object among the elements (not measured on TradingView)")
                    : field(items[i]);
            return values;
        }

        // ---- order ----

        static int Compare<T>(T a, T b)
        {
            if (a is double x && b is double y)
            {
                if (double.IsNaN(x))
                    return double.IsNaN(y) ? 0 : 1;
                return double.IsNaN(y) ? -1 : x.CompareTo(y);
            }
            // the na string (null) is "", which comes before every other string
            if (typeof(T) == typeof(string))
                return string.CompareOrdinal(a as string ?? "", b as string ?? "");
            return Comparer<T>.Default.Compare(a, b);
        }

        static bool Descending(string? order) => order == "descending";

        public static void array_sort<T>(PineArray<T> id, string order = "ascending")
        {
            var items = Need(id, "array.sort").Items;
            var values = items.ToArray();
            var positions = SortedPositions(values, Descending(order));
            for (int k = 0; k < positions.Length; k++)
                items[k] = values[positions[k]];
            id.Wrote();
        }

        // Descending, equal elements come with the later index first, the reverse of the ascending order (measured,
        // tealscript-oracle, trace-equal-key-sort-indices-v6).
        public static PineArray<double> array_sort_indices<T>(PineArray<T> id, string order = "ascending")
        {
            var positions = SortedPositions(Need(id, "array.sort_indices").Items.ToArray(), Descending(order), laterFirst: Descending(order));
            return new PineArray<double>(positions.Select(i => (double)i));
        }

        // Objects by one of their fields (User Manual v6, "Sorting arrays of user-defined types": with the rules of the
        // arrays of numbers and strings); equal ones keep their order (measured, tealscript-oracle v4 and v11).
        public static void array_sort_by<T, K>(PineArray<T> id, Func<T, K> sort_field, string order = "ascending")
        {
            var items = Need(id, "array.sort").Items;
            var values = items.ToArray();
            var positions = SortedPositions(FieldValues(values, sort_field, "array.sort"), Descending(order));
            for (int k = 0; k < positions.Length; k++)
                items[k] = values[positions[k]];
            id.Wrote();
        }

        public static PineArray<double> array_sort_indices_by<T, K>(PineArray<T> id, Func<T, K> sort_field, string order = "ascending")
        {
            var positions = SortedPositions(FieldValues(Need(id, "array.sort_indices").Items.ToArray(), sort_field, "array.sort_indices"), Descending(order));
            return new PineArray<double>(positions.Select(i => (double)i));
        }

        /// <summary>The positions of the values in sorted order: ascending by <see cref="Compare{T}"/> (na last for
        /// numbers, first for strings), or the other way round: na first for numbers, last for strings (PyneCore t06_array
        /// test_011 and test_018, measured on TradingView; the user manual says the same of numbers); values that compare
        /// equal keep their order (a stable sort). One index sort with the position as the last key: the same order as LINQ's stable
        /// OrderBy / ThenByDescending, about thirty times faster on 10,000 elements (an array sorted on every bar of a
        /// published script took 22 ms per bar). An array that is almost in order (sorted on the bar before, one value
        /// set since, as that script does) is put in order by insertion, a few comparisons per element; past a budget
        /// of comparisons the index sort finishes the job. The order is total (the position breaks every tie), so both
        /// end in the same order.</summary>
        static int[] SortedPositions<T>(T[] values, bool descending, bool laterFirst = false)
        {
            var positions = new int[values.Length];
            for (int i = 0; i < positions.Length; i++)
                positions[i] = i;
            Comparison<int> by = descending
                ? (i, j) =>
                {
                    int c = Compare(values[j], values[i]);
                    return c != 0 ? c : laterFirst ? j.CompareTo(i) : i.CompareTo(j);
                }
                : (i, j) =>
                {
                    int c = Compare(values[i], values[j]);
                    return c != 0 ? c : i.CompareTo(j);
                };
            long budget = 4L * positions.Length + 64;
            for (int i = 1; i < positions.Length; i++)
            {
                int p = positions[i], k = i;
                while (k > 0 && --budget >= 0 && by(positions[k - 1], p) > 0)
                {
                    positions[k] = positions[k - 1];
                    k--;
                }
                positions[k] = p;
                if (budget < 0)
                {
                    Array.Sort(positions, by);
                    break;
                }
            }
            return positions;
        }

        // ---- statistics ----

        static List<double> Num(PineArray<double> id, string fn) => Need(id, fn).Items;

        static double Sum(List<double> a)
        {
            double s = 0;
            foreach (var x in a)
                s += x;
            return s;
        }

        // array.sum, avg, variance, stdev and standardize leave na elements out; of na elements only, the result is na
        // (measured on TradingView, Tealstreet/tealscript-oracle: coverage-collections-1, array-standardize-multihole).
        static List<double> WithoutNa(List<double> a)
        {
            foreach (var x in a)
                if (double.IsNaN(x))
                    return a.Where(y => !double.IsNaN(y)).ToList();
            return a;
        }

        static double SumOf(List<double> all)
        {
            var a = WithoutNa(all);
            return a.Count == 0 && all.Count > 0 ? double.NaN : Sum(a);
        }

        static double AvgOf(List<double> all)
        {
            var a = WithoutNa(all);
            return a.Count == 0 ? double.NaN : Sum(a) / a.Count;
        }

        public static double array_sum(PineArray<double> id) => SumOf(Num(id, "array.sum"));
        public static double array_avg(PineArray<double> id) => AvgOf(Num(id, "array.avg"));

        // array.max/min(id, nth) as PyneSys measured them on TradingView (PyneCore lib/array.py, max() and min():
        // "FX:EURUSD 240, bar 100, array [10, 20, 30, 40]: max(a, na) -> 40", "[30, na, 10, na] every rank from the
        // non-na count up to the array's size repeats the last ranked value"): na elements are ignored, an na nth is
        // 0, a fractional one is truncated, a rank outside the array's size gives na (no error).
        public static double array_max(PineArray<double> id, double nth = 0) => Ranked(Num(id, "array.max"), nth, descending: true);

        public static double array_min(PineArray<double> id, double nth = 0) => Ranked(Num(id, "array.min"), nth, descending: false);

        private static double Ranked(List<double> all, double nth, bool descending)
        {
            int k = double.IsNaN(nth) ? 0 : (int)nth;
            var a = all.Where(x => !double.IsNaN(x)).ToList();
            if (a.Count == 0)
                return double.NaN;
            if (k == 0)
                return descending ? a.Max() : a.Min();
            if (k < 0 || k >= all.Count)
                return double.NaN;
            a.Sort();
            if (descending)
                a.Reverse();
            return a[Math.Min(k, a.Count - 1)];
        }

        public static double array_range(PineArray<double> id) => array_max(id) - array_min(id);

        public static double array_median(PineArray<double> id)
        {
            var s = SortedFinite(Num(id, "array.median"));
            if (s.Length == 0)
                return double.NaN;
            int m = s.Length / 2;
            return s.Length % 2 == 1 ? s[m] : (s[m - 1] + s[m]) / 2;
        }

        /// <summary>The finite values of <paramref name="a"/> in ascending order, the order LINQ's stable OrderBy gives
        /// them (which these built-ins used on every call: a published script spent most of its run time sorting there).
        /// Array.Sort is not stable, and of two finite numbers only 0 and -0 compare equal and still differ, so their run
        /// is put back in the order of the input.</summary>
        static double[] SortedFinite(List<double> a)
        {
            var items = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(a);
            int n = 0;
            foreach (double x in items)
                if (double.IsFinite(x))
                    n++;
            var s = new double[n];
            n = 0;
            foreach (double x in items)
                if (double.IsFinite(x))
                    s[n++] = x;
            Array.Sort(s);
            int zero = 0;
            while (zero < s.Length && s[zero] < 0)
                zero++;
            if (zero + 1 < s.Length && s[zero] == 0 && s[zero + 1] == 0)
                foreach (double x in items)
                    if (x == 0)
                        s[zero++] = x;
            return s;
        }

        // Documented: the most frequent value; on a tie the smallest.
        public static double array_mode(PineArray<double> id)
        {
            var a = Num(id, "array.mode").Where(double.IsFinite).ToList();
            if (a.Count == 0)
                return double.NaN;
            return a.GroupBy(x => x).OrderByDescending(g => g.Count()).ThenBy(g => g.Key).First().Key;
        }

        public static double array_variance(PineArray<double> id, bool biased = true)
        {
            var a = WithoutNa(Num(id, "array.variance"));
            int n = a.Count;
            if (n == 0 || !biased && n < 2)
                return double.NaN;
            double d = biased ? n : n - 1, sx = 0, sxx = 0;
            foreach (var x in a)
            {
                sx += x;
                sxx += x * x;
            }
            double mean = sx / n;
            return sxx / d - mean * (sx / d);
        }

        public static double array_stdev(PineArray<double> id, bool biased = true)
        {
            double v = array_variance(id, biased);
            return v < 0 ? double.NaN : Math.Sqrt(v);
        }

        /// <summary>array.covariance as PyneSys measured it on TradingView (PyneCore lib/array.py, BINANCE:BTCUSDT 30m,
        /// every bar bit-identical): a pair with an na on either side is dropped and the divisor counts the pairs left;
        /// both means first, then the co-moment summed front to back; one pair is 0 biased and na unbiased. Arrays of
        /// different sizes are refused (not measured).</summary>
        public static double array_covariance(PineArray<double> id1, PineArray<double> id2, bool biased = true)
        {
            var all1 = Num(id1, "array.covariance");
            var all2 = Num(id2, "array.covariance");
            if (all1.Count != all2.Count)
                throw new PineRuntimeException("The sizes of the `id1` and `id2` arrays must be equal.");
            var a = new List<double>();
            var b = new List<double>();
            for (int i = 0; i < all1.Count; i++)
            {
                if (double.IsNaN(all1[i]) || double.IsNaN(all2[i]))
                    continue;
                a.Add(all1[i]);
                b.Add(all2[i]);
            }
            int n = a.Count;
            if (n == 0 || !biased && n < 2)
                return double.NaN;
            double ma = Sum(a) / n, mb = Sum(b) / n, s = 0;
            for (int i = 0; i < n; i++)
                s += (a[i] - ma) * (b[i] - mb);
            return s / (biased ? n : n - 1);
        }

        public static PineArray<double> array_standardize(PineArray<double> id)
        {
            var a = Num(id, "array.standardize");
            // Without any deviation every element is 1 (measured on TradingView: PyneCore lib/array.py).
            double mean = array_avg(id), sd = array_stdev(id);
            return new PineArray<double>(a.Select(x => sd == 0 && !double.IsNaN(x) ? 1 : (x - mean) / sd));
        }

        public static PineArray<double> array_abs(PineArray<double> id) => new(Num(id, "array.abs").Select(Math.Abs));

        /// <summary>array.percentrank as PyneSys measured it on TradingView (PyneCore lib/array.py, FX:EURUSD 240): an
        /// na index is index 0; an empty array is na; an index outside 0..size-1 halts (no counting from the end); a
        /// one-element array is na, an na element at the index too; otherwise (count - 1) * 100 / (size - 1) with count
        /// the non-na elements at or below it, compared with the tolerance (measured through ta.percentrank, probe
        /// m548), na elements still counting toward the size.</summary>
        public static double array_percentrank(PineArray<double> id, double index)
        {
            var a = Num(id, "array.percentrank");
            int i = double.IsNaN(index) ? 0 : (int)index;
            if (a.Count == 0)
                return double.NaN;
            if (i < 0 || i >= a.Count)
                throw new PineRuntimeException($"In 'array.percentrank()' function. Index {i} is out of bounds, array size is {a.Count}.");
            double v = a[i];
            if (a.Count == 1 || double.IsNaN(v))
                return double.NaN;
            int count = 0;
            foreach (var x in a)
                if (!double.IsNaN(x) && (x <= v || x - v <= G.Epsilon))
                    count++;
            return (count - 1) * 100.0 / (a.Count - 1);
        }

        // The two percentiles as measured on TradingView (Tealstreet/tealscript-oracle, ranked-window-missing-slots,
        // array-linear-fraction, array-linear-standardize-matrix): na elements stand at the end of the sorted array and
        // count toward its size.
        //
        // Nearest rank: the element at the rank ceil(percentage * size / 100), at least the first; na when an na stands
        // there. An na percentage is 0 (trace-array-nearest-rank-*-dynamic-na).
        public static double array_percentile_nearest_rank(PineArray<double> id, double percentage)
        {
            var a = Num(id, "array.percentile_nearest_rank");
            CheckPercentage("array.percentile_nearest_rank", percentage);
            var s = SortedFinite(a);
            if (a.Count == 0)
                return double.NaN;
            int rank = double.IsNaN(percentage) ? 0 : (int)Math.Ceiling(percentage / 100.0 * a.Count);
            int at = Math.Clamp(rank - 1, 0, a.Count - 1);
            return at < s.Length ? s[at] : double.NaN;
        }

        // Linear interpolation: at the position size * percentage / 100 + 0.5, counted from 1 and cut to the ends (so
        // [10, 21] gives 10 at 25 % and 21 at 75 %). A whole position is that element; between two elements the result
        // is na as soon as the array holds an na anywhere.
        public static double array_percentile_linear_interpolation(PineArray<double> id, double percentage)
        {
            var a = Num(id, "array.percentile_linear_interpolation");
            CheckPercentage("array.percentile_linear_interpolation", percentage);
            var s = SortedFinite(a);
            if (a.Count == 0 || double.IsNaN(percentage))
                return double.NaN;
            double position = Math.Clamp(a.Count * percentage / 100.0 + 0.5, 1, a.Count);
            int k = (int)position;
            if (position == k)
                return k <= s.Length ? s[k - 1] : double.NaN;
            return s.Length < a.Count ? double.NaN : s[k - 1] + (position - k) * (s[k] - s[k - 1]);
        }

        public static bool array_some(PineArray<bool> id) => Need(id, "array.some").Items.Any(x => x);
        public static bool array_every(PineArray<bool> id) => Need(id, "array.every").Items.Count > 0 && id.Items.All(x => x);
        // Up to v5 also an array of numbers, each read as a condition (measured on TradingView, Tealstreet/tealscript-oracle:
        // of 0, -7 and 2 some are true, not every one).
        public static bool array_some(PineArray<double> id) => Need(id, "array.some").Items.Any(x => Op.Bool(x));
        public static bool array_every(PineArray<double> id) => Need(id, "array.every").Items.Count > 0 && id.Items.All(x => Op.Bool(x));
        public static bool array_some(PineArray<PineBool> id) => Need(id, "array.some").Items.Any(x => x);
        public static bool array_every(PineArray<PineBool> id) => Need(id, "array.every").Items.Count > 0 && id.Items.All(x => x);

        public static string array_join<T>(PineArray<T> id, string separator = ",") =>
            string.Join(separator, Need(id, "array.join").Items.Select(x => x is double d ? FormatNumber(d, null) : FormatElement(x)));

        // ---- map ----

        static PineMap<TKey, TValue> NeedMap<TKey, TValue>(PineMap<TKey, TValue> id, string fn) where TKey : notnull =>
            id ?? throw new PineRuntimeException($"In '{fn}()' function. Cannot call methods on an na map.");

        public static PineMap<TKey, TValue> map_new<TKey, TValue>() where TKey : notnull => new();

        // The na string is "" as a key too (PyneCore t05_string test_020, measured on TradingView).
        private static TKey Key<TKey>(TKey key) => key is null && typeof(TKey) == typeof(string) ? (TKey)(object)"" : key;

        public static TValue map_get<TKey, TValue>(PineMap<TKey, TValue> id, TKey key) where TKey : notnull =>
            Key(key) is { } k && NeedMap(id, "map.get").Items.TryGetValue(k, out var v) ? v : Na<TValue>.Value;

        public static TValue map_put<TKey, TValue>(PineMap<TKey, TValue> id, TKey key, TValue value) where TKey : notnull
        {
            key = Key(key);
            if (key is null)
                throw new PineRuntimeException("In 'map.put()' function. The key cannot be na.");
            var items = NeedMap(id, "map.put").Items;
            bool had = items.TryGetValue(key, out var v);
            if (!had)
                PineLimits.Pairs(items.Count + 1);
            items[key] = value;
            return had ? v : Na<TValue>.Value;
        }

        public static bool map_contains<TKey, TValue>(PineMap<TKey, TValue> id, TKey key) where TKey : notnull =>
            Key(key) is { } k && NeedMap(id, "map.contains").Items.ContainsKey(k);

        public static TValue map_remove<TKey, TValue>(PineMap<TKey, TValue> id, TKey key) where TKey : notnull
        {
            var items = NeedMap(id, "map.remove").Items;
            key = Key(key);
            if (key is null || !items.TryGetValue(key, out var v))
                return Na<TValue>.Value;
            items.Remove(key);
            return v;
        }

        public static PineArray<TKey> map_keys<TKey, TValue>(PineMap<TKey, TValue> id) where TKey : notnull =>
            new(NeedMap(id, "map.keys").Items.Keys);
        public static PineArray<TValue> map_values<TKey, TValue>(PineMap<TKey, TValue> id) where TKey : notnull =>
            new(NeedMap(id, "map.values").Items.Values);
        public static double map_size<TKey, TValue>(PineMap<TKey, TValue> id) where TKey : notnull =>
            id is null ? double.NaN : id.Items.Count;
        public static void map_clear<TKey, TValue>(PineMap<TKey, TValue> id) where TKey : notnull => NeedMap(id, "map.clear").Items.Clear();

        public static PineMap<TKey, TValue> map_copy<TKey, TValue>(PineMap<TKey, TValue> id) where TKey : notnull
        {
            var m = new PineMap<TKey, TValue>();
            foreach (var p in NeedMap(id, "map.copy").Items)
                m.Items[p.Key] = p.Value;
            return m;
        }

        public static void map_put_all<TKey, TValue>(PineMap<TKey, TValue> id, PineMap<TKey, TValue> id2) where TKey : notnull
        {
            var items = NeedMap(id, "map.put_all").Items;
            var pairs = NeedMap(id2, "map.put_all").Items.ToList();
            PineLimits.Pairs(items.Count + pairs.Count(p => !items.ContainsKey(p.Key)));
            foreach (var p in pairs)
                items[p.Key] = p.Value;
        }

        // ---- matrix ----

        static PineMatrix<T> NeedM<T>(PineMatrix<T> id, string fn) =>
            id ?? throw new PineRuntimeException($"In '{fn}()' function. Cannot call methods on an na matrix.");

        // "Initial value of all matrix elements. Optional. The default is 'na'." (reference, matrix.new<type>)
        public static PineMatrix<T> matrix_new<T>(double rows = 0, double columns = 0) => new PineMatrix<T>(Size(rows), Size(columns), Na<T>.Value);
        public static PineMatrix<T> matrix_new<T>(double rows, double columns, T initial_value) => new PineMatrix<T>(Size(rows), Size(columns), initial_value);

        // An na row or column index (measured on TradingView by PyneSys, FX:EURUSD 240, PyneCore
        // tests/t01_lib/t08_matrix/test_002_matrix_na_index.py): matrix.get returns na, matrix.set changes nothing,
        // matrix.row and matrix.col return an na array. The other matrix functions refuse it (PineMatrix.RowIndex).
        public static T matrix_get<T>(PineMatrix<T> id, double row, double column)
        {
            NeedM(id, "matrix.get");
            return double.IsNaN(row) || double.IsNaN(column) ? Na<T>.Value : id[row, column];
        }

        public static void matrix_set<T>(PineMatrix<T> id, double row, double column, T value)
        {
            NeedM(id, "matrix.set");
            if (!double.IsNaN(row) && !double.IsNaN(column))
                id[row, column] = value;
        }
        public static double matrix_rows<T>(PineMatrix<T> id) => id is null ? double.NaN : id.Rows.Count;
        public static double matrix_columns<T>(PineMatrix<T> id) => id is null ? double.NaN : id.Rows.Count == 0 ? 0 : id.Columns;
        public static double matrix_elements_count<T>(PineMatrix<T> id) => id is null ? double.NaN : id.Rows.Count * id.Columns;
        public static PineMatrix<T> matrix_copy<T>(PineMatrix<T> id) => NeedM(id, "matrix.copy").Copy();

        public static PineArray<T> matrix_row<T>(PineMatrix<T> id, double row)
        {
            NeedM(id, "matrix.row");
            return double.IsNaN(row) ? null! : new(id.Rows[id.RowIndex(row)]);
        }

        public static PineArray<T> matrix_col<T>(PineMatrix<T> id, double column)
        {
            NeedM(id, "matrix.col");
            if (double.IsNaN(column))
                return null!;
            int c = id.ColumnIndex(column);
            return new PineArray<T>(id.Rows.Select(r => r[c]));
        }

        public static void matrix_add_row<T>(PineMatrix<T> id, double row = double.NaN, PineArray<T> array_id = null!)
        {
            NeedM(id, "matrix.add_row");
            int r = double.IsNaN(row) ? id.Rows.Count : (int)row;
            if (r < 0 || r > id.Rows.Count)
                throw new PineRuntimeException($"In 'matrix.add_row()' function. Row index {r} is out of bounds.");
            if (array_id is null)
            {
                // A row of na values in a matrix without columns: the reference and the user manual do not say what
                // rows() and columns() give afterwards (a published library loops on `while matrix.columns(m) < n`
                // with `matrix.add_col(m, 0)` after `matrix.new<float>()`), so it is refused, never guessed.
                if (id.Columns == 0)
                    throw new PineNotSupportedException("matrix.add_row() of na values on a matrix without columns (not measured on TradingView)");
                PineLimits.Elements((long)(id.Rows.Count + 1) * id.Columns, "A matrix");
                id.Rows.Insert(r, Enumerable.Repeat(Na<T>.Value, id.Columns).ToList());
                return;
            }
            if (id.Rows.Count == 0)
                id.Columns = array_id.Count;
            if (array_id.Count != id.Columns)
                throw new PineRuntimeException($"In 'matrix.add_row()' function. The array size {array_id.Count} does not match the {id.Columns} columns.");
            PineLimits.Elements((long)(id.Rows.Count + 1) * id.Columns, "A matrix");
            id.Rows.Insert(r, new List<T>(array_id.Items));
        }

        public static void matrix_add_col<T>(PineMatrix<T> id, double column = double.NaN, PineArray<T> array_id = null!)
        {
            NeedM(id, "matrix.add_col");
            int c = double.IsNaN(column) ? id.Columns : (int)column;
            if (c < 0 || c > id.Columns)
                throw new PineRuntimeException($"In 'matrix.add_col()' function. Column index {c} is out of bounds.");
            // a column of na values in a matrix without rows: not measured, as in matrix_add_row
            if (array_id is null && id.Rows.Count == 0)
                throw new PineNotSupportedException("matrix.add_col() of na values on a matrix without rows (not measured on TradingView)");
            if (array_id is not null && id.Rows.Count == 0)
                for (int i = 0; i < array_id.Count; i++)
                    id.Rows.Add(new List<T>(Enumerable.Repeat(Na<T>.Value, id.Columns)));
            if (array_id is not null && array_id.Count != id.Rows.Count)
                throw new PineRuntimeException($"In 'matrix.add_col()' function. The array size {array_id.Count} does not match the {id.Rows.Count} rows.");
            PineLimits.Elements((long)id.Rows.Count * (id.Columns + 1), "A matrix");
            for (int i = 0; i < id.Rows.Count; i++)
                id.Rows[i].Insert(c, array_id is null ? Na<T>.Value : array_id.Items[i]);
            id.Columns++;
        }

        public static PineArray<T> matrix_remove_row<T>(PineMatrix<T> id, double row = double.NaN)
        {
            int r = NeedM(id, "matrix.remove_row").RowIndex(double.IsNaN(row) ? id.Rows.Count - 1 : row);
            var removed = id.Rows[r];
            id.Rows.RemoveAt(r);
            if (id.Rows.Count == 0)
                id.Columns = 0;
            return new PineArray<T>(removed);
        }

        public static PineArray<T> matrix_remove_col<T>(PineMatrix<T> id, double column = double.NaN)
        {
            int c = NeedM(id, "matrix.remove_col").ColumnIndex(double.IsNaN(column) ? id.Columns - 1 : column);
            var removed = new PineArray<T>(id.Rows.Select(r => r[c]));
            foreach (var r in id.Rows)
                r.RemoveAt(c);
            id.Columns--;
            if (id.Columns == 0)
                id.Rows.Clear();
            return removed;
        }

        public static void matrix_fill<T>(PineMatrix<T> id, T value, double from_row = 0, double to_row = double.NaN,
            double from_column = 0, double to_column = double.NaN)
        {
            NeedM(id, "matrix.fill");
            int r0 = double.IsNaN(from_row) ? 0 : (int)from_row, r1 = double.IsNaN(to_row) ? id.Rows.Count : (int)to_row;
            int c0 = double.IsNaN(from_column) ? 0 : (int)from_column, c1 = double.IsNaN(to_column) ? id.Columns : (int)to_column;
            for (int r = Math.Max(r0, 0); r < Math.Min(r1, id.Rows.Count); r++)
                for (int c = Math.Max(c0, 0); c < Math.Min(c1, id.Columns); c++)
                    id.Rows[r][c] = value;
        }

        public static PineMatrix<T> matrix_submatrix<T>(PineMatrix<T> id, double from_row = 0, double to_row = double.NaN,
            double from_column = 0, double to_column = double.NaN)
        {
            NeedM(id, "matrix.submatrix");
            int r0 = double.IsNaN(from_row) ? 0 : (int)from_row, r1 = double.IsNaN(to_row) ? id.Rows.Count : (int)to_row;
            int c0 = double.IsNaN(from_column) ? 0 : (int)from_column, c1 = double.IsNaN(to_column) ? id.Columns : (int)to_column;
            if (r0 < 0 || r1 > id.Rows.Count || r0 > r1 || c0 < 0 || c1 > id.Columns || c0 > c1)
                throw new PineRuntimeException("In 'matrix.submatrix()' function. The index range is out of bounds.");
            var m = new PineMatrix<T> { Columns = c1 - c0 };
            for (int r = r0; r < r1; r++)
                m.Rows.Add(id.Rows[r].GetRange(c0, c1 - c0));
            return m;
        }

        public static PineMatrix<T> matrix_transpose<T>(PineMatrix<T> id)
        {
            NeedM(id, "matrix.transpose");
            var m = new PineMatrix<T> { Columns = id.Rows.Count };
            for (int c = 0; c < id.Columns; c++)
                m.Rows.Add(id.Rows.Select(r => r[c]).ToList());
            return m;
        }

        public static PineMatrix<T> matrix_concat<T>(PineMatrix<T> id1, PineMatrix<T> id2)
        {
            NeedM(id1, "matrix.concat");
            NeedM(id2, "matrix.concat");
            if (id1.Rows.Count == 0)
                id1.Columns = id2.Columns;
            if (id2.Rows.Count > 0 && id1.Columns != id2.Columns)
                throw new PineRuntimeException("In 'matrix.concat()' function. The matrices have different numbers of columns.");
            PineLimits.Elements((long)(id1.Rows.Count + id2.Rows.Count) * id1.Columns, "A matrix");
            foreach (var r in id2.Rows.ToList())
                id1.Rows.Add(new List<T>(r));
            return id1;
        }

        public static void matrix_reshape<T>(PineMatrix<T> id, double rows, double columns)
        {
            NeedM(id, "matrix.reshape");
            var all = id.Rows.SelectMany(r => r).ToList();
            int nr = Size(rows), nc = Size(columns);
            if (nr * nc != all.Count)
                throw new PineRuntimeException($"In 'matrix.reshape()' function. {nr} x {nc} does not hold the {all.Count} elements.");
            id.Rows.Clear();
            id.Columns = nc;
            for (int r = 0; r < nr; r++)
                id.Rows.Add(all.GetRange(r * nc, nc));
        }

        // Documented: reverses the order of rows and columns (the last element becomes the first).
        public static void matrix_reverse<T>(PineMatrix<T> id)
        {
            NeedM(id, "matrix.reverse").Rows.Reverse();
            foreach (var r in id.Rows)
                r.Reverse();
        }

        public static void matrix_swap_rows<T>(PineMatrix<T> id, double row1, double row2)
        {
            int a = NeedM(id, "matrix.swap_rows").RowIndex(row1), b = id.RowIndex(row2);
            (id.Rows[a], id.Rows[b]) = (id.Rows[b], id.Rows[a]);
        }

        public static void matrix_swap_columns<T>(PineMatrix<T> id, double column1, double column2)
        {
            int a = NeedM(id, "matrix.swap_columns").ColumnIndex(column1), b = id.ColumnIndex(column2);
            foreach (var r in id.Rows)
                (r[a], r[b]) = (r[b], r[a]);
        }

        public static void matrix_sort<T>(PineMatrix<T> id, double column = 0, string order = "ascending")
        {
            int c = NeedM(id, "matrix.sort").ColumnIndex(double.IsNaN(column) ? 0 : column);
            var cmp = Comparer<T>.Create(Compare);
            var sorted = Descending(order)
                ? id.Rows.OrderByDescending(r => r[c], cmp).ToList()
                : id.Rows.OrderBy(r => r[c], cmp).ToList();
            id.Rows.Clear();
            id.Rows.AddRange(sorted);
        }

        /// <summary>The rows by a field of the objects in one column.</summary>
        public static void matrix_sort_by<T, K>(PineMatrix<T> id, Func<T, K> sort_field, double column = 0, string order = "ascending")
        {
            int c = NeedM(id, "matrix.sort").ColumnIndex(double.IsNaN(column) ? 0 : column);
            var keys = FieldValues(id.Rows.Select(r => r[c]).ToArray(), sort_field, "matrix.sort");
            var cmp = Comparer<K>.Create(Compare);
            var rows = Enumerable.Range(0, keys.Length);
            var sorted = (Descending(order) ? rows.OrderByDescending(i => keys[i], cmp) : rows.OrderBy(i => keys[i], cmp)).Select(i => id.Rows[i]).ToList();
            id.Rows.Clear();
            id.Rows.AddRange(sorted);
        }

        public static bool matrix_is_square<T>(PineMatrix<T> id) => NeedM(id, "matrix.is_square").Rows.Count == id.Columns;

        // ---- numeric matrix ----

        static IEnumerable<double> Cells(PineMatrix<double> m) => m.Rows.SelectMany(r => r);

        static PineMatrix<double> Map(PineMatrix<double> a, Func<int, int, double> f)
        {
            var m = new PineMatrix<double> { Columns = a.Columns };
            for (int r = 0; r < a.Rows.Count; r++)
            {
                var row = new List<double>(a.Columns);
                for (int c = 0; c < a.Columns; c++)
                    row.Add(f(r, c));
                m.Rows.Add(row);
            }
            return m;
        }

        static void SameShape(PineMatrix<double> a, PineMatrix<double> b, string fn)
        {
            if (a.Rows.Count != b.Rows.Count || a.Columns != b.Columns)
                throw new PineRuntimeException($"In '{fn}()' function. The matrices must have the same dimensions.");
        }

        public static PineMatrix<double> matrix_sum(PineMatrix<double> id1, double id2) => Map(NeedM(id1, "matrix.sum"), (r, c) => id1.Rows[r][c] + id2);
        public static PineMatrix<double> matrix_sum(PineMatrix<double> id1, PineMatrix<double> id2)
        {
            SameShape(NeedM(id1, "matrix.sum"), NeedM(id2, "matrix.sum"), "matrix.sum");
            return Map(id1, (r, c) => id1.Rows[r][c] + id2.Rows[r][c]);
        }

        public static PineMatrix<double> matrix_diff(PineMatrix<double> id1, double id2) => Map(NeedM(id1, "matrix.diff"), (r, c) => id1.Rows[r][c] - id2);
        public static PineMatrix<double> matrix_diff(PineMatrix<double> id1, PineMatrix<double> id2)
        {
            SameShape(NeedM(id1, "matrix.diff"), NeedM(id2, "matrix.diff"), "matrix.diff");
            return Map(id1, (r, c) => id1.Rows[r][c] - id2.Rows[r][c]);
        }

        public static PineMatrix<double> matrix_mult(PineMatrix<double> id1, double id2) => Map(NeedM(id1, "matrix.mult"), (r, c) => id1.Rows[r][c] * id2);

        public static PineMatrix<double> matrix_mult(PineMatrix<double> id1, PineMatrix<double> id2)
        {
            if (NeedM(id1, "matrix.mult").Columns != NeedM(id2, "matrix.mult").Rows.Count)
                throw new PineRuntimeException("In 'matrix.mult()' function. The number of columns of the first matrix must equal the number of rows of the second.");
            PineLimits.Elements((long)id1.Rows.Count * id2.Columns, "A matrix");
            var m = new PineMatrix<double> { Columns = id2.Columns };
            for (int r = 0; r < id1.Rows.Count; r++)
            {
                var row = new List<double>(id2.Columns);
                for (int c = 0; c < id2.Columns; c++)
                {
                    double s = 0;
                    for (int k = 0; k < id1.Columns; k++)
                        s += id1.Rows[r][k] * id2.Rows[k][c];
                    row.Add(s);
                }
                m.Rows.Add(row);
            }
            return m;
        }

        public static PineArray<double> matrix_mult(PineMatrix<double> id1, PineArray<double> id2)
        {
            if (NeedM(id1, "matrix.mult").Columns != Need(id2, "matrix.mult").Count)
                throw new PineRuntimeException("In 'matrix.mult()' function. The array size must equal the number of columns.");
            return new PineArray<double>(id1.Rows.Select(row =>
            {
                double s = 0;
                for (int k = 0; k < row.Count; k++)
                    s += row[k] * id2.Items[k];
                return s;
            }));
        }

        public static double matrix_avg(PineMatrix<double> id) => AvgOf(Cells(NeedM(id, "matrix.avg")).ToList());

        public static double matrix_max(PineMatrix<double> id) => array_max(new PineArray<double>(Cells(NeedM(id, "matrix.max"))));
        public static double matrix_min(PineMatrix<double> id) => array_min(new PineArray<double>(Cells(NeedM(id, "matrix.min"))));
        public static double matrix_median(PineMatrix<double> id) => array_median(new PineArray<double>(Cells(NeedM(id, "matrix.median"))));
        public static double matrix_mode(PineMatrix<double> id) => array_mode(new PineArray<double>(Cells(NeedM(id, "matrix.mode"))));

        static void Square(PineMatrix<double> m, string fn)
        {
            if (NeedM(m, fn).Rows.Count != m.Columns)
                throw new PineRuntimeException($"In '{fn}()' function. The matrix must be square.");
        }

        public static double matrix_trace(PineMatrix<double> id)
        {
            Square(id, "matrix.trace");
            double s = 0;
            for (int i = 0; i < id.Columns; i++)
                s += id.Rows[i][i];
            return s;
        }

        // Gaussian elimination with partial pivoting.
        public static double matrix_det(PineMatrix<double> id)
        {
            Square(id, "matrix.det");
            int n = id.Columns;
            var a = id.Rows.Select(r => r.ToArray()).ToArray();
            double det = 1;
            for (int c = 0; c < n; c++)
            {
                int p = c;
                for (int r = c + 1; r < n; r++)
                    if (Math.Abs(a[r][c]) > Math.Abs(a[p][c]))
                        p = r;
                if (a[p][c] == 0)
                    return 0;
                if (p != c)
                {
                    (a[p], a[c]) = (a[c], a[p]);
                    det = -det;
                }
                det *= a[c][c];
                for (int r = c + 1; r < n; r++)
                {
                    double f = a[r][c] / a[c][c];
                    for (int k = c; k < n; k++)
                        a[r][k] -= f * a[c][k];
                }
            }
            return det;
        }

        // Gauss-Jordan; a singular matrix gives na cells.
        public static PineMatrix<double> matrix_inv(PineMatrix<double> id)
        {
            Square(id, "matrix.inv");
            int n = id.Columns;
            var a = id.Rows.Select(r => r.ToArray()).ToArray();
            var inv = new double[n][];
            for (int i = 0; i < n; i++)
            {
                inv[i] = new double[n];
                inv[i][i] = 1;
            }
            for (int c = 0; c < n; c++)
            {
                int p = c;
                for (int r = c + 1; r < n; r++)
                    if (Math.Abs(a[r][c]) > Math.Abs(a[p][c]))
                        p = r;
                if (a[p][c] == 0)
                    return new PineMatrix<double>(n, n, double.NaN);
                (a[p], a[c]) = (a[c], a[p]);
                (inv[p], inv[c]) = (inv[c], inv[p]);
                double d = a[c][c];
                for (int k = 0; k < n; k++)
                {
                    a[c][k] /= d;
                    inv[c][k] /= d;
                }
                for (int r = 0; r < n; r++)
                {
                    if (r == c)
                        continue;
                    double f = a[r][c];
                    for (int k = 0; k < n; k++)
                    {
                        a[r][k] -= f * a[c][k];
                        inv[r][k] -= f * inv[c][k];
                    }
                }
            }
            var m = new PineMatrix<double> { Columns = n };
            foreach (var row in inv)
                m.Rows.Add(row.ToList());
            return m;
        }

        /// <summary>The singular value decomposition of a matrix with at least as many rows as columns, by one-sided Jacobi
        /// rotations: the columns of the matrix times V, V, the singular values, and the size up to which one counts as
        /// zero, max(rows, columns) * 2^-52 times the largest one. For a 2x2 matrix TradingView's limit lies between 1e-16
        /// and 1e-15 times the largest (measured, Tealstreet/tealscript-oracle, matrix-pinv-cutoff).</summary>
        static (double[][] columns, double[][] v, double[] sigma, double zero) SingularValues(double[][] rows, int n)
        {
            int m = rows.Length;
            var u = Enumerable.Range(0, n).Select(c => rows.Select(r => r[c]).ToArray()).ToArray();
            var v = Enumerable.Range(0, n).Select(c => Enumerable.Range(0, n).Select(r => r == c ? 1.0 : 0.0).ToArray()).ToArray();
            static double Dot(double[] a, double[] b)
            {
                double s = 0;
                for (int i = 0; i < a.Length; i++)
                    s += a[i] * b[i];
                return s;
            }
            bool turned = true;
            for (int sweep = 0; turned && sweep < 60; sweep++)
            {
                turned = false;
                for (int p = 0; p < n; p++)
                    for (int q = p + 1; q < n; q++)
                    {
                        double pp = Dot(u[p], u[p]), qq = Dot(u[q], u[q]), pq = Dot(u[p], u[q]);
                        if (pq == 0 || Math.Abs(pq) <= 1e-16 * Math.Sqrt(pp) * Math.Sqrt(qq))
                            continue;
                        turned = true;
                        double zeta = (qq - pp) / (2 * pq);
                        double t = (zeta < 0 ? -1 : 1) / (Math.Abs(zeta) + Math.Sqrt(1 + zeta * zeta));
                        double c = 1 / Math.Sqrt(1 + t * t), s = c * t;
                        foreach (var x in new[] { u, v })
                            for (int i = 0; i < x[p].Length; i++)
                                (x[p][i], x[q][i]) = (c * x[p][i] - s * x[q][i], s * x[p][i] + c * x[q][i]);
                    }
            }
            var sigma = u.Select(c => Math.Sqrt(Dot(c, c))).ToArray();
            return (u, v, sigma, n == 0 ? 0 : Math.Max(m, n) * Math.Pow(2, -52) * sigma.Max());
        }

        /// <summary>The Moore-Penrose pseudo-inverse, also of a matrix without full rank.</summary>
        public static PineMatrix<double> matrix_pinv(PineMatrix<double> id)
        {
            if (NeedM(id, "matrix.pinv").Rows.Count < id.Columns)
                return matrix_transpose(matrix_pinv(matrix_transpose(id)));
            int m = id.Rows.Count, n = id.Columns;
            if (id.Rows.Any(r => r.Any(x => !double.IsFinite(x))))
                return new PineMatrix<double>(n, m, double.NaN);
            var (u, v, sigma, zero) = SingularValues(id.Rows.Select(r => r.ToArray()).ToArray(), n);
            return Map(new PineMatrix<double>(n, m, 0), (r, c) =>
            {
                double sum = 0;
                for (int k = 0; k < n; k++)
                    if (sigma[k] > zero)
                        sum += v[k][r] * (u[k][c] / sigma[k] / sigma[k]);
                return sum;
            });
        }

        public static PineMatrix<double> matrix_pow(PineMatrix<double> id, double power)
        {
            Square(id, "matrix.pow");
            int n = id.Columns, p = (int)power;
            if (p < 0)
                throw new PineRuntimeException("In the 'matrix.pow()' function. The 'power' argument must be positive.");
            var result = Map(id, (r, c) => r == c ? 1 : 0);
            for (int i = 0; i < p; i++)
                result = matrix_mult(result, id);
            return result;
        }

        public static double matrix_rank<T>(PineMatrix<T> id)
        {
            NeedM(id, "matrix.rank");
            var a = id.Rows.Select(r => r.Select(x => Convert.ToDouble(x)).ToArray()).ToArray();
            int rows = a.Length, cols = id.Columns, rank = 0;
            for (int c = 0; c < cols && rank < rows; c++)
            {
                int p = rank;
                for (int r = rank + 1; r < rows; r++)
                    if (Math.Abs(a[r][c]) > Math.Abs(a[p][c]))
                        p = r;
                if (Math.Abs(a[p][c]) < 1e-12)
                    continue;
                (a[p], a[rank]) = (a[rank], a[p]);
                for (int r = rank + 1; r < rows; r++)
                {
                    double f = a[r][c] / a[rank][c];
                    for (int k = c; k < cols; k++)
                        a[r][k] -= f * a[rank][k];
                }
                rank++;
            }
            return rank;
        }

        public static PineMatrix<double> matrix_kron(PineMatrix<double> id1, PineMatrix<double> id2)
        {
            NeedM(id1, "matrix.kron");
            NeedM(id2, "matrix.kron");
            PineLimits.Elements((long)id1.Rows.Count * id2.Rows.Count * id1.Columns * id2.Columns, "A matrix");
            var m = new PineMatrix<double> { Columns = id1.Columns * id2.Columns };
            for (int r1 = 0; r1 < id1.Rows.Count; r1++)
                for (int r2 = 0; r2 < id2.Rows.Count; r2++)
                {
                    var row = new List<double>(m.Columns);
                    for (int c1 = 0; c1 < id1.Columns; c1++)
                        for (int c2 = 0; c2 < id2.Columns; c2++)
                            row.Add(id1.Rows[r1][c1] * id2.Rows[r2][c2]);
                    m.Rows.Add(row);
                }
            return m;
        }

        // The eigenvalues and eigenvectors are calculated in PineRuntime/Library/Eigen.cs. TradingView's order: from the
        // largest to the smallest for a symmetric matrix, as the decomposition gives them for another one; the vectors of
        // a symmetric matrix have the length 1, those of another one keep the length of the calculation (all measured,
        // Tealstreet/tealscript-oracle, 30.12.2026: eigen-reference, eigen-nonsymmetric-*, eigenvectors-and-integer-pinv).
        static (double[] values, double[][] vectors) Eigen(PineMatrix<double> id, string fn, bool vectors)
        {
            Square(id, fn);
            var a = id.Rows.Select(r => r.ToArray()).ToArray();
            int n = a.Length;
            if (a.Any(r => r.Any(x => !double.IsFinite(x))))
                throw new PineNotSupportedException($"{fn} of a matrix with na or infinite elements (not measured on TradingView)");
            if (EigenSolver.IsSymmetric(a))
            {
                var (d, z) = EigenSolver.Symmetric(a);
                var order = Enumerable.Range(0, n).OrderByDescending(i => d[i]).ToArray();
                return (order.Select(i => d[i]).ToArray(), order.Select(i => z.Select(row => row[i]).ToArray()).ToArray());
            }
            var (re, im, v) = EigenSolver.General(a);
            // Of a complex pair the array holds the real parts. Only a pair without one, 0 and 0, is measured, so another
            // one could as well read 0 there; eigenvectors of such a matrix are not measured at all.
            for (int i = 0; i < n; i++)
                if (im[i] != 0 && (vectors || Math.Abs(re[i]) > 1e-12))
                    throw new PineNotSupportedException($"{fn} of a matrix with complex eigenvalues (not measured on TradingView)");
            return (re, Enumerable.Range(0, n).Select(i => v.Select(row => row[i]).ToArray()).ToArray());
        }

        public static PineArray<double> matrix_eigenvalues(PineMatrix<double> id) => new(Eigen(id, "matrix.eigenvalues", false).values);

        public static PineMatrix<double> matrix_eigenvectors(PineMatrix<double> id)
        {
            var (_, vectors) = Eigen(id, "matrix.eigenvectors", true);
            int n = vectors.Length;
            return Map(new PineMatrix<double>(n, n, 0), (r, c) => vectors[c][r]);
        }

        static bool All(PineMatrix<double> id, string fn, Func<int, int, bool> f)
        {
            NeedM(id, fn);
            for (int r = 0; r < id.Rows.Count; r++)
                for (int c = 0; c < id.Columns; c++)
                    if (!f(r, c))
                        return false;
            return true;
        }

        // The elements compare with the tolerance of `==` (measured on TradingView, Tealstreet/tealscript-oracle:
        // matrix-zero-binary-epsilon-boundary, matrix-predicate-epsilon: 1e-10 counts as 0, the next double does not).
        public static bool matrix_is_zero(PineMatrix<double> id) => All(id, "matrix.is_zero", (r, c) => G.Eq(id.Rows[r][c], 0));
        public static bool matrix_is_binary(PineMatrix<double> id) =>
            All(id, "matrix.is_binary", (r, c) => G.Eq(id.Rows[r][c], 0) || G.Eq(id.Rows[r][c], 1));
        public static bool matrix_is_symmetric(PineMatrix<double> id) =>
            NeedM(id, "matrix.is_symmetric").Rows.Count == id.Columns && All(id, "matrix.is_symmetric", (r, c) => G.Eq(id.Rows[r][c], id.Rows[c][r]));
        public static bool matrix_is_antisymmetric(PineMatrix<double> id) =>
            NeedM(id, "matrix.is_antisymmetric").Rows.Count == id.Columns && All(id, "matrix.is_antisymmetric", (r, c) => G.Eq(id.Rows[r][c], -id.Rows[c][r]));
        public static bool matrix_is_diagonal(PineMatrix<double> id) =>
            NeedM(id, "matrix.is_diagonal").Rows.Count == id.Columns && All(id, "matrix.is_diagonal", (r, c) => r == c || G.Eq(id.Rows[r][c], 0));
        public static bool matrix_is_antidiagonal(PineMatrix<double> id) =>
            NeedM(id, "matrix.is_antidiagonal").Rows.Count == id.Columns && All(id, "matrix.is_antidiagonal", (r, c) => r + c == id.Columns - 1 || G.Eq(id.Rows[r][c], 0));
        public static bool matrix_is_identity(PineMatrix<double> id) =>
            NeedM(id, "matrix.is_identity").Rows.Count == id.Columns && All(id, "matrix.is_identity", (r, c) => G.Eq(id.Rows[r][c], r == c ? 1 : 0));
        public static bool matrix_is_triangular(PineMatrix<double> id) =>
            NeedM(id, "matrix.is_triangular").Rows.Count == id.Columns
            && (All(id, "matrix.is_triangular", (r, c) => c <= r || G.Eq(id.Rows[r][c], 0)) || All(id, "matrix.is_triangular", (r, c) => c >= r || G.Eq(id.Rows[r][c], 0)));
        public static bool matrix_is_stochastic(PineMatrix<double> id) =>
            All(id, "matrix.is_stochastic", (r, c) => id.Rows[r][c] >= 0) && id.Rows.All(r => Math.Abs(r.Sum() - 1) < 1e-12);
    }
}
