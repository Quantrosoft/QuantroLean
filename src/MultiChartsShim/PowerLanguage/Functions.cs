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
using System.Linq;

// The standard functions the corpus strategies use, with the textbook definitions of their indicators (simple and
// exponential averages, Wilder's RSI / ADX / parabolic SAR, the stochastic oscillator, least-squares regression).
// [NAMESPACES] The corpus files use the helpers below (PublicFunctions, the extension methods, Lambda) without
// `using PowerLanguage.Function` and the function classes (AverageFC, XAverage, RSI ...) only with it: the helpers sit
// in PowerLanguage, the function classes in PowerLanguage.Function.
namespace PowerLanguage
{
   /// <summary>A series whose value per bar is the given function of bars ago.</summary>
   public sealed class Lambda<T> : ISeries<T>
   {
      private readonly Func<int, T> _get;
      public Lambda(Func<int, T> get) { _get = get; }
      public T this[int barsAgo] => _get(barsAgo);
      public T Value => _get(0);
   }

   public static class PublicFunctions
   {
      public const double Epsilon = 1e-10;

      public static bool DoubleEquals(double a, double b) => Math.Abs(a - b) <= Epsilon * Math.Max(1.0, Math.Max(Math.Abs(a), Math.Abs(b)));
      public static bool DoubleGreater(double a, double b) => a > b && !DoubleEquals(a, b);
      public static bool DoubleLess(double a, double b) => a < b && !DoubleEquals(a, b);
      public static bool DoubleGreaterEquals(double a, double b) => a > b || DoubleEquals(a, b);
      public static bool DoubleLessEquals(double a, double b) => a < b || DoubleEquals(a, b);
      public static double Min(double a, double b) => Math.Min(a, b);
      public static double Max(double a, double b) => Math.Max(a, b);
      public static int Min(int a, int b) => Math.Min(a, b);
      public static int Max(int a, int b) => Math.Max(a, b);
      public static T IffLogic<T>(bool condition, T whenTrue, T whenFalse) => condition ? whenTrue : whenFalse;
      public static T Iff<T>(bool condition, T whenTrue, T whenFalse) => condition ? whenTrue : whenFalse;
      public static double Round2Fraction(double value, double fraction) => fraction == 0 ? value : Math.Round(value / fraction) * fraction;
   }

   public static class SeriesExtensions
   {
      /// <summary>[DEEPEST-FIRST] a function that always reads its whole span reads the oldest value first: with
      /// auto-detected max bars back one restart takes the whole span instead of one restart per bar (the final
      /// maximum is the same).</summary>
      internal static void TouchDeepest(this ISeries<double> s, int barsAgo)
      {
         if (barsAgo > 0) _ = s[barsAgo];
      }

      public static double Highest(this ISeries<double> s, int length)
      {
         s.TouchDeepest(length - 1);
         var v = s[0];
         for (var i = 1; i < length; i++) v = Math.Max(v, s[i]);
         return v;
      }

      /// <summary>The highest value over `length` bars, the newest of them `barsAgo` bars back.</summary>
      public static double Highest(this ISeries<double> s, int length, int barsAgo)
      {
         s.TouchDeepest(barsAgo + length - 1);
         var v = s[barsAgo];
         for (var i = 1; i < length; i++) v = Math.Max(v, s[barsAgo + i]);
         return v;
      }

      public static double Lowest(this ISeries<double> s, int length, int barsAgo)
      {
         s.TouchDeepest(barsAgo + length - 1);
         var v = s[barsAgo];
         for (var i = 1; i < length; i++) v = Math.Min(v, s[barsAgo + i]);
         return v;
      }

      public static double Lowest(this ISeries<double> s, int length)
      {
         s.TouchDeepest(length - 1);
         var v = s[0];
         for (var i = 1; i < length; i++) v = Math.Min(v, s[i]);
         return v;
      }

      public static double Summation(this ISeries<double> s, int length)
      {
         s.TouchDeepest(length - 1);
         var sum = 0.0;
         for (var i = 0; i < length; i++) sum += s[i];
         return sum;
      }

