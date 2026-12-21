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
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using PowerLanguage;

// The run-time library of EasyLanguage strategies translated by tools/EasyLanguage (el_translate.py) to C# studies of
// the MultiCharts shim: EasyLanguage's math and history functions. A history function takes its price as a function of
// bars ago (0 = the bar the expression is evaluated for), so an argument expression is evaluated at past bars as
// EasyLanguage does.
namespace QuantroLean.EasyLanguage
{
   public sealed class ElRuntimeException : Exception
   {
      public ElRuntimeException(string message) : base("[ELRT] " + message) { }
   }

   /// <summary>An EasyLanguage array: it keeps its values from bar to bar, and an element can be read bars back
   /// (`A[i][1]`). The values of the bars before are kept as far back as the study's maximum bars back reaches; a
   /// read further back raises it as for any series.</summary>
   public sealed class ElArray<T>
   {
      private readonly CStudyControl _owner;
      private readonly int[] _sizes;
      private readonly T _init;
      private T[] _cur;
      private readonly List<T[]> _history = new List<T[]>();   // [Count - 1] = the bar before's final values
      private int _bar = -1;

      public ElArray(IStudy owner, T init, params int[] sizes)
      {
         _owner = owner as CStudyControl;
         _sizes = sizes;
         _init = init;
         var n = 1;
         foreach (var s in sizes)
         {
            if (s <= 0) throw new ElRuntimeException($"array of size {s}");
            n *= s;
         }
         _cur = Enumerable.Repeat(init, n).ToArray();
      }

      public int Length(int dimension) => _sizes[dimension];

      private int Flat(int[] index)
      {
         if (index.Length != _sizes.Length)
            throw new ElRuntimeException($"array of {_sizes.Length} dimensions read with {index.Length} indexes");
         var flat = 0;
         for (var d = 0; d < index.Length; d++)
         {
            if (index[d] < 0 || index[d] >= _sizes[d])
               throw new ElRuntimeException($"array index {index[d]} outside 0..{_sizes[d] - 1}");
            flat = flat * _sizes[d] + index[d];
         }
         return flat;
      }

      private void Sync()
      {
         var bar = _owner == null ? 0 : _owner.McBarIndex;
         if (_bar == bar)
            return;
         if (_bar > bar)
            throw new InvalidOperationException("[ELRT] an array outlived its study's run. No fallback.");
         if (_bar >= 0)
         {
            var snapshot = (T[])_cur.Clone();
            for (var b = _bar; b < bar; b++)
               _history.Add(snapshot);
            var keep = Math.Max(1, _owner == null ? 1 : _owner.ExecInfo.MaxBarsBack) + 1;
            if (_history.Count > keep)
               _history.RemoveRange(0, _history.Count - keep);
         }
         _bar = bar;
      }

      public T this[params int[] index]
      {
         get { Sync(); return _cur[Flat(index)]; }
         set { Sync(); _cur[Flat(index)] = value; }
      }

      /// <summary>The element's value `barsAgo` bars back.</summary>
      public T Ago(int barsAgo, params int[] index)
      {
         Sync();
         var flat = Flat(index);
         if (barsAgo == 0)
            return _cur[flat];
         if (barsAgo < 0)
            throw new ArgumentOutOfRangeException(nameof(barsAgo), "[ELRT] an array has no future values.");
         _owner?.McCheckBarsBack(barsAgo);
         return barsAgo > _history.Count ? _init : _history[_history.Count - barsAgo][flat];
      }
   }

   public static class El
   {
      // ------------------------------------------------------------------------------------------ conversions

      /// <summary>A number used as a count or index (bars ago, a length, an array index): its integer part.</summary>
      public static int I(double x)
      {
         if (double.IsNaN(x) || double.IsInfinity(x))
            throw new ElRuntimeException($"{x} used as a count or index");
         return (int)x;
      }

      public static double Div(double a, double b)
      {
         if (b == 0)
            throw new ElRuntimeException("division by zero");
         return a / b;
      }

      /// <summary>EasyLanguage's date number of a bar time: (year - 1900) * 10000 + month * 100 + day.</summary>
      public static double Date(DateTime t) => (t.Year - 1900) * 10000 + t.Month * 100 + t.Day;

      /// <summary>EasyLanguage's time number of a bar time: hour * 100 + minute.</summary>
      public static double Time(DateTime t) => t.Hour * 100 + t.Minute;

      // ------------------------------------------------------------------------------------------ math

