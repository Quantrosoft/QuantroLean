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
   /// <summary>The rest of the platform's functions: indicators, statistics, static and dynamic variables, dates, texts and
   /// categories, after the function reference of the platform.</summary>
   internal static partial class Library
   {
      private static double[] New(Interp x, Func<int, double> f)
      {
         var r = new double[x.Count];
         for (var i = 0; i < r.Length; i++) r[i] = f(i);
         return r;
      }

      private static void More()
      {
         MoreMathematics();
         MoreIndicators();
         Statistics();
         Patterns();
         Variables();
         Dates();
         MoreTexts();
         Categories();
         Silent(V.Null, "plottextsetfont", "plotvapoverlaya", "xychartaddpoint", "xychartsetaxis", "threadsleep", "requestmousemoverefresh", "setgradientfill",
                "voicesetrate", "voicesetvolume", "voiceselect", "voicewaituntildone", "guisettext", "guisetvalue", "guisetvisible", "guisetcheck", "guienable",
                "guisetcolors", "guisetfont", "guisetrange", "guisendkeyevents", "gfxselectstockobject", "gfxselecthatchbrush", "gfxsetpixel", "gfxarc", "gfxchord",
                "gfxpie", "gfxdrawimage", "noteset", "clipboardset", "trimresultrows", "addrankcolumn", "setstopprecedence", "internetclose", "internetsetagent",
                "internetsetheaders", "internetsetoption");
         Silent(0, "guibutton", "guicheckbox", "guiedit", "guiradio", "guislider", "guidatetime", "guigetevent", "guigetcheck", "guigetvalue", "gfxgettextwidth",
                "voicecount", "fdelete", "fmkdir", "frmdir", "fgetstatus", "getperformancecounter", "getlastoserror", "millisec", "microsec",
                "internetopenurl", "internetpostrequest", "internetgetstatuscode", "sendemail", "shellexecute");      // nothing is reached from a backtest
         Silent(1, "feof");
         Silent("", "guigettext", "noteget", "clipboardget", "internetreadstring", "getformulapath", "fgetcwd", "fdir");
         Refuse("reads a database of its own", "odbcopendatabase", "odbcgetarray", "odbcgetarraysql", "odbcgetvalue", "odbcgetvaluesql", "odbcgettext", "odbcgettextsql");
         Refuse("ranks many symbols", "staticvargeneraterank", "staticvargenerateranks", "staticvargetrankedsymbols");
         Refuse("needs the quotes of the platform's broker interface", "getrtdata", "getrtdataforeign", "getextradataforeign", "getplaybackdatetime");
         Refuse("needs the figures of a whole exchange", "adline", "advissues", "advvolume", "decissues", "decvolume", "uncissues", "uncvolume", "trin");
         Refuse("needs lists of symbols the platform keeps", "getcategorysymbols", "categoryaddsymbol", "categoryremovesymbol", "categorysetname", "categoryfind");
      }

      private static void MoreMathematics()
      {
         Add("acos", (x, a) => Each(x, a[0], Math.Acos));
         Add("asin", (x, a) => Each(x, a[0], Math.Asin));
         Add("sinh", (x, a) => Each(x, a[0], Math.Sinh));
         Add("cosh", (x, a) => Each(x, a[0], Math.Cosh));
         Add("tanh", (x, a) => Each(x, a[0], Math.Tanh));
         Add("atan2", (x, a) => Each2(x, a[0], a[1], Math.Atan2));
         Add("safedivide", (x, a) =>
         {
            var other = Num(x, a, 2, double.NaN);
            return Each2(x, a[0], a[1], (u, v) => v == 0 ? other : u / v);
         });
         Add("almostequal", (x, a) => Each2(x, a[0], a[1], (u, v) => Math.Abs(u - v) <= 1e-6 * Math.Max(Math.Abs(u), Math.Abs(v)) ? 1 : 0));
         Add("remap", (x, a) =>
         {
            double i0 = Num(x, a, 1, "the input's low"), i1 = Num(x, a, 2, "the input's high"), o0 = Num(x, a, 3, "the output's low"), o1 = Num(x, a, 4, "the output's high");
            return Each(x, a[0], v => i1 == i0 ? double.NaN : o0 + (v - i0) * (o1 - o0) / (i1 - i0));
         });
         // [RANDOM-BY-BAR] a bar keeps its number when a later bar evaluates the formula again
         Func<Interp, double, int, double> dice = (x, seed, i) =>
         {
            var u = (ulong)x.Bars.Start[i].Ticks * 0x9E3779B97F4A7C15UL + (ulong)BitConverter.DoubleToInt64Bits(double.IsNaN(seed) ? x.Line : seed);
            u ^= u >> 30; u *= 0xBF58476D1CE4E5B9UL; u ^= u >> 27; u *= 0x94D049BB133111EBUL; u ^= u >> 31;
            return (u >> 11) / (double)(1UL << 53);
         };
         Add("random", (x, a) => { x.World.Note("[RANDOM-BY-BAR] a random number belongs to its bar"); var s = Num(x, a, 0, double.NaN); return New(x, i => dice(x, s, i)); });
         Add("mtrandoma", (x, a) => { x.World.Note("[RANDOM-BY-BAR] a random number belongs to its bar"); var s = Num(x, a, 0, double.NaN); return New(x, i => dice(x, s, i)); });
         Add("mtrandom", (x, a) => { x.World.Note("[RANDOM-BY-BAR] a random number belongs to its bar"); return dice(x, Num(x, a, 0, double.NaN), x.Count - 1); });
         Add("cumprod", (x, a) => { var v = x.Array(a[0]); var p = 1.0; return New(x, i => double.IsNaN(v[i]) ? p : p *= v[i]); });
         Add("prod", (x, a) => { var v = x.Array(a[0]); return Maths.Rolling(v, a[1], (from, to) => { var p = 1.0; for (var k = from; k <= to; k++) p *= v[k]; return p; }); });
         Func<bool, Func<Interp, V[], V>> since = product => (x, a) =>
         {
            double[] test = x.Array(a[0]), v = x.Array(a[1]);
            var s = double.NaN;
            return New(x, i =>
            {
               if (Maths.On(test[i])) s = product ? 1 : 0;
               else if (!double.IsNaN(v[i])) s = product ? s * v[i] : s + v[i];
               return s;
            });
         };
         Add("sumsince", since(false));
         Add("prodsince", since(true));
         Add("nullcount", (x, a) =>
         {
            var v = x.Array(a[0]);
            var mode = (int)Num(x, a, 1, 1.0);
            if (mode == 0) return v.Count(double.IsNaN);
            var n = 0;
            if ((mode & 1) != 0) while (n < v.Length && double.IsNaN(v[n])) n++;
            if ((mode & 2) != 0) for (var i = v.Length - 1; i > n && double.IsNaN(v[i]); i--) n++;
            return n;
         });
         Add("reverse", (x, a) =>
         {
            var v = (double[])x.Array(a[0]).Clone();
            var from = Math.Max(0, (int)Num(x, a, 1, 0.0));
            var to = (int)Num(x, a, 2, -1.0);
            if (to < 0 || to >= v.Length) to = v.Length - 1;
            if (to > from) System.Array.Reverse(v, from, to - from + 1);
            return v;
         });
         Add("findindex", (x, a) =>
         {
            var v = x.Array(a[0]);
            var what = Num(x, a, 1, "the value");
            for (var i = Math.Max(0, (int)Num(x, a, 2, 0.0)); i < v.Length; i++) if (v[i] == what) return i;
            return -1;
         });
      }

      private static void MoreIndicators()
      {
         Func<Interp, double[], V, V> cci = (x, v, periods) => Maths.Rolling(v, periods, (from, to) =>
         {
            double n = to - from + 1, mean = 0, dev = 0;
            for (var k = from; k <= to; k++) mean += v[k] / n;
            for (var k = from; k <= to; k++) dev += Math.Abs(v[k] - mean) / n;
            return dev == 0 ? 0 : (v[to] - mean) / (0.015 * dev);
         });
         Add("cci", (x, a) => cci(x, x.Price("avg"), Opt(a, 0, 14)));
         Add("ccia", (x, a) => cci(x, x.Array(a[0]), Opt(a, 1, 14)));
         Add("mfi", (x, a) =>
         {
            double[] price = x.Price("avg"), volume = P(x).V;
            return Maths.Rolling(price, Opt(a, 0, 14), (from, to) =>
            {
               if (from == 0) return double.NaN;
               double up = 0, down = 0;
               for (var k = from; k <= to; k++)
                  if (price[k] > price[k - 1]) up += price[k] * volume[k];
                  else if (price[k] < price[k - 1]) down += price[k] * volume[k];
               return up + down == 0 ? 50 : 100 * up / (up + down);
            });
         });
         Func<Func<Interp, double[]>, Func<Interp, V[], V>> oscillator = of => (x, a) =>
         {
            var fast = Maths.Ema(x, of(x), a[0]);
            var slow = Maths.Ema(x, of(x), a[1]);
            return New(x, i => slow[i] == 0 ? double.NaN : 100 * (fast[i] - slow[i]) / slow[i]);
         };
         Add("oscp", oscillator(x => P(x).C));
         Add("oscv", oscillator(x => P(x).V));
         Add("trix", (x, a) =>
         {
            var n = Opt(a, 0, 9);
            var e = Maths.Ema(x, Maths.Ema(x, Maths.Ema(x, P(x).C, n), n), n);
            return New(x, i => i == 0 || e[i - 1] == 0 ? double.NaN : 100 * (e[i] - e[i - 1]) / e[i - 1]);
         });
         Add("hma", (x, a) =>
         {
            var v = x.Array(a[0]);
            var n = Num(x, a, 1, "the number of bars");
            double[] half = Maths.Wma(v, Math.Max(1, (int)(n / 2))), whole = Maths.Wma(v, n);
            return Maths.Wma(New(x, i => 2 * half[i] - whole[i]), Math.Max(1, (int)Math.Sqrt(n)));
         });
         Add("ultimate", (x, a) =>
         {
            var p = P(x);
            var range = Maths.TrueRange(p);
            var press = New(x, i => i == 0 ? p.C[0] - p.L[0] : p.C[i] - Math.Min(p.L[i], p.C[i - 1]));
            Func<V, double[]> part = n => { double[] u = Maths.Sum(press, n), d = Maths.Sum(range, n); return New(x, i => d[i] == 0 ? 0 : u[i] / d[i]); };
            double[] fast = part(Opt(a, 0, 7)), mid = part(Opt(a, 1, 14)), slow = part(Opt(a, 2, 28));
            return New(x, i => 100 * (4 * fast[i] + 2 * mid[i] + slow[i]) / 7);
         });
         Add("sar", (x, a) => Sar(P(x), Num(x, a, 0, 0.02), Num(x, a, 1, 0.2)));
         Func<int, Interp, V[], double[]> walk = (sign, x, a) =>
         {
            // [RANDOM-WALK] the way from the low (high) n bars ago over n average ranges' square root, the largest n counts
            var p = P(x);
            var range = Maths.TrueRange(p);
            int low = Math.Max(1, (int)Num(x, a, 0, "the least number of bars")), high = (int)Num(x, a, 1, "the most bars");
            var r = Maths.Fill(x.Count, double.NaN);
            var sum = new double[x.Count + 1];
            for (var i = 0; i < range.Length; i++) sum[i + 1] = sum[i] + range[i];
            for (var n = low; n <= high; n++)
               for (var i = high; i < r.Length; i++)
               {
                  var mean = (sum[i + 1] - sum[i + 1 - n]) / n;
                  var v = mean == 0 ? 0 : (sign > 0 ? p.H[i] - p.L[i - n] : p.H[i - n] - p.L[i]) / (mean * Math.Sqrt(n));
                  if (!(v <= r[i])) r[i] = v;
               }
            return r;
         };
         Add("rwihi", (x, a) => walk(1, x, a));
         Add("rwilo", (x, a) => walk(-1, x, a));
         Add("rwi", (x, a) => { double[] u = walk(1, x, a), d = walk(-1, x, a); return New(x, i => u[i] - d[i]); });
         Add("obv", (x, a) => { var p = P(x); var s = 0.0; return New(x, i => i == 0 ? 0 : s += p.V[i] * Math.Sign(p.C[i] - p.C[i - 1])); });
         Func<AflBars, Interp, double[]> distribution = (p, x) =>
         {
            var s = 0.0;
            return New(x, i => s += p.H[i] == p.L[i] ? 0 : (2 * p.C[i] - p.H[i] - p.L[i]) / (p.H[i] - p.L[i]) * p.V[i]);
         };
         Add("accdist", (x, a) => distribution(P(x), x));
         Add("chaikin", (x, a) =>
         {
            var line = distribution(P(x), x);
            double[] fast = Maths.Ema(x, line, Opt(a, 0, 9)), slow = Maths.Ema(x, line, Opt(a, 1, 14));
            return New(x, i => fast[i] - slow[i]);
         });
         Func<int, Func<Interp, V[], V>> index = sign => (x, a) =>
         {
            var p = P(x);
            var s = 100.0;
            return New(x, i => i > 0 && Math.Sign(p.V[i] - p.V[i - 1]) == sign && p.C[i - 1] != 0 ? s += s * (p.C[i] - p.C[i - 1]) / p.C[i - 1] : s);
         };
         Add("nvi", index(-1));
         Add("pvi", index(1));
         Add("rmi", (x, a) =>
         {
            var c = P(x).C;
            int n = (int)Num(x, a, 0, 20.0), back = (int)Num(x, a, 1, 5.0);
            double[] up = New(x, i => i < back ? double.NaN : Math.Max(c[i] - c[i - back], 0)), down = New(x, i => i < back ? double.NaN : Math.Max(c[i - back] - c[i], 0));
            up = Maths.Wilders(x, up, n);
            down = Maths.Wilders(x, down, n);
            return New(x, i => up[i] + down[i] == 0 ? 50 : 100 * up[i] / (up[i] + down[i]));
         });
      }

      /// <summary>Wilder's parabolic stop: it follows the extreme of the move and turns when a bar touches it.</summary>
      private static double[] Sar(AflBars p, double step, double most)
      {
         var r = Maths.Fill(p.Count, double.NaN);
         if (r.Length == 0) return r;
         var rising = true;
         double pace = step, high = p.H[0], low = p.L[0], stop = p.C[0];
         r[0] = stop;
         for (var i = 1; i < r.Length; i++)
         {
            stop += pace * ((rising ? high : low) - stop);
            var turned = false;
            if (rising && p.L[i] < stop) { rising = false; turned = true; stop = high; low = p.L[i]; pace = step; }
            else if (!rising && p.H[i] > stop) { rising = true; turned = true; stop = low; high = p.H[i]; pace = step; }
            if (!turned)
               if (rising)
               {
                  if (p.H[i] > high) { high = p.H[i]; pace = Math.Min(pace + step, most); }
                  stop = Math.Min(stop, p.L[i - 1]);
                  if (i > 1) stop = Math.Min(stop, p.L[i - 2]);
               }
               else
               {
                  if (p.L[i] < low) { low = p.L[i]; pace = Math.Min(pace + step, most); }
                  stop = Math.Max(stop, p.H[i - 1]);
                  if (i > 1) stop = Math.Max(stop, p.H[i - 2]);
               }
            r[i] = stop;
         }
         return r;
      }

      private static void Statistics()
      {
         Add("linregintercept", (x, a) => Maths.LinReg(x.Array(a[0]), a[1], false, n => 0));
         Add("stderr", (x, a) =>
         {
            var v = x.Array(a[0]);
            return Maths.Rolling(v, a[1], (from, to) =>
            {
               double n = to - from + 1, sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0;
               if (n < 3) return double.NaN;
               for (var k = from; k <= to; k++) { double u = k - from; sx += u; sy += v[k]; sxx += u * u; sxy += u * v[k]; }
               var mean = sy / n;
               for (var k = from; k <= to; k++) syy += (v[k] - mean) * (v[k] - mean);
               double xx = sxx - sx * sx / n, xy = sxy - sx * sy / n;
               return Math.Sqrt(Math.Max(0, syy - xy * xy / xx) / (n - 2));
            });
         });
         Add("correlation", (x, a) =>
         {
            double[] u = x.Array(a[0]), v = x.Array(a[1]);
            return Maths.Rolling(u, a[2], (from, to) =>
            {
               double n = to - from + 1, mu = 0, mv = 0, uu = 0, vv = 0, uv = 0;
               for (var k = from; k <= to; k++) { mu += u[k] / n; mv += v[k] / n; }
               for (var k = from; k <= to; k++) { uu += (u[k] - mu) * (u[k] - mu); vv += (v[k] - mv) * (v[k] - mv); uv += (u[k] - mu) * (v[k] - mv); }
               return uu * vv == 0 ? 0 : uv / Math.Sqrt(uu * vv);
            });
         });
         Func<int, Func<Interp, V[], V>> moment = order => (x, a) =>
         {
            var v = x.Array(a[0]);
            var population = Num(x, a, 2, 1.0) != 0;
            return Maths.Rolling(v, a[1], (from, to) =>
            {
               double n = to - from + 1, mean = 0, two = 0, high = 0;
               for (var k = from; k <= to; k++) mean += v[k] / n;
               for (var k = from; k <= to; k++) { var d = v[k] - mean; two += d * d / n; high += Math.Pow(d, order) / n; }
               if (two == 0) return double.NaN;
               if (order == 3) return high / Math.Pow(two, 1.5) * (population ? 1 : Math.Sqrt(n * (n - 1)) / (n - 2));
               var g = high / (two * two) - 3;
               return population ? g : (n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * g + 6);
            });
         };
         Add("skewness", moment(3));
         Add("kurtosis", moment(4));
         Func<int, Func<Interp, V[], V>> visible = sign => (x, a) =>
         {
            // the bars there are when the formula runs are the visible ones
            var r = double.NaN;
            foreach (var v in x.Array(a[0])) if (!double.IsNaN(v) && !(sign * v <= sign * r)) r = v;
            return r;
         };
         Add("highestvisiblevalue", visible(1));
         Add("lowestvisiblevalue", visible(-1));
         Add("firstvisiblevalue", (x, a) => a[0].IsArray ? a[0].A[0] : a[0]);
         Add("lastvisiblevalue", (x, a) => Last(x, a[0]));
         Func<int, Func<Interp, V[], V>> extreme = sign => (x, a) =>
         {
            var v = x.Array(a[0]);
            var at = -1;
            return New(x, i => { if (!double.IsNaN(v[i]) && (at < 0 || sign * v[i] >= sign * v[at])) at = i; return at < 0 ? double.NaN : i - at; });
         };
         Add("highestbars", extreme(1));
         Add("lowestbars", extreme(-1));
         Func<int, Func<Interp, V[], V>> after = sign => (x, a) =>
         {
            double[] test = x.Array(a[0]), v = x.Array(a[1]);
            var at = -1;
            return New(x, i => { if (Maths.On(test[i]) || at >= 0 && sign * v[i] >= sign * v[at]) at = i; return at < 0 ? double.NaN : i - at; });
         };
         Add("highestsincebars", after(1));
         Add("lowestsincebars", after(-1));
      }

      private static void Patterns()
      {
         Func<Func<AflBars, int, bool>, Func<Interp, V[], V>> bar = test => (x, a) => { var p = P(x); return New(x, i => i > 0 && test(p, i) ? 1 : 0); };
         Add("inside", bar((p, i) => p.H[i] < p.H[i - 1] && p.L[i] > p.L[i - 1]));
         Add("outside", bar((p, i) => p.H[i] > p.H[i - 1] && p.L[i] < p.L[i - 1]));
         Add("gapup", bar((p, i) => p.L[i] > p.H[i - 1]));
         Add("gapdown", bar((p, i) => p.H[i] < p.L[i - 1]));
         Add("cddoji", (x, a) =>
         {
            x.World.Note("[OWN-DOJI] CdDoji() is a body of at most the threshold's part of the bar's range");
            var part = Num(x, a, 0, 0.05);
            var p = P(x);
            return New(x, i => p.H[i] > p.L[i] && Math.Abs(p.C[i] - p.O[i]) <= part * (p.H[i] - p.L[i]) ? 1 : 0);
         });
         Add("zig", (x, a) =>
         {
            // [ZIG-REPAINTS] the line through the turning points known when the formula runs; its last piece ends on the last bar
            x.World.Note("[ZIG-REPAINTS] Zig() is drawn through the turning points known on the bar the formula runs");
            var v = x.Array(a[0]);
            var change = Num(x, a, 1, "the change");
            var points = Maths.Turns(v, change);
            var r = Maths.Fill(v.Length, double.NaN);
            for (var k = 0; k < points.Count; k++)
            {
               r[points[k]] = v[points[k]];
               if (k == 0) continue;
               int from = points[k - 1], to = points[k];
               for (var i = from + 1; i < to; i++) r[i] = v[from] + (v[to] - v[from]) * (i - from) / (to - from);
            }
            return r;
         });
         Add("hold", (x, a) =>
         {
            var v = x.Array(a[0]);
            var n = Num(x, a, 1, "the number of bars");
            var left = 0.0;
            return New(x, i => { if (Maths.On(v[i])) left = n; return left-- > 0 ? 1 : 0; });
         });
         Add("barssincecompare", (x, a) =>
         {
            double[] u = x.Array(a[0]), v = x.Array(a[1]);
            var how = Str(x, a[2]);
            return New(x, i =>
            {
               for (var k = i; k >= 0; k--)
                  if (how == "<" ? u[k] < v[i] : how == ">" ? u[k] > v[i] : how == "<=" ? u[k] <= v[i] : how == ">=" ? u[k] >= v[i] : how == "!=" ? u[k] != v[i] : u[k] == v[i]) return i - k;
               return double.NaN;
            });
         });
         Add("study", (x, a) =>
         {
            x.World.Note("[NO-DRAWINGS] Study() reads a line drawn by hand, there is none");
            return Maths.Fill(x.Count, double.NaN);
         });
      }

      private static void Variables()
      {
         // [STATIC-VARIABLES] numbers and texts stay from one run of the formula to the next, an array only within its run
         Func<Interp, V[], V> set = (x, a) => { x.Statics[Str(x, a[0])] = a[1].IsArray ? (V)(double[])a[1].A.Clone() : a[1]; return 1; };
         Add("staticvarset", set);
         Add("staticvarsettext", set);
         Add("staticvarget", (x, a) => x.Statics.TryGetValue(Str(x, a[0]), out var v) ? v.IsArray ? (V)(double[])v.A.Clone() : v : V.Null);
         Add("staticvargettext", (x, a) => x.Statics.TryGetValue(Str(x, a[0]), out var v) ? Maths.Text(x, v) : "");
         Add("staticvarremove", (x, a) =>
         {
            var name = Str(x, a[0]);
            foreach (var key in x.Statics.Keys.Where(k => Like(k, name)).ToList()) x.Statics.Remove(key);
            return V.Null;
         });
         Add("staticvaradd", (x, a) =>
         {
            var name = Str(x, a[0]);
            x.Statics[name] = x.Statics.TryGetValue(name, out var v) ? Maths.Binary(x, "+", v, a[1], x.Line) : a[1];
            return V.Null;
         });
         Add("staticvarcompareexchange", (x, a) =>
         {
            var name = Str(x, a[0]);
            var before = x.Statics.TryGetValue(name, out var v) && v.IsNumber && !double.IsNaN(v.N) ? v.N : 0;
            if (before == Num(x, a, 2, "the value to compare")) x.Statics[name] = a[1];
            return before;
         });
         Add("staticvarcount", (x, a) => x.Statics.Count);
         Func<Interp, V[], V> varset = (x, a) => { x.PutDynamic(Str(x, a[0]), a[1].IsArray ? (V)(double[])a[1].A.Clone() : a[1]); return 1; };
         Add("varset", varset);
         Add("varsettext", varset);
         Add("varget", (x, a) => { var v = x.GetDynamic(Str(x, a[0])); return v.IsArray ? (V)(double[])v.A.Clone() : v; });
         Add("vargettext", (x, a) => { var v = x.GetDynamic(Str(x, a[0])); return v.IsText ? v : v.IsNumber && double.IsNaN(v.N) ? "" : Maths.Text(x, v); });
      }

      /// <summary>* stands for any characters, ? for one.</summary>
      private static bool Like(string text, string pattern) => System.Text.RegularExpressions.Regex.IsMatch(text,
         "^" + System.Text.RegularExpressions.Regex.Escape(pattern).Replace("\\*", ".*").Replace("\\?", ".") + "$", System.Text.RegularExpressions.RegexOptions.IgnoreCase);

      private static DateTime Moment(double seconds) => new DateTime(1900, 1, 1).AddSeconds(seconds);

      private static void Dates()
      {
         Add("dayssince1900", (x, a) => Times(x, t => (t.Date - new DateTime(1900, 1, 1)).Days + 2));
         Add("strtodatetime", (x, a) => DateTime.TryParse(Str(x, a[0]), CultureInfo.InvariantCulture, DateTimeStyles.None, out var t) ? DateNumber(t) : double.NaN);
         Add("datetimediff", (x, a) => Each2(x, a[0], a[1], (u, v) => u - v));
         Add("datetimeadd", (x, a) =>
         {
            var unit = (int)Num(x, a, 2, 86400.0);
            Func<double, double, double> add = (t, n) => double.IsNaN(t) || double.IsNaN(n) ? double.NaN
               : unit == 432001 || unit == 5 * 86400 + 1 ? t + 7 * 86400 * n
               : unit == 2160001 ? DateNumber(Moment(t).AddMonths((int)n))
               : unit == 6480001 ? DateNumber(Moment(t).AddMonths(3 * (int)n))
               : unit == 25920001 ? DateNumber(Moment(t).AddYears((int)n)) : t + unit * n;
            return Each2(x, a[0], a[1], add);
         });
         Add("datetimeconvert", (x, a) =>
         {
            var way = (int)Num(x, a, 0, "the direction");
            if (way == 0) return Each(x, a[1], v => DayNumber(Moment(v)));
            if (way == 1) return Each(x, a[1], v => { var t = Moment(v); return t.Hour * 10000 + t.Minute * 100 + t.Second; });
            return Each2(x, a[1], Opt(a, 2, 0), (d, c) =>
            {
               if (double.IsNaN(d)) return double.NaN;
               int n = (int)d, s = double.IsNaN(c) ? 0 : (int)c, month = n / 100 % 100, day = n % 100;
               if (month < 1 || month > 12 || day < 1 || day > DateTime.DaysInMonth(n / 10000 + 1900, month)) return double.NaN;
               return DateNumber(new DateTime(n / 10000 + 1900, month, day)) + s / 10000 * 3600 + s / 100 % 100 * 60 + s % 100;
            });
         });
         Add("datetimeformat", (x, a) => Moment(Nz(Last(x, a[1]))).ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture));      // the text only shows
         Add("timeframemode", (x, a) => Num(x, a, 0, 0.0) == 0 ? V.Null : throw new AflException("unsupported", $"line {x.Line}: TimeFrameMode({Num(x, a, 0, 0.0)})"));
      }

      private static void MoreTexts()
      {
         Add("asc", (x, a) => { var s = Str(x, a[0]); var i = (int)Num(x, a, 1, 0.0); if (i < 0) i += s.Length; return i >= 0 && i < s.Length ? s[i] : 0; });
         Add("chr", (x, a) => ((char)(int)Num(x, a, 0, "the character's number")).ToString());
         Add("strcount", (x, a) =>
         {
            string s = Str(x, a[0]), part = Str(x, a[1]);
            var n = 0;
            if (part.Length > 0) for (var i = s.IndexOf(part, StringComparison.Ordinal); i >= 0; i = s.IndexOf(part, i + part.Length, StringComparison.Ordinal)) n++;
            return n;
         });
         Add("strtrim", (x, a) =>
         {
            var s = Str(x, a[0]);
            var which = a.Length > 1 ? Str(x, a[1]) : "";
            var set = which.Length == 0 ? new[] { ' ', '\t', '\n', '\r' } : which.ToCharArray();
            var side = (int)Num(x, a, 2, 3.0);
            return side == 1 ? s.TrimStart(set) : side == 2 ? s.TrimEnd(set) : s.Trim(set);
         });
         Add("strmatch", (x, a) => Like(Str(x, a[0]), Str(x, a[1])));
         Add("strsort", (x, a) =>
         {
            var sep = a.Length > 1 ? Str(x, a[1]) : ",";
            return string.Join(sep, Str(x, a[0]).Split(sep).OrderBy(s => s, StringComparer.Ordinal));
         });
      }

      private static void Categories()
      {
         // the symbol belongs to no group: number 0, no name
         foreach (var name in new[] { "industryid", "sectorid", "groupid", "marketid", "gicsid", "icbid" })
            Add(name, (x, a) => Num(x, a, 0, 0.0) == 0 ? (V)0.0 : (V)"");
         Silent(0, "ingics", "inicb", "inwatchlist", "inwatchlistname", "isfavorite", "isindex", "iscontinuous");
         Silent("", "categorygetname");
         Silent(V.Null, "getfndata", "getfndataforeign");
         // the settings of the platform as they come: RSI, MACD, stochastic, ultimate oscillator, ROC, TRIX, CCI, MFI, Chaikin
         var preset = new Dictionary<int, double> { [7] = 15, [8] = 2, [9] = 12, [10] = 14, [11] = 12, [12] = 26, [13] = 9, [14] = 14, [15] = 7, [16] = 14, [17] = 28, [26] = 9,
            [33] = 14, [36] = 14, [37] = 9, [38] = 14 };
         Add("prefs", (x, a) => preset.TryGetValue((int)Num(x, a, 0, "the setting"), out var v) ? v : 0);
         Add("getbaseindex", (x, a) => { x.World.Note("[BASE-INDEX] the base index of the symbol is US500"); return "US500"; });
      }
   }
}
