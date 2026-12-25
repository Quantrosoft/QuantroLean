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
using System.Linq;
using System.Text;

namespace QuantroLean.AflShim
{
   /// <summary>The platform's functions by name. Drawing, printing and reports do nothing; what a backtest cannot do
   /// outside the platform is refused by name.</summary>
   internal static partial class Library
   {
      public static readonly Dictionary<string, Func<Interp, V[], V>> Functions = new Dictionary<string, Func<Interp, V[], V>>();

      public static readonly HashSet<string> Refused = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

      private static void Add(string name, Func<Interp, V[], V> f) => Functions.Add(name, f);
      private static void Silent(V result, params string[] names) { foreach (var name in names) Add(name, (x, a) => result); }
      private static void Refuse(string why, params string[] names)
      {
         foreach (var name in names)
         {
            Refused.Add(name);
            Add(name, (x, a) => throw new AflException("refused", $"line {x.Line}: {name}() {why}"));
         }
      }

      private static V Opt(V[] a, int i, V preset) => a.Length > i ? a[i] : preset;
      private static double Num(Interp x, V[] a, int i, string what) => x.Number(a[i], x.Line, what);
      private static double Num(Interp x, V[] a, int i, double preset) => a.Length > i ? x.Number(a[i], x.Line, "an argument") : preset;
      private static string Str(Interp x, V v) => v.IsText ? (string)v.O : throw new AflException("runtime", $"line {x.Line}: a text is needed, not {v.Kind}");

      /// <summary>f element by element over a number or an array.</summary>
      private static V Each(Interp x, V v, Func<double, double> f)
      {
         if (v.IsArray) return Maths.Map(v.A, f);
         var n = x.Number(v, x.Line, "an argument");
         return double.IsNaN(n) ? double.NaN : f(n);
      }

      private static V Each2(Interp x, V a, V b, Func<double, double, double> f)
      {
         if (!a.IsArray && !b.IsArray)
            return f(x.Number(a, x.Line, "an argument"), x.Number(b, x.Line, "an argument"));
         double[] p = x.Array(a), q = x.Array(b);
         var r = new double[p.Length];
         for (var i = 0; i < r.Length; i++) r[i] = f(p[i], q[i]);
         return r;
      }

      /// <summary>The value a chart's cursor or the last bar shows.</summary>
      private static double Last(Interp x, V v) => v.IsArray ? v.A.Length > 0 ? v.A[v.A.Length - 1] : double.NaN : x.Number(v, x.Line, "an argument");

      private static AflBars P(Interp x) => new AflBars
      {
         O = x.Price("o"), H = x.Price("h"), L = x.Price("l"), C = x.Price("c"), V = x.Price("v"), Oi = x.Price("oi"), Start = x.Bars.Start,
      };

      private static double[] Times(Interp x, Func<DateTime, double> f)
      {
         var t = x.Prices().Start;
         var r = new double[t.Length];
         for (var i = 0; i < r.Length; i++) r[i] = t[i] == default ? double.NaN : f(t[i]);
         return r;
      }

      internal static double DateNumber(DateTime t) => (t - new DateTime(1900, 1, 1)).TotalSeconds;
      private static double DayNumber(DateTime t) => (t.Year - 1900) * 10000 + t.Month * 100 + t.Day;

      static Library()
      {
         Mathematics();
         Averages();
         Indicators();
         Signals();
         TimeAndSymbol();
         Backtest();
         Texts();
         Nothing();
         More();
      }

