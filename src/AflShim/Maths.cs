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

namespace QuantroLean.AflShim
{
   /// <summary>The array operators and indicators. An element without a value (Null) is NaN; a window that holds one gives
   /// NaN, as does a window that starts before the first bar.</summary>
   internal static class Maths
   {
      public static double[] Fill(int n, double value)
      {
         var r = new double[n];
         if (value != 0) Array.Fill(r, value);
         return r;
      }

      public static string Text(double v) => double.IsNaN(v) ? "{EMPTY}" : v.ToString("0.######", CultureInfo.InvariantCulture);

      public static string Text(Interp x, V v) =>
         v.IsText ? (string)v.O : v.IsArray ? Text(v.A.Length > 0 ? v.A[v.A.Length - 1] : double.NaN) : v.IsNumber ? Text(v.N) : v.O.ToString();

      private static double One(string op, double a, double b)
      {
         if (op == "&&") return a == 0 || b == 0 ? 0 : double.IsNaN(a) || double.IsNaN(b) ? double.NaN : 1;
         if (op == "||") return a != 0 && !double.IsNaN(a) || b != 0 && !double.IsNaN(b) ? 1 : double.IsNaN(a) || double.IsNaN(b) ? double.NaN : 0;
         if (double.IsNaN(a) || double.IsNaN(b)) return double.NaN;
         switch (op)
         {
            case "+": return a + b;
            case "-": return a - b;
            case "*": return a * b;
            case "/": return Finite(a / b);
            case "%": return Finite(a % b);
            case "^": return Finite(Math.Pow(a, b));
            case "<": return a < b ? 1 : 0;
            case ">": return a > b ? 1 : 0;
            case "<=": return a <= b ? 1 : 0;
            case ">=": return a >= b ? 1 : 0;
            case "==": return a == b ? 1 : 0;
            case "!=": return a != b ? 1 : 0;
            case "&": return (long)a & (long)b;
            case "|": return (long)a | (long)b;
         }
         throw new ArgumentException(op);
      }

      private static double Finite(double v) => double.IsInfinity(v) ? double.NaN : v;

      public static V Binary(Interp x, string op, V a, V b, int line)
      {
         if (a.O != null || b.O != null)
         {
            if (op == "+" && (a.IsText || b.IsText)) return Text(x, a) + Text(x, b);
            if (a.IsText && b.IsText)
            {
               var c = string.CompareOrdinal((string)a.O, (string)b.O);
               switch (op)
               {
                  case "==": return c == 0;
                  case "!=": return c != 0;
                  case "<": return c < 0;
                  case ">": return c > 0;
                  case "<=": return c <= 0;
                  case ">=": return c >= 0;
               }
            }
            throw new AflException("runtime", $"line {line}: '{op}' between {a.Kind} and {b.Kind}");
         }
         if (a.A == null && b.A == null) return One(op, a.N, b.N);
         var n = a.A?.Length ?? b.A.Length;
         var r = new double[n];
         double[] p = a.A, q = b.A;
         double u = a.N, w = b.N;
         // the frequent ones without a switch per element; NaN passes through by itself in the arithmetic ones
         switch (op)
         {
            case "+": for (var i = 0; i < n; i++) r[i] = (p == null ? u : p[i]) + (q == null ? w : q[i]); return r;
            case "-": for (var i = 0; i < n; i++) r[i] = (p == null ? u : p[i]) - (q == null ? w : q[i]); return r;
            case "*": for (var i = 0; i < n; i++) r[i] = (p == null ? u : p[i]) * (q == null ? w : q[i]); return r;
            case "/": for (var i = 0; i < n; i++) r[i] = Finite((p == null ? u : p[i]) / (q == null ? w : q[i])); return r;
            default: for (var i = 0; i < n; i++) r[i] = One(op, p == null ? u : p[i], q == null ? w : q[i]); return r;
         }
      }

      public static double[] Map(double[] a, Func<double, double> f)
      {
         var r = new double[a.Length];
         for (var i = 0; i < r.Length; i++) r[i] = double.IsNaN(a[i]) ? double.NaN : Finite(f(a[i]));
         return r;
      }

      public static bool On(double v) => v != 0 && !double.IsNaN(v);

      // ---- windows; `periods` is a number or one number per bar --------------------------------------------------------

      /// <summary>The window length on bar i, or 0 where there is none.</summary>
      private static int Window(V periods, int i)
      {
         var p = periods.IsArray ? periods.A[i] : periods.N;
         return double.IsNaN(p) || p < 1 ? 0 : (int)Math.Min(p, int.MaxValue);
      }

