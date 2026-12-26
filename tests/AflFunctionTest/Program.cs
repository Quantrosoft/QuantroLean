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

namespace QuantroLean.AflShim
{
   /// <summary>Functions of the AmiBroker shim against the same thing written with elementary ones in the language itself, over
   /// made-up bars, and against values worked out by hand. Exit code 0 = all as expected.</summary>
   internal static class Program
   {
      private sealed class World : IAflWorld
      {
         public string Symbol => "TEST";
         public int Interval => 86400;
         public double TickSize => 0.01;
         public double MarginDeposit => 0;
         public int TestStart => 50;
         public DateTime NextStart => new DateTime(2024, 1, 1);
         public AflBars Foreign(string symbol) => null;
         public string Parameter(string name) => null;
         public void Note(string text) { }
      }

      private static AflBars Bars(int n)
      {
         var dice = new Random(7);
         var b = new AflBars { O = new double[n], H = new double[n], L = new double[n], C = new double[n], V = new double[n], Oi = new double[n], Start = new DateTime[n] };
         var p = 100.0;
         for (var i = 0; i < n; i++)
         {
            b.Start[i] = new DateTime(2021, 3, 1).AddDays(i);
            b.O[i] = Math.Round(p + dice.NextDouble() - 0.5, 2);
            p = Math.Round(p + 2.4 * (dice.NextDouble() - 0.49), 2);
            b.C[i] = p;
            b.H[i] = Math.Round(Math.Max(b.O[i], b.C[i]) + dice.NextDouble(), 2);
            b.L[i] = Math.Round(Math.Min(b.O[i], b.C[i]) - dice.NextDouble(), 2);
            b.V[i] = 1000 + dice.Next(5000);
         }
         return b;
      }

      private static readonly AflBars Data = Bars(300);
      private static int _bad;

      private static void Check(bool good, string what)
      {
         Console.WriteLine((good ? "ok    " : "FAIL  ") + what);
         if (!good) _bad++;
      }

      private static Interp Run(string text)
      {
         var x = new Interp(AflProgram.Parse(text, name => null));
         x.Run(Data, new World());
         return x;
      }

      /// <summary>The function against a formula that computes y the long way; from bar 60 on both have a value on every bar.</summary>
      private static void Same(string call, string longway, string before = "")
      {
         var x = Run(before + "x = " + call + ";\n" + longway + "\nz = x + y;");
         double[] u = x.Price("x"), v = x.Price("y");
         var worst = 0.0;
         for (var i = 60; i < u.Length; i++)
            worst = double.IsNaN(u[i]) || double.IsNaN(v[i]) ? double.PositiveInfinity : Math.Max(worst, Math.Abs(u[i] - v[i]) / Math.Max(1, Math.Abs(v[i])));
         Check(worst < 1e-9 && u.Skip(60).Distinct().Count() > 1, $"{call}: largest difference {worst.ToString("0.0e0", CultureInfo.InvariantCulture)}");
      }

      private static void Is(string call, object value, string before = "")
      {
         var v = Run(before + "x = " + call + ";\ny = x;").Get("x");
         var got = v.IsText ? (object)(string)v.O : v.IsArray ? v.A[v.A.Length - 1] : v.N;
         var good = got is double g && !(value is string) ? Math.Abs(g - Convert.ToDouble(value, CultureInfo.InvariantCulture)) < 1e-9 : Equals(got, value);
         Check(good, $"{call} = {got}" + (good ? "" : $", expected {value}"));
      }