      private static void Mathematics()
      {
         Add("abs", (x, a) => Each(x, a[0], Math.Abs));
         Add("sqrt", (x, a) => Each(x, a[0], Math.Sqrt));
         Add("exp", (x, a) => Each(x, a[0], Math.Exp));
         Add("ln", (x, a) => Each(x, a[0], Math.Log));
         Add("log", (x, a) => Each(x, a[0], Math.Log));
         Add("log10", (x, a) => Each(x, a[0], Math.Log10));
         Add("sin", (x, a) => Each(x, a[0], Math.Sin));
         Add("cos", (x, a) => Each(x, a[0], Math.Cos));
         Add("tan", (x, a) => Each(x, a[0], Math.Tan));
         Add("atan", (x, a) => Each(x, a[0], Math.Atan));
         Add("int", (x, a) => Each(x, a[0], Math.Truncate));
         Add("frac", (x, a) => Each(x, a[0], v => v - Math.Truncate(v)));
         Add("floor", (x, a) => Each(x, a[0], Math.Floor));
         Add("ceil", (x, a) => Each(x, a[0], Math.Ceiling));
         Add("round", (x, a) => Each(x, a[0], v => Math.Round(v, MidpointRounding.AwayFromZero)));
         Add("prec", (x, a) => { var d = (int)Num(x, a, 1, "the precision"); return Each(x, a[0], v => Math.Round(v, Math.Clamp(d, 0, 15))); });
         Add("sign", (x, a) => Each(x, a[0], v => Math.Sign(v)));
         Add("max", (x, a) => Each2(x, a[0], a[1], (u, v) => double.IsNaN(u) || double.IsNaN(v) ? double.NaN : Math.Max(u, v)));
         Add("min", (x, a) => Each2(x, a[0], a[1], (u, v) => double.IsNaN(u) || double.IsNaN(v) ? double.NaN : Math.Min(u, v)));
         Add("iif", (x, a) =>
         {
            if (!a[0].IsArray && !a[1].IsArray && !a[2].IsArray) return Maths.On(x.Number(a[0], x.Line, "the condition")) ? a[1] : a[2];
            double[] test = x.Array(a[0]), yes = x.Array(a[1]), no = x.Array(a[2]);
            var r = new double[test.Length];
            for (var i = 0; i < r.Length; i++) r[i] = Maths.On(test[i]) ? yes[i] : no[i];
            return r;
         });
         Add("nz", (x, a) =>
         {
            var other = Num(x, a, 1, 0.0);
            if (!a[0].IsArray) { var n = x.Number(a[0], x.Line, "an argument"); return double.IsNaN(n) || double.IsInfinity(n) ? other : n; }
            var r = (double[])a[0].A.Clone();
            for (var i = 0; i < r.Length; i++) if (double.IsNaN(r[i]) || double.IsInfinity(r[i])) r[i] = other;
            return r;
         });
         Func<Interp, V[], V> empty = (x, a) =>
         {
            if (a[0].O != null) return false;
            if (!a[0].IsArray) return double.IsNaN(a[0].N);
            var r = new double[a[0].A.Length];
            for (var i = 0; i < r.Length; i++) r[i] = double.IsNaN(a[0].A[i]) ? 1 : 0;
            return r;
         };
         Add("isnull", empty);
         Add("isempty", empty);
         Add("isnan", empty);
         Add("isfinite", (x, a) => new UnaryNode { Op = '!', Value = new Holder(empty(x, a)) }.Eval(x));
         Add("istrue", (x, a) =>
         {
            if (!a[0].IsArray) return Maths.On(x.Number(a[0], x.Line, "an argument"));
            var r = new double[a[0].A.Length];
            for (var i = 0; i < r.Length; i++) r[i] = Maths.On(a[0].A[i]) ? 1 : 0;
            return r;
         });
      }

      private sealed class Holder : Node
      {
         private readonly V _value;
         public Holder(V value) { _value = value; }
         public override V Eval(Interp x) => _value;
      }

      private static void Averages()
      {
         Add("ma", (x, a) => Maths.Ma(x.Array(a[0]), a[1]));
         Add("ema", (x, a) => Maths.Ema(x, x.Array(a[0]), a[1]));
         Add("wilders", (x, a) => Maths.Wilders(x, x.Array(a[0]), a[1]));
         Add("dema", (x, a) => Maths.Dema(x, x.Array(a[0]), a[1]));
         Add("tema", (x, a) => Maths.Tema(x, x.Array(a[0]), a[1]));
         Add("wma", (x, a) => Maths.Wma(x.Array(a[0]), a[1]));
         Add("ama", (x, a) => Maths.Ama(x.Array(a[0]), x.Array(a[1])));
         Add("ama2", (x, a) => Maths.Ama2(x.Array(a[0]), x.Array(a[1]), x.Array(a[2])));
         Add("sum", (x, a) => Maths.Sum(x.Array(a[0]), a[1]));
         Add("cum", (x, a) => Maths.Cum(x.Array(a[0])));
         Add("stdev", (x, a) => Maths.StDev(x.Array(a[0]), a[1], Num(x, a, 2, 1.0) != 0));
         Add("linregslope", (x, a) => Maths.LinReg(x.Array(a[0]), a[1], true, null));
         Add("linearreg", (x, a) => Maths.LinReg(x.Array(a[0]), a[1], false, n => n - 1));
         Add("tsf", (x, a) => Maths.LinReg(x.Array(a[0]), a[1], false, n => n));
         Add("percentile", (x, a) => Maths.Percentile(x.Array(a[0]), a[1], a[2]));
         Add("median", (x, a) => Maths.Percentile(x.Array(a[0]), a[1], 50));
         Add("percentrank", (x, a) => Maths.PercentRank(x.Array(a[0]), a[1]));
         Add("hhv", (x, a) => Maths.Extreme(x.Array(a[0]), a[1], 1).Value);
         Add("llv", (x, a) => Maths.Extreme(x.Array(a[0]), a[1], -1).Value);
         Add("hhvbars", (x, a) => Maths.Extreme(x.Array(a[0]), a[1], 1).Bars);
         Add("llvbars", (x, a) => Maths.Extreme(x.Array(a[0]), a[1], -1).Bars);
         Add("highest", (x, a) => Maths.Running(x.Array(a[0]), 1));
         Add("lowest", (x, a) => Maths.Running(x.Array(a[0]), -1));
         Add("highestsince", (x, a) => Maths.Since(x.Array(a[0]), x.Array(a[1]), (int)Num(x, a, 2, 1.0), 1));
         Add("lowestsince", (x, a) => Maths.Since(x.Array(a[0]), x.Array(a[1]), (int)Num(x, a, 2, 1.0), -1));
      }

