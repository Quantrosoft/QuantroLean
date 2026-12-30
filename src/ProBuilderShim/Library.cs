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

namespace QuantroLean.ProBuilderShim
{
   /// <summary>The words and functions of the platform's language, after its public documentation. A function the platform has
   /// and this table lacks ends the run with its name; nothing is approximated.</summary>
   internal static class Library
   {
      /// <summary>Words with one value per bar.</summary>
      private static readonly HashSet<string> s_words = new HashSet<string>
      {
         "open", "high", "low", "close", "volume", "customclose", "typicalprice", "medianprice", "weightedclose", "totalprice", "range",
         "barindex", "intradaybarindex", "time", "opentime", "date", "opendate", "year", "month", "day", "dayofweek", "opendayofweek",
         "hour", "minute", "openhour", "openminute", "pointsize", "pointvalue", "pipsize", "pipvalue", "ticksize", "true", "false",
         "onmarket", "longonmarket", "shortonmarket", "countofposition", "countoflongshares", "countofshortshares", "longtriggered",
         "shorttriggered", "positionprice", "strategyprofit", "openday", "openmonth", "openyear", "undefined",
         "currenttime", "currentyear", "currentmonth", "currentday", "currentdayofweek", "currenthour", "currentminute", "gettimeframe",
      };

      /// <summary>name -> (parameters in brackets at most, defaults; arguments in parentheses at least, at most).</summary>
      private static readonly Dictionary<string, (double[] Defaults, int Min, int Max)> s_functions =
         new Dictionary<string, (double[], int, int)>
      {
         // [n](price)
         ["average"] = (new[] { double.NaN, 0 }, 0, 1), ["exponentialaverage"] = (new[] { double.NaN }, 0, 1),
         ["weightedaverage"] = (new[] { double.NaN }, 0, 1), ["wilderaverage"] = (new[] { double.NaN }, 0, 1),
         ["highest"] = (new[] { double.NaN }, 0, 1), ["lowest"] = (new[] { double.NaN }, 0, 1), ["summation"] = (new[] { double.NaN }, 0, 1),
         ["std"] = (new[] { double.NaN }, 0, 1), ["bollingerup"] = (new[] { 20.0, 2 }, 0, 1), ["bollingerdown"] = (new[] { 20.0, 2 }, 0, 1),
         ["rsi"] = (new[] { 14.0 }, 0, 1), ["cci"] = (new[] { 20.0 }, 0, 1), ["momentum"] = (new[] { 12.0 }, 0, 1), ["roc"] = (new[] { 12.0 }, 0, 1),
         ["macd"] = (new[] { 12.0, 26, 9 }, 0, 1), ["macdline"] = (new[] { 12.0, 26, 9 }, 0, 1), ["macdsignal"] = (new[] { 12.0, 26, 9 }, 0, 1),
         ["averagetruerange"] = (new[] { 14.0 }, 0, 1), ["stochastic"] = (new[] { 14.0, 3 }, 0, 1), ["supertrend"] = (new[] { 3.0, 10 }, 0, 1),
         ["tema"] = (new[] { double.NaN }, 0, 1), ["dema"] = (new[] { double.NaN }, 0, 1),
         ["linearregression"] = (new[] { double.NaN }, 0, 1), ["linearregressionslope"] = (new[] { double.NaN }, 0, 1),
         ["bollingerbandwidth"] = (new[] { 20.0 }, 0, 1), ["smi"] = (new[] { 14.0, 3, 5 }, 0, 1), ["williams"] = (new[] { 14.0 }, 0, 1),
         ["sar"] = (new[] { 0.02, 0.02, 0.2 }, 0, 1), ["adx"] = (new[] { 14.0 }, 0, 1), ["adxr"] = (new[] { 14.0 }, 0, 1),
         ["diplus"] = (new[] { 14.0 }, 0, 1), ["diminus"] = (new[] { 14.0 }, 0, 1), ["di"] = (new[] { 14.0 }, 0, 1),
         // (price) and plain mathematics
         ["obv"] = (Array.Empty<double>(), 0, 1), ["cumsum"] = (Array.Empty<double>(), 1, 1), ["tr"] = (Array.Empty<double>(), 0, 1),
         ["min"] = (Array.Empty<double>(), 2, 2), ["max"] = (Array.Empty<double>(), 2, 2), ["abs"] = (Array.Empty<double>(), 1, 1),
         ["round"] = (Array.Empty<double>(), 1, 2), ["floor"] = (Array.Empty<double>(), 1, 2), ["ceil"] = (Array.Empty<double>(), 1, 2),
         ["sgn"] = (Array.Empty<double>(), 1, 1), ["square"] = (Array.Empty<double>(), 1, 1), ["sqrt"] = (Array.Empty<double>(), 1, 1),
         ["log"] = (Array.Empty<double>(), 1, 1), ["exp"] = (Array.Empty<double>(), 1, 1), ["pow"] = (Array.Empty<double>(), 2, 2),
         ["cos"] = (Array.Empty<double>(), 1, 1), ["sin"] = (Array.Empty<double>(), 1, 1), ["tan"] = (Array.Empty<double>(), 1, 1),
         ["acos"] = (Array.Empty<double>(), 1, 1), ["asin"] = (Array.Empty<double>(), 1, 1), ["atan"] = (Array.Empty<double>(), 1, 1),
         // the strategy and the day
         ["tradeprice"] = (Array.Empty<double>(), 0, 1), ["tradeindex"] = (Array.Empty<double>(), 0, 1),
         ["positionperf"] = (Array.Empty<double>(), 0, 1), ["dopen"] = (Array.Empty<double>(), 0, 1), ["dhigh"] = (Array.Empty<double>(), 0, 1),
         ["dlow"] = (Array.Empty<double>(), 0, 1), ["dclose"] = (Array.Empty<double>(), 0, 1),
      };