      /// <summary>f(from, to) over the window that ends on each bar.</summary>
      internal static double[] Rolling(double[] a, V periods, Func<int, int, double> f)
      {
         var r = new double[a.Length];
         for (var i = 0; i < r.Length; i++)
         {
            var n = Window(periods, i);
            r[i] = n == 0 || n > i + 1 ? double.NaN : Finite(f(i - n + 1, i));
         }
         return r;
      }

      public static double[] Sum(double[] a, V periods)
      {
         if (periods.IsArray)
            return Rolling(a, periods, (from, to) => { double s = 0; for (var k = from; k <= to; k++) s += a[k]; return s; });
         var n = Window(periods, 0);
         var r = new double[a.Length];
         double sum = 0;
         var empty = 0;
         for (var i = 0; i < r.Length; i++)
         {
            if (double.IsNaN(a[i])) empty++; else sum += a[i];
            if (n > 0 && i >= n) { if (double.IsNaN(a[i - n])) empty--; else sum -= a[i - n]; }
            // the running sum is built anew now and then: no rounding error over many bars
            if (n > 0 && i % 512 == 511 && i >= n)
            {
               sum = 0;
               for (var k = i - n + 1; k <= i; k++) if (!double.IsNaN(a[k])) sum += a[k];
            }
            r[i] = n == 0 || i < n - 1 || empty > 0 ? double.NaN : sum;
         }
         return r;
      }

      public static double[] Ma(double[] a, V periods)
      {
         var r = Sum(a, periods);
         for (var i = 0; i < r.Length; i++) r[i] /= Math.Max(1, Window(periods, i));
         return r;
      }

      /// <summary>The highest (sign 1) or lowest (sign -1) value of the window and the bars since then. Empty elements do
      /// not count.</summary>
      public static (double[] Value, double[] Bars) Extreme(double[] a, V periods, int sign)
      {
         var value = new double[a.Length];
         var bars = new double[a.Length];
         for (var i = 0; i < a.Length; i++)
         {
            var n = Window(periods, i);
            var at = -1;
            for (var k = i; n > 0 && n <= i + 1 && k > i - n; k--)
               if (!double.IsNaN(a[k]) && (at < 0 || a[k] * sign > a[at] * sign)) at = k;
            value[i] = at < 0 ? double.NaN : a[at];
            bars[i] = at < 0 ? double.NaN : i - at;
         }
         return (value, bars);
      }

      /// <summary>r[i] = r[i-1] + factor * (a[i] - r[i-1]), from the mean of the first `periods` values [EMA-START] or from
      /// the first value.</summary>
      public static double[] Smooth(double[] a, double factor, int periods, bool fromMean)
      {
         var r = Fill(a.Length, double.NaN);
         int seen = 0;
         double sum = 0, last = double.NaN;
         for (var i = 0; i < r.Length; i++)
         {
            if (double.IsNaN(a[i])) { if (seen > 0) r[i] = last; continue; }
            if (double.IsNaN(last))
            {
               sum += a[i];
               if (++seen >= (fromMean ? periods : 1)) r[i] = last = sum / seen;
               else last = double.NaN;
            }
            else
               r[i] = last += factor * (a[i] - last);
         }
         return r;
      }

      private static int Whole(Interp x, V v, string function)
      {
         if (!v.IsNumber) throw new AflException("unsupported", $"line {x.Line}: {function}() with a period per bar");
         if (double.IsNaN(v.N) || v.N < 1) throw new AflException("runtime", $"line {x.Line}: {function}() with period {Text(v.N)}");
         return (int)v.N;
      }

      public static double[] Ema(Interp x, double[] a, V periods)
      {
         if (periods.IsArray)
            return Ama(a, Map(periods.A, p => 2 / (p + 1)));
         var n = Whole(x, periods, "EMA");
         return Smooth(a, 2.0 / (n + 1), n, true);
      }

      public static double[] Wilders(Interp x, double[] a, V periods)
      {
         if (periods.IsArray) return Ama(a, Map(periods.A, p => 1 / p));
         var n = Whole(x, periods, "Wilders");
         return Smooth(a, 1.0 / n, n, true);
      }

      public static double[] Dema(Interp x, double[] a, V periods)
      {
         var n = Whole(x, periods, "DEMA");
         var one = Smooth(a, 2.0 / (n + 1), n, false);
         var two = Smooth(one, 2.0 / (n + 1), n, false);
         var r = new double[a.Length];
         for (var i = 0; i < r.Length; i++) r[i] = 2 * one[i] - two[i];
         return r;
      }

