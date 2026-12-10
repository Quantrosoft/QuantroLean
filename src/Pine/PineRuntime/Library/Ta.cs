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
    // The ta.* functions. Every call site owns its state (CallState): the history of its inputs as it saw them -
    // one entry per bar on which the call ran, so a call inside an `if` sees only the bars where it ran, as on
    // TradingView - and, for the recursive averages, the value committed at the end of the previous bar, so a second
    // call on the same bar (in a loop) recomputes instead of advancing twice.
    //
    // Float order: TradingView's results are reproduced bit for bit only in its order of operations. The orders used
    // here are those OpenPineScript (tests/common/ta_bit_exact_tv.test.ts) records as matching TradingView's exported
    // values: rma = (prev * (length - 1) + src) / length, ema = prev + alpha * (src - prev), both seeded with the sma of
    // the first `length` finite values and skipping na and infinite samples; sma = compensated window sum / length;
    // variance = compensated sum of squares / n - (compensated mean)^2; percentrank = 100 * count / length.

    internal static class TaMath
    {
        /// <summary>The last n finite values of s, oldest first, into buf; false if there are fewer.</summary>
        public static bool LastFinite(Series<double> s, int n, double[] buf)
        {
            int found = 0;
            var values = s.Values;
            for (int i = values.Length - 1; i >= 0 && found < n; i--)
            {
                double v = values[i];
                if (double.IsFinite(v))
                    buf[n - 1 - found++] = v;
            }
            return found == n;
        }

        /// <summary>Neumaier's compensated sum, in the order given.</summary>
        public static double CompSum(double[] xs, int n)
        {
            double t = 0, c = 0;
            for (int i = 0; i < n; i++)
            {
                double x = xs[i];
                double u = t + x;
                c += Math.Abs(t) >= Math.Abs(x) ? t - u + x : x - u + t;
                t = u;
            }
            return t + c;
        }

        /// <summary>
        /// A length as a whole number, truncated toward zero. An "int" can hold a fraction: an int division keeps its
        /// remainder (migration guide to v6, "Fractional division of constants": `5 / inputNum` is 2.5 in v5 and v6),
        /// and published scripts pass `len / 2` as a length. TradingView truncates it: PyneCore converts every length
        /// with Python's int() (PyneSys/pynecore src/pynecore/lib/ta.py, read 09.12.2026) and matched TradingView on
        /// every compared bar of scripts that do this ("Pyne in the Wild", bit-exact: hull_suite_hg92pFwS, whose
        /// default length 55 gives ta.wma(src, 27.5)). History offsets and array indexes are truncated the same way
        /// (PyneCore core/series.py and lib/array.py: "A float index is truncated to an integer").
        /// </summary>
        public static int Len(double length) => double.IsNaN(length) ? 0 : (int)length;

        /// <summary>A length argument of a `ta.*` function: truncated (see <see cref="Len"/>), then it must be defined
        /// and above zero. TradingView halts the script otherwise, with the texts of its chart banners (pine-tools
        /// scripts/probes/re-class-runtime-errors/tv-banners, captured on TradingView 25.08.2026): RE10003 "Invalid
        /// value of the 'length' argument in the "sma" function. It must not be na" and RE10001 "Invalid value of the
        /// 'length' argument (0) in the "sma" function. It must be > 0."; PyneSys measured the na case for "sma/stdev/
        /// wma/linreg/change/highest/percentrank and the rest" (PyneCore lib/ta.py, percentile notes) and PyneCore
        /// checks every length this way. A truncated 0.5 is an invalid 0 (PyneCore: "a 0.5 IS an invalid 0").</summary>
        public static int Length(double length, string function, string parameter = "length")
        {
            if (!double.IsFinite(length))
                throw new PineRuntimeException($"Invalid value of the '{parameter}' argument in the \"{function}\" function. It must not be na");
            int n = (int)length;
            if (n <= 0)
                throw new PineRuntimeException($"Invalid value of the '{parameter}' argument ({n}) in the \"{function}\" function. It must be > 0.");
            return n;
        }

        /// <summary>A count that may be zero (ta.pivothigh/pivotlow's leftbars and rightbars, ta.valuewhen's
        /// occurrence): RE10001 "Invalid value of the 'leftbars' argument (-1) in the 'pivothigh' function. It must
        /// be >= 0." (banner as above). What TradingView does with a na count is not measured (PyneCore fails only
        /// because Python's int() of NaN does): refused.</summary>
        public static int Count(double value, string function, string parameter)
        {
            if (!double.IsFinite(value))
                throw new PineNotSupportedException($"a na '{parameter}' argument of ta.{function} (not measured on TradingView)");
            int n = (int)value;
            if (n < 0)
                throw new PineRuntimeException($"Invalid value of the '{parameter}' argument ({n}) in the '{function}' function. It must be >= 0.");
            return n;
        }
    }

    /// <summary>A window of the last finite values of one input.</summary>
    internal sealed class Window
    {
        public readonly Series<double> S = new Series<double>();
        private double[] _buf = new double[16];

        public double[]? Last(int bar, double x, int n)
        {
            S.Set(bar, x);
            return Peek(n);
        }

        public double[]? Peek(int n)
        {
            if (n <= 0)
                return null;
            if (_buf.Length < n)
                _buf = new double[Math.Max(n, _buf.Length * 2)];
            return TaMath.LastFinite(S, n, _buf) ? _buf : null;
        }
    }

    /// <summary>The recursive averages ema and rma, with the commit at bar boundaries.</summary>
    internal sealed class Smoother
    {
        private readonly Window _w = new Window();
        private int _bar = int.MinValue;
        private double _prev = double.NaN, _prevC = double.NaN;
        private int _n, _nC;

        public double Update(int bar, double x, int length, bool wilder)
        {
            if (bar != _bar)
            {
                _prevC = _prev;
                _nC = _n;
                _bar = bar;
            }
            _w.S.Set(bar, x);
            if (length <= 0)
                return double.NaN;
            // An na bar is skipped whole: the result is na and the state does not advance (PyneCore lib/ta.py ema and
            // rma, matched bit for bit with TradingView, probes m558).
            if (!double.IsFinite(x))
            {
                _prev = _prevC;
                _n = _nC;
                return double.NaN;
            }
            _n = _nC + 1;
            if (_n < length)
            {
                _prev = double.NaN;
                return double.NaN;
            }
            if (_n == length || double.IsNaN(_prevC))
            {
                var buf = _w.Peek(length);
                _prev = buf is null ? double.NaN : TaMath.CompSum(buf, length) / length;
                return _prev;
            }
            _prev = wilder ? (_prevC * (length - 1) + x) / length : _prevC + 2.0 / (length + 1) * (x - _prevC);
            return _prev;
        }
    }

    public static partial class P
    {
        private sealed class W1 { public readonly Window A = new Window(); }
        private sealed class W2 { public readonly Window A = new Window(); public readonly Window B = new Window(); }
        private sealed class S1 { public readonly Smoother A = new Smoother(); }
        private sealed class H1
        {
            public readonly Series<double> A = new Series<double>();
            public readonly ExtremeCache Hi = new ExtremeCache(), Lo = new ExtremeCache();
        }
        private sealed class H2 { public readonly Series<double> A = new Series<double>(); public readonly Series<double> B = new Series<double>(); }
        private sealed class HB { public readonly Series<bool> A = new Series<bool>(); }

        // --- moving averages --------------------------------------------------------------------------------------

        public static double ta_sma(PineContext C, CallState cs, double source, double length)
        {
            int n = TaMath.Length(length, "sma");
            var buf = cs.Get<W1>().A.Last(C.Bar, source, n);
            return buf is null ? double.NaN : TaMath.CompSum(buf, n) / n;
        }

        public static double ta_ema(PineContext C, CallState cs, double source, double length) =>
            cs.Get<S1>().A.Update(C.Bar, source, TaMath.Length(length, "ema"), wilder: false);

        public static double ta_rma(PineContext C, CallState cs, double source, double length) =>
            cs.Get<S1>().A.Update(C.Bar, source, TaMath.Length(length, "rma"), wilder: true);

        public static double ta_wma(PineContext C, CallState cs, double source, double length)
        {
            int n = TaMath.Length(length, "wma");
            var buf = cs.Get<W1>().A.Last(C.Bar, source, n);
            if (buf is null)
                return double.NaN;
            double num = 0, den = 0;
            for (int i = 0; i < n; i++)
            {
                num += buf[i] * (i + 1);
                den += i + 1;
            }
            return num / den;
        }

        private sealed class HmaState
        {
            public readonly Window Half = new Window(), Full = new Window(), Out = new Window();
        }

        /// <summary>ta.hma: wma(2 * wma(src, length / 2) - wma(src, length), floor(sqrt(length))).</summary>
        public static double ta_hma(PineContext C, CallState cs, double source, double length)
        {
            int n = TaMath.Length(length, "hma");
            var s = cs.Get<HmaState>();
            double a = Wma(s.Half.Last(C.Bar, source, n / 2), n / 2);
            double b = Wma(s.Full.Last(C.Bar, source, n), n);
            int m = (int)Math.Floor(Math.Sqrt(n));
            return Wma(s.Out.Last(C.Bar, 2 * a - b, m), m);
        }

        private static double Wma(double[]? buf, int n)
        {
            if (buf is null || n <= 0)
                return double.NaN;
            double num = 0, den = 0;
            for (int i = 0; i < n; i++)
            {
                num += buf[i] * (i + 1);
                den += i + 1;
            }
            return num / den;
        }

        public static double ta_vwma(PineContext C, CallState cs, double source, double length)
        {
            var s = cs.Get<W2>();
            int n = TaMath.Length(length, "vwma");
            var a = s.A.Last(C.Bar, source * C.volume, n);
            double sa = a is null ? double.NaN : TaMath.CompSum(a, n) / n;
            var b = s.B.Last(C.Bar, C.volume, n);
            double sb = b is null ? double.NaN : TaMath.CompSum(b, n) / n;
            return sa / sb;
        }

        public static double ta_swma(PineContext C, CallState cs, double source)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            return h[3] * (1.0 / 6) + h[2] * (2.0 / 6) + h[1] * (2.0 / 6) + h[0] * (1.0 / 6);
        }

        public static double ta_alma(PineContext C, CallState cs, double series, double length, double offset, double sigma, bool floor = false)
        {
            int n = TaMath.Length(length, "alma");
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, series);
            if (n <= 0 || h.Count < n)
                return double.NaN;
            double m = floor ? Math.Floor(offset * (n - 1)) : offset * (n - 1);
            double s = n / sigma;
            double norm = 0, sum = 0;
            for (int i = 0; i < n; i++)
            {
                double w = Math.Exp(-(i - m) * (i - m) / (2 * s * s));
                norm += w;
                sum += h[n - 1 - i] * w;
            }
            return sum / norm;
        }

        // --- sums, changes, extremes ---------------------------------------------------------------------------------

        public static double math_sum(PineContext C, CallState cs, double source, double length)
        {
            int n = TaMath.Length(length, "alma");
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            if (n <= 0 || h.Count < n)
                return double.NaN;
            double s = 0;
            for (int k = n - 1; k >= 0; k--)
                s += h[k];
            return s;
        }

        private sealed class CumState
        {
            public int Bar = int.MinValue;
            public double Sum = double.NaN, SumC = double.NaN;
        }

        // na until the first term that is not na; a later na term adds nothing. TradingView's Pine Logs (OpenPineScript,
        // conformance/common/volume_builtins_golden.test.ts, BINANCE:BTCUSDT 1D, v4-v6): ta.obv, which the reference
        // defines as cum(sign(change(close)) * volume), is na on bar 0, where its term is na, and has a value from bar
        // 1 on; ta.pvt likewise. How a later na term counts is not measured; it adds nothing here.
        internal static double CumStep(double total, double term) =>
            !double.IsFinite(term) ? total : (double.IsNaN(total) ? 0 : total) + term;

        public static double ta_cum(PineContext C, CallState cs, double source)
        {
            var s = cs.Get<CumState>();
            if (s.Bar != C.Bar)
            {
                s.SumC = s.Sum;
                s.Bar = C.Bar;
            }
            s.Sum = CumStep(s.SumC, source);
            return s.Sum;
        }

        public static double ta_change(PineContext C, CallState cs, double source, double length = 1) =>
            Change(C, cs, source, TaMath.Length(length, "change"));

        private static double Change(PineContext C, CallState cs, double source, int length)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            return source - h.Get(length);
        }

        public static bool ta_change(PineContext C, CallState cs, bool source, double length = 1)
        {
            var h = cs.Get<HB>().A;
            h.Set(C.Bar, source);
            int k = TaMath.Length(length, "change");
            return k < h.Count && source != h[k];
        }

        public static double ta_mom(PineContext C, CallState cs, double source, double length) =>
            Change(C, cs, source, TaMath.Length(length, "mom"));

        public static double ta_roc(PineContext C, CallState cs, double source, double length)
        {
            int n = TaMath.Length(length, "roc");
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            double past = h.Get(n);
            return 100 * (source - past) / past;
        }

        /// <summary>The relation of the two sources of ta.cross, ta.crossover and ta.crossunder on the last bar where
        /// both were defined (<see cref="Armed"/> this bar, <see cref="ArmedC"/> as the bar began, so that a bar run
        /// again starts from the same state).</summary>
        private sealed class CrossState
        {
            public int Bar = int.MinValue;
            public int Armed, ArmedC;
        }

        private static CrossState CrossStateOf(PineContext C, CallState cs)
        {
            var s = cs.Get<CrossState>();
            if (s.Bar != C.Bar)
            {
                s.ArmedC = s.Armed;
                s.Bar = C.Bar;
            }
            s.Armed = s.ArmedC;
            return s;
        }

        /// <summary>ta.crossover, as PyneSys measured it on TradingView (PyneCore lib/ta.py, probes S1-S9): exact, no
        /// tolerance; true when source1 was at or below source2 on the last bar where both were defined and is strictly
        /// above now. A bar with an na source is false and leaves that state alone; the first defined bar is
        /// false.</summary>
        public static bool ta_crossover(PineContext C, CallState cs, double source1, double source2)
        {
            var s = CrossStateOf(C, cs);
            if (double.IsNaN(source1) || double.IsNaN(source2))
                return false;
            bool result = source1 > source2 && s.ArmedC == 1;
            s.Armed = source1 <= source2 ? 1 : 0;
            return result;
        }

        /// <summary>ta.crossunder: the mirror of <see cref="ta_crossover"/> (measured the same way).</summary>
        public static bool ta_crossunder(PineContext C, CallState cs, double source1, double source2)
        {
            var s = CrossStateOf(C, cs);
            if (double.IsNaN(source1) || double.IsNaN(source2))
                return false;
            bool result = source1 < source2 && s.ArmedC == 1;
            s.Armed = source1 >= source2 ? 1 : 0;
            return result;
        }

        /// <summary>ta.cross, as PyneSys measured it on TradingView (PyneCore lib/ta.py, probes U to I): not crossover
        /// or crossunder. It remembers the last relation that was unequal beyond the comparison tolerance (above,
        /// below, or none yet) and is true on a strict jump out of it; a run of tolerantly equal values keeps the
        /// remembered direction, and with none yet (an equal start) it is false. A bar with an na source is false and
        /// leaves the state alone.</summary>
        public static bool ta_cross(PineContext C, CallState cs, double source1, double source2)
        {
            var s = CrossStateOf(C, cs);
            if (double.IsNaN(source1) || double.IsNaN(source2))
                return false;
            bool result = s.ArmedC < 0 && source1 > source2 || s.ArmedC > 0 && source1 < source2;
            double d = source1 - source2;
            if (d < -G.Epsilon)
                s.Armed = -1;
            else if (d > G.Epsilon)
                s.Armed = 1;
            return result;
        }

        /// <summary>ta.rising: the source is above every value of the last `length` bars (reference), each step
        /// compared with Pine's tolerance (a rise of at most 1e-10 is none: PyneCore lib/ta.py, measured on TradingView,
        /// probe m547).</summary>
        public static bool ta_rising(PineContext C, CallState cs, double source, double length)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            int n = TaMath.Length(length, "rising");
            if (h.Count <= n)
                return false;
            for (int k = 1; k <= n; k++)
                if (!G.Gt(source, h[k]))
                    return false;
            return true;
        }

        /// <summary>ta.falling: the mirror of <see cref="ta_rising"/>.</summary>
        public static bool ta_falling(PineContext C, CallState cs, double source, double length)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            int n = TaMath.Length(length, "falling");
            if (h.Count <= n)
                return false;
            for (int k = 1; k <= n; k++)
                if (!G.Lt(source, h[k]))
                    return false;
            return true;
        }

        /// <summary>The extreme of the entries before the newest one of a series, for one length: valid while the
        /// series has the same entry count and last bar, which change only when a bar appends (a set on the same bar
        /// overwrites only the newest entry). A call site run many times on one bar (inside a loop) scans its older
        /// entries once per bar.</summary>
        private sealed class ExtremeCache
        {
            public int Count = -1, Bar, N;
            public double Value;
            public int At;
        }

        /// <summary>The extreme of the last `length` values (na values ignored), and its offset (0 = this bar,
        /// negative into the past, as ta.highestbars returns it). Scanned from the newest entry, the first strictly
        /// better value wins: the newest value is the extreme unless an older one is strictly better, and then the
        /// newest of the best older values is; the older part comes from <paramref name="older"/> when it holds it.</summary>
        private static (double Value, int Offset) Extreme(Series<double> h, int n, bool highest, ExtremeCache? older = null)
        {
            if (n <= 0 || h.Count < n)
                return (double.NaN, 0);
            var values = h.Values;
            int newest = values.Length - 1;
            double best;
            int at;
            if (older is not null && older.Count == h.Count && older.Bar == h.LastBar && older.N == n)
            {
                best = older.Value;
                at = older.At;
            }
            else
            {
                best = double.NaN;
                at = 0;
                for (int k = 1; k < n; k++)
                {
                    double v = values[newest - k];
                    if (double.IsNaN(v))
                        continue;
                    if (double.IsNaN(best) || (highest ? v > best : v < best))
                    {
                        best = v;
                        at = k;
                    }
                }
                if (older is not null)
                {
                    older.Count = h.Count;
                    older.Bar = h.LastBar;
                    older.N = n;
                    older.Value = best;
                    older.At = at;
                }
            }
            double v0 = values[newest];
            if (!double.IsNaN(v0) && (double.IsNaN(best) || !(highest ? best > v0 : best < v0)))
            {
                best = v0;
                at = 0;
            }
            return (best, double.IsNaN(best) ? 0 : -at);
        }

        public static double ta_highest(PineContext C, CallState cs, double source, double length)
        {
            var s = cs.Get<H1>();
            s.A.Set(C.Bar, source);
            return Extreme(s.A, TaMath.Length(length, "highest"), true, s.Hi).Value;
        }

        public static double ta_highest(PineContext C, CallState cs, double length) => ta_highest(C, cs, C.high, length);

        public static double ta_lowest(PineContext C, CallState cs, double source, double length)
        {
            var s = cs.Get<H1>();
            s.A.Set(C.Bar, source);
            return Extreme(s.A, TaMath.Length(length, "lowest"), false, s.Lo).Value;
        }

        public static double ta_lowest(PineContext C, CallState cs, double length) => ta_lowest(C, cs, C.low, length);

        public static double ta_highestbars(PineContext C, CallState cs, double source, double length)
        {
            var s = cs.Get<H1>();
            s.A.Set(C.Bar, source);
            var e = Extreme(s.A, TaMath.Length(length, "highestbars"), true, s.Hi);
            return double.IsNaN(e.Value) ? double.NaN : e.Offset;
        }

        public static double ta_highestbars(PineContext C, CallState cs, double length) => ta_highestbars(C, cs, C.high, length);

        public static double ta_lowestbars(PineContext C, CallState cs, double source, double length)
        {
            var s = cs.Get<H1>();
            s.A.Set(C.Bar, source);
            var e = Extreme(s.A, TaMath.Length(length, "lowestbars"), false, s.Lo);
            return double.IsNaN(e.Value) ? double.NaN : e.Offset;
        }

        public static double ta_lowestbars(PineContext C, CallState cs, double length) => ta_lowestbars(C, cs, C.low, length);

        public static double ta_range(PineContext C, CallState cs, double source, double length)
        {
            var s = cs.Get<H1>();
            s.A.Set(C.Bar, source);
            int n = TaMath.Length(length, "range");
            return Extreme(s.A, n, true, s.Hi).Value - Extreme(s.A, n, false, s.Lo).Value;
        }

        private sealed class AllTime
        {
            public int Bar = int.MinValue;
            public double V = double.NaN, VC = double.NaN;
        }

        public static double ta_max(PineContext C, CallState cs, double source)
        {
            var s = cs.Get<AllTime>();
            if (s.Bar != C.Bar)
            {
                s.VC = s.V;
                s.Bar = C.Bar;
            }
            s.V = double.IsNaN(source) ? s.VC : double.IsNaN(s.VC) ? source : Math.Max(s.VC, source);
            return s.V;
        }

        public static double ta_min(PineContext C, CallState cs, double source)
        {
            var s = cs.Get<AllTime>();
            if (s.Bar != C.Bar)
            {
                s.VC = s.V;
                s.Bar = C.Bar;
            }
            s.V = double.IsNaN(source) ? s.VC : double.IsNaN(s.VC) ? source : Math.Min(s.VC, source);
            return s.V;
        }

        // --- conditions over time ---------------------------------------------------------------------------------

        private sealed class SinceState
        {
            public int Bar = int.MinValue;
            public int Last = -1, LastC = -1;
            public int Runs, RunsC;
        }

        /// <summary>ta.barssince(): bars since the condition was last true (0 on a true bar), na before the first
        /// true.</summary>
        public static double ta_barssince(PineContext C, CallState cs, bool condition)
        {
            var s = cs.Get<SinceState>();
            if (s.Bar != C.Bar)
            {
                s.LastC = s.Last;
                s.RunsC = s.Runs;
                s.Bar = C.Bar;
            }
            s.Runs = s.RunsC + 1;
            s.Last = condition ? s.Runs : s.LastC;
            return s.Last < 0 ? double.NaN : s.Runs - s.Last;
        }

        private sealed class WhenState<T>
        {
            public readonly List<(int Bar, T Value)> Hits = new List<(int, T)>();
        }

        /// <summary>ta.valuewhen(): the source's value on the occurrence-th most recent bar where the condition was
        /// true (0 = the most recent).</summary>
        public static T ta_valuewhen<T>(PineContext C, CallState cs, bool condition, T source, double occurrence)
        {
            var s = cs.Get<WhenState<T>>();
            if (s.Hits.Count > 0 && s.Hits[^1].Bar == C.Bar)
                s.Hits.RemoveAt(s.Hits.Count - 1);
            if (condition)
                s.Hits.Add((C.Bar, source));
            int k = TaMath.Count(occurrence, "valuewhen", "occurrence");
            return k < 0 || k >= s.Hits.Count ? Na<T>.Value : s.Hits[s.Hits.Count - 1 - k].Value;
        }

        // --- dispersion ---------------------------------------------------------------------------------------------

        /// <summary>The variance of the window as TradingView computes it (PyneCore lib/ta.py, matched bit for bit
        /// with TradingView, probes m556): with p the sum, q the sum of squares and m = p / n, biased max(0, q / n - m *
        /// m), unbiased max(0, q / (n - 1) - p * m / (n - 1)), na for an unbiased variance of one value.</summary>
        [ThreadStatic]
        private static double[]? _squares;

        private static double Variance(double[] buf, int n, bool biased)
        {
            if (!biased && n == 1)
                return double.NaN;
            double p = TaMath.CompSum(buf, n);
            double m = p / n;
            // One scratch array per thread for the squares (a new one per call was most of the cost of a stdev
            // called hundreds of times per bar); CompSum reads only its first n entries.
            var sq = _squares is { } s && s.Length >= n ? s : _squares = new double[Math.Max(n, 64)];
            for (int i = 0; i < n; i++)
                sq[i] = buf[i] * buf[i];
            double q = TaMath.CompSum(sq, n);
            return biased ? Math.Max(0, q / n - m * m) : Math.Max(0, q / (n - 1) - p * m / (n - 1));
        }

        public static double ta_variance(PineContext C, CallState cs, double source, double length, bool biased = true)
        {
            int n = TaMath.Length(length, "variance");
            var buf = cs.Get<W1>().A.Last(C.Bar, source, n);
            return buf is null ? double.NaN : Variance(buf, n, biased);
        }

        public static double ta_stdev(PineContext C, CallState cs, double source, double length, bool biased = true)
        {
            double v = ta_variance(C, cs, source, length, biased);
            return double.IsNaN(v) ? double.NaN : Math.Sqrt(Math.Max(0, v));
        }

        public static double ta_dev(PineContext C, CallState cs, double source, double length)
        {
            int n = TaMath.Length(length, "dev");
            var buf = cs.Get<W1>().A.Last(C.Bar, source, n);
            if (buf is null)
                return double.NaN;
            double mean = TaMath.CompSum(buf, n) / n, s = 0;
            for (int i = 0; i < n; i++)
                s += Math.Abs(buf[i] - mean);
            return s / n;
        }

        private sealed class CorrelationState
        {
            public readonly Window X = new Window(), Y = new Window(), Xy = new Window(), X2 = new Window(), Y2 = new Window();
        }

        private static double WindowSum(Window w, int bar, double x, int n)
        {
            var buf = w.Last(bar, x, n);
            return buf is null ? double.NaN : TaMath.CompSum(buf, n);
        }

        /// <summary>ta.correlation as TradingView computes it (PyneCore lib/ta.py, matched bit for bit with TradingView,
        /// probes m557): five sums over `length` bars, each skipping its own na values (math.sum), of source1, source2,
        /// their product and their squares; cov = sxy / n - mx * my is 0 when within 1e-10 of zero (so length 1 is 0),
        /// else cov / sqrt(max(0, sx2 / n - mx * mx) * max(0, sy2 / n - my * my)), na when that product is 0.</summary>
        public static double ta_correlation(PineContext C, CallState cs, double source1, double source2, double length)
        {
            var s = cs.Get<CorrelationState>();
            int n = TaMath.Length(length, "correlation");
            double sx = WindowSum(s.X, C.Bar, source1, n);
            double sy = WindowSum(s.Y, C.Bar, source2, n);
            double sxy = WindowSum(s.Xy, C.Bar, source1 * source2, n);
            double sx2 = WindowSum(s.X2, C.Bar, source1 * source1, n);
            double sy2 = WindowSum(s.Y2, C.Bar, source2 * source2, n);
            if (double.IsNaN(sx) || double.IsNaN(sy) || double.IsNaN(sxy) || double.IsNaN(sx2) || double.IsNaN(sy2))
                return double.NaN;
            double mx = sx / n, my = sy / n;
            double cov = sxy / n - mx * my;
            if (G.Eq(cov, 0))
                return 0;
            double product = Math.Max(0, sx2 / n - mx * mx) * Math.Max(0, sy2 / n - my * my);
            return product == 0 ? double.NaN : cov / Math.Sqrt(product);
        }

        public static double ta_median(PineContext C, CallState cs, double source, double length)
        {
            // An na length gives na: PyneSys measured an all-na plot for median and mode with an na length (PyneCore
            // lib/ta.py, notes on the percentile machines); 0 is RE10001 as elsewhere. The bar still feeds the history
            // a later valid length reads (PyneCore median feeds it ahead of every length guard).
            if (double.IsNaN(length))
            {
                cs.Get<W1>().A.S.Set(C.Bar, source);
                return double.NaN;
            }
            int n = TaMath.Length(length, "median");
            var buf = cs.Get<W1>().A.Last(C.Bar, source, n);
            if (buf is null)
                return double.NaN;
            var sorted = buf.Take(n).OrderBy(x => x).ToArray();
            return n % 2 == 1 ? sorted[n / 2] : (sorted[n / 2 - 1] + sorted[n / 2]) / 2;
        }

        public static double ta_mode(PineContext C, CallState cs, double source, double length)
        {
            // An na length gives na, the bar still feeds the history: as ta_median.
            if (double.IsNaN(length))
            {
                cs.Get<W1>().A.S.Set(C.Bar, source);
                return double.NaN;
            }
            int n = TaMath.Length(length, "mode");
            var buf = cs.Get<W1>().A.Last(C.Bar, source, n);
            if (buf is null)
                return double.NaN;
            return buf.Take(n).GroupBy(x => x).OrderByDescending(g => g.Count()).ThenBy(g => g.Key).First().Key;
        }

        public static double ta_percentrank(PineContext C, CallState cs, double source, double length)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            int n = TaMath.Length(length, "percentrank");
            if (n <= 0 || h.Count <= n || double.IsNaN(source))
                return double.NaN;
            // A previous value at most 1e-10 above the current one counts as at or below it (measured on TradingView by
            // PyneSys, PyneCore lib/array.py percentrank, probe m548).
            int count = 0;
            for (int k = 1; k <= n; k++)
                if (h[k] <= source || h[k] - source <= G.Epsilon)
                    count++;
            return 100.0 * count / n;
        }

        /// <summary>The rolling machine of ta.percentile_nearest_rank and ta.percentile_linear_interpolation, as PyneSys
        /// measured it on TradingView (PyneCore lib/ta.py, probes m552-m554 and m577-m580, BINANCE:BTCUSDT 30m, 22k bars
        /// per configuration, zero mismatches): the window in bar order beside its rank order, na elements included.
        /// Every execution of the call site advances it once (loop iterations too). An na length is na and leaves the
        /// machine alone; a length that is not positive halts. The value goes in front of the values it ties with
        /// (tolerance 1e-10), an evicted value takes the last of its ties; an na is transparent to the search (a
        /// warm-up na stays in front, one arriving later goes to the back). An underfull window is topped up from the
        /// source's history (na beyond it), the oldest first, and those values stay in the window. Before bar
        /// length - 1 the answer is na.</summary>
        private sealed class PercentileState
        {
            public readonly Series<double> History = new Series<double>();
            public readonly List<double> Window = new List<double>();
            public readonly List<double> Ranks = new List<double>();
        }

        private static List<double>? PercentileRanks(PineContext C, CallState cs, string function, double source, double length)
        {
            var s = cs.Get<PercentileState>();
            s.History.Set(C.Bar, source);
            if (double.IsNaN(length))
                return null;
            int n = TaMath.Length(length, function.Substring("ta.".Length));
            s.Window.Add(source);
            s.Ranks.Insert(RankInsertPosition(s.Ranks, source), source);
            if (s.Window.Count < n)
            {
                var fills = new List<double>();
                for (int i = s.Window.Count; i < n; i++)
                    fills.Add(s.History[i]);
                for (int i = 0; i < fills.Count; i++)
                    s.Window.Insert(0, fills[i]);
                foreach (var v in fills)
                    s.Ranks.Insert(double.IsNaN(v) ? 0 : RankInsertPosition(s.Ranks, v), v);
            }
            while (s.Window.Count > n)
            {
                double old = s.Window[0];
                s.Window.RemoveAt(0);
                s.Ranks.RemoveAt(RankRemovePosition(s.Ranks, old));
            }
            return C.Bar < n - 1 ? null : s.Ranks;
        }

        private static int RankInsertPosition(List<double> ranks, double value)
        {
            int lo = 0, hi = ranks.Count;
            bool valueNa = double.IsNaN(value);
            while (lo < hi)
            {
                int mid = (lo + hi) / 2;
                double other = ranks[mid];
                if (valueNa || double.IsNaN(other) || other - value < -G.Epsilon)
                    lo = mid + 1;
                else
                    hi = mid;
            }
            return lo;
        }

        private static int RankRemovePosition(List<double> ranks, double value)
        {
            if (double.IsNaN(value))
            {
                int first = ranks.FindIndex(double.IsNaN);
                return first >= 0 ? first : 0;
            }
            int lo = 0, hi = ranks.Count;
            while (lo < hi)
            {
                int mid = (lo + hi) / 2;
                double other = ranks[mid];
                if (double.IsNaN(other) || value - other >= -G.Epsilon)
                    lo = mid + 1;
                else
                    hi = mid;
            }
            int pos = lo - 1;
            if (pos >= 0 && pos < ranks.Count && !double.IsNaN(ranks[pos]) && Math.Abs(value - ranks[pos]) <= G.Epsilon)
                return pos;
            // The search steps past na slots and may walk off the value's own slot: the last of its ties then.
            int found = -1;
            for (int i = 0; i < ranks.Count; i++)
                if (!double.IsNaN(ranks[i]) && Math.Abs(value - ranks[i]) <= G.Epsilon)
                    found = i;
            if (found >= 0)
                return found;
            // Tolerant equality is not transitive: a chain of ties can drift away from the evicted value.
            return pos > 0 ? pos : 0;
        }

        private static void CheckPercentage(string function, double percentage)
        {
            if (!(percentage >= 0 && percentage <= 100))
                throw new PineRuntimeException($"In '{function}()' function. The 'percentage' argument must be between 0 and 100, it is {percentage.ToString(CultureInfo.InvariantCulture)}.");
        }

        /// <summary>ta.percentile_nearest_rank: rank ceil(percentage * length / 100) of the window, clamped to 1..length;
        /// an na percentage counts as 0 (rank 1, na included).</summary>
        public static double ta_percentile_nearest_rank(PineContext C, CallState cs, double source, double length, double percentage)
        {
            if (PercentileRanks(C, cs, "ta.percentile_nearest_rank", source, length) is not { } ranks)
                return double.NaN;
            if (double.IsNaN(percentage))
                percentage = 0;
            CheckPercentage("ta.percentile_nearest_rank", percentage);
            int n = ranks.Count;
            int rank = Math.Max(1, Math.Min((int)Math.Ceiling(percentage * n / 100), n));
            return ranks[rank - 1];
        }

        /// <summary>ta.percentile_linear_interpolation: the 1-based position length * percentage / 100 + 0.5 (snapped to
        /// an integer within 1e-9), clamped to the ends, else the weighted mean lower * (1 - f) + upper * f of the two
        /// ranks around it; an na neighbour makes it na even at f = 0; an na percentage is na.</summary>
        public static double ta_percentile_linear_interpolation(PineContext C, CallState cs, double source, double length, double percentage)
        {
            if (PercentileRanks(C, cs, "ta.percentile_linear_interpolation", source, length) is not { } ranks)
                return double.NaN;
            if (double.IsNaN(percentage))
                return double.NaN;
            CheckPercentage("ta.percentile_linear_interpolation", percentage);
            int n = ranks.Count;
            double pos = n * percentage / 100.0 + 0.5;
            double nearest = Math.Round(pos);
            if (Math.Abs(pos - nearest) < 1e-9)
                pos = nearest;
            if (pos <= 1)
                return ranks[0];
            if (pos >= n)
                return ranks[n - 1];
            int lower = (int)Math.Floor(pos);
            double f = pos - lower;
            return ranks[lower - 1] * (1 - f) + ranks[lower] * f;
        }

        public static double ta_linreg(PineContext C, CallState cs, double source, double length, double offset)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            int n = TaMath.Length(length, "linreg");
            if (n <= 0 || h.Count < n)
                return double.NaN;
            double sx = 0, sy = 0, sxy = 0, sxx = 0;
            for (int i = 0; i < n; i++)
            {
                double y = h[n - 1 - i];
                sx += i;
                sy += y;
                sxy += i * y;
                sxx += i * i;
            }
            double slope = (n * sxy - sx * sy) / (n * sxx - sx * sx);
            double intercept = (sy - slope * sx) / n;
            return intercept + slope * (n - 1 - offset);
        }

        // --- oscillators -------------------------------------------------------------------------------------------

        private sealed class RsiState
        {
            public readonly Series<double> Src = new Series<double>();
            public readonly Smoother Up = new Smoother(), Down = new Smoother();
        }

        /// <summary>ta.rsi: rma of the gains over rma of the losses; 100 when there are no losses, 0 when there are no
        /// gains.</summary>
        public static double ta_rsi(PineContext C, CallState cs, double source, double length)
        {
            var s = cs.Get<RsiState>();
            s.Src.Set(C.Bar, source);
            double ch = source - s.Src[1];
            int n = TaMath.Length(length, "rsi");
            double up = s.Up.Update(C.Bar, double.IsNaN(ch) ? double.NaN : Math.Max(ch, 0), n, true);
            double down = s.Down.Update(C.Bar, double.IsNaN(ch) ? double.NaN : Math.Max(-ch, 0), n, true);
            if (double.IsNaN(up) || double.IsNaN(down))
                return double.NaN;
            // A side within 1e-10 of zero is zero and saturates the result, the down side tested first, so both
            // zero is 100 (PyneCore lib/ta.py, measured on TradingView, probe rsiconst_probe).
            if (G.Eq(down, 0))
                return 100;
            if (G.Eq(up, 0))
                return 0;
            return 100 - 100 / (1 + up / down);
        }

        private sealed class MacdState
        {
            public readonly Smoother Fast = new Smoother(), Slow = new Smoother(), Signal = new Smoother();
        }

        public static (double, double, double) ta_macd(PineContext C, CallState cs, double source, double fastlen, double slowlen, double siglen)
        {
            var s = cs.Get<MacdState>();
            double macd = s.Fast.Update(C.Bar, source, TaMath.Length(fastlen, "macd", "fastlen"), false) - s.Slow.Update(C.Bar, source, TaMath.Length(slowlen, "macd", "slowlen"), false);
            double signal = s.Signal.Update(C.Bar, macd, TaMath.Length(siglen, "macd", "siglen"), false);
            return (macd, signal, macd - signal);
        }

        private sealed class StochState
        {
            public readonly Series<double> High = new Series<double>(), Low = new Series<double>();
        }

        public static double ta_stoch(PineContext C, CallState cs, double source, double high, double low, double length)
        {
            var s = cs.Get<StochState>();
            s.High.Set(C.Bar, high);
            s.Low.Set(C.Bar, low);
            int n = TaMath.Length(length, "stoch");
            double hh = Extreme(s.High, n, true).Value, ll = Extreme(s.Low, n, false).Value;
            return 100 * (source - ll) / (hh - ll);
        }

        public static double ta_wpr(PineContext C, CallState cs, double length)
        {
            var s = cs.Get<StochState>();
            s.High.Set(C.Bar, C.high);
            s.Low.Set(C.Bar, C.low);
            int n = TaMath.Length(length, "wpr");
            double hh = Extreme(s.High, n, true).Value, ll = Extreme(s.Low, n, false).Value;
            return 100 * (C.close - hh) / (hh - ll);
        }

        private sealed class CciState
        {
            public readonly Window W = new Window();
        }

        public static double ta_cci(PineContext C, CallState cs, double source, double length)
        {
            int n = TaMath.Length(length, "cci");
            var buf = cs.Get<CciState>().W.Last(C.Bar, source, n);
            if (buf is null)
                return double.NaN;
            double mean = TaMath.CompSum(buf, n) / n, dev = 0;
            for (int i = 0; i < n; i++)
                dev += Math.Abs(buf[i] - mean);
            dev /= n;
            return (source - mean) / (0.015 * dev);
        }

        private sealed class CmoState
        {
            public readonly Series<double> Src = new Series<double>(), Ch = new Series<double>();
        }

        public static double ta_cmo(PineContext C, CallState cs, double series, double length)
        {
            var s = cs.Get<CmoState>();
            s.Src.Set(C.Bar, series);
            s.Ch.Set(C.Bar, series - s.Src[1]);
            int n = TaMath.Length(length, "cmo");
            if (s.Ch.Count < n)
                return double.NaN;
            // A momentum of at most 1e-10 below zero counts as up (PyneCore lib/ta.py, measured on TradingView, probe
            // m548); both sums zero is 0 / 0, na.
            double up = 0, down = 0;
            for (int k = 0; k < n; k++)
            {
                double m = s.Ch[k];
                if (m >= -G.Epsilon)
                    up += m;
                else
                    down -= m;
            }
            return 100 * (up - down) / (up + down);
        }

        public static double ta_cog(PineContext C, CallState cs, double source, double length)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            int n = TaMath.Length(length, "cog");
            if (h.Count < n)
                return double.NaN;
            double num = 0, den = 0;
            for (int k = 0; k < n; k++)
            {
                num += h[k] * (k + 1);
                den += h[k];
            }
            return -num / den;
        }

        private sealed class MfiState
        {
            public readonly Series<double> Src = new Series<double>(), Up = new Series<double>(), Down = new Series<double>();
        }

        /// <summary>ta.mfi as the reference's Pine equivalent computes it (`volume * (ta.change(src) &lt;= 0.0 ? 0.0 :
        /// src)` summed over `length` bars for the upper side, the mirror for the lower: an na change, as on the first
        /// bar, counts on both sides), with what PyneSys measured on TradingView (PyneCore lib/ta.py): the change is
        /// compared with Pine's tolerance (probes m548, m549), a side whose sum is within 1e-10 of zero is zero (m566),
        /// and a lower side of zero gives 100, also when both are zero (m550).</summary>
        public static double ta_mfi(PineContext C, CallState cs, double series, double length)
        {
            var s = cs.Get<MfiState>();
            s.Src.Set(C.Bar, series);
            double ch = series - s.Src[1];
            double v = C.volume;
            s.Up.Set(C.Bar, double.IsNaN(series) ? double.NaN : v * (G.Le(ch, 0) ? 0 : series));
            s.Down.Set(C.Bar, double.IsNaN(series) ? double.NaN : v * (G.Ge(ch, 0) ? 0 : series));
            if (double.IsNaN(series))
                return double.NaN;
            int n = TaMath.Length(length, "mfi");
            if (s.Up.Count < n)
                return double.NaN;
            double up = 0, down = 0;
            for (int k = 0; k < n; k++)
            {
                up += s.Up[k];
                down += s.Down[k];
            }
            if (double.IsNaN(up) || double.IsNaN(down))
                return double.NaN;
            if (G.Eq(up, 0))
                up = 0;
            if (G.Eq(down, 0))
                return 100;
            return 100 - 100 / (1 + up / down);
        }

        private sealed class TsiState
        {
            public readonly Series<double> Src = new Series<double>();
            public readonly Smoother A1 = new Smoother(), A2 = new Smoother(), B1 = new Smoother(), B2 = new Smoother();
        }

        /// <summary>ta.tsi: double-smoothed momentum over double-smoothed absolute momentum, in [-1, 1] (reference:
        /// "A value in range [-1, 1]").</summary>
        public static double ta_tsi(PineContext C, CallState cs, double source, double short_length, double long_length)
        {
            var s = cs.Get<TsiState>();
            s.Src.Set(C.Bar, source);
            double pc = source - s.Src[1];
            int sl = TaMath.Length(short_length, "tsi", "short_length"), ll = TaMath.Length(long_length, "tsi", "long_length");
            double num = s.A2.Update(C.Bar, s.A1.Update(C.Bar, pc, ll, false), sl, false);
            double den = s.B2.Update(C.Bar, s.B1.Update(C.Bar, Math.Abs(pc), ll, false), sl, false);
            return num / den;
        }

        /// <summary>ta.rci as TradingView computes it (PyneCore lib/ta.py, matched bit for bit with TradingView on
        /// synthetic and real windows with ties): na until bar_index reaches `length`; the last `length` values, newest
        /// first, ranked 0-based by value descending, where a group of ties collects every value closer than 1e-10 to
        /// the group's smallest member (ascending sweep) and gets the average rank; then the correlation of the ranks
        /// with the bar offsets: moment variances (E[x^2] - mean^2), the covariance of the deviations, and (100 * cov) /
        /// (sd_x * sd_y); na when a variance is not above 0.</summary>
        public static double ta_rci(PineContext C, CallState cs, double source, double length)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            int n = TaMath.Length(length, "rci");
            if (n <= 0 || double.IsNaN(source) || C.Bar < n)
                return double.NaN;
            var values = new double[n];
            for (int k = 0; k < n; k++)
            {
                values[k] = h[k];
                if (double.IsNaN(values[k]))
                    return double.NaN;
            }
            var order = new int[n];
            for (int k = 0; k < n; k++)
                order[k] = k;
            Array.Sort(order, (a, b) => values[a].CompareTo(values[b]) is var c && c != 0 ? c : a.CompareTo(b));
            var ranks = new double[n];
            int pos = 0;
            for (int i = 0; i < n;)
            {
                double anchor = values[order[i]];
                int j = i;
                while (j < n && values[order[j]] - anchor < 1e-10)
                    j++;
                double rank = (n - 1) - (pos + pos + (j - i) - 1) / 2.0;
                for (int t = i; t < j; t++)
                    ranks[order[t]] = rank;
                pos += j - i;
                i = j;
            }
            double sumX = 0, sumY = 0, sumX2 = 0, sumY2 = 0;
            for (int i = 0; i < n; i++)
            {
                double x = i, y = ranks[i];
                sumX += x;
                sumY += y;
                sumX2 += x * x;
                sumY2 += y * y;
            }
            double meanX = sumX / n, meanY = sumY / n;
            double varX = sumX2 / n - meanX * meanX, varY = sumY2 / n - meanY * meanY;
            if (varX <= 0 || varY <= 0)
                return double.NaN;
            double cov = 0;
            for (int i = 0; i < n; i++)
                cov += (i - meanX) * (ranks[i] - meanY);
            cov /= n;
            return 100.0 * cov / (Math.Sqrt(varX) * Math.Sqrt(varY));
        }

        // --- bands --------------------------------------------------------------------------------------------------

        private sealed class BbState
        {
            public readonly Window W = new Window();
        }

        public static (double, double, double) ta_bb(PineContext C, CallState cs, double series, double length, double mult)
        {
            int n = TaMath.Length(length, "bb");
            var buf = cs.Get<BbState>().W.Last(C.Bar, series, n);
            if (buf is null)
                return (double.NaN, double.NaN, double.NaN);
            double basis = TaMath.CompSum(buf, n) / n;
            double dev = mult * Math.Sqrt(Math.Max(0, Variance(buf, n, true)));
            return (basis, basis + dev, basis - dev);
        }

        /// <summary>ta.bbw: the band span divided by the basis, in percent from v6 on. The reference of v6 defines it as
        /// `(((basis + dev) - (basis - dev)) / basis) * 100`, the reference of v5 as the same without `* 100` (both read
        /// 09.12.2026); PyneCore (TradingView-verified, v6) multiplies by 100 and answers na for a zero basis.</summary>
        public static double ta_bbw(PineContext C, CallState cs, double series, double length, double mult)
        {
            var (basis, upper, lower) = ta_bb(C, cs, series, length, mult);
            if (double.IsNaN(basis) || basis == 0)
                return double.NaN;
            double width = (upper - lower) / basis;
            return C.Version >= 6 ? width * 100 : width;
        }

        private sealed class KcState
        {
            public readonly Smoother Basis = new Smoother(), Range = new Smoother();
            public readonly Series<double> Close = new Series<double>();
        }

        public static (double, double, double) ta_kc(PineContext C, CallState cs, double series, double length, double mult, bool useTrueRange = true)
        {
            var s = cs.Get<KcState>();
            int n = TaMath.Length(length, "kc");
            double basis = s.Basis.Update(C.Bar, series, n, false);
            double range = useTrueRange ? TrueRange(C, true) : C.high - C.low;
            double r = s.Range.Update(C.Bar, range, n, false);
            return (basis, basis + r * mult, basis - r * mult);
        }

        public static double ta_kcw(PineContext C, CallState cs, double series, double length, double mult, bool useTrueRange = true)
        {
            var (basis, upper, lower) = ta_kc(C, cs, series, length, mult, useTrueRange);
            return (upper - lower) / basis;
        }

        // --- true range, atr, dmi, supertrend, sar -----------------------------------------------------------------

        /// <summary>The true range of the current bar; with handleNa the first bar's is high - low, else na.</summary>
        internal static double TrueRange(PineContext C, bool handleNa)
        {
            double prevClose = C.close_h(1);
            if (double.IsNaN(prevClose))
                return handleNa ? C.high - C.low : double.NaN;
            return Math.Max(C.high - C.low, Math.Max(Math.Abs(C.high - prevClose), Math.Abs(C.low - prevClose)));
        }

        public static double ta_tr(PineContext C, bool handle_na) => TrueRange(C, handle_na);

        /// <summary>ta.atr: rma of the true range, the first bar's being high - low (reference example:
        /// `na(high[1]) ? high - low : ...`).</summary>
        public static double ta_atr(PineContext C, CallState cs, double length) =>
            cs.Get<S1>().A.Update(C.Bar, TrueRange(C, true), TaMath.Length(length, "atr"), true);

        private sealed class DmiState
        {
            public readonly Smoother Tr = new Smoother(), Plus = new Smoother(), Minus = new Smoother(), Adx = new Smoother();
        }

        public static (double, double, double) ta_dmi(PineContext C, CallState cs, double diLength, double adxSmoothing)
        {
            var s = cs.Get<DmiState>();
            double up = C.high - C.high_h(1), down = C.low_h(1) - C.low;
            double plusDm = double.IsNaN(up) ? double.NaN : up > down && up > 0 ? up : 0;
            double minusDm = double.IsNaN(down) ? double.NaN : down > up && down > 0 ? down : 0;
            int n = TaMath.Length(diLength, "dmi", "diLength");
            double tr = s.Tr.Update(C.Bar, TrueRange(C, false), n, true);
            double plus = 100 * s.Plus.Update(C.Bar, plusDm, n, true) / tr;
            double minus = 100 * s.Minus.Update(C.Bar, minusDm, n, true) / tr;
            double sum = plus + minus;
            double adx = 100 * s.Adx.Update(C.Bar, Math.Abs(plus - minus) / (sum == 0 ? 1 : sum), TaMath.Length(adxSmoothing, "dmi", "adxSmoothing"), true);
            return (plus, minus, adx);
        }

        private sealed class SupertrendState
        {
            public readonly Smoother Atr = new Smoother();
            public int Bar = int.MinValue;
            public double Upper = double.NaN, Lower = double.NaN, St = double.NaN, AtrPrev = double.NaN;
            public double UpperC = double.NaN, LowerC = double.NaN, StC = double.NaN, AtrPrevC = double.NaN, AtrCur = double.NaN;
        }

        /// <summary>ta.supertrend, as the reference's Pine equivalent computes it; direction -1 is up, 1 down.</summary>
        public static (double, double) ta_supertrend(PineContext C, CallState cs, double factor, double atrPeriod)
        {
            var s = cs.Get<SupertrendState>();
            if (s.Bar != C.Bar)
            {
                s.UpperC = s.Upper;
                s.LowerC = s.Lower;
                s.StC = s.St;
                s.AtrPrevC = s.AtrCur;
                s.Bar = C.Bar;
            }
            double atr = s.Atr.Update(C.Bar, TrueRange(C, true), TaMath.Length(atrPeriod, "supertrend", "atrPeriod"), true);
            s.AtrCur = atr;
            double src = C.hl2;
            double upper = src + factor * atr, lower = src - factor * atr;
            double prevLower = P.nz(s.LowerC), prevUpper = P.nz(s.UpperC);
            double prevClose = C.close_h(1);
            lower = lower > prevLower || prevClose < prevLower ? lower : prevLower;
            upper = upper < prevUpper || prevClose > prevUpper ? upper : prevUpper;
            double direction;
            if (double.IsNaN(s.AtrPrevC))
                direction = 1;
            else if (s.StC == prevUpper)
                direction = C.close > upper ? -1 : 1;
            else
                direction = C.close < lower ? 1 : -1;
            double st = direction == -1 ? lower : upper;
            s.Upper = upper;
            s.Lower = lower;
            s.St = st;
            return (st, direction);
        }

        private sealed class SarState
        {
            public int Bar = int.MinValue;
            public double Result = double.NaN, MaxMin = double.NaN, Acc = double.NaN;
            public bool? IsBelow;
            public double ResultC = double.NaN, MaxMinC = double.NaN, AccC = double.NaN;
            public bool? IsBelowC;
        }

        /// <summary>ta.sar, as the reference's Pine equivalent computes it.</summary>
        public static double ta_sar(PineContext C, CallState cs, double start, double inc, double max)
        {
            var s = cs.Get<SarState>();
            if (s.Bar != C.Bar)
            {
                s.ResultC = s.Result;
                s.MaxMinC = s.MaxMin;
                s.AccC = s.Acc;
                s.IsBelowC = s.IsBelow;
                s.Bar = C.Bar;
            }
            double result = s.ResultC, maxMin = s.MaxMinC, acc = s.AccC;
            bool? isBelow = s.IsBelowC;
            bool first = false;
            double high = C.high, low = C.low;
            if (C.Bar == 1)
            {
                if (C.close > C.close_h(1))
                {
                    isBelow = true;
                    maxMin = high;
                    result = C.low_h(1);
                }
                else
                {
                    isBelow = false;
                    maxMin = low;
                    result = C.high_h(1);
                }
                first = true;
                acc = start;
            }
            result = result + acc * (maxMin - result);
            if (isBelow == true)
            {
                if (result > low)
                {
                    first = true;
                    isBelow = false;
                    result = Math.Max(high, maxMin);
                    maxMin = low;
                    acc = start;
                }
            }
            else if (result < high)
            {
                first = true;
                isBelow = true;
                result = Math.Min(low, maxMin);
                maxMin = high;
                acc = start;
            }
            if (!first)
            {
                if (isBelow == true)
                {
                    if (high > maxMin)
                    {
                        maxMin = high;
                        acc = Math.Min(acc + inc, max);
                    }
                }
                else if (low < maxMin)
                {
                    maxMin = low;
                    acc = Math.Min(acc + inc, max);
                }
            }
            if (isBelow == true)
            {
                result = Math.Min(result, C.low_h(1));
                if (C.Bar > 1)
                    result = Math.Min(result, C.low_h(2));
            }
            else
            {
                result = Math.Max(result, C.high_h(1));
                if (C.Bar > 1)
                    result = Math.Max(result, C.high_h(2));
            }
            s.Result = result;
            s.MaxMin = maxMin;
            s.Acc = acc;
            s.IsBelow = isBelow;
            return result;
        }

        // --- pivots ---------------------------------------------------------------------------------------------------

        /// <summary>
        /// ta.pivothigh / ta.pivotlow: the extreme of the window of the last left + right + 1 values when it lies
        /// exactly `right` bars back (PyneCore lib/ta.py pivothigh/pivotlow over _series_window_extreme, measured on
        /// TradingView, BINANCE:BTCUSDT 30m and 1D, 2026-12-03): na values hold no entry of the window, and of equal
        /// extremes the newest counts, so a bar before the pivot may equal it and a bar after it may not.
        /// </summary>
        private static double Pivot(Series<double> h, int left, int right, bool high)
        {
            int length = left + right + 1;
            if (left < 0 || right < 0 || h.Count < length || double.IsNaN(h[0]))
                return double.NaN;
            double best = double.NaN;
            int at = -1;
            for (int k = 0, entries = 0; k < h.Count && entries < length; k++)
            {
                double v = h[k];
                if (double.IsNaN(v))
                    continue;
                entries++;
                if (at < 0 || (high ? v > best : v < best))
                {
                    best = v;
                    at = k;
                }
            }
            return at == right ? best : double.NaN;
        }

        public static double ta_pivothigh(PineContext C, CallState cs, double source, double leftbars, double rightbars)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            return Pivot(h, TaMath.Count(leftbars, "pivothigh", "leftbars"), TaMath.Count(rightbars, "pivothigh", "rightbars"), true);
        }

        public static double ta_pivothigh(PineContext C, CallState cs, double leftbars, double rightbars) => ta_pivothigh(C, cs, C.high, leftbars, rightbars);

        public static double ta_pivotlow(PineContext C, CallState cs, double source, double leftbars, double rightbars)
        {
            var h = cs.Get<H1>().A;
            h.Set(C.Bar, source);
            return Pivot(h, TaMath.Count(leftbars, "pivotlow", "leftbars"), TaMath.Count(rightbars, "pivotlow", "rightbars"), false);
        }

        public static double ta_pivotlow(PineContext C, CallState cs, double leftbars, double rightbars) => ta_pivotlow(C, cs, C.low, leftbars, rightbars);

        // --- volume-weighted average price ------------------------------------------------------------------------

        private sealed class VwapState
        {
            public int Bar = int.MinValue;
            public double Pv, V, Pv2, PvC, VC, Pv2C;
            public bool Started, StartedC;
        }

        public static double ta_vwap(PineContext C, CallState cs, double source) => ta_vwap(C, cs, source, C.session_isfirstbar);

        public static double ta_vwap(PineContext C, CallState cs, double source, bool anchor) => Vwap(C, cs, source, anchor).Vwap;

        public static (double, double, double) ta_vwap(PineContext C, CallState cs, double source, bool anchor, double stdev_mult)
        {
            var (vwap, sd) = Vwap(C, cs, source, anchor);
            return (vwap, vwap + sd * stdev_mult, vwap - sd * stdev_mult);
        }

        private static (double Vwap, double Sd) Vwap(PineContext C, CallState cs, double source, bool anchor)
        {
            var s = cs.Get<VwapState>();
            if (s.Bar != C.Bar)
            {
                s.PvC = s.Pv;
                s.VC = s.V;
                s.Pv2C = s.Pv2;
                s.StartedC = s.Started;
                s.Bar = C.Bar;
            }
            double v = C.volume;
            if (anchor)
            {
                s.Started = true;
                s.Pv = source * v;
                s.V = v;
                s.Pv2 = source * source * v;
            }
            else if (s.StartedC)
            {
                s.Started = true;
                s.Pv = s.PvC + source * v;
                s.V = s.VC + v;
                s.Pv2 = s.Pv2C + source * source * v;
            }
            else
                return (double.NaN, double.NaN);
            double vwap = s.Pv / s.V;
            double variance = s.Pv2 / s.V - vwap * vwap;
            return (vwap, Math.Sqrt(Math.Max(0, variance)));
        }

        // ---- ta.pivot_point_levels ----
        // Reference (Pine v6, ta.pivot_point_levels): 11 levels [P, R1, S1, R2, S2, R3, S3, R4, S4, R5, S5], na where
        // the type has none; `anchor` true resets the calculation (a new period starts on that bar); with `developing`
        // false the levels are those computed at the last anchor (from the period before it) and stay until the next
        // one; with `developing` true they are recomputed every bar from the period since the last anchor (or bar
        // zero) up to the current bar; Woodie with `developing` true is a runtime error. Formulas: TradingView Help
        // Center, "Pivot Points Standard", section Calculation ("prev" = the period before the anchor, "currOpen" =
        // the open of the anchor bar). pineforge's probe validation/ta-pivot-point-levels-break-01 states that with
        // anchor true on every bar each bar's levels come from the previous bar, as here. Not measured yet against
        // TradingView: the levels before the first anchor (na here) and a period of one bar whose values are na.

        private struct PivotPeriod
        {
            public double Open, High, Low, Close;
            public bool Has;

            public void Add(double open, double high, double low, double close)
            {
                if (!Has)
                {
                    Open = open;
                    High = high;
                    Low = low;
                    Has = true;
                }
                else
                {
                    if (high > High || double.IsNaN(High))
                        High = high;
                    if (low < Low || double.IsNaN(Low))
                        Low = low;
                }
                Close = close;
            }
        }

        private sealed class PivotState
        {
            public int Bar = int.MinValue;
            public PivotPeriod Period, PeriodC;
            public double[]? Levels, LevelsC;
        }

        public static PineArray<double> ta_pivot_point_levels(PineContext C, CallState cs, string type, bool anchor, bool developing = false)
        {
            if (developing && type == "Woodie")
                throw new PineRuntimeException("ta.pivot_point_levels(): the \"Woodie\" type cannot be developing.");
            var s = cs.Get<PivotState>();
            if (s.Bar != C.Bar)
            {
                s.PeriodC = s.Period;
                s.LevelsC = s.Levels;
                s.Bar = C.Bar;
            }
            s.Period = s.PeriodC;
            s.Levels = s.LevelsC;
            double open = C.open, high = C.high, low = C.low, close = C.close;
            if (anchor)
            {
                s.Levels = s.Period.Has ? PivotLevels(type, s.Period, open) : NaLevels();
                s.Period = default;
            }
            s.Period.Add(open, high, low, close);
            double[] levels = developing ? PivotLevels(type, s.Period, double.NaN) : s.Levels ?? NaLevels();
            return new PineArray<double>(levels);
        }

        private static double[] NaLevels()
        {
            var levels = new double[11];
            Array.Fill(levels, double.NaN);
            return levels;
        }

        /// <summary>[P, R1, S1, R2, S2, R3, S3, R4, S4, R5, S5] of a finished period.</summary>
        private static double[] PivotLevels(string type, PivotPeriod prev, double currOpen)
        {
            double h = prev.High, l = prev.Low, c = prev.Close, o = prev.Open;
            var r = NaLevels();
            void Set(double p, double r1, double s1, double r2 = double.NaN, double s2 = double.NaN, double r3 = double.NaN,
                double s3 = double.NaN, double r4 = double.NaN, double s4 = double.NaN, double r5 = double.NaN, double s5 = double.NaN)
            {
                r[0] = p; r[1] = r1; r[2] = s1; r[3] = r2; r[4] = s2; r[5] = r3; r[6] = s3; r[7] = r4; r[8] = s4; r[9] = r5; r[10] = s5;
            }
            switch (type)
            {
                case "Traditional":
                {
                    double p = (h + l + c) / 3;
                    Set(p, p * 2 - l, p * 2 - h, p + (h - l), p - (h - l), p * 2 + (h - 2 * l), p * 2 - (2 * h - l),
                        p * 3 + (h - 3 * l), p * 3 - (3 * h - l), p * 4 + (h - 4 * l), p * 4 - (4 * h - l));
                    break;
                }
                case "Fibonacci":
                {
                    double p = (h + l + c) / 3;
                    Set(p, p + 0.382 * (h - l), p - 0.382 * (h - l), p + 0.618 * (h - l), p - 0.618 * (h - l), p + (h - l), p - (h - l));
                    break;
                }
                case "Woodie":
                {
                    double p = (h + l + 2 * currOpen) / 4;
                    double r3 = h + 2 * (p - l), s3 = l - 2 * (h - p);
                    Set(p, 2 * p - l, 2 * p - h, p + (h - l), p - (h - l), r3, s3, r3 + (h - l), s3 - (h - l));
                    break;
                }
                case "Classic":
                {
                    double p = (h + l + c) / 3;
                    Set(p, 2 * p - l, 2 * p - h, p + (h - l), p - (h - l), p + 2 * (h - l), p - 2 * (h - l), p + 3 * (h - l), p - 3 * (h - l));
                    break;
                }
                case "DM":
                {
                    double x = o == c ? h + l + 2 * c : c > o ? 2 * h + l + c : 2 * l + h + c;
                    Set(x / 4, x / 2 - l, x / 2 - h);
                    break;
                }
                case "Camarilla":
                {
                    double p = (h + l + c) / 3;
                    double r5 = h / l * c;
                    Set(p, c + 1.1 * (h - l) / 12, c - 1.1 * (h - l) / 12, c + 1.1 * (h - l) / 6, c - 1.1 * (h - l) / 6,
                        c + 1.1 * (h - l) / 4, c - 1.1 * (h - l) / 4, c + 1.1 * (h - l) / 2, c - 1.1 * (h - l) / 2, r5, c - (r5 - c));
                    break;
                }
                default:
                    throw new PineRuntimeException($"ta.pivot_point_levels(): unknown type \"{type}\".");
            }
            return r;
        }
    }
}