      private static void Indicators()
      {
         Add("roc", (x, a) =>
         {
            var v = x.Array(a[0]);
            var before = Maths.Ref(x, v, new UnaryNode { Op = '-', Value = new Holder(Opt(a, 1, 12)) }.Eval(x));
            var absolute = Num(x, a, 2, 0.0) != 0;
            var r = new double[v.Length];
            for (var i = 0; i < r.Length; i++)
               r[i] = before[i] == 0 ? double.NaN : 100 * (v[i] - before[i]) / (absolute ? Math.Abs(before[i]) : before[i]);
            return r;
         });
         Add("rsi", (x, a) => Maths.Rsi(x, P(x).C, Opt(a, 0, 14)));
         Add("rsia", (x, a) => Maths.Rsi(x, x.Array(a[0]), Opt(a, 1, 14)));
         Add("atr", (x, a) => Maths.Wilders(x, Maths.TrueRange(P(x)), a[0]));
         Add("adx", (x, a) => Maths.Directional(x, P(x), Opt(a, 0, 14)).Adx);
         Add("pdi", (x, a) => Maths.Directional(x, P(x), Opt(a, 0, 14)).Plus);
         Add("mdi", (x, a) => Maths.Directional(x, P(x), Opt(a, 0, 14)).Minus);
         Func<Interp, V[], double[]> macd = (x, a) =>
         {
            var c = P(x).C;
            var fast = Maths.Ema(x, c, Opt(a, 0, 12));
            var slow = Maths.Ema(x, c, Opt(a, 1, 26));
            var r = new double[c.Length];
            for (var i = 0; i < r.Length; i++) r[i] = fast[i] - slow[i];
            return r;
         };
         Add("macd", (x, a) => macd(x, a));
         Add("signal", (x, a) => Maths.Ema(x, macd(x, a), Opt(a, 2, 9)));
         Add("stochk", (x, a) => Maths.StochK(P(x), Opt(a, 0, 14), Opt(a, 1, 3)));
         Add("stochd", (x, a) => Maths.Ma(Maths.StochK(P(x), Opt(a, 0, 14), Opt(a, 1, 3)), Opt(a, 2, 3)));
         Func<int, Func<Interp, V[], V>> band = sign => (x, a) =>
         {
            var v = x.Array(a[0]);
            var periods = Opt(a, 1, 15);
            var width = Opt(a, 2, 2);
            var mean = Maths.Ma(v, periods);
            var dev = Maths.StDev(v, periods, true);
            var r = new double[v.Length];
            for (var i = 0; i < r.Length; i++) r[i] = mean[i] + sign * (width.IsArray ? width.A[i] : width.N) * dev[i];
            return r;
         };
         Add("bbandtop", band(1));
         Add("bbandbot", band(-1));
         Func<int, bool, Func<Interp, V[], V>> pivot = (sign, bars) => (x, a) =>
         {
            x.World.Note("[ZIG-CONFIRMED] peaks and troughs count from the bar that confirms them");
            var v = x.Array(a[0]);
            var at = Maths.Pivot(v, Num(x, a, 1, "the change"), (int)Num(x, a, 2, 1.0), sign);
            var r = new double[v.Length];
            for (var i = 0; i < r.Length; i++) r[i] = at[i] < 0 ? double.NaN : bars ? i - at[i] : v[at[i]];
            return r;
         };
         Add("peak", pivot(1, false));
         Add("trough", pivot(-1, false));
         Add("peakbars", pivot(1, true));
         Add("troughbars", pivot(-1, true));
      }