      public static double Average(this ISeries<double> s, int length) => length <= 0 ? 0 : s.Summation(length) / length;
      /// <summary>The average of `length` values, the latest of them `offset` bars back.</summary>
      public static double Average(this ISeries<double> s, int length, int offset)
      {
         var sum = 0.0;
         for (var i = 0; i < length; i++)
            sum += s[offset + i];
         return length <= 0 ? 0 : sum / length;
      }

      public static double Momentum(this ISeries<double> s, int length) => s[0] - s[length];

      /// <summary>dataType 1: the population's standard deviation, 2: the sample's.</summary>
      public static double StandardDeviationCustom(this ISeries<double> s, int length, int dataType)
      {
         if (length <= 0) return 0;
         var mean = s.Average(length);
         var sum = 0.0;
         for (var i = 0; i < length; i++) sum += (s[i] - mean) * (s[i] - mean);
         var n = dataType == 2 ? length - 1 : length;
         return n <= 0 ? 0 : Math.Sqrt(sum / n);
      }

      public static double BollingerBandCustom(this ISeries<double> s, int length, double numDevs) =>
         s.Average(length) + numDevs * s.StandardDeviationCustom(length, 1);

      /// <summary>s crossed above other: above now and, going back over bars where they are equal, below before
      /// (within `length` bars).</summary>
      public static bool CrossesOver(this ISeries<double> s, ISeries<double> other, int length) => Cross(i => s[i] - other[i], length, true);
      public static bool CrossesOver(this ISeries<double> s, double value, int length) => Cross(i => s[i] - value, length, true);
      public static bool CrossesOver(this ISeries<double> s, ISeries<double> other) => Cross(i => s[i] - other[i], 1, true);
      public static bool CrossesOver(this ISeries<double> s, double value) => Cross(i => s[i] - value, 1, true);
      public static bool CrossesUnder(this ISeries<double> s, ISeries<double> other, int length) => Cross(i => s[i] - other[i], length, false);
      public static bool CrossesUnder(this ISeries<double> s, double value, int length) => Cross(i => s[i] - value, length, false);
      public static bool CrossesUnder(this ISeries<double> s, ISeries<double> other) => Cross(i => s[i] - other[i], 1, false);
      public static bool CrossesUnder(this ISeries<double> s, double value) => Cross(i => s[i] - value, 1, false);

      internal static bool Cross(Func<int, double> diff, int length, bool over)
      {
         var now = diff(0);
         if (over ? now <= 0 : now >= 0)
            return false;
         for (var i = 1; i <= Math.Max(1, length); i++)
         {
            var d = diff(i);
            if (over ? d < 0 : d > 0) return true;
            if (over ? d > 0 : d < 0) return false;
         }
         return false;
      }
   }

   public static class ResolutionExtensions
   {
      /// <summary>[DAY-BASED] the bars of the resolution span whole sessions: Day, Week, Month, Quarter, Year (a
      /// convention of the shim; a corpus run has minute bars).</summary>
      public static bool IsDayBased(this EResolution r) =>
         r == EResolution.Day || r == EResolution.Week || r == EResolution.Month || r == EResolution.Quarter
         || r == EResolution.Year;
   }

   public static class InstrumentExtensions
   {
      /// <summary>High - Low of each bar.</summary>
      public static ISeries<double> RangeSeries(this IInstrument bars) => new SeriesExpression<double>(i => bars.High[i] - bars.Low[i]);

      public static double Range(this IInstrument bars) => bars.High[0] - bars.Low[0];

      /// <summary>Williams' %R over `length` bars: 100 - 100 * (highest high - close) / (highest high - lowest low).</summary>
      public static double PercentR(this IInstrument bars, int length)
      {
         var hh = bars.High.Highest(length);
         var ll = bars.Low.Lowest(length);
         return hh == ll ? 0 : 100 - 100 * (hh - bars.Close[0]) / (hh - ll);
      }