      public static double[] Tema(Interp x, double[] a, V periods)
      {
         var n = Whole(x, periods, "TEMA");
         var one = Smooth(a, 2.0 / (n + 1), n, false);
         var two = Smooth(one, 2.0 / (n + 1), n, false);
         var three = Smooth(two, 2.0 / (n + 1), n, false);
         var r = new double[a.Length];
         for (var i = 0; i < r.Length; i++) r[i] = 3 * one[i] - 3 * two[i] + three[i];
         return r;
      }

      public static double[] Wma(double[] a, V periods) => Rolling(a, periods, (from, to) =>
      {
         double s = 0, w = 0;
         for (var k = from; k <= to; k++) { s += a[k] * (k - from + 1); w += k - from + 1; }
         return s / w;
      });

      public static double[] Ama(double[] a, double[] factor)
      {
         var r = Fill(a.Length, double.NaN);
         var last = double.NaN;
         for (var i = 0; i < r.Length; i++)
         {
            if (!double.IsNaN(a[i]))
               last = double.IsNaN(last) ? a[i] : double.IsNaN(factor[i]) ? last : factor[i] * a[i] + (1 - factor[i]) * last;
            r[i] = last;
         }
         return r;
      }

      public static double[] Ama2(double[] a, double[] factor, double[] keep)
      {
         var r = Fill(a.Length, double.NaN);
         var last = double.NaN;
         for (var i = 0; i < r.Length; i++)
         {
            if (!double.IsNaN(a[i]) && !double.IsNaN(factor[i]) && !double.IsNaN(keep[i]))
               last = double.IsNaN(last) ? a[i] : factor[i] * a[i] + keep[i] * last;
            r[i] = last;
         }
         return r;
      }

      public static double[] StDev(double[] a, V periods, bool population) => Rolling(a, periods, (from, to) =>
      {
         double n = to - from + 1, mean = 0, s = 0;
         for (var k = from; k <= to; k++) mean += a[k] / n;
         for (var k = from; k <= to; k++) s += (a[k] - mean) * (a[k] - mean);
         return Math.Sqrt(s / (population ? n : n - 1));
      });

      /// <summary>The line of least squares over the window: its slope and its value on the window's bar `at` (0 = first).</summary>
      public static double[] LinReg(double[] a, V periods, bool slope, Func<int, double> at) => Rolling(a, periods, (from, to) =>
      {
         double n = to - from + 1, sx = 0, sy = 0, sxx = 0, sxy = 0;
         for (var k = from; k <= to; k++)
         {
            double u = k - from;
            sx += u; sy += a[k]; sxx += u * u; sxy += u * a[k];
         }
         var d = n * sxx - sx * sx;
         var b = d == 0 ? 0 : (n * sxy - sx * sy) / d;
         return slope ? b : (sy - b * sx) / n + b * at(to - from + 1);
      });

      /// <summary>The value below which `rank` percent of the window lie, between two values in proportion.</summary>
      public static double[] Percentile(double[] a, V periods, V rank)
      {
         var r = Fill(a.Length, double.NaN);
         for (var i = 0; i < r.Length; i++)
         {
            var n = Window(periods, i);
            if (n == 0 || n > i + 1) continue;
            var w = new double[n];
            Array.Copy(a, i - n + 1, w, 0, n);
            if (Array.Exists(w, double.IsNaN)) continue;
            Array.Sort(w);
            var at = Math.Clamp((rank.IsArray ? rank.A[i] : rank.N) / 100, 0, 1) * (n - 1);
            var low = (int)Math.Floor(at);
            r[i] = low + 1 < n ? w[low] + (at - low) * (w[low + 1] - w[low]) : w[low];
         }
         return r;
      }

      public static double[] PercentRank(double[] a, V periods)
      {
         var r = Fill(a.Length, double.NaN);
         for (var i = 0; i < r.Length; i++)
         {
            var n = Window(periods, i);
            if (n == 0 || n > i || double.IsNaN(a[i])) continue;
            var below = 0;
            for (var k = 1; k <= n; k++) if (a[i] > a[i - k]) below++;
            r[i] = 100.0 * below / n;
         }
         return r;
      }

      // ---- shifts and signals ------------------------------------------------------------------------------------------

      public static double[] Ref(Interp x, double[] a, V shift)
      {
         var r = Fill(a.Length, double.NaN);
         for (var i = 0; i < r.Length; i++)
         {
            var s = shift.IsArray ? shift.A[i] : shift.N;
            if (double.IsNaN(s)) continue;
            var k = i + (long)s;
            if (k >= 0 && k < a.Length) r[i] = a[k];
         }
         if (shift.IsNumber && shift.N >= 1) x.World.Note("[FORWARD-REF] the formula reads later bars (Ref with a positive shift)");
         return r;
      }