      private static void Signals()
      {
         Add("ref", (x, a) => Maths.Ref(x, x.Array(a[0]), a[1]));
         Add("cross", (x, a) => Maths.Cross(x.Array(a[0]), x.Array(a[1])));
         Add("exrem", (x, a) => Maths.ExRem(x.Array(a[0]), x.Array(a[1])));
         Add("exremspan", (x, a) => Maths.ExRemSpan(x.Array(a[0]), (int)Num(x, a, 1, "the number of bars")));
         Add("flip", (x, a) => Maths.Flip(x.Array(a[0]), x.Array(a[1])));
         Add("valuewhen", (x, a) => Maths.ValueWhen(x, x.Array(a[0]), x.Array(a[1]), Opt(a, 2, 1)));
         Add("barssince", (x, a) => Maths.BarsSince(x.Array(a[0])));
         Add("barindex", (x, a) =>
         {
            var r = new double[x.Count];
            for (var i = 0; i < r.Length; i++) r[i] = i;
            return r;
         });
         Func<Interp, V[], V> last = (x, a) => Last(x, a[0]);
         Add("lastvalue", last);
         Add("selectedvalue", last);
         Add("endvalue", last);
         Add("beginvalue", (x, a) => a[0].IsArray ? a[0].A[0] : a[0].N);
         Add("linearray", (x, a) =>
         {
            double x0 = Num(x, a, 0, "x0"), y0 = Num(x, a, 1, "y0"), x1 = Num(x, a, 2, "x1"), y1 = Num(x, a, 3, "y1");
            var extend = (int)Num(x, a, 4, 0.0);
            var r = Maths.Fill(x.Count, double.NaN);
            for (var i = 0; i < r.Length; i++)
               if ((i >= x0 || (extend & 2) != 0) && (i <= x1 || (extend & 1) != 0))
                  r[i] = x1 == x0 ? y0 : y0 + (y1 - y0) * (i - x0) / (x1 - x0);
            return r;
         });
      }