      public static double TrueRange(this IInstrument bars, int barsAgo = 0)
      {
         var h = bars.High[barsAgo];
         var l = bars.Low[barsAgo];
         if (bars.CurrentBar - barsAgo <= 1 && bars.CurrentBarAbsolute() - barsAgo <= 0)
            return h - l;
         var c = bars.Close[barsAgo + 1];
         return Math.Max(h, c) - Math.Min(l, c);
      }
   }

   public static class StudyExtensions
   {
      public static double TrueRange(this CStudyControl study) => study.Bars.TrueRange();

      public static double AverageTrueRange(this CStudyControl study, int length)
      {
         if (length > 1) study.Bars.TrueRange(length - 1);   // [DEEPEST-FIRST]
         var sum = 0.0;
         for (var i = 0; i < length; i++) sum += study.Bars.TrueRange(i);
         return length <= 0 ? 0 : sum / length;
      }

      public static bool CrossesOver(this CStudyControl study, ISeries<double> s, double value) => s.CrossesOver(value, study.ExecInfo.MaxBarsBack);
      public static bool CrossesOver(this CStudyControl study, ISeries<double> s, ISeries<double> other) => s.CrossesOver(other, study.ExecInfo.MaxBarsBack);
      public static bool CrossesUnder(this CStudyControl study, ISeries<double> s, double value) => s.CrossesUnder(value, study.ExecInfo.MaxBarsBack);
      public static bool CrossesUnder(this CStudyControl study, ISeries<double> s, ISeries<double> other) => s.CrossesUnder(other, study.ExecInfo.MaxBarsBack);

      private static IMarketPosition Position(CStudyControl study, int positionsAgo)
      {
         var list = study.Positions;
         return positionsAgo >= 0 && positionsAgo < list.Count ? list[positionsAgo] : null;
      }

      private static QuantroLean.MultiChartsShim.McPosition Pos(CStudyControl study, int positionsAgo) =>
         study.McEngine.PositionAgo(positionsAgo);

      public static double EntryPrice(this CStudyControl study, int positionsAgo = 0)
      {
         var p = Pos(study, positionsAgo);
         return p == null || p.Entries.Count == 0 ? 0 : p.FirstEntryPrice;
      }

      public static DateTime EntryTime(this CStudyControl study, int positionsAgo = 0)
      {
         var p = Pos(study, positionsAgo);
         return p == null || p.Entries.Count == 0 ? DateTime.MinValue : p.FirstEntryTime;
      }

      public static double ExitPrice(this CStudyControl study, int positionsAgo = 1)
      {
         var p = Pos(study, positionsAgo);
         return p == null || p.Closed.Count == 0 ? 0 : p.Closed[p.Closed.Count - 1].ExitOrder.Price;
      }

      public static DateTime ExitTime(this CStudyControl study, int positionsAgo = 1)
      {
         var p = Pos(study, positionsAgo);
         return p == null || p.Closed.Count == 0 ? DateTime.MinValue : p.Closed[p.Closed.Count - 1].ExitOrder.Time;
      }

      /// <summary>Bars from the bar of the position's first entry to the current bar (0 on the entry bar).</summary>
      public static int BarsSinceEntry(this CStudyControl study, int positionsAgo = 0)
      {
         var p = Pos(study, positionsAgo);
         return p == null || p.Entries.Count == 0 ? 0 : study.Bars.CurrentBarAbsolute() - p.FirstBarIndex;
      }

      public static int BarsSinceExit(this CStudyControl study, int positionsAgo = 1)
      {
         var p = Pos(study, positionsAgo);
         return p == null || p.Closed.Count == 0 ? 0 : study.Bars.CurrentBarAbsolute() - p.Closed[p.Closed.Count - 1].ExitOrder.BarNumber;
      }

      public static int MarketPosition(this CStudyControl study, int positionsAgo = 0)
      {
         if (positionsAgo == 0)
            return Math.Sign(study.StrategyInfo.MarketPosition);
         var p = Pos(study, positionsAgo);
         return p == null || p.Entries.Count == 0 ? 0 : p.Long ? 1 : -1;
      }