      public static double[] Cross(double[] a, double[] b)
      {
         var r = new double[a.Length];
         for (var i = 1; i < r.Length; i++) r[i] = a[i] > b[i] && a[i - 1] <= b[i - 1] ? 1 : 0;
         return r;
      }

      public static double[] ExRem(double[] a, double[] b)
      {
         var r = new double[a.Length];
         var open = true;
         for (var i = 0; i < r.Length; i++)
         {
            if (open && On(a[i])) { r[i] = 1; open = false; }
            // a bar with both: the signal passes and its counterpart opens the way for the next one
            if (On(b[i])) open = true;
         }
         return r;
      }

      public static double[] ExRemSpan(double[] a, int bars)
      {
         var r = new double[a.Length];
         for (int i = 0, free = 0; i < r.Length; i++)
            if (i >= free && On(a[i])) { r[i] = a[i]; free = i + bars; }
         return r;
      }

      public static double[] Flip(double[] a, double[] b)
      {
         var r = new double[a.Length];
         var on = false;
         for (var i = 0; i < r.Length; i++)
         {
            if (On(a[i])) on = true;
            else if (On(b[i])) on = false;
            r[i] = on ? 1 : 0;
         }
         return r;
      }

      public static double[] ValueWhen(Interp x, double[] test, double[] a, V nth)
      {
         var hits = new List<int>();
         for (var i = 0; i < a.Length; i++) if (On(test[i])) hits.Add(i);
         var r = Fill(a.Length, double.NaN);
         for (int i = 0, seen = 0; i < r.Length; i++)
         {
            if (On(test[i])) seen++;
            var n = nth.IsArray ? nth.A[i] : nth.N;
            if (double.IsNaN(n)) continue;
            var k = seen - (int)n;
            if (k >= 0 && k < hits.Count) r[i] = a[hits[k]];
         }
         if (nth.IsNumber && nth.N < 1) x.World.Note("[FORWARD-REF] the formula reads later bars (ValueWhen with n below 1)");
         return r;
      }

      public static double[] BarsSince(double[] a)
      {
         var r = Fill(a.Length, double.NaN);
         for (int i = 0, last = -1; i < r.Length; i++)
         {
            if (On(a[i])) last = i;
            if (last >= 0) r[i] = i - last;
         }
         return r;
      }

      /// <summary>The highest (sign 1) or lowest (-1) value since the n-th last time the test was true.</summary>
      public static double[] Since(double[] test, double[] a, int nth, int sign)
      {
         var hits = new List<int>();
         var r = Fill(a.Length, double.NaN);
         for (var i = 0; i < r.Length; i++)
         {
            if (On(test[i])) hits.Add(i);
            if (hits.Count < nth) continue;
            var best = double.NaN;
            for (var k = hits[hits.Count - nth]; k <= i; k++)
               if (double.IsNaN(best) || a[k] * sign > best * sign) best = a[k];
            r[i] = best;
         }
         return r;
      }

      public static double[] Running(double[] a, int sign)
      {
         var r = Fill(a.Length, double.NaN);
         var best = double.NaN;
         for (var i = 0; i < r.Length; i++)
         {
            if (!double.IsNaN(a[i]) && (double.IsNaN(best) || a[i] * sign > best * sign)) best = a[i];
            r[i] = best;
         }
         return r;
      }

      public static double[] Cum(double[] a)
      {
         var r = new double[a.Length];
         double s = 0;
         for (var i = 0; i < r.Length; i++)
         {
            if (!double.IsNaN(a[i])) s += a[i];
            r[i] = s;
         }
         return r;
      }

      // ---- indicators --------------------------------------------------------------------------------------------------

      public static double[] TrueRange(AflBars p)
      {
         var r = new double[p.Count];
         for (var i = 0; i < r.Length; i++)
            r[i] = i == 0 ? p.H[0] - p.L[0] : Math.Max(p.H[i], p.C[i - 1]) - Math.Min(p.L[i], p.C[i - 1]);
         return r;
      }

      public static double[] Rsi(Interp x, double[] a, V periods)
      {
         var n = Whole(x, periods, "RSI");
         var up = Fill(a.Length, double.NaN);
         var down = Fill(a.Length, double.NaN);
         for (var i = 1; i < a.Length; i++)
         {
            var d = a[i] - a[i - 1];
            if (double.IsNaN(d)) continue;
            up[i] = Math.Max(d, 0);
            down[i] = Math.Max(-d, 0);
         }
         up = Smooth(up, 1.0 / n, n, true);
         down = Smooth(down, 1.0 / n, n, true);
         var r = new double[a.Length];
         for (var i = 0; i < r.Length; i++)
            r[i] = double.IsNaN(up[i]) ? double.NaN : up[i] + down[i] == 0 ? 50 : 100 * up[i] / (up[i] + down[i]);
         return r;
      }