      private static void TimeAndSymbol()
      {
         Add("month", (x, a) => Times(x, t => t.Month));
         Add("year", (x, a) => Times(x, t => t.Year));
         Add("day", (x, a) => Times(x, t => t.Day));
         Add("dayofweek", (x, a) => Times(x, t => (int)t.DayOfWeek));
         Add("dayofyear", (x, a) => Times(x, t => t.DayOfYear));
         Add("hour", (x, a) => Times(x, t => t.Hour));
         Add("minute", (x, a) => Times(x, t => t.Minute));
         Add("second", (x, a) => Times(x, t => t.Second));
         Add("timenum", (x, a) => Times(x, t => t.Hour * 10000 + t.Minute * 100 + t.Second));
         Add("datenum", (x, a) => Times(x, DayNumber));
         Add("datetime", (x, a) => Times(x, DateNumber));
         Add("_dt", (x, a) => DateTime.TryParse(Str(x, a[0]), CultureInfo.InvariantCulture, DateTimeStyles.None, out var t) ? DateNumber(t) : double.NaN);
         Add("lookup", (x, a) =>
         {
            var v = x.Array(a[0]);
            var when = Num(x, a, 1, "the time");
            var t = x.Prices().Start;
            for (var i = t.Length - 1; i >= 0; i--)
               if (DateNumber(t[i]) <= when) return v[i];
            return double.NaN;
         });
         // the wall clock is not the data's time: a backtest reads the time of the last bar
         Add("now", (x, a) => a.Length == 0 || Num(x, a, 0, 0.0) < 3
            ? (V)x.Bars.Start[x.Count - 1].ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture) : (V)DateNumber(x.Bars.Start[x.Count - 1]));
         Add("date", (x, a) => x.Bars.Start[x.Count - 1].ToString("yyyy-MM-dd", CultureInfo.InvariantCulture));
         Add("interval", (x, a) => (int)Num(x, a, 0, 0.0) == 2 ? (V)(x.World.Interval + " s") : (V)(double)(x.FrameSeconds == 0 ? x.World.Interval : x.FrameSeconds));
         Add("name", (x, a) => x.World.Symbol);
         Add("fullname", (x, a) => x.World.Symbol);
         Add("getdatabasename", (x, a) => "data");
         Add("version", (x, a) => 6.4);                          // the release whose functions this library has; a formula asks for a least one
         Add("status", (x, a) =>
         {
            var code = Str(x, a[0]).ToLowerInvariant();
            switch (code)
            {
               case "action": case "actionex": return 5;            // a backtest
               case "stocknum": return 0;
               case "barinrange": case "barintest":
               {
                  var r = new double[x.Count];
                  for (var i = Math.Max(0, x.World.TestStart); i < r.Length; i++) r[i] = 1;
                  return r;
               }
               case "firstbarinrange": case "firstbarintest":
               {
                  var r = new double[x.Count];
                  if (x.World.TestStart >= 0 && x.World.TestStart < r.Length) r[x.World.TestStart] = 1;
                  return r;
               }
               case "lastbarinrange": case "lastbarintest":
                  // the last bar of a test is known only when the test is over
                  x.World.Note($"[LAST-BAR] Status(\"{code}\") is never true while trading");
                  return new double[x.Count];
               // the range runs from the first bar of the test to the last bar there is, as in a run made on that day
               case "rangefromdate": return DayNumber(x.Bars.Start[Math.Clamp(x.World.TestStart, 0, x.Count - 1)]);
               case "rangetodate": return DayNumber(x.Bars.Start[x.Count - 1]);
               case "barvisible": return Maths.Fill(x.Count, 1);
               case "firstvisiblebar": case "firstvisiblebarindex": return 0;
               case "lastvisiblebar": case "lastvisiblebarindex": return x.Count - 1;
               case "redrawaction": return 0;
               case "buydelay": return x.Settings.BuyDelay;
               case "selldelay": return x.Settings.SellDelay;
               case "shortdelay": return x.Settings.ShortDelay;
               case "coverdelay": return x.Settings.CoverDelay;
            }
            if (code.StartsWith("px", StringComparison.Ordinal) || code.StartsWith("axis", StringComparison.Ordinal)) return 0;
            throw new AflException("unsupported", $"line {x.Line}: Status(\"{code}\")");
         });
         Add("foreign", (x, a) => Foreign(x, Str(x, a[0]), Opt(a, 1, "C")));
         Add("setforeign", (x, a) =>
         {
            var bars = Bars(x, Str(x, a[0])) ?? throw new AflException("data", $"line {x.Line}: no data for {Str(x, a[0])}");
            foreach (var (name, v) in new[] { ("o", bars.O), ("h", bars.H), ("l", bars.L), ("c", bars.C), ("v", bars.V), ("oi", bars.Oi) }) x.Put(name, v);
            x.Put("avg", Maths.Binary(x, "/", Maths.Binary(x, "+", Maths.Binary(x, "+", bars.H, bars.L, x.Line), bars.C, x.Line), 3, x.Line));
            return 1;
         });
         Add("restorepricearrays", (x, a) => { x.SetFrame(x.FrameSeconds, x.Prices()); return V.Null; });
         Add("relstrength", (x, a) => Maths.Binary(x, "/", P(x).C, Foreign(x, Str(x, a[0]), "C"), x.Line));
         Add("addtocomposite", (x, a) =>
         {
            // in a run over one symbol the composite holds this symbol's values
            var name = Str(x, a[1]);
            var v = x.Array(a[0]);
            foreach (var field in Str(x, a[2]).ToUpperInvariant())
            {
               if (field == 'X')
                  foreach (var f in "OHLC") x.Composites[name + "|" + f] = (double[])v.Clone();
               else
                  x.Composites[name + "|" + field] = (double[])v.Clone();
            }
            x.World.Note("[COMPOSITE] a composite over a watch list holds this one symbol");
            return V.Null;
         });
         Add("timeframeset", (x, a) =>
         {
            if (x.FrameSeconds != 0) throw new AflException("runtime", $"line {x.Line}: TimeFrameSet() without TimeFrameRestore()");
            var seconds = (int)Num(x, a, 0, "the interval");
            x.SetFrame(seconds, TimeFrames.Compress(x, seconds));
            return V.Null;
         });
         Add("timeframerestore", (x, a) => { x.SetFrame(0, null); return V.Null; });
         Add("timeframecompress", (x, a) => TimeFrames.Compress(x, x.Array(a[0]), (int)Num(x, a, 1, "the interval"), (int)Num(x, a, 2, 0.0)));
         Add("timeframeexpand", (x, a) => TimeFrames.Expand(x, x.Array(a[0]), (int)Num(x, a, 1, "the interval"), (int)Num(x, a, 2, 0.0)));
         Add("timeframegetprice", (x, a) =>
         {
            var field = Str(x, a[0]).ToUpperInvariant();
            var seconds = (int)Num(x, a, 1, "the interval");
            var bars = TimeFrames.Compress(x, seconds);
            var v = field == "O" ? bars.O : field == "H" ? bars.H : field == "L" ? bars.L : field == "C" ? bars.C : field == "V" ? bars.V : bars.Oi;
            return TimeFrames.Expand(x, Maths.Ref(x, v, Num(x, a, 2, 0.0)), seconds, (int)Num(x, a, 3, 0.0));
         });
      }

      private static AflBars Bars(Interp x, string symbol) =>
         string.Equals(symbol, x.World.Symbol, StringComparison.OrdinalIgnoreCase) || symbol.Length == 0 ? x.Bars : x.World.Foreign(symbol);

      private static V Foreign(Interp x, string symbol, V field)
      {
         var f = char.ToUpperInvariant((Str(x, field) + " ")[0]);
         if (x.Composites.TryGetValue(symbol + "|" + f, out var composite)) return composite;
         var bars = Bars(x, symbol);
         if (bars == null && x.Scan)
         {
            var empty = new double[x.Count];
            Array.Fill(empty, double.NaN);
            return empty;
         }
         if (bars == null)
            throw new AflException(symbol.StartsWith('~') && !x.Scanned ? "composite" : "data", $"line {x.Line}: no data for {symbol}");
         switch (f)
         {
            case 'O': return bars.O;
            case 'H': return bars.H;
            case 'L': return bars.L;
            case 'V': return bars.V;
            case 'I': return bars.Oi;
            default: return bars.C;
         }
      }