      public static double MaxPositionProfit(this CStudyControl study, int positionsAgo = 0) => Position(study, positionsAgo)?.MaxRunUp ?? 0;
      public static double MaxPositionLoss(this CStudyControl study, int positionsAgo = 0) => Position(study, positionsAgo)?.MaxDrawDown ?? 0;
      public static double PositionProfit(this CStudyControl study, int positionsAgo = 0) => Position(study, positionsAgo)?.Profit ?? 0;
      public static double OpenPositionProfit(this CStudyControl study) => study.CurrentPosition.OpenProfit;
   }
}

namespace PowerLanguage.Function
{
   // ---------------------------------------------------------------------------------------------- function classes

   /// <summary>Simple moving average of `price` over `length` bars.</summary>
   public sealed class AverageFC : FunctionSeries<double>
   {
      public AverageFC(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> price { get; set; }
      public int length { get; set; }
      protected override double CalcBar() => price.Average(length);
   }

   /// <summary>Simple moving average (the same as AverageFC).</summary>
   public sealed class Average : FunctionSeries<double>
   {
      public Average(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> price { get; set; }
      public int length { get; set; }
      protected override double CalcBar() => price.Average(length);
   }

   /// <summary>Exponential average: weight 2 / (Length + 1), starting at the price of its first bar.</summary>
   public sealed class XAverage : FunctionSeries<double>
   {
      private bool _started;
      private double _value;
      public XAverage(CStudyControl ctx) : base(ctx) { }
      public XAverage(CStudyControl ctx, int dataStream) : base(ctx, dataStream) { }
      public ISeries<double> Price { get; set; }
      public int Length { get; set; }
      protected override double CalcBar()
      {
         var p = Price[0];
         if (!_started)
         {
            _started = true;
            _value = p;
         }
         else
            _value += 2.0 / (Length + 1) * (p - _value);
         return _value;
      }
   }

   /// <summary>Highest value of `pricevalue` over `len` bars.</summary>
   public sealed class HighestFC : FunctionSeries<double>
   {
      public HighestFC(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> pricevalue { get; set; }
      public int len { get; set; }
      protected override double CalcBar() => pricevalue.Highest(len);
   }

   /// <summary>Lowest value of `pricevalue` over `len` bars.</summary>
   public sealed class LowestFC : FunctionSeries<double>
   {
      public LowestFC(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> pricevalue { get; set; }
      public int len { get; set; }
      protected override double CalcBar() => pricevalue.Lowest(len);
   }

   /// <summary>Wilder's relative strength index: the average net change over the average absolute change, both
   /// smoothed by 1 / length after a first simple average over `length` bars; 50 * (ratio + 1).</summary>
   public sealed class RSI : FunctionSeries<double>
   {
      private bool _started;
      private double _net, _tot;
      public RSI(CStudyControl ctx) : base(ctx) { }
      public RSI(CStudyControl ctx, int dataStream) : base(ctx, dataStream) { }
      public ISeries<double> price { get; set; }
      public int length { get; set; }
      protected override double CalcBar()
      {
         if (!_started)
         {
            _started = true;
            _net = (price[0] - price[length]) / length;
            var sum = 0.0;
            for (var i = 0; i < length; i++) sum += Math.Abs(price[i] - price[i + 1]);
            _tot = sum / length;
         }
         else
         {
            var change = price[0] - price[1];
            _net += (change - _net) / length;
            _tot += (Math.Abs(change) - _tot) / length;
         }
         var ratio = _tot != 0 ? _net / _tot : 0;
         return 50 * (ratio + 1);
      }
   }

