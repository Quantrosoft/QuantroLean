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
         "shorttriggered", "positionprice", "strategyprofit",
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
         "under", "return", "call", "quit", "break", "continue", "as", "coloured", "colored", "style", "graph", "graphonprice",
      };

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
      }

      public static double Call(Func f, double[] given, double[] x, IPrtWorld world, bool closing)
      {
         var defaults = s_functions[f.Name].Defaults;
         double P(int i) => i < given.Length ? given[i] : defaults[i];
         int N(int i)
         {
            var v = P(i);
            if (v >= 1) return (int)v;
            if (closing) return 1;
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
         double high = world.Word("high"), low = world.Word("low");
         // slot 7 of the state: the close of the bar before, for the true range
         double TrueRange()
         {
            f.Now[7] = world.Word("close");
            return count == 1 ? high - low : Math.Max(high, f.Prev[7]) - Math.Min(low, f.Prev[7]);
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
               var n = N(0);
               double top = world.Word("high"), bottom = world.Word("low");
               for (var i = 1; i < Math.Min(n, count); i++)
               {
                  top = Math.Max(top, world.Of("highback", i));
                  bottom = Math.Min(bottom, world.Of("lowback", i));
               }
               f.NowX = v0 = top == bottom ? 50 : 100 * (v0 - bottom) / (top - bottom);
               return Mean(N(1));
            }
            case "supertrend": return SuperTrend(f, P(0), Wilder(0, TrueRange(), N(1), count), (high + low) / 2, world.Word("close"), count == 1);
            case "obv":
               return f.Now[0] = count == 1 ? 0 : f.Prev[0] + Math.Sign(v0 - At(1)) * world.Word("volume");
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
            case "tradeindex": return world.Of(f.Name, Which(1));
            case "positionperf":
            case "dopen":
            case "dhigh":
            case "dlow":
            case "dclose": return world.Of(f.Name, Which(0));
            default: throw new InvalidOperationException(f.Name);
         }
      }

      private static double Digits(double[] x, Func<double, double> f)
      {
         var scale = x.Length > 1 ? Math.Pow(10, x[1]) : 1;
         return f(x[0] * scale) / scale;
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
