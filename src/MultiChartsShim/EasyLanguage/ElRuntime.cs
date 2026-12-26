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

      private static DateTime Day(double elDate)
      {
         var d = I(elDate);
         try { return new DateTime(1900 + d / 10000, d / 100 % 100, d % 100); }
         catch (ArgumentOutOfRangeException) { throw new ElRuntimeException($"{d} used as a date"); }
      }

      /// <summary>0 = Sunday ... 6 = Saturday.</summary>
      public static double DayOfWeek(double date) => (int)Day(date).DayOfWeek;
      public static double DayOfMonth(double date) => Day(date).Day;
      public static double Month(double date) => Day(date).Month;
      /// <summary>The year as EasyLanguage counts it: 1900 = 0, 2026 = 126.</summary>
      public static double Year(double date) => Day(date).Year - 1900;
      public static double ElDate(double month, double day, double year) => Date(new DateTime(I(year) < 1000 ? 1900 + I(year) : I(year), I(month), I(day)));
      public static string ElDateToString(double date) => Day(date).ToString("MM/dd/yyyy", CultureInfo.InvariantCulture);
      /// <summary>Days since 30 December 1899.</summary>
      public static double DateToJulian(double date) => (Day(date) - new DateTime(1899, 12, 30)).Days;
      public static double JulianToDate(double days) => Date(new DateTime(1899, 12, 30).AddDays(I(days)));
      public static double CalcDate(double date, double days) => Date(Day(date).AddDays(I(days)));
      public static double TimeToMinutes(double time) => I(time) / 100 * 60 + I(time) % 100;
      public static double MinutesToTime(double minutes) => I(minutes) / 60 * 100 + I(minutes) % 60;
      public static double CalcTime(double time, double minutes) => MinutesToTime(((TimeToMinutes(time) + I(minutes)) % 1440 + 1440) % 1440);

      public static string LeftStr(string s, double n) => s.Substring(0, Math.Min(s.Length, Math.Max(0, I(n))));
      public static string RightStr(string s, double n) => s.Substring(s.Length - Math.Min(s.Length, Math.Max(0, I(n))));
      /// <summary>`n` characters from position `from` (the first is 1).</summary>
      public static string MidStr(string s, double from, double n)
      {
         var a = Math.Min(s.Length, Math.Max(0, I(from) - 1));
         return s.Substring(a, Math.Min(s.Length - a, Math.Max(0, I(n))));
      }
      /// <summary>The position of `part` in `s` (the first is 1), 0 where it is not in it.</summary>
      public static double InStr(string s, string part) => s.IndexOf(part, StringComparison.Ordinal) + 1;
      public static double StrLen(string s) => s.Length;
      public static double StrToNum(string s) => double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out var x) ? x : 0;
      public static string UpperStr(string s) => s.ToUpperInvariant();
      public static string LowerStr(string s) => s.ToLowerInvariant();

      /// <summary>[BAR-STATUS] 2 = the bar has closed, 1 = inside it, 0 = its open, -1 = no such data series.</summary>
      public static double BarStatus(CStudyControl study, int data)
      {
         if (data > 1 && !study.IsExist(data)) return -1;
         switch (study.BarsOfData(data).Status)
         {
            case EBarState.Close: return 2;
            case EBarState.Open: return 0;
            default: return 1;
         }
      }

      /// <summary>The start or the end of the day's session as a time number.</summary>
      public static double Session(IInstrument bars, bool start)
      {
         var s = bars.Sessions;
         if (s.Count == 0) throw new ElRuntimeException("the chart's symbol has no session times");
         var t = start ? s[0].StartTime : s[0].EndTime;
         return t.Hours * 100 + t.Minutes;
      }

      public static double PerContract(double profit, int position) => position == 0 ? 0 : profit / Math.Abs(position);

      /// <summary>The minutes of a minute bar, 0 of a day bar (its size otherwise).</summary>
      public static double BarInterval(IInstrument bars) =>
         bars.Info.Resolution.Type == EResolution.Day ? 0 : bars.Info.Resolution.Size;

      /// <summary>0 = ticks, 1 = minutes, 2 = days, 3 = weeks, 4 = months.</summary>
      public static double BarType(IInstrument bars)
      {
         switch (bars.Info.Resolution.Type)
         {
            case EResolution.Tick: return 0;
            case EResolution.Minute: return 1;
            case EResolution.Day: return 2;
            case EResolution.Week: return 3;
            case EResolution.Month: return 4;
            default: throw new ElRuntimeException($"BarType of {bars.Info.Resolution.Type} bars");
         }
      }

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
         var c = bars.Close[barsAgo + 1];
         return Math.Max(h, c) - Math.Min(l, c);
      }

      /// <summary>The higher of the bar's high and the close before; TrueLow the lower of its low and that close.</summary>
      public static double TrueHigh(IInstrument bars, int barsAgo) =>
         Math.Max(bars.High[barsAgo], bars.Close[barsAgo + 1]);

      public static double TrueLow(IInstrument bars, int barsAgo) =>
         Math.Min(bars.Low[barsAgo], bars.Close[barsAgo + 1]);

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