      public static double AbsValue(double x) => Math.Abs(x);
      public static double SquareRoot(double x) => x < 0 ? throw new ElRuntimeException($"square root of {x}") : Math.Sqrt(x);
      public static double Square(double x) => x * x;
      public static double Power(double x, double y) => Math.Pow(x, y);
      public static double Log(double x) => x <= 0 ? throw new ElRuntimeException($"log of {x}") : Math.Log(x);
      public static double ExpValue(double x) => Math.Exp(x);
      /// <summary>The trigonometric functions take and return degrees.</summary>
      public static double Sine(double degrees) => Math.Sin(degrees * Math.PI / 180);
      public static double Cosine(double degrees) => Math.Cos(degrees * Math.PI / 180);
      public static double Tangent(double degrees) => Math.Tan(degrees * Math.PI / 180);
      public static double ArcTangent(double x) => Math.Atan(x) * 180 / Math.PI;
      public static double Round(double x, double places) => Math.Round(x, I(places), MidpointRounding.AwayFromZero);
      public static double IntPortion(double x) => Math.Truncate(x);
      public static double FracPortion(double x) => x - Math.Truncate(x);
      public static double Mod(double a, double b) => b == 0 ? throw new ElRuntimeException("modulo by zero") : a % b;
      public static double Sign(double x) => Math.Sign(x);
      public static double Neg(double x) => -Math.Abs(x);
      public static double Pos(double x) => Math.Abs(x);
      public static double Ceiling(double x) => Math.Ceiling(x);
      public static double Floor(double x) => Math.Floor(x);
      public static double MinList(params double[] v) => v.Min();
      public static double MaxList(params double[] v) => v.Max();
      public static T Iff<T>(bool condition, T whenTrue, T whenFalse) => condition ? whenTrue : whenFalse;
      public static string NumToStr(double x, double decimals) => x.ToString("F" + I(decimals), CultureInfo.InvariantCulture);

      /// <summary>[BARDATETIME-TEXT] BarDateTime.ToString(): the bar's time as yyyy-MM-dd HH:mm:ss (a convention of the
      /// shim; it only reaches the log).</summary>
      public static string DateTimeText(DateTime barTime) => barTime.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture);

      // ------------------------------------------------------------------------------------------ history

      /// <summary>[DEEPEST-FIRST] a function that always reads its whole span reads the oldest value first: with
      /// auto-detected max bars back one restart takes the whole span instead of one restart per bar (the final
      /// maximum is the same).</summary>
      private static void TouchDeepest(Func<int, double> price, int n)
      {
         if (n > 1) _ = price(n - 1);
      }

      public static double Summation(Func<int, double> price, double length)
      {
         var n = I(length);
         TouchDeepest(price, n);
         var sum = 0.0;
         for (var i = 0; i < n; i++) sum += price(i);
         return sum;
      }

      public static double Average(Func<int, double> price, double length)
      {
         var n = I(length);
         return n <= 0 ? throw new ElRuntimeException($"average over {n} bars") : Summation(price, n) / n;
      }

      /// <summary>Linearly weighted average: the current value weighs `length`, the oldest 1.</summary>
      public static double WAverage(Func<int, double> price, double length)
      {
         var n = I(length);
         if (n <= 0) throw new ElRuntimeException($"weighted average over {n} bars");
         TouchDeepest(price, n);
         double sum = 0, weights = 0;
         for (var i = 0; i < n; i++)
         {
            sum += (n - i) * price(i);
            weights += n - i;
         }
         return sum / weights;
      }

      /// <summary>Average plus numDevs population standard deviations (negative numDevs: the lower band).</summary>
      public static double BollingerBand(Func<int, double> price, double length, double numDevs) =>
         Average(price, length) + numDevs * StandardDev(price, length, 1);

      public static double Highest(Func<int, double> price, double length)
      {
         var n = Math.Max(1, I(length));
         TouchDeepest(price, n);
         var v = price(0);
         for (var i = 1; i < n; i++) v = Math.Max(v, price(i));
         return v;
      }

      public static double Lowest(Func<int, double> price, double length)
      {
         var n = Math.Max(1, I(length));
         TouchDeepest(price, n);
         var v = price(0);
         for (var i = 1; i < n; i++) v = Math.Min(v, price(i));
         return v;
      }

      /// <summary>Bars ago of the highest value (the most recent one when several are equal).</summary>
      public static double HighestBar(Func<int, double> price, double length)
      {
         var n = Math.Max(1, I(length));
         TouchDeepest(price, n);
         var best = 0;
         for (var i = 1; i < n; i++) if (price(i) > price(best)) best = i;
         return best;
      }

