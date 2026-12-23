/* MIT License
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

namespace QuantroLean.SierraShim
{
   /// <summary>The study calculations the platform offers, after the formulas of its documentation. Each computes one index from
   /// the elements before it, so the last bar can be computed again with every new price.</summary>
   internal static class Formulas
   {
      private const int Exponential = 0, Regression = 1, Simple = 2, Weighted = 3, Wilders = 4, SkipZeros = 5, Smoothed = 6;

      public static double Get(Seg s, int i)
      {
         if (s == null || s.Length == 0) return 0;
         i = Math.Clamp(i, 0, s.Length - 1);
         return i < s.V.Length ? s.Double(i) : 0;
      }

      public static void Set(Seg s, int i, double v)
      {
         if (s == null || i < 0 || i >= s.Length) return;
         if (i >= s.V.Length) s.Reserve();
         s.Double(i, v);
      }

      public static void Average(Seg x, Seg to, int type, int t, int n)
      {
         if (n < 1 || t < 0) return;
         var v = Get(x, t);
         switch (type)
         {
            case Exponential:
            {
               if (t == 0) { Set(to, 0, v); return; }
               var c = 2.0 / (Math.Min(n, t + 1) + 1);
               var before = Get(to, t - 1);
               Set(to, t, c * v + (1 - c) * (before == 0 ? Get(x, t - 1) : before));
               return;
            }
            case Wilders:
            {
               var before = t == 0 ? 0 : Get(to, t - 1);
               Set(to, t, t == 0 ? v : before == 0 ? NonZero(x, t, n) : before + (v - before) / n);
               return;
            }
            case SkipZeros: Set(to, t, NonZero(x, t, n)); return;
         }
         if (t < n - 1) return;
         switch (type)
         {
            case Simple: Set(to, t, Sum(x, t, n) / n); return;
            case Smoothed: Set(to, t, t == n - 1 ? Sum(x, t, n) / n : (Get(to, t - 1) * (n - 1) + v) / n); return;
            case Weighted:
            {
               double sum = 0;
               for (var i = 0; i < n; i++) sum += (n - i) * Get(x, t - i);
               Set(to, t, sum / (n * (n + 1.0) / 2));
               return;
            }
            case Regression:
            {
               if (n == 1) { Set(to, t, v); return; }
               double sy = 0, sxy = 0;
               for (var i = 0; i < n; i++)
               {
                  var y = Get(x, t - n + 1 + i);
                  sy += y;
                  sxy += i * y;
               }
               double sx = n * (n - 1.0) / 2, sxx = (n - 1.0) * n * (2.0 * n - 1) / 6;
               var slope = (n * sxy - sx * sy) / (n * sxx - sx * sx);
               Set(to, t, (sy - slope * sx) / n + slope * (n - 1));
               return;
            }
            default: throw new SierraException("runtime", "moving average type " + type);
         }
      }

      private static double NonZero(Seg x, int t, int n)
      {
         double sum = 0;
         var count = 0;
         for (var i = Math.Max(0, t - n + 1); i <= t; i++)
         {
            var v = Get(x, i);
            if (v == 0) continue;
            sum += v;
            count++;
         }
         return count == 0 ? 0 : sum / count;
      }

      public static double Sum(Seg x, int t, int n)
      {
         double sum = 0;
         for (var i = Math.Max(0, t - n + 1); i <= t; i++) sum += Get(x, i);
         return sum;
      }

      public static double Extreme(Seg x, int t, int n, bool highest)
      {
         var v = Get(x, t);
         for (var i = Math.Max(0, t - n + 1); i < t; i++) v = highest ? Math.Max(v, Get(x, i)) : Math.Min(v, Get(x, i));
         return v;
      }

      public static void Deviation(Seg x, Seg to, int t, int n)
      {
         if (n < 1 || t < n - 1) return;
         var mean = Sum(x, t, n) / n;
         double sum = 0;
         for (var i = 0; i < n; i++) { var d = Get(x, t - i) - mean; sum += d * d; }
         Set(to, t, Math.Sqrt(sum / n));
      }

      /// <summary>-1 a crosses b from below, 1 from above, 0 no crossing at this index.</summary>
      public static int Cross(Seg a, Seg b, int t)
      {
         if (t < 1) return 0;
         var now = Math.Sign(Get(a, t) - Get(b, t));
         if (now == 0) return 0;
         for (var i = t - 1; i >= 0; i--)
         {
            var was = Math.Sign(Get(a, i) - Get(b, i));
            if (was == 0) continue;                                  // they touched: the side before that counts
            return was == now ? 0 : now > 0 ? -1 : 1;
         }
         return 0;
      }

      public static void Strength(Seg x, Seg to, Seg[] more, int t, int type, int n)
      {
         var change = t == 0 ? 0 : Get(x, t) - Get(x, t - 1);
         Set(more[0], t, Math.Max(change, 0));
         Set(more[1], t, Math.Max(-change, 0));
         if (t < 1) return;
         Average(more[0], more[2], type, t, n);
         Average(more[1], more[3], type, t, n);
         if (t < n) return;
         double up = Get(more[2], t), down = Get(more[3], t);
         Set(to, t, up == 0 ? 0 : down == 0 ? 100 : 100 - 100 / (1 + up / down));
      }

      public static void Directional(Seg high, Seg low, Seg close, Seg to, Seg[] more, int t, int n, int smoothing)
      {
         if (t < 1) return;
         double h = Get(high, t), l = Get(low, t), up = h - Get(high, t - 1), down = Get(low, t - 1) - l, last = Get(close, t - 1);
         void Wilder(Seg s, double v)
         {
            var before = Get(s, t - 1);
            Set(s, t, t <= n ? before + v : before - before / n + v);
         }
         Wilder(more[1], up > down && up > 0 ? up : 0);
         Wilder(more[2], down > up && down > 0 ? down : 0);
         Wilder(more[3], Math.Max(h, last) - Math.Min(l, last));
         if (t < n) return;
         var range = Get(more[3], t);
         double plus = range == 0 ? 100 : 100 * Get(more[1], t) / range, minus = range == 0 ? 100 : 100 * Get(more[2], t) / range;
         Set(more[0], t, plus + minus == 0 ? Get(more[0], t - 1) : 100 * Math.Abs(plus - minus) / (plus + minus));
         if (t < n + smoothing - 1) return;
         Set(to, t, t == n + smoothing - 1 ? Sum(more[0], t, smoothing) / smoothing : Get(to, t - 1) + (Get(more[0], t) - Get(to, t - 1)) / smoothing);
      }

      /// <summary>Parabolic: side, extreme and step of the trend are kept per bar in the first extra arrays.</summary>
      public static void Parabolic(Seg high, Seg low, Seg to, Seg[] more, int t, double start, double step, double most)
      {
         double h = Get(high, t), l = Get(low, t);
         if (t < 1) return;
         var side = Get(more[0], t - 1);
         double best = Get(more[1], t - 1), af = Get(more[2], t - 1), sar = Get(to, t - 1);
         if (side == 0)
         {
            side = h + l >= Get(high, t - 1) + Get(low, t - 1) ? 1 : -1;
            best = side > 0 ? Math.Max(h, Get(high, t - 1)) : Math.Min(l, Get(low, t - 1));
            (sar, af) = (side > 0 ? Math.Min(l, Get(low, t - 1)) : Math.Max(h, Get(high, t - 1)), start);
         }
         else
         {
            sar += af * (best - sar);
            // the level of a trend never enters the range of the two bars before
            sar = side > 0 ? Math.Min(sar, Extreme(low, t - 1, Math.Min(2, t), false)) : Math.Max(sar, Extreme(high, t - 1, Math.Min(2, t), true));
            if (side > 0 ? l < sar : h > sar) (side, sar, best, af) = (-side, side > 0 ? Math.Max(best, h) : Math.Min(best, l), side > 0 ? l : h, start);
            else if (side > 0 ? h > best : l < best) (best, af) = (side > 0 ? h : l, Math.Min(af + step, most));
         }
         Set(more[0], t, side);
         Set(more[1], t, best);
         Set(more[2], t, af);
         Set(to, t, sar);
      }
   }
}