   /// <summary>Difference of two exponential averages of Price (FastLength, SlowLength).</summary>
   public sealed class MACD : FunctionSeries<double>
   {
      private bool _started;
      private double _fast, _slow;
      public MACD(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> Price { get; set; }
      public int FastLength { get; set; }
      public int SlowLength { get; set; }
      protected override double CalcBar()
      {
         var p = Price[0];
         if (!_started)
         {
            _started = true;
            _fast = _slow = p;
         }
         else
         {
            _fast += 2.0 / (FastLength + 1) * (p - _fast);
            _slow += 2.0 / (SlowLength + 1) * (p - _slow);
         }
         return _fast - _slow;
      }
   }

   /// <summary>Double exponential average: 2 * EMA - EMA of the EMA.</summary>
   public sealed class Dema : FunctionSeries<double>
   {
      private bool _started;
      private double _e1, _e2;
      public Dema(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> Price { get; set; }
      public int Length { get; set; }
      protected override double CalcBar()
      {
         var p = Price[0];
         var a = 2.0 / (Length + 1);
         if (!_started)
         {
            _started = true;
            _e1 = _e2 = p;
         }
         else
         {
            _e1 += a * (p - _e1);
            _e2 += a * (_e1 - _e2);
         }
         return 2 * _e1 - _e2;
      }
   }

   /// <summary>The stochastic oscillator. Fast %K = 100 (close - lowest low) / (highest high - lowest low) over
   /// stochlength bars. smoothingtype 1: fast %D = the ratio of the sums of those two over length1 bars, slow %K = fast
   /// %D, slow %D = the ratio of the sums over length2 bars of the length1 sums; otherwise fast %D, slow %D are
   /// exponential averages (length1, length2). Returns 1.</summary>
   public sealed class Stochastic : FunctionSeries<int>
   {
      private readonly List<double> _num1 = new List<double>(), _den1 = new List<double>(), _num2 = new List<double>(), _den2 = new List<double>();
      private bool _started;
      private double _fastD, _slowD;
      public Stochastic(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> priceh { get; set; }
      public ISeries<double> pricel { get; set; }
      public ISeries<double> pricec { get; set; }
      public int stochlength { get; set; }
      public int length1 { get; set; }
      public int length2 { get; set; }
      public int smoothingtype { get; set; }
      public IVar<double> ofastk { get; set; }
      public IVar<double> ofastd { get; set; }
      public IVar<double> oslowk { get; set; }
      public IVar<double> oslowd { get; set; }

      private static double Sum(List<double> values, int length)
      {
         var sum = 0.0;
         for (var i = Math.Max(0, values.Count - length); i < values.Count; i++) sum += values[i];
         return sum;
      }

      protected override int CalcBar()
      {
         var ll = pricel.Lowest(stochlength);
         var hh = priceh.Highest(stochlength);
         var num1 = pricec[0] - ll;
         var den1 = hh - ll;
         var fastK = den1 > 0 ? num1 / den1 * 100 : 0;
         double fastD, slowK, slowD;
         if (smoothingtype == 1)
         {
            _num1.Add(num1); _den1.Add(den1);
            var num2 = Sum(_num1, length1);
            var den2 = Sum(_den1, length1);
            _num2.Add(num2); _den2.Add(den2);
            fastD = den2 > 0 ? num2 / den2 * 100 : 0;
            slowK = fastD;
            var num3 = Sum(_num2, length2);
            var den3 = Sum(_den2, length2);
            slowD = den3 > 0 ? num3 / den3 * 100 : 0;
         }
         else
         {
            if (!_started)
            {
               _started = true;
               _fastD = fastK;
               _slowD = fastK;
            }
            else
            {
               _fastD += 2.0 / (length1 + 1) * (fastK - _fastD);
               _slowD += 2.0 / (length2 + 1) * (_fastD - _slowD);
            }
            fastD = _fastD;
            slowK = _fastD;
            slowD = _slowD;
         }
         if (ofastk != null) ofastk.Value = fastK;
         if (ofastd != null) ofastd.Value = fastD;
         if (oslowk != null) oslowk.Value = slowK;
         if (oslowd != null) oslowd.Value = slowD;
         return 1;
      }
   }