      /// <summary>Words of the language's grammar: no value.</summary>
      public static readonly HashSet<string> Reserved = new HashSet<string>
      {
         "if", "then", "else", "elsif", "endif", "for", "to", "downto", "do", "next", "while", "wend", "once", "defparam", "at", "market",
         "limit", "stop", "set", "target", "buy", "sell", "sellshort", "exitshort", "and", "or", "xor", "not", "mod", "crosses", "over",
         "under", "return", "call", "quit", "break", "continue", "as", "timeframe", "updateonclose", "coloured", "colored", "style", "graph", "graphonprice",
      };

      /// <summary>Made of the bar's high, low and close: another price in their parentheses is refused.</summary>
      private static readonly HashSet<string> s_ofTheBar = new HashSet<string> { "sar", "adx", "adxr", "diplus", "diminus", "di" };

      public static bool IsWord(string name) => s_words.Contains(name);
      public static bool IsFunction(string name) => s_functions.ContainsKey(name);
      public static bool HasParameters(string name) => s_functions[name].Defaults.Length > 0;

      public static void Check(Func f)
      {
         var (defaults, min, max) = s_functions[f.Name];
         if (f.Params.Count > defaults.Length || f.Args.Count < min || f.Args.Count > max)
            throw new PrtException("unsupported", $"line {f.Line}: {f.Name} with {f.Params.Count} parameters and {f.Args.Count} values");
         if (f.Params.Count == 0 && defaults.Length > 0 && double.IsNaN(defaults[0]))
            throw new PrtException("syntax", $"line {f.Line}: {f.Name} without its number of bars");
         if (s_ofTheBar.Contains(f.Name) && f.Args.Count == 1 && !(f.Args[0] is Word { Name: "close" }))
            throw new PrtException("unsupported", $"line {f.Line}: {f.Name} of another price than the close");
      }

