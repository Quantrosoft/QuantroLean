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
using System.Collections;
using System.Runtime.CompilerServices;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>Small helpers the generated code calls where plain C# has no expression for a Pine construct.</summary>
    public static class G
    {
        /// <summary>`expr[k]` of a value that is not a variable: records this execution's value in the call site's
        /// series and reads k entries back (k = 0 is the value itself).</summary>
        public static T Hist<T>(Series<T> series, int bar, T value, double k)
        {
            series.Set(bar, value);
            return series.Get(k);
        }

        /// <summary>`name[k]` of a built-in variable without a history accessor of its own: the series is recorded at
        /// the end of every bar, so k = 0 (or na, see <see cref="Series{T}.Get"/>) is the current value and k >= 1 a
        /// recorded one.</summary>
        public static T BuiltinAt<T>(Series<T> series, double k, T current) => k == 0 || double.IsNaN(k) ? current : series.Before(k);

        /// <summary>The object of a field access (`obj.field`, read or assigned). A field of an na object stops the
        /// script, as PyneSys measured on TradingView (PyneCore types/na.py: "A field of an na object stops the script
        /// (measured on TradingView: the read, a method reading it, na(t.v) and a nested field alike)"; its code R0043
        /// covers a written field too). The text is the one TradingView shows for a field of an na chart.point (measured,
        /// helenananaa/pine-compat-runtime, "point" 41).</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static T Obj<T>(T? obj, string field) where T : class => obj ?? throw Undefined(field);

        internal static PineRuntimeException Undefined(string field) =>
            new PineRuntimeException($"Cannot access the '{field}' field of an undefined object. The object is 'na'.");

        /// <summary>The object of `copy()`: copying an na object stops the script (PyneCore code R0044, "An `na`
        /// object cannot be copied": a copy reads every field, see <see cref="Obj{T}"/>).</summary>
        public static T Copied<T>(T? obj) where T : class =>
            obj ?? throw new PineRuntimeException("An na object cannot be copied.");

        /// <summary>`==` of two strings: the na string (null) is "" (see Lib.na(string)).</summary>
        public static bool StrEq(string? a, string? b) => string.Equals(a ?? "", b ?? "", StringComparison.Ordinal);

        /// <summary>Pine's comparison tolerance. TradingView does not compare numbers bit-exactly: two values whose
        /// difference is at most 1e-10 are equal at every magnitude, the boundary belonging to equality (PyneCore
        /// core/pine_compare.py and transformers/float_tolerance.py: "Measured directly on TradingView across four
        /// decades of operand magnitude"). The operators are written over the difference, so an na operand satisfies
        /// none of them; an infinity is na to `==` and `!=` and a value to the orderings, as measured there: inf == inf
        /// and inf != 1.0 are false, inf > 1e300 and -inf &lt; inf true, inf >= inf false, 1.7e308 != -1.7e308
        /// true. Ints keep exact results, as their difference is 0 or at least 1.</summary>
        public const double Epsilon = 1e-10;

        /// <summary>`&lt;` of two numbers (see <see cref="Epsilon"/>).</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool Lt(double a, double b) => -Epsilon > a - b;

        /// <summary>`>` of two numbers (see <see cref="Epsilon"/>).</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool Gt(double a, double b) => Epsilon < a - b;

        /// <summary>`&lt;=` of two numbers (see <see cref="Epsilon"/>).</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool Le(double a, double b) => Epsilon >= a - b;

        /// <summary>`>=` of two numbers (see <see cref="Epsilon"/>).</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool Ge(double a, double b) => -Epsilon <= a - b;

        /// <summary>`==` of two numbers (see <see cref="Epsilon"/>): false when either is na or infinite.</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool Eq(double a, double b)
        {
            double d = a - b;
            return -Epsilon <= d && d <= Epsilon;
        }

        /// <summary>`!=` of two numbers (see <see cref="Epsilon"/>): false when either is na or infinite (na != x is
        /// false on TradingView, PyneCore's measured comparison rule); two finite values whose difference overflows
        /// differ.</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static bool Ne(double a, double b)
        {
            double d = a - b;
            return (d > Epsilon || d < -Epsilon) && a - a == b - b;
        }

        /// <summary>request.security_lower_tf of a tuple expression: the reference returns a tuple of arrays, one per
        /// element of the tuple; the runtime collects an array of tuples, turned around here. An na array of tuples (a
        /// request that is not evaluated where it is read, see RequestFlow, or an ignored invalid timeframe) is a tuple
        /// of na arrays.</summary>
        public static TResult Unzip<TRow, TResult>(PineArray<TRow>? rows)
        {
            var arrayTypes = typeof(TResult).GetGenericArguments();
            if (arrayTypes.Length > 7)
                throw new PineNotSupportedException("request.security_lower_tf of a tuple of more than 7 elements");
            if (rows is null)
                return (TResult)Activator.CreateInstance(typeof(TResult), new object?[arrayTypes.Length])!;
            var lists = new IList[arrayTypes.Length];
            for (int i = 0; i < lists.Length; i++)
                lists[i] = (IList)Activator.CreateInstance(typeof(System.Collections.Generic.List<>).MakeGenericType(arrayTypes[i].GetGenericArguments()[0]))!;
            foreach (var row in rows.Items)
            {
                var tuple = (ITuple)row!;
                for (int i = 0; i < lists.Length; i++)
                    lists[i].Add(tuple[i]);
            }
            // Each array is built from its finished list (PineArray(IEnumerable<T>)), not filled through Items.
            var arrays = new object[arrayTypes.Length];
            for (int i = 0; i < arrays.Length; i++)
                arrays[i] = Activator.CreateInstance(arrayTypes[i], lists[i])!;
            return (TResult)Activator.CreateInstance(typeof(TResult), arrays)!;
        }
    }
}