   /// <summary>Wilder's parabolic stop and reverse. oparcl = the stop for the bar's close, oparop = the stop for the
   /// next bar, oposition = 1 long / -1 short, otransition = the reversal on this bar (1 / -1, else 0). Returns 1.</summary>
   public sealed class ParabolicSAR : FunctionSeries<int>
   {
      private bool _started;
      private int _position;
      private double _af, _hh, _ll, _parOp, _parCl;
      public ParabolicSAR(CStudyControl ctx) : base(ctx) { }
      public double afstep { get; set; }
      public double aflimit { get; set; }
      public IVar<double> oparcl { get; set; }
      public IVar<double> oparop { get; set; }
      public IVar<int> oposition { get; set; }
      public IVar<int> otransition { get; set; }

      protected override int CalcBar()
      {
         var high = Bars.High[0];
         var low = Bars.Low[0];
         var transition = 0;
         if (!_started)
         {
            _started = true;
            _position = 1;
            transition = 1;
            _af = afstep;
            _hh = high;
            _ll = low;
            _parCl = _ll;
            _parOp = _parCl + _af * (_hh - _parCl);
            if (_parOp > low) _parOp = low;
         }
         else
         {
            var prevHh = _hh;
            var prevLl = _ll;
            var high1 = Bars.High[1];
            var low1 = Bars.Low[1];
            if (high > _hh) _hh = high;
            if (low < _ll) _ll = low;
            if (_position == 1)
            {
               if (low <= _parOp)
               {
                  _position = -1;
                  transition = -1;
                  _parCl = _hh;
                  _hh = high;
                  _ll = low;
                  _af = afstep;
                  _parOp = _parCl + _af * (_ll - _parCl);
                  if (_parOp < high) _parOp = high;
                  if (_parOp < high1) _parOp = high1;
               }
               else
               {
                  _parCl = _parOp;
                  if (_hh > prevHh && _af < aflimit) _af = Math.Min(_af + afstep, aflimit);
                  _parOp = _parCl + _af * (_hh - _parCl);
                  if (_parOp > low) _parOp = low;
                  if (_parOp > low1) _parOp = low1;
               }
            }
            else
            {
               if (high >= _parOp)
               {
                  _position = 1;
                  transition = 1;
                  _parCl = _ll;
                  _hh = high;
                  _ll = low;
                  _af = afstep;
                  _parOp = _parCl + _af * (_hh - _parCl);
                  if (_parOp > low) _parOp = low;
                  if (_parOp > low1) _parOp = low1;
               }
               else
               {
                  _parCl = _parOp;
                  if (_ll < prevLl && _af < aflimit) _af = Math.Min(_af + afstep, aflimit);
                  _parOp = _parCl + _af * (_ll - _parCl);
                  if (_parOp < high) _parOp = high;
                  if (_parOp < high1) _parOp = high1;
               }
            }
         }
         if (oparcl != null) oparcl.Value = _parCl;
         if (oparop != null) oparop.Value = _parOp;
         if (oposition != null) oposition.Value = _position;
         if (otransition != null) otransition.Value = transition;
         return 1;
      }
   }

   /// <summary>The price of the instance-th most recent swing high within `length` bars: a bar higher than the
   /// `strength` bars before it and not lower than the `strength` bars after it; -1 when there is none.</summary>
   public sealed class SwingHigh : FunctionSeries<double>
   {
      public SwingHigh(CStudyControl ctx) : base(ctx) { }
      public int instance { get; set; }
      public ISeries<double> price { get; set; }
      public int strength { get; set; }
      public int length { get; set; }
      protected override double CalcBar() => Swing.Find(price, instance, strength, length, true);
   }

   /// <summary>The price of the instance-th most recent swing low within `length` bars; -1 when there is none.</summary>
   public sealed class SwingLow : FunctionSeries<double>
   {
      public SwingLow(CStudyControl ctx) : base(ctx) { }
      public int instance { get; set; }
      public ISeries<double> price { get; set; }
      public int strength { get; set; }
      public int length { get; set; }
      protected override double CalcBar() => Swing.Find(price, instance, strength, length, false);
   }