      public static double Call(Func f, double[] given, double[] x, IPrtWorld world, int frame, bool closing)
      {
         var defaults = s_functions[f.Name].Defaults;
         double P(int i) => i < given.Length ? given[i] : defaults[i];
         int N(int i)
         {
            var v = P(i);
            if (v >= 1) return (int)v;
            if (closing) return 1;
            // [FIRST-BAR] a length the program sets below the call is still 0 when the first bar comes by
            if (f.X.Count == 0 && v == 0) return 1;
            throw new PrtException("runtime", $"line {f.Line}: {f.Name} over {v} bars");
         }
         // the number behind TRADEPRICE, DOPEN ...: 1 (the last trade) or 0 (today, the running position)
         int Which(int without) => x.Length > 0 ? (int)x[0] : without;
         var v0 = f.NowX;
         var count = f.X.Count + 1;                                // bars so far, this one included
         double At(int back) => back == 0 ? v0 : f.X[f.X.Count - back];
         double Window(int n, Func<double, int, double> add, double start)
         {
            var r = start;
            for (var i = 0; i < Math.Min(n, count); i++) r += add(At(i), i);
            return r;
         }
         double Mean(int n) => Window(n, (v, _) => v, 0) / Math.Min(n, count);
         double Deviation(int n)
         {
            var mean = Mean(n);
            return Math.Sqrt(Window(n, (v, _) => (v - mean) * (v - mean), 0) / Math.Min(n, count));
         }
         // the recursive averages: state k of the call holds the average, begun with its first value
         double Exponential(int k, double v, int n) => f.Now[k] = count == 1 ? v : f.Prev[k] + 2.0 / (n + 1) * (v - f.Prev[k]);
         double Wilder(int k, double v, int n, int seen) => f.Now[k] = f.Prev[k] + (v - f.Prev[k]) / Math.Min(n, Math.Max(1, seen));
         double Weighted(int n)
         {
            n = Math.Min(n, count);
            return Window(n, (v, i) => v * (n - i), 0) / (n * (n + 1) / 2.0);
         }
         double high = world.Word("high", frame), low = world.Word("low", frame);
         // slot 7 of the state: the close of the bar before, for the true range
         double TrueRange()
         {
            f.Now[7] = world.Word("close", frame);
            return count == 1 ? high - low : Math.Max(high, f.Prev[7]) - Math.Min(low, f.Prev[7]);
         }

         // the plain least-squares line over the last n values: its slope a bar, and its value on the running bar
         (double Slope, double End) Line(int n)
         {
            n = Math.Min(n, count);
            double mean = Mean(n), middle = (n - 1) / 2.0, xy = 0, xx = 0;
            for (var i = 0; i < n; i++) { var d = n - 1 - i - middle; xy += d * (At(i) - mean); xx += d * d; }
            var slope = xx == 0 ? 0 : xy / xx;
            return (slope, mean + slope * middle);
         }
         (double Top, double Bottom) Channel(int n)
         {
            double top = high, bottom = low;
            for (var i = 1; i < Math.Min(n, count); i++)
            {
               top = Math.Max(top, world.Of("highback", i, frame));
               bottom = Math.Min(bottom, world.Of("lowback", i, frame));
            }
            return (top, bottom);
         }
         // Wilder's directional movement. State: 0 the true range, 1 and 2 the two movements, 3 the ADX, 5 and 6 the high and the
         // low of the bar before, 7 its close
         (double Plus, double Minus, double Adx) Directional(int n)
         {
            var range = TrueRange();
            (f.Now[5], f.Now[6]) = (high, low);
            if (count == 1) return (0, 0, 0);
            double up = high - f.Prev[5], down = f.Prev[6] - low;
            var mean = Wilder(0, range, n, count - 1);
            var plus = Wilder(1, up > down && up > 0 ? up : 0, n, count - 1);
            var minus = Wilder(2, down > up && down > 0 ? down : 0, n, count - 1);
            (plus, minus) = mean == 0 ? (0, 0) : (100 * plus / mean, 100 * minus / mean);
            return (plus, minus, Wilder(3, plus + minus == 0 ? 0 : 100 * Math.Abs(plus - minus) / (plus + minus), n, count - 1));
         }

         switch (f.Name)
         {
            case "average":
               switch ((int)P(1))
               {
                  case 0: return Mean(N(0));
                  case 1: return Exponential(0, v0, N(0));
                  case 2: return Weighted(N(0));
                  case 3: return Wilder(0, v0, N(0), count);
                  default: throw new PrtException("unsupported", $"line {f.Line}: Average of type {P(1)}");
               }
            case "exponentialaverage": return Exponential(0, v0, N(0));
            case "weightedaverage": return Weighted(N(0));
            case "wilderaverage": return Wilder(0, v0, N(0), count);
            case "highest": { var r = v0; for (int i = 1, n = Math.Min(N(0), count); i < n; i++) r = Math.Max(r, At(i)); return r; }
            case "lowest": { var r = v0; for (int i = 1, n = Math.Min(N(0), count); i < n; i++) r = Math.Min(r, At(i)); return r; }
            case "summation": return Window(N(0), (v, _) => v, 0);
            case "std": return Deviation(N(0));
            case "bollingerup": return Mean(N(0)) + P(1) * Deviation(N(0));
            case "bollingerdown": return Mean(N(0)) - P(1) * Deviation(N(0));
            case "rsi":
            {
               if (count == 1) return 50;
               var d = v0 - At(1);
               var up = Wilder(0, Math.Max(d, 0), N(0), count - 1);
               var down = Wilder(1, Math.Max(-d, 0), N(0), count - 1);
               return up + down == 0 ? 50 : 100 * up / (up + down);
            }
            case "cci":
            {
               var n = N(0);
               var mean = Mean(n);
               var spread = Window(n, (v, _) => Math.Abs(v - mean), 0) / Math.Min(n, count);
               return spread == 0 ? 0 : (v0 - mean) / (0.015 * spread);
            }
            case "momentum": return v0 - At(Math.Min(N(0), count - 1));
            case "roc": { var then = At(Math.Min(N(0), count - 1)); return then == 0 ? double.NaN : 100 * (v0 - then) / then; }
            case "macd":
            case "macdline":
            case "macdsignal":
            {
               var line = Exponential(0, v0, N(0)) - Exponential(1, v0, N(1));
               var signal = Exponential(2, line, N(2));
               return f.Name == "macdline" ? line : f.Name == "macdsignal" ? signal : line - signal;
            }
            case "tr": return TrueRange();
            case "averagetruerange": return Wilder(0, TrueRange(), N(0), count);
            case "stochastic":
            {
               // the raw value over n bars, smoothed over k; X holds the raw values instead of the price
               var (top, bottom) = Channel(N(0));
               f.NowX = v0 = top == bottom ? 50 : 100 * (v0 - bottom) / (top - bottom);
               return Mean(N(1));
            }
            case "supertrend": return SuperTrend(f, P(0), Wilder(0, TrueRange(), N(1), count), (high + low) / 2, world.Word("close", frame), count == 1);
            case "tema":
            {
               double a = Exponential(0, v0, N(0)), b = Exponential(1, a, N(0));
               return 3 * (a - b) + Exponential(2, b, N(0));
            }
            case "dema": { var a = Exponential(0, v0, N(0)); return 2 * a - Exponential(1, a, N(0)); }
            case "linearregression": return Line(N(0)).End;
            case "linearregressionslope": return Line(N(0)).Slope;
            case "bollingerbandwidth": return 4 * Deviation(N(0));
            case "williams": { var (top, bottom) = Channel(N(0)); return top == bottom ? -50 : -100 * (top - v0) / (top - bottom); }
            case "smi":
            {
               // the distance from the middle of the range over half the range, both smoothed twice
               var (top, bottom) = Channel(N(0));
               var distance = Exponential(1, Exponential(0, v0 - (top + bottom) / 2, N(1)), N(2));
               var half = Exponential(3, Exponential(2, (top - bottom) / 2, N(1)), N(2));
               return half == 0 ? 0 : 100 * distance / half;
            }
            case "diplus": return Directional(N(0)).Plus;
            case "diminus": return Directional(N(0)).Minus;
            case "di": { var (plus, minus, _) = Directional(N(0)); return plus - minus; }
            case "adx": return Directional(N(0)).Adx;
            case "adxr":
            {
               // X holds the ADX instead of the price
               f.NowX = v0 = Directional(N(0)).Adx;
               return (v0 + At(Math.Min(N(0), count - 1))) / 2;
            }
            case "sar": return Parabolic(f, P(0), P(1), P(2), high, low, count == 1);
            case "obv":
               return f.Now[0] = count == 1 ? 0 : f.Prev[0] + Math.Sign(v0 - At(1)) * world.Word("volume", frame);
            case "cumsum": return f.Now[0] = (count == 1 ? 0 : f.Prev[0]) + v0;
            case "min": return Math.Min(x[0], x[1]);
            case "max": return Math.Max(x[0], x[1]);
            case "abs": return Math.Abs(v0);
            case "sgn": return double.IsNaN(v0) ? v0 : Math.Sign(v0);
            case "square": return v0 * v0;
            case "sqrt": return Math.Sqrt(v0);
            case "log": return Math.Log(v0);
            case "exp": return Math.Exp(v0);
            case "pow": return Math.Pow(x[0], x[1]);
            case "round": return Digits(x, v => Math.Round(v, MidpointRounding.AwayFromZero));
            case "floor": return Digits(x, Math.Floor);
            case "ceil": return Digits(x, Math.Ceiling);
            // the platform's angles are degrees
            case "cos": return Math.Cos(v0 * Math.PI / 180);
            case "sin": return Math.Sin(v0 * Math.PI / 180);
            case "tan": return Math.Tan(v0 * Math.PI / 180);
            case "acos": return Math.Acos(v0) * 180 / Math.PI;
            case "asin": return Math.Asin(v0) * 180 / Math.PI;
            case "atan": return Math.Atan(v0) * 180 / Math.PI;
            case "tradeprice":
            case "tradeindex": return world.Of(f.Name, Which(1), frame);
            case "positionperf":
            case "dopen":
            case "dhigh":
            case "dlow":
            case "dclose": return world.Of(f.Name, Which(0), frame);
            default: throw new InvalidOperationException(f.Name);
         }
      }