      private static void Backtest()
      {
         Add("optimize", (x, a) => Parameter(x, a, a[1]));
         Add("param", (x, a) => Parameter(x, a, a[1]));
         Add("paramtoggle", (x, a) => Parameter(x, a, Opt(a, 2, 0)));
         Add("paramstr", (x, a) => Parameter(x, a, a[1]));
         Add("paramlist", (x, a) =>
         {
            var preset = Opt(a, 2, 0);
            if (preset.IsText) return Parameter(x, a, preset);
            var items = Str(x, a[1]).Split('|', ',');
            return Parameter(x, a, items[Math.Clamp((int)preset.N, 0, items.Length - 1)]);
         });
         Add("paramfield", (x, a) =>
         {
            var p = P(x);
            switch ((int)Num(x, a, 1, 3.0))
            {
               case 0: return p.O;
               case 1: return p.H;
               case 2: return p.L;
               case 4: return x.Price("avg");
               case 5: return p.V;
               case 6: return p.Oi;
               default: return p.C;                               // the close; the values of other indicators exist in a chart only
            }
         });
         Add("paramtime", (x, a) =>
         {
            var parts = Str(x, a[1]).Split(':');
            double n = 0;
            for (var i = 0; i < 3; i++) n = n * 100 + (i < parts.Length ? double.Parse(parts[i], CultureInfo.InvariantCulture) : 0);
            return n;
         });
         Add("paramdate", (x, a) => DateTime.TryParse(Str(x, a[1]), CultureInfo.InvariantCulture, DateTimeStyles.None, out var t)
            ? (t.Year - 1900) * 10000 + t.Month * 100 + t.Day : double.NaN);
         Add("settradedelays", (x, a) =>
         {
            var d = new int[4];
            for (var i = 0; i < 4; i++) d[i] = (int)Num(x, a, i, "a trade delay");
            (x.Settings.BuyDelay, x.Settings.SellDelay, x.Settings.ShortDelay, x.Settings.CoverDelay) = (d[0], d[1], d[2], d[3]);
            return V.Null;
         });
         Add("setoption", (x, a) =>
         {
            if (a[1].IsNumber) x.Settings.Options[Str(x, a[0])] = a[1].N;
            return V.Null;
         });
         Add("getoption", (x, a) =>
         {
            var name = Str(x, a[0]).ToLowerInvariant();
            var preset = name == "initialequity" ? 10000 : name == "accountmargin" ? 100 : name == "maxopenpositions" ? 1
               : name == "allowsamebarexit" || name == "reversesignalforcesexit" ? 1 : 0;
            return x.Settings.Option(name, preset);
         });
         Add("setbacktestmode", (x, a) =>
         {
            x.Settings.Mode = (int)Num(x, a, 0, "the mode");
            if (x.Settings.Mode == 5) throw new AflException("refused", $"line {x.Line}: the rotational mode chooses among many symbols");
            return V.Null;
         });
         Refuse("chooses among many symbols", "enablerotationaltrading");
         Add("setpositionsize", (x, a) =>
         {
            // [SIZE-CODE] the ranges of PositionSize: above 0 money, -100..0 percent of the equity, -2000..-1000 percent of
            // the position, below -2000 shares
            var size = a[0];
            if (a[1].IsArray || a[1].N == 0)
            {
               // one method per bar; 0 leaves the size of the bar as it is
               double[] how = x.Array(a[1]), amount = x.Array(size), now = x.Array(x.Program.Globals.ContainsKey("positionsize") || !x.Settings.SizeSet ? x.Get("positionsize") : x.Settings.Size);
               var r = New(x, i => (int)how[i] == 1 ? amount[i] : (int)how[i] == 2 ? -amount[i] : (int)how[i] == 3 ? -1000 - amount[i] : (int)how[i] == 4 ? -2000 - amount[i] : now[i]);
               x.Settings.SizeSet = true;
               x.Settings.Size = r;
               x.Put("positionsize", r);
               return (double[])r.Clone();
            }
            var method = (int)Num(x, a, 1, "the method");
            V coded = method == 1 ? size : method == 2 ? Maths.Binary(x, "-", 0, size, x.Line)
               : method == 3 ? Maths.Binary(x, "-", -1000, size, x.Line) : method == 4 ? Maths.Binary(x, "-", -2000, size, x.Line)
               : throw new AflException("runtime", $"line {x.Line}: SetPositionSize() with method {method}");
            x.Settings.SizeSet = true;
            x.Settings.Size = coded;
            x.Put("positionsize", coded);
            return coded;
         });
         Add("applystop", (x, a) =>
         {
            var type = (int)Num(x, a, 0, "the stop type");
            var mode = (int)Num(x, a, 1, "the stop mode");
            if (type < 0 || type > 3) throw new AflException("runtime", $"line {x.Line}: ApplyStop() with type {type}");
            x.Settings.Stops[type] = mode == 0 ? null : new AflStop
            {
               Type = type, Mode = mode, Amount = x.Array(a[2]), ExitAtStop = (int)Last(x, Opt(a, 3, 0)), Volatile = Num(x, a, 4, 0.0) != 0,
               ReEntryDelay = (int)Num(x, a, 5, 0.0), ValidFrom = (int)Num(x, a, 6, 0.0), ValidTo = (int)Num(x, a, 7, -1.0),
            };
            return V.Null;
         });
         Add("equity", (x, a) =>
         {
            var flags = (int)Num(x, a, 0, 0.0);
            return BarBacktest.OfFormula(x, flags);
         });
         Refuse("belongs to the platform's custom backtest", "getbacktesterobject");
         Refuse("needs the platform's scripting host", "enablescript", "createobject", "createstaticobject", "callfunction");
         Refuse("needs lists of symbols the platform keeps", "categorygetsymbols", "categorycreate", "insp100", "innasdaq100", "indow30");
         Refuse("trades through the platform's broker interface", "getextradata", "gettradinginterface");
      }