      private static int Main()
      {
         const string typical = "a = (H + L + C) / 3;\n";
         Same("CCI(20)", typical + "m = MA(a, 20); d = 0; for (k = 0; k < 20; k++) d = d + abs(Ref(a, -k) - m) / 20; y = (a - m) / (0.015 * d);");
         Same("CCIa(H, 14)", "m = MA(H, 14); d = 0; for (k = 0; k < 14; k++) d = d + abs(Ref(H, -k) - m) / 14; y = (H - m) / (0.015 * d);");
         Same("MFI(14)", typical + "u = Sum(IIf(a > Ref(a, -1), a * V, 0), 14); w = Sum(IIf(a < Ref(a, -1), a * V, 0), 14); y = 100 - 100 / (1 + u / w);");
         Is("GuiGetEvent(0, 1) == notifyClicked", 0);
         Is("typeof(never)", "undefined");
         Is("typeof(k)", "number", "k = 3;");
         Is("typeof(k)", "array", "k = C * 2;");
         Is("typeof(k)", "string", "k = \"a\";");
         Is("typeof(C)", "array");
         Is("typeof(f)", "user function", "function f(a) { return a; }");
         Is("typeof(MA)", "function");
         Is("IIf(typeof(HOME) == \"undefined\", 1, 2)", 1);
         Same("OscP(9, 18)", "y = 100 * (EMA(C, 9) / EMA(C, 18) - 1);");
         Same("OscV(9, 18)", "y = 100 * (EMA(V, 9) / EMA(V, 18) - 1);");
         Same("TRIX(9)", "e = EMA(EMA(EMA(C, 9), 9), 9); y = ROC(e, 1);");
         Same("HMA(C, 16)", "y = WMA(2 * WMA(C, 8) - WMA(C, 16), 4);");
         Same("Ultimate(7, 14, 28)", "t = Min(L, Ref(C, -1)); b = C - t; r = Max(H, Ref(C, -1)) - t;\n" +
              "y = 100 * (4 * Sum(b, 7) / Sum(r, 7) + 2 * Sum(b, 14) / Sum(r, 14) + Sum(b, 28) / Sum(r, 28)) / 7;");
         Same("RWIHi(8, 10)", "r = Max(H, Ref(C, -1)) - Min(L, Ref(C, -1)); y = -1e9; for (n = 8; n <= 10; n++) y = Max(y, (H - Ref(L, -n)) / (MA(r, n) * sqrt(n)));");
         Same("RWILo(8, 10)", "r = Max(H, Ref(C, -1)) - Min(L, Ref(C, -1)); y = -1e9; for (n = 8; n <= 10; n++) y = Max(y, (Ref(H, -n) - L) / (MA(r, n) * sqrt(n)));");
         Same("RWI(8, 10)", "y = RWIHi(8, 10) - RWILo(8, 10);");
         Same("OBV()", "y[0] = 0; for (i = 1; i < BarCount; i++) { y[i] = y[i - 1]; if (C[i] > C[i - 1]) y[i] = y[i - 1] + V[i]; if (C[i] < C[i - 1]) y[i] = y[i - 1] - V[i]; }");
         Same("AccDist()", "y = Cum(((C - L) - (H - C)) / (H - L) * V);");
         Same("Chaikin(9, 14)", "a = AccDist(); y = EMA(a, 9) - EMA(a, 14);");
         Same("RMI(14, 5)", "y = 100 * Wilders(Max(C - Ref(C, -5), 0), 14) / (Wilders(Max(C - Ref(C, -5), 0), 14) + Wilders(Max(Ref(C, -5) - C, 0), 14));");
         Same("LinRegIntercept(C, 20)", "y = LinearReg(C, 20) - 19 * LinRegSlope(C, 20);");
         Same("StdErr(C, 20)", "b = LinRegSlope(C, 20); a = LinRegIntercept(C, 20); s = 0; for (k = 0; k < 20; k++) s = s + (Ref(C, -k) - a - b * (19 - k)) ^ 2; y = sqrt(s / 18);");
         Same("Correlation(C, V, 20)", "u = MA(C * V, 20) - MA(C, 20) * MA(V, 20); y = u / sqrt((MA(C * C, 20) - MA(C, 20) ^ 2) * (MA(V * V, 20) - MA(V, 20) ^ 2));");
         Same("Skewness(C, 20)", "m = MA(C, 20); s = 0; for (k = 0; k < 20; k++) s = s + (Ref(C, -k) - m) ^ 3 / 20; y = s / StDev(C, 20) ^ 3;");
         Same("Kurtosis(C, 20)", "m = MA(C, 20); s = 0; for (k = 0; k < 20; k++) s = s + (Ref(C, -k) - m) ^ 4 / 20; y = s / StDev(C, 20) ^ 4 - 3;");
         Same("Inside()", "y = H < Ref(H, -1) AND L > Ref(L, -1);");
         Same("Outside()", "y = H > Ref(H, -1) AND L < Ref(L, -1);");
         Same("GapUp()", "y = L > Ref(H, -1);");
         Same("GapDown()", "y = H < Ref(L, -1);");
         Same("Hold(Cross(C, MA(C, 10)), 4)", "s = Cross(C, MA(C, 10)); y = s OR Ref(s, -1) OR Ref(s, -2) OR Ref(s, -3);");
         Same("SumSince(DayOfWeek() == 1, V)", "y = Cum(V) - ValueWhen(DayOfWeek() == 1, Cum(V));");
         Same("HighestBars(H)", "y = BarsSince(H == Highest(H));");
         Same("LowestSinceBars(DayOfWeek() == 1, L)", "y = BarsSince(DayOfWeek() == 1 OR L == LowestSince(DayOfWeek() == 1, L));");
         Same("DaysSince1900()", "y = 44256 + BarIndex();");
         Same("SAR(0.02, 0.2)", @"
long = 1; af = 0.02; hp = H[0]; lp = L[0]; y[0] = C[0];
for (i = 1; i < BarCount; i++)
{
   if (long) y[i] = y[i - 1] + af * (hp - y[i - 1]); else y[i] = y[i - 1] + af * (lp - y[i - 1]);
   turn = 0;
   if (long AND L[i] < y[i]) { long = 0; turn = 1; y[i] = hp; lp = L[i]; af = 0.02; }
   else if (NOT long AND H[i] > y[i]) { long = 1; turn = 1; y[i] = lp; hp = H[i]; af = 0.02; }
   if (turn == 0 AND long == 1)
   {
      if (H[i] > hp) { hp = H[i]; af = Min(af + 0.02, 0.2); }
      y[i] = Min(y[i], L[i - 1]);
      if (i > 1) y[i] = Min(y[i], L[i - 2]);
   }
   if (turn == 0 AND long == 0)
   {
      if (L[i] < lp) { lp = L[i]; af = Min(af + 0.02, 0.2); }
      y[i] = Max(y[i], H[i - 1]);
      if (i > 1) y[i] = Max(y[i], H[i - 2]);
   }
}");
         Same("SetPositionSize(50, spsPercentOfPosition * (C > O))", "y = IIf(C > O, -1050, -2003);", "SetPositionSize(3, spsShares);");
         Same("A", "y = (H + L + C) / 3;");
         Zigzag();
         Same("Random()", "y = Random() * 0 + x;");
         Is("LastValue(Random()) >= 0 AND LastValue(Random()) < 1", 1);
         Is("StrCount(\"a,b,c\", \",\")", 2);
         Is("StrTrim(\"== x ==\", \" =\")", "x");
         Is("StrTrim(\"==x==\", \"=\", 1)", "x==");
         Is("StrMatch(\"ES #F\", \"ES*\")", 1);
         Is("Asc(\"B\")", 66);
         Is("Chr(66)", "B");
         Is("DateTimeConvert(0, StrToDateTime(\"2008-01-31 09:30:00\"))", 1080131);
         Is("DateTimeConvert(1, StrToDateTime(\"2008-01-31 09:30:00\"))", 93000);
         Is("DateTimeConvert(2, 1080131, 93000) == StrToDateTime(\"2008-01-31 09:30:00\")", 1);
         Is("DateTimeAdd(StrToDateTime(\"2008-01-31\"), 1, inMonthly) == StrToDateTime(\"2008-02-29\")", 1);
         Is("DateTimeDiff(StrToDateTime(\"2008-01-31 00:01:00\"), StrToDateTime(\"2008-01-31\"))", 60);
         Is("DaysSince1900() - DaysSince1900() + 39448", 39448);
         Is("StaticVarGet(\"n\")", 3, "StaticVarSet(\"n\", 3);\n");
         Is("Nz(StaticVarGet(\"nothing\"), -1)", -1);
         Is("StaticVarGetText(\"nothing\")", "");
         Is("StaticVarCompareExchange(\"lock\", 1, 0) + 10 * StaticVarCompareExchange(\"lock\", 5, 0)", 10);
         Is("VarGet(\"C\" + 3) + c3", 14, "VarSet(\"C\" + 3, 7);\n");
         Is("Status(\"rangetodate\")", 1211225);
         Is("Version()", 6.4);
         Is("GroupID() + SectorID()", 0);
         Is("IndustryID(1)", "");
         Is("NullCount(MA(C, 10))", 9);
         Is("FindIndex(BarIndex(), 12)", 12);
         Is("Remap(5, 0, 10, 100, 200)", 150);
         Statics();
         NotNeeded();
         Console.WriteLine(_bad == 0 ? "all passed" : _bad + " failed");
         return _bad == 0 ? 0 : 1;
      }

      /// <summary>The line of a zigzag: straight between its corners, on the price at each corner, every corner at least the change
      /// away from the one before it and an extreme of the bars around it; the last bar ends it.</summary>
      private static void Zigzag()
      {
         var z = Run("x = Zig(C, 5); y = x;").Price("x");
         var c = Data.C;
         var corners = new List<int> { 0 };
         for (var i = 1; i < z.Length - 1; i++) if (Math.Abs(z[i + 1] - 2 * z[i] + z[i - 1]) > 1e-9) corners.Add(i);
         corners.Add(z.Length - 1);
         var good = corners.Count > 8 && corners.All(i => Math.Abs(z[i] - c[i]) < 1e-9);
         for (var k = 2; k < corners.Count - 2; k++)
         {
            int from = corners[k - 1], to = corners[k];
            var up = c[to] > c[from];
            good &= up ? c[to] >= c[from] * 1.05 - 1e-9 : c[to] <= c[from] * 0.95 + 1e-9;
            for (var i = from; i <= to; i++) good &= up ? c[i] <= c[to] && c[i] >= c[from] : c[i] >= c[to] && c[i] <= c[from];
         }
         Check(good, $"Zig(C, 5): {corners.Count} corners");
      }

      /// <summary>A function that is not there stops a formula exactly when a signal can depend on it.</summary>
      private static void NotNeeded()
      {
         var cases = new (string Text, bool Runs)[]
         {
            ("Buy = C > O; Plot(Magic(C), \"m\", 1);", true),
            ("m = Magic(C); Title = \"\" + m; Buy = C > O;", true),
            ("m = Magic(C); Buy = C > O AND m > 0;", false),
            ("Buy = Magic(C);", false),
            ("m = Magic(C); k = m + 1; q = k; Sell = Cross(C, q);", false),
            ("function f(x) { return x + Magic(x); } Buy = f(C) > 0;", false),
            ("function f(x) { return x + Magic(x); } Buy = C > 0; t = f(C);", true),
            ("function f(x) { global g; g = x; return 1; } t = f(Magic(C)); Buy = g > 1;", false),
            ("if (Magic(1) > 0) { Buy = C > O; } else Sell = 1;", false),
            ("if (Magic(1) > 0) { z = 1; } Buy = C > O;", true),
            ("z = 0; if (Magic(1) > 0) z = 1; Buy = z;", false),
            ("ApplyStop(0, 1, Magic(1)); Buy = C > O;", false),
            ("C = Magic(C); Buy = C > O;", false),
            ("d = odbcGetValueSQL(\"q\"); Buy = C > O;", true),
            ("Buy = odbcGetValueSQL(\"q\");", false),
         };
         foreach (var (text, runs) in cases)
         {
            var ran = true;
            try { Run(text); }
            catch (AflException e) when (e.Kind == "unsupported" || e.Kind == "refused") { ran = false; }
            Check(ran == runs, (runs ? "runs:  " : "stops: ") + text);
         }
         Is("StrExtract(\"3-4-5\", 1, '-')", "4");
         Is("'B'", 66);
      }

      /// <summary>A static number lives on in the next run of the formula, a static array and a dynamic variable do not.</summary>
      private static void Statics()
      {
         var x = new Interp(AflProgram.Parse("n = Nz(StaticVarGet(\"runs\")) + 1; StaticVarSet(\"runs\", n);\n" +
            "a = IsNull(LastValue(StaticVarGet(\"array\"))); StaticVarSet(\"array\", C); d = IsNull(VarGet(\"dyn\")); VarSet(\"dyn\", 1); q = n + a + d;", name => null));
         for (var i = 0; i < 3; i++) x.Run(Data, new World());
         Check(x.Get("n").N == 3 && x.Get("a").N == 1 && x.Get("d").N == 1, $"three runs: static number {x.Get("n").N}, array gone {x.Get("a").N}, dynamic variable gone {x.Get("d").N}");
      }
   }
}