      private static double Digits(double[] x, Func<double, double> f)
      {
         var scale = x.Length > 1 ? Math.Pow(10, x[1]) : 1;
         return f(x[0] * scale) / scale;
      }

      /// <summary>Wilder's stop and reverse: it moves towards the extreme of the trend by a factor that grows with every new extreme,
      /// never into the two bars before, and changes the side when a bar reaches it. State: 0 the value, 1 the extreme, 2 the
      /// factor, 3 the trend, 4 to 7 the highs and lows of the two bars before.</summary>
      private static double Parabolic(Func f, double begin, double step, double limit, double high, double low, bool first)
      {
         double[] p = f.Prev, s = f.Now;
         if (first)
         {
            (s[0], s[1], s[2], s[3]) = (low, high, begin, 1);
            (s[4], s[5], s[6], s[7]) = (high, low, high, low);
            return low;
         }
         double value = p[0] + p[2] * (p[1] - p[0]), extreme = p[1], factor = p[2], trend = p[3];
         value = trend > 0 ? Math.Min(value, Math.Min(p[5], p[7])) : Math.Max(value, Math.Max(p[4], p[6]));
         if (trend > 0 ? low < value : high > value)
         {
            value = trend > 0 ? Math.Max(extreme, Math.Max(high, p[4])) : Math.Min(extreme, Math.Min(low, p[5]));
            trend = -trend;
            extreme = trend > 0 ? high : low;
            factor = begin;
         }
         else if (trend > 0 ? high > extreme : low < extreme)
         {
            extreme = trend > 0 ? high : low;
            factor = Math.Min(limit, factor + step);
         }
         (s[0], s[1], s[2], s[3]) = (value, extreme, factor, trend);
         (s[4], s[5], s[6], s[7]) = (high, low, p[4], p[5]);
         return value;
      }

      /// <summary>The two bands around the middle of the bar at m average true ranges; the lower one only rises while the trend is
      /// up, the upper one only falls while it is down, and a close beyond the band of the bar before turns the trend. State:
      /// 1 the lower band, 2 the upper band, 3 the trend.</summary>
      private static double SuperTrend(Func f, double m, double range, double middle, double close, bool first)
      {
         double lower = middle - m * range, upper = middle + m * range;
         var trend = first ? 1 : close > f.Prev[2] ? 1 : close < f.Prev[1] ? -1 : f.Prev[3];
         if (!first && trend > 0 && f.Prev[3] > 0) lower = Math.Max(lower, f.Prev[1]);
         if (!first && trend < 0 && f.Prev[3] < 0) upper = Math.Min(upper, f.Prev[2]);
         f.Now[1] = lower;
         f.Now[2] = upper;
         f.Now[3] = trend;
         return trend > 0 ? lower : upper;
      }
   }
}