      private static V Parameter(Interp x, V[] a, V preset)
      {
         var given = x.World.Parameter(Str(x, a[0]));
         if (given == null) return preset;
         return preset.IsText ? given : double.Parse(given, NumberStyles.Float, CultureInfo.InvariantCulture);
      }

      private static void Texts()
      {
         Func<Interp, V[], V> number = (x, a) => Maths.Text(Last(x, a[0]));
         Add("writeval", number);
         Add("numtostr", number);
         Add("writeif", (x, a) => Maths.On(Last(x, a[0])) ? a[1] : a[2]);
         Add("strtonum", (x, a) => double.TryParse(Str(x, a[0]), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : 0);
         Add("strlen", (x, a) => Str(x, a[0]).Length);
         Add("strleft", (x, a) => { var s = Str(x, a[0]); return s.Substring(0, Math.Clamp((int)Num(x, a, 1, "a length"), 0, s.Length)); });
         Add("strright", (x, a) => { var s = Str(x, a[0]); return s.Substring(s.Length - Math.Clamp((int)Num(x, a, 1, "a length"), 0, s.Length)); });
         Add("strmid", (x, a) =>
         {
            var s = Str(x, a[0]);
            var from = Math.Clamp((int)Num(x, a, 1, "a start"), 0, s.Length);
            return s.Substring(from, Math.Clamp((int)Num(x, a, 2, "a length"), 0, s.Length - from));
         });
         Add("strfind", (x, a) => Str(x, a[0]).IndexOf(Str(x, a[1]), StringComparison.Ordinal) + 1);
         Add("strextract", (x, a) =>
         {
            var parts = Str(x, a[0]).Split(a.Length > 2 ? (char)(int)Num(x, a, 2, 44.0) : ',');
            var i = (int)Num(x, a, 1, "an item");
            if (i < 0) i += parts.Length;
            return i >= 0 && i < parts.Length ? parts[i] : "";
         });
         Add("strtoupper", (x, a) => Str(x, a[0]).ToUpperInvariant());
         Add("strtolower", (x, a) => Str(x, a[0]).ToLowerInvariant());
         Add("strreplace", (x, a) => Str(x, a[0]).Replace(Str(x, a[1]), Str(x, a[2])));
         Add("strformat", (x, a) =>
         {
            // the text only shows: the arguments follow the pattern
            var r = new StringBuilder(Str(x, a[0]));
            foreach (var v in a.Skip(1)) r.Append(' ').Append(Maths.Text(x, v));
            return r.ToString();
         });
         Add("datetimetostr", (x, a) => new DateTime(1900, 1, 1).AddSeconds(Nz(Last(x, a[0]))).ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture));
      }

      private static double Nz(double v) => double.IsNaN(v) ? 0 : v;

