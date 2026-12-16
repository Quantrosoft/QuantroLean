/*
 * MIT License
 * Copyright (c) 2026 Quantrosoft Pte. Ltd.
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

using System;
using System.Globalization;
using System.Reflection;
using System.Runtime.InteropServices;
using QuantConnect;
using QuantConnect.Data;
using QuantConnect.Data.Market;
using QuantConnect.Indicators;

namespace QuantroLean.Shims.Python
{
    /// <summary>
    /// Feeds a Lean indicator with whole arrays in one call and writes the chosen outputs per step.
    /// Arrays are passed as raw addresses (a numpy array's data pointer) so nothing is copied element by element
    /// across the Python/.NET boundary.
    /// </summary>
    public static class LeanSeries
    {
        /// <summary>One input value per step (an IndicatorDataPoint at the step's time).</summary>
        public const int InputValue = 0;

        /// <summary>One bar per step (a TradeBar: open, high, low, close, volume; time = open time).</summary>
        public const int InputBar = 1;

        /// <summary>
        /// Runs <paramref name="indicator"/> over n steps.
        /// times: int64 epoch seconds (UTC) of each step (the bar's open time); value / bar inputs are float64.
        /// outputs: one entry per output - "" is the indicator itself, otherwise a property path ("Signal",
        /// "UpperBand", "Tenkan") to a sub-indicator (its Current.Value) or to a decimal / double / int / bool value.
        /// result: float64[2 * k * n] - k output rows of n values, then k rows of n ready flags (1 = the output's
        /// indicator was ready at that step). Values are written for every step, ready or not.
        /// Returns the number of steps fed: feeding stops at the first non-finite input (that step and the rest
        /// stay NaN / not ready).
        /// </summary>
        public static int Run(IIndicator indicator, int inputKind, long periodSeconds, int n, long timesPtr,
            long openPtr, long highPtr, long lowPtr, long closePtr, long volumePtr, string[] outputs, long resultPtr)
        {
            if (indicator == null) throw new ArgumentNullException(nameof(indicator));
            var times = new long[n];
            Marshal.Copy(new IntPtr(timesPtr), times, 0, n);
            var close = Read(closePtr, n);
            double[]? open = null, high = null, low = null, volume = null;
            if (inputKind == InputBar)
            {
                open = Read(openPtr, n);
                high = Read(highPtr, n);
                low = Read(lowPtr, n);
                volume = volumePtr != 0 ? Read(volumePtr, n) : new double[n];
            }
            var k = outputs.Length;
            var getters = new Func<(double value, bool ready)>[k];
            for (var j = 0; j < k; j++) getters[j] = Getter(indicator, outputs[j]);
            var result = new double[2 * k * n];
            for (var i = 0; i < result.Length; i++) result[i] = double.NaN;
            for (var j = 0; j < k; j++)
                for (var i = 0; i < n; i++) result[(k + j) * n + i] = 0.0;
            var period = TimeSpan.FromSeconds(periodSeconds);
            var fed = 0;
            for (var i = 0; i < n; i++)
            {
                var time = DateTime.UnixEpoch.AddSeconds(times[i]);
                IBaseData input;
                if (inputKind == InputBar)
                {
                    if (!Finite(open![i]) || !Finite(high![i]) || !Finite(low![i]) || !Finite(close[i]) || !Finite(volume![i]))
                        break;
                    input = new TradeBar(time, Symbol.Empty, Exact(open[i]), Exact(high[i]), Exact(low[i]),
                        Exact(close[i]), Exact(volume![i]), period);
                }
                else
                {
                    if (!Finite(close[i])) break;
                    input = new IndicatorDataPoint(Symbol.Empty, time, Exact(close[i]));
                }
                indicator.Update(input);
                for (var j = 0; j < k; j++)
                {
                    var (value, ready) = getters[j]();
                    result[j * n + i] = value;
                    result[(k + j) * n + i] = ready ? 1.0 : 0.0;
                }
                fed++;
            }
            Marshal.Copy(result, 0, new IntPtr(resultPtr), result.Length);
            return fed;
        }

        private static bool Finite(double x) => !double.IsNaN(x) && !double.IsInfinity(x) && Math.Abs(x) < 7.9e27;

        /// <summary>
        /// The double's exact binary value as a decimal (28-29 significant digits). A plain (decimal) cast keeps only
        /// 15 digits, which turns 184.02 - 183.92 and 183.92 - 183.82 into the same 0.10; the libraries the shims
        /// stand in for compute in double, where the first is 0.10000000000002274 and the second 0.09999999999999432,
        /// and their pattern and threshold tests decide on that. With the exact value Lean's decimal arithmetic sees
        /// the same numbers.
        /// </summary>
        public static decimal Exact(double x)
        {
            if (x == 0.0) return 0m;
            var bits = BitConverter.DoubleToInt64Bits(x);
            var negative = bits < 0;
            var exponent = (int)((bits >> 52) & 0x7FF);
            var mantissa = bits & 0xFFFFFFFFFFFFFL;
            if (exponent == 0) exponent = 1;
            else mantissa |= 1L << 52;
            exponent -= 1075;
            while ((mantissa & 1) == 0 && exponent < 0)
            {
                mantissa >>= 1;
                exponent++;
            }
            decimal d = mantissa;
            while (exponent > 0)
            {
                var s = Math.Min(exponent, 30);
                d *= 1L << s;
                exponent -= s;
            }
            while (exponent < 0)
            {
                var s = Math.Min(-exponent, 62);
                d /= 1L << s;
                exponent += s;
            }
            return negative ? -d : d;
        }

        private static readonly double[] Pow10 =
        {
            1e0, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10, 1e11, 1e12, 1e13, 1e14, 1e15, 1e16, 1e17, 1e18,
            1e19, 1e20, 1e21, 1e22,
        };

        /// <summary>
        /// The decimal rounded to the nearest double. The (double) cast divides the 96-bit mantissa by a power of ten
        /// in double arithmetic and can miss the nearest double by one unit in the last place: Lean's Maximum of
        /// 99036.9 came back as 99036.90000000001, so a close equal to its rolling high no longer tested equal. A
        /// mantissa below 2^53 with at most 22 decimals divides exactly-representable numbers (one correctly rounded
        /// division); everything else goes through the round-trip parser, which rounds correctly.
        /// </summary>
        public static double ToDouble(decimal d)
        {
            var bits = decimal.GetBits(d);
            var scale = (bits[3] >> 16) & 0xFF;
            var low = (uint)bits[0] | ((ulong)(uint)bits[1] << 32);
            if (bits[2] == 0 && low < (1UL << 53) && scale <= 22)
            {
                var r = low / Pow10[scale];
                return bits[3] < 0 ? -r : r;
            }
            return double.Parse(d.ToString(CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
        }

        private static double Value(object? v) => v is decimal m ? ToDouble(m) : Convert.ToDouble(v);

        private static double[] Read(long ptr, int n)
        {
            var a = new double[n];
            if (ptr != 0) Marshal.Copy(new IntPtr(ptr), a, 0, n);
            return a;
        }

        /// <summary>a reader of one output: walks the property path once, reads the value on every call</summary>
        private static Func<(double, bool)> Getter(IIndicator root, string path)
        {
            if (string.IsNullOrEmpty(path)) return () => (ToDouble(root.Current.Value), root.IsReady);
            object target = root;
            var parts = path.Split('.');
            for (var p = 0; p < parts.Length - 1; p++)
                target = Property(target, parts[p]).GetValue(target)
                         ?? throw new ArgumentException($"{path}: {parts[p]} is null");
            var last = Property(target, parts[^1]);
            var owner = target;
            if (typeof(IIndicator).IsAssignableFrom(last.PropertyType))
            {
                var sub = (IIndicator)(last.GetValue(owner) ?? throw new ArgumentException($"{path} is null"));
                return () => (ToDouble(sub.Current.Value), sub.IsReady);
            }
            return () => (Value(last.GetValue(owner)), root.IsReady);
        }

        private static PropertyInfo Property(object target, string name)
        {
            return target.GetType().GetProperty(name, BindingFlags.Public | BindingFlags.Instance)
                   ?? throw new ArgumentException($"{target.GetType().Name} has no public property {name}");
        }
    }
}