      /// <summary>Wilder's directional movement: +DI, -DI and their average difference.</summary>
      public static (double[] Plus, double[] Minus, double[] Adx) Directional(Interp x, AflBars p, V periods)
      {
         var n = Whole(x, periods, "ADX");
         var plus = Fill(p.Count, double.NaN);
         var minus = Fill(p.Count, double.NaN);
         var range = TrueRange(p);
         if (p.Count > 0) range[0] = double.NaN;
         for (var i = 1; i < p.Count; i++)
         {
            if (double.IsNaN(p.H[i - 1]) || double.IsNaN(p.H[i])) continue;
            double up = p.H[i] - p.H[i - 1], down = p.L[i - 1] - p.L[i];
            plus[i] = up > down && up > 0 ? up : 0;
            minus[i] = down > up && down > 0 ? down : 0;
         }
         plus = Smooth(plus, 1.0 / n, n, true);
         minus = Smooth(minus, 1.0 / n, n, true);
         range = Smooth(range, 1.0 / n, n, true);
         var dx = new double[p.Count];
         for (var i = 0; i < p.Count; i++)
         {
            plus[i] = range[i] == 0 ? 0 : 100 * plus[i] / range[i];
            minus[i] = range[i] == 0 ? 0 : 100 * minus[i] / range[i];
            var both = plus[i] + minus[i];
            dx[i] = both == 0 ? 0 : 100 * Math.Abs(plus[i] - minus[i]) / both;
         }
         return (plus, minus, Smooth(dx, 1.0 / n, n, true));
      }

      public static double[] StochK(AflBars p, V periods, V slowing)
      {
         var high = Extreme(p.H, periods, 1).Value;
         var low = Extreme(p.L, periods, -1).Value;
         var r = new double[p.Count];
         for (var i = 0; i < r.Length; i++) r[i] = high[i] == low[i] ? 50 : 100 * (p.C[i] - low[i]) / (high[i] - low[i]);
         return Ma(r, slowing);
      }

      /// <summary>The corners of a zigzag of `change` percent through all bars there are: the first bar with a value, the turning
      /// points confirmed so far, the extreme since the last of them and the last bar.</summary>
      public static List<int> Turns(double[] a, double change)
      {
         var r = new List<int>();
         int dir = 0, high = -1, low = -1;
         for (var i = 0; i < a.Length; i++)
         {
            if (double.IsNaN(a[i])) continue;
            if (r.Count == 0) r.Add(i);
            if (high < 0 || a[i] > a[high]) high = i;
            if (low < 0 || a[i] < a[low]) low = i;
            if (dir >= 0 && a[i] <= a[high] * (1 - change / 100)) { Corner(r, high); dir = -1; low = i; }
            else if (dir <= 0 && a[i] >= a[low] * (1 + change / 100)) { Corner(r, low); dir = 1; high = i; }
         }
         if (r.Count == 0) return r;
         if (dir != 0) Corner(r, dir > 0 ? high : low);
         for (var i = a.Length - 1; i >= 0; i--)
            if (!double.IsNaN(a[i])) { Corner(r, i); break; }
         return r;
      }

      private static void Corner(List<int> list, int at)
      {
         if (at > list[list.Count - 1]) list.Add(at);
      }

      /// <summary>[ZIG-CONFIRMED] The turning points of a zigzag of `change` percent, each known only on the bar that
      /// confirms it: per bar the bar index of the n-th last peak (sign 1) or trough (-1), or -1.</summary>
      public static int[] Pivot(double[] a, double change, int nth, int sign)
      {
         var found = new List<int>();
         var r = new int[a.Length];
         int dir = 0, high = -1, low = -1;
         for (var i = 0; i < a.Length; i++)
         {
            if (!double.IsNaN(a[i]))
            {
               if (high < 0 || a[i] > a[high]) high = i;
               if (low < 0 || a[i] < a[low]) low = i;
               if (dir >= 0 && a[i] <= a[high] * (1 - change / 100))
               {
                  if (sign > 0) found.Add(high);
                  dir = -1;
                  low = i;
               }
               else if (dir <= 0 && a[i] >= a[low] * (1 + change / 100))
               {
                  if (sign < 0) found.Add(low);
                  dir = 1;
                  high = i;
               }
            }
            r[i] = found.Count >= nth && nth > 0 ? found[found.Count - nth] : -1;
         }
         return r;
      }
   }
}