   internal static class Swing
   {
      /// <summary>[SWING] the EasyLanguage swing rule: the swing bar lies within the last `length` bars (offsets
      /// strength .. length-1); its `strength` older bars may lie beyond `length` (max bars back = length - 1 +
      /// strength). A swing high is at least as high as each older bar and higher than each newer bar; a swing low at
      /// least as low as each older bar and lower than each newer bar.</summary>
      public static double Find(ISeries<double> price, int instance, int strength, int length, bool high)
      {
         var found = 0;
         for (var j = strength; j < length; j++)
         {
            var v = price[j];
            var ok = true;
            for (var k = 1; k <= strength && ok; k++)
            {
               var older = price[j + k];
               var newer = price[j - k];
               ok = high ? v >= older && v > newer : v <= older && v < newer;
            }
            if (ok && ++found == Math.Max(1, instance))
               return v;
         }
         return -1;
      }
   }

   /// <summary>The least-squares line over `length` bars of `price`, its value `tgtbar` bars back (negative =
   /// ahead).</summary>
   public sealed class LinearRegValue : FunctionSeries<double>
   {
      public LinearRegValue(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> price { get; set; }
      public int length { get; set; }
      public int tgtbar { get; set; }
      protected override double CalcBar()
      {
         if (length <= 1) return price[0];
         price.TouchDeepest(length - 1);
         double sx = 0, sy = 0, sxx = 0, sxy = 0;
         for (var i = 0; i < length; i++)
         {
            double x = length - 1 - i;
            var y = price[i];
            sx += x; sy += y; sxx += x * x; sxy += x * y;
         }
         var n = (double)length;
         var den = n * sxx - sx * sx;
         var slope = den == 0 ? 0 : (n * sxy - sx * sy) / den;
         var intercept = (sy - slope * sx) / n;
         return intercept + slope * (length - 1 - tgtbar);
      }
   }

   /// <summary>The population standard deviation of `price` over `length` bars.</summary>
   public sealed class StandardDeviation : FunctionSeries<double>
   {
      public StandardDeviation(CStudyControl ctx) : base(ctx) { }
      public ISeries<double> price { get; set; }
      public ISeries<double> values { get => price; set => price = value; }
      public int length { get; set; }
      public int datatype { get; set; } = 1;
      protected override double CalcBar() => price.StandardDeviationCustom(length, datatype == 2 ? 2 : 1);
   }

   /// <summary>Wilder's average directional index over `Length` bars.</summary>
   public sealed class ADX : FunctionSeries<double>
   {
      private int _n;
      private double _tr, _plus, _minus, _adx;
      private readonly List<double> _dx = new List<double>();
      public ADX(CStudyControl ctx) : base(ctx) { }
      public int Length { get; set; }
      protected override double CalcBar()
      {
         _n++;
         if (_n == 1)
            return 0;
         var up = Bars.High[0] - Bars.High[1];
         var down = Bars.Low[1] - Bars.Low[0];
         var plusDm = up > down && up > 0 ? up : 0;
         var minusDm = down > up && down > 0 ? down : 0;
         var tr = Math.Max(Bars.High[0], Bars.Close[1]) - Math.Min(Bars.Low[0], Bars.Close[1]);
         var k = 1.0 / Length;
         if (_n == 2)
         {
            _tr = tr; _plus = plusDm; _minus = minusDm;
         }
         else
         {
            _tr += k * (tr - _tr);
            _plus += k * (plusDm - _plus);
            _minus += k * (minusDm - _minus);
         }
         var pdi = _tr == 0 ? 0 : 100 * _plus / _tr;
         var mdi = _tr == 0 ? 0 : 100 * _minus / _tr;
         var dx = pdi + mdi == 0 ? 0 : 100 * Math.Abs(pdi - mdi) / (pdi + mdi);
         if (_dx.Count < Length)
         {
            _dx.Add(dx);
            _adx = _dx.Average();
         }
         else
            _adx += k * (dx - _adx);
         return _adx;
      }
   }
}