      private static void Nothing()
      {
         Silent(V.Null, "plot", "plotohlc", "plotshapes", "plottext", "plotgrid", "plotforeign", "plotvapoverlay", "printf", "_trace", "_tracef",
                "say", "_n", "_section_begin", "_section_end", "addcolumn", "addtextcolumn", "addsummaryrows", "addmultitextcolumn", "addrow",
                "setchartoptions", "setchartbkcolor", "setchartbkgradientfill", "setbarfillcolor", "setsortcolumns", "setbarsrequired",
                "setformulaname", "alertif", "playsound", "error", "requesttimedrefresh", "setcustombacktestproc", "optimizersetengine",
                "optimizersetoption", "fclose", "fputs", "popupwindow", "showwindow", "enabletextoutput",
                "gfxselectpen", "gfxselectfont", "gfxselectsolidbrush", "gfxsetbkmode", "gfxsetbkcolor", "gfxsettextcolor", "gfxsettextalign",
                "gfxtextout", "gfxdrawtext", "gfxrectangle", "gfxroundrect", "gfxlineto", "gfxmoveto", "gfxgradientrect", "gfxfillsolidrect",
                "gfxsetoverlaymode", "gfxsetzorder", "gfxsetcoordsmode", "gfxcircle", "gfxellipse", "gfxpolygon", "gfxpolyline");
         Silent(0, "paramcolor", "paramstyle", "paramtrigger", "getpricestyle", "getcharttype", "colorhsb", "colorrgb", "colorblend", "fopen",
                "getcursormousebuttons", "getcursorxposition", "getcursoryposition", "getchartid", "getchartbkcolor", "getasynckeystate");
         Silent("", "encodecolor", "_section_name", "_default_name", "_param_values", "getlasterror", "fgets");
      }
   }

   /// <summary>Bars of a longer interval inside a formula. A compressed array keeps the length of the others: its values
   /// stand at the end, empty elements before them [COMPRESSED-RIGHT].</summary>
   internal static class TimeFrames
   {
      /// <summary>The number of the longer bar a time lies in.</summary>
      private static long Bucket(DateTime t, int seconds)
      {
         if (seconds == 432001) return (t.Date - new DateTime(1900, 1, 1)).Days / 7;                 // 1 January 1900 was a Monday
         if (seconds == 2160001) return t.Year * 12L + t.Month;
         if (seconds == 6480001) return t.Year * 4L + (t.Month - 1) / 3;
         if (seconds == 25920001) return t.Year;
         if (seconds <= 0) return -1;
         var days = (long)(t.Date - new DateTime(1900, 1, 1)).Days;
         // longer than a day: whole days; shorter: from midnight on
         return seconds >= 86400 ? days / (seconds / 86400) : days * 100000 + (long)t.TimeOfDay.TotalSeconds / seconds;
      }

      private static long[] Buckets(Interp x, int seconds)
      {
         if (seconds < x.World.Interval && seconds < 86400)
            throw new AflException("runtime", $"line {x.Line}: a time frame of {seconds} s from bars of {x.World.Interval} s");
         var r = new long[x.Count];
         for (var i = 0; i < r.Length; i++) r[i] = Bucket(x.Bars.Start[i], seconds);
         return r;
      }

      private static double[] Compress(Interp x, double[] a, long[] bucket, int mode)
      {
         var r = Maths.Fill(a.Length, double.NaN);
         var at = a.Length;
         for (var i = a.Length - 1; i >= 0; i--)
         {
            if (i == a.Length - 1 || bucket[i] != bucket[i + 1]) r[--at] = a[i];
            else if (!double.IsNaN(a[i]))
               r[at] = mode == 1 || double.IsNaN(r[at]) ? a[i] : mode == 2 ? Math.Max(r[at], a[i]) : mode == 3 ? Math.Min(r[at], a[i])
                  : mode == 4 ? r[at] + a[i] : r[at];
         }
         return r;
      }

      public static double[] Compress(Interp x, double[] a, int seconds, int mode) => Compress(x, a, Buckets(x, seconds), mode);

      public static AflBars Compress(Interp x, int seconds)
      {
         var b = Buckets(x, seconds);
         var start = new DateTime[x.Count];
         var at = x.Count;
         for (var i = x.Count - 1; i >= 0; i--)
         {
            if (i == x.Count - 1 || b[i] != b[i + 1]) at--;
            start[at] = x.Bars.Start[i];
         }
         return new AflBars
         {
            O = Compress(x, x.Bars.O, b, 1), H = Compress(x, x.Bars.H, b, 2), L = Compress(x, x.Bars.L, b, 3), C = Compress(x, x.Bars.C, b, 0),
            V = Compress(x, x.Bars.V, b, 4), Oi = Compress(x, x.Bars.Oi, b, 0), Start = start,
         };
      }

      public static double[] Expand(Interp x, double[] a, int seconds, int mode)
      {
         var b = Buckets(x, seconds);
         var r = Maths.Fill(a.Length, double.NaN);
         var at = a.Length;
         for (var i = a.Length - 1; i >= 0; i--)
         {
            var ends = i == a.Length - 1 || b[i] != b[i + 1];
            if (ends) at--;
            // [EXPAND-LAST] a longer bar's value stands from its last bar on; the newest bar ends it only when the next one
            // lies in another longer bar
            if (i == a.Length - 1) ends = Bucket(x.World.NextStart, seconds) != b[i];
            r[i] = mode == 1 || ends ? a[at] : mode == 2 || at == 0 ? double.NaN : a[at - 1];
         }
         if (mode == 1) x.World.Note("[FORWARD-REF] TimeFrameExpand with expandFirst shows a longer bar before it is over");
         return r;
      }
   }
}