      public static double LowestBar(Func<int, double> price, double length)
      {
         var n = Math.Max(1, I(length));
         TouchDeepest(price, n);
         var best = 0;
         for (var i = 1; i < n; i++) if (price(i) < price(best)) best = i;
         return best;
      }

      /// <summary>dataType 1: the population's standard deviation, 2: the sample's.</summary>
      public static double StandardDev(Func<int, double> price, double length, double dataType)
      {
         var n = I(length);
         if (n <= 0) return 0;
         var mean = Average(price, n);
         var sum = 0.0;
         for (var i = 0; i < n; i++) sum += (price(i) - mean) * (price(i) - mean);
         var d = I(dataType) == 2 ? n - 1 : n;
         return d <= 0 ? 0 : Math.Sqrt(sum / d);
      }

      public static double StdDev(Func<int, double> price, double length) => StandardDev(price, length, 1);

      public static double Momentum(Func<int, double> price, double length) => price(0) - price(I(length));

      public static double RateOfChange(Func<int, double> price, double length) => (Div(price(0), price(I(length))) - 1) * 100;

      /// <summary>The least-squares line through the last `length` values, evaluated `targetBar` bars back from the
      /// current bar (negative: ahead), as the platform's TgtBar.</summary>
      public static double LinearRegValue(Func<int, double> price, double length, double targetBar)
      {
         var n = I(length);
         if (n <= 1) return price(0);
         TouchDeepest(price, n);
         double sx = 0, sy = 0, sxy = 0, sxx = 0;
         for (var i = 0; i < n; i++)
         {
            double x = n - 1 - i, y = price(i);
            sx += x; sy += y; sxy += x * y; sxx += x * x;
         }
         var den = n * sxx - sx * sx;
         var slope = den == 0 ? 0 : (n * sxy - sx * sy) / den;
         var intercept = (sy - slope * sx) / n;
         return intercept + slope * (n - 1 - targetBar);
      }

      /// <summary>The bar's high and low extended to the close of the bar before.</summary>
      public static double TrueRange(IInstrument bars, int barsAgo)
      {
         var h = bars.High[barsAgo];
         var l = bars.Low[barsAgo];
         if (bars.CurrentBar - barsAgo <= 1)
            return h - l;
         var c = bars.Close[barsAgo + 1];
         return Math.Max(h, c) - Math.Min(l, c);
      }

      public static double AvgTrueRange(IInstrument bars, double length, int barsAgo) =>
         Average(i => TrueRange(bars, i + barsAgo), length);

      /// <summary>Lambert's commodity channel index of the typical price (high + low + close) / 3.</summary>
      public static double CCI(IInstrument bars, double length, int barsAgo)
      {
         Func<int, double> tp = i => (bars.High[i + barsAgo] + bars.Low[i + barsAgo] + bars.Close[i + barsAgo]) / 3;
         var n = I(length);
         var avg = Average(tp, n);
         var dev = 0.0;
         for (var i = 0; i < n; i++) dev += Math.Abs(tp(i) - avg);
         dev /= n;
         return dev == 0 ? 0 : (tp(0) - avg) / (0.015 * dev);
      }

      /// <summary>a crossed above b: above now and, going back over bars where they are equal, below before.</summary>
      public static bool CrossesOver(Func<int, double> a, Func<int, double> b, int maxBarsBack) =>
         Cross(a, b, maxBarsBack, true);

      public static bool CrossesUnder(Func<int, double> a, Func<int, double> b, int maxBarsBack) =>
         Cross(a, b, maxBarsBack, false);

      private static bool Cross(Func<int, double> a, Func<int, double> b, int maxBarsBack, bool over)
      {
         var now = a(0) - b(0);
         if (over ? now <= 0 : now >= 0)
            return false;
         for (var i = 1; i <= Math.Max(1, maxBarsBack); i++)
         {
            double d;
            if (i == 1)
               d = a(1) - b(1);   // the previous bar: a real need of bars back
            else
            {
               // [CROSS-LOOKBACK] the look-back over equal values stays within the bars back the study already
               // has: an operand read bars back of its own (B[Delay]) would otherwise raise it at every restart
               try { d = a(i) - b(i); }
               catch (QuantroLean.MultiChartsShim.MaxBarsBackException) { return false; }
            }
            if (over ? d < 0 : d > 0) return true;
            if (over ? d > 0 : d < 0) return false;
         }
         return false;
      }
   }
}
