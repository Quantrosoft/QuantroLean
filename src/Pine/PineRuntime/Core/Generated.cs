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
        /// the end of every bar, so k = 0 is the current value and k >= 1 a recorded one.</summary>
        public static T BuiltinAt<T>(Series<T> series, double k, T current) => k == 0 ? current : series.Before(k);

        /// <summary>The object of a field access (`obj.field`, read or assigned). A field of an na object stops the
        /// script, as PyneSys measured on TradingView (PyneCore types/na.py: "A field of an na object stops the script
        /// (measured on TradingView: the read, a method reading it, na(t.v) and a nested field alike)"; its code R0043
        /// covers a written field too). TradingView's wording of the error is not known.</summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static T Obj<T>(T? obj) where T : class =>
            obj ?? throw new PineRuntimeException("A field of an na object was read or written.");

        /// <summary>The object of `copy()`: copying an na object stops the script (PyneCore code R0044, "An `na`
        /// object cannot be copied": a copy reads every field, see <see cref="Obj{T}"/>).</summary>
        public static T Copied<T>(T? obj) where T : class =>
            obj ?? throw new PineRuntimeException("An na object cannot be copied.");

        /// <summary>`==` of two strings: the na string (null) is "" (see Lib.na(string)).</summary>
        public static bool StrEq(string? a, string? b) => string.Equals(a ?? "", b ?? "", StringComparison.Ordinal);

        /// <summary>`!=` of two numbers: false when either is na, as `==` is (not measured yet; the reference says a
        /// comparison with na gives na, which a condition reads as false).</summary>
        public static bool Ne(double a, double b) => !double.IsNaN(a) && !double.IsNaN(b) && a != b;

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
            var arrays = new object[arrayTypes.Length];
            for (int i = 0; i < arrays.Length; i++)
                arrays[i] = Activator.CreateInstance(arrayTypes[i])!;
            foreach (var row in rows.Items)
            {
                var tuple = (ITuple)row!;
                for (int i = 0; i < arrays.Length; i++)
                    ((IList)arrayTypes[i].GetField("Items")!.GetValue(arrays[i])!).Add(tuple[i]);
            }
            return (TResult)Activator.CreateInstance(typeof(TResult), arrays)!;
        }
    }
}
