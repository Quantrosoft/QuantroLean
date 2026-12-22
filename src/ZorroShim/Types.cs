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
using System.Text;

namespace QuantroLean.ZorroShim
{
   /// <summary>An error of the script (not of the shim): the run ends with it.</summary>
   public sealed class ZorroScriptException : Exception
   {
      public ZorroScriptException(string message) : base(message) { }
   }

   /// <summary>The script called quit(): the run ends normally.</summary>
   public sealed class ZorroQuitException : Exception
   {
      public ZorroQuitException(string message) : base(message) { }
   }

   /// <summary>[LOOKBACK-RERUN] an indicator needs more history than the series were made for; the worker runs the script
   /// again with that lookback.</summary>
   public sealed class ZorroLookBackException : Exception
   {
      public int Needed { get; }
      public ZorroLookBackException(int needed)
         : base($"[ZHOST][LOOKBACK-RERUN] lookback {needed}: an indicator reads further back than the series reach") { Needed = needed; }
   }

   /// <summary>A lite-C pointer into an array: a series, a static array or one of its elements.</summary>
   public struct Ptr<T>
   {
      public T[] A;
      public int O;

      public Ptr(int length) { A = new T[length]; O = 0; }
      public Ptr(T[] array, int offset) { A = array; O = offset; }

      /// <summary>An array of the script with an initializer list (the rest is zero).</summary>
      public static Ptr<T> Of(int length, params T[] values)
      {
         var a = new T[Math.Max(length, values.Length)];
         Array.Copy(values, a, values.Length);
         return new Ptr<T>(a, 0);
      }

      /// <summary>An array of objects or arrays, each element made by the factory.</summary>
      public static Ptr<T> Make(int length, Func<T> factory)
      {
         var a = new T[length];
         for (var i = 0; i < length; i++) a[i] = factory();
         return new Ptr<T>(a, 0);
      }

      public bool IsNull => A == null;
      public int Length => A == null ? 0 : A.Length - O;

      public ref T this[int i]
      {
         get
         {
            if (A == null)
               throw new ZorroScriptException("the script reads through a null pointer");
            var k = O + i;
            if ((uint)k >= (uint)A.Length)
               throw new ZorroScriptException($"the script reads element {i} of an array or series of {A.Length - O} elements");
            return ref A[k];
         }
      }

      public static Ptr<T> operator +(Ptr<T> p, int n) => new Ptr<T>(p.A, p.O + n);
      public static Ptr<T> operator -(Ptr<T> p, int n) => new Ptr<T>(p.A, p.O - n);
      public static int operator -(Ptr<T> p, Ptr<T> q) => p.O - q.O;
      public static Ptr<T> operator ++(Ptr<T> p) => new Ptr<T>(p.A, p.O + 1);
      public static Ptr<T> operator --(Ptr<T> p) => new Ptr<T>(p.A, p.O - 1);
      public static bool operator ==(Ptr<T> p, Ptr<T> q) => ReferenceEquals(p.A, q.A) && (p.A == null || p.O == q.O);
      public static bool operator !=(Ptr<T> p, Ptr<T> q) => !(p == q);
      public override bool Equals(object o) => o is Ptr<T> q && this == q;
      public override int GetHashCode() => (A == null ? 0 : A.GetHashCode()) ^ O;
   }

   /// <summary>A trade management function with its up to eight variables.</summary>
   public delegate int Tmf(double[] v);

   /// <summary>Lite-C conversions and string operations the translated scripts use.</summary>
   public static class Lc
   {
      public static bool B(bool x) => x;
      public static bool B(int x) => x != 0;
      public static bool B(long x) => x != 0;
      public static bool B(double x) => x != 0;          // NaN counts as true, as in C
      public static bool B(string x) => x != null;
      public static bool B<T>(Ptr<T> x) => !x.IsNull;
      public static bool B(object x) => x != null;

      public static int I(bool x) => x ? 1 : 0;
      public static int I(int x) => x;
      public static int I(long x) => unchecked((int)x);
      public static int I(double x) => double.IsNaN(x) ? int.MinValue : unchecked((int)(long)Math.Truncate(Math.Max(-9e18, Math.Min(9e18, x))));
      public static long L(double x) => double.IsNaN(x) ? long.MinValue : unchecked((long)Math.Truncate(Math.Max(-9e18, Math.Min(9e18, x))));
      public static long L(long x) => x;

      /// <summary>The character code at a position of a string; 0 at and behind its end.</summary>
      public static int Ch(string s, int i)
      {
         if (s == null) throw new ZorroScriptException("the script reads a character of a null string");
         return i >= 0 && i < s.Length ? s[i] : 0;
      }

      public static string ChSet(string s, int i, int c)
      {
         var b = new StringBuilder(s ?? "");
         if (c == 0) { if (i < b.Length) b.Length = Math.Max(0, i); return b.ToString(); }
         while (b.Length <= i) b.Append(' ');
         b[i] = (char)c;
         return b.ToString();
      }

      /// <summary>string pointer + n: the text from its n-th character on.</summary>
      public static string Tail(string s, int n)
      {
         if (s == null) throw new ZorroScriptException("pointer arithmetic on a null string");
         return n <= 0 ? s : n >= s.Length ? "" : s.Substring(n);
      }

      public static Ptr<T> Alloc<T>(double bytes, int size) => new Ptr<T>(Math.Max(1, I(bytes / Math.Max(1, size))));

      public static void Fill<T>(Ptr<T> p, T value, int n) { for (var i = 0; i < n && i < p.Length; i++) p[i] = value; }
      public static void None() { }
      /// <summary>setf / resf: a flag in a mode variable.</summary>
      public static long SetFlag(long v, long flag, bool on) => on ? v | flag : v & ~flag;

      /// <summary>C's printf on boxed arguments (int, long, double, bool, string, char codes).</summary>
      public static string Format(string f, params object[] a)
      {
         if (f == null) return "";
         var o = new StringBuilder();
         var n = 0;
         object Next() => a != null && n < a.Length ? a[n++] : null;
         for (var i = 0; i < f.Length; i++)
         {
            if (f[i] != '%') { o.Append(f[i]); continue; }
            if (++i >= f.Length) { o.Append('%'); break; }
            if (f[i] == '%') { o.Append('%'); continue; }
            bool left = false, plus = false, space = false, zero = false;
            for (; i < f.Length && "-+ #0".IndexOf(f[i]) >= 0; i++)
            {
               if (f[i] == '-') left = true;
               else if (f[i] == '+') plus = true;
               else if (f[i] == ' ') space = true;
               else if (f[i] == '0') zero = true;
            }
            var width = 0;
            if (i < f.Length && f[i] == '*') { width = ToInt(Next()); i++; if (width < 0) { left = true; width = -width; } }
            for (; i < f.Length && char.IsDigit(f[i]); i++) width = width * 10 + f[i] - '0';
            var prec = -1;
            if (i < f.Length && f[i] == '.')
            {
               prec = 0; i++;
               if (i < f.Length && f[i] == '*') { prec = ToInt(Next()); i++; }
               for (; i < f.Length && char.IsDigit(f[i]); i++) prec = prec * 10 + f[i] - '0';
            }
            while (i < f.Length && "hlLqjzt".IndexOf(f[i]) >= 0) i++;
            if (i >= f.Length) break;
            string t;
            var c = f[i];
            switch (c)
            {
               case 'd': case 'i': case 'u':
               {
                  var v = ToLong(Next());
                  t = Math.Abs((decimal)v).ToString(CultureInfo.InvariantCulture);
                  if (prec > t.Length) t = t.PadLeft(prec, '0');
                  t = Signed(v < 0, t, plus, space);
                  break;
               }
               case 'x': t = ToLong(Next()).ToString("x", CultureInfo.InvariantCulture); break;
               case 'X': t = ToLong(Next()).ToString("X", CultureInfo.InvariantCulture); break;
               case 'c': t = ((char)ToInt(Next())).ToString(); break;
               case 's':
                  t = Convert.ToString(Next(), CultureInfo.InvariantCulture) ?? "(null)";
                  if (prec >= 0 && t.Length > prec) t = t.Substring(0, prec);
                  break;
               case 'f': case 'F':
               {
                  var v = ToDouble(Next());
                  t = double.IsNaN(v) || double.IsInfinity(v) ? v.ToString(CultureInfo.InvariantCulture)
                     : Signed(v < 0, Math.Abs(v).ToString("F" + (prec < 0 ? 6 : prec), CultureInfo.InvariantCulture), plus, space);
                  break;
               }
               case 'e': case 'E':
               {
                  var v = ToDouble(Next());
                  t = v.ToString((c == 'e' ? "0." + new string('0', prec < 0 ? 6 : prec) + "e+00" : "0." + new string('0', prec < 0 ? 6 : prec) + "E+00"), CultureInfo.InvariantCulture);
                  break;
               }
               case 'g': case 'G':
                  t = ToDouble(Next()).ToString("G" + (prec < 0 ? 6 : Math.Max(1, prec)), CultureInfo.InvariantCulture);
                  break;
               case 'p': t = "0"; Next(); break;
               default: t = "%" + c; break;
            }
            if (t.Length < width)
               t = left ? t.PadRight(width)
                  : zero && c != 's' ? (t.Length > 0 && (t[0] == '-' || t[0] == '+') ? t[0] + t.Substring(1).PadLeft(width - 1, '0') : t.PadLeft(width, '0'))
                  : t.PadLeft(width);
            o.Append(t);
         }
         return o.ToString();
      }

      private static string Signed(bool negative, string digits, bool plus, bool space) =>
         negative ? "-" + digits : plus ? "+" + digits : space ? " " + digits : digits;

      public static double ToDouble(object x)
      {
         switch (x)
         {
            case null: return 0;
            case double d: return d;
            case int i: return i;
            case long l: return l;
            case bool b: return b ? 1 : 0;
            case string s: return Atof(s);
            case Ptr<double> p: return p.IsNull ? 0 : p[0];
            default: return 0;
         }
      }

      private static long ToLong(object x) => x is long l ? l : L(ToDouble(x));
      private static int ToInt(object x) => I(ToDouble(x));

      /// <summary>C's atof: the number a text starts with, 0 without one.</summary>
      public static double Atof(string s)
      {
         if (s == null) return 0;
         var i = 0;
         while (i < s.Length && char.IsWhiteSpace(s[i])) i++;
         var start = i;
         if (i < s.Length && (s[i] == '-' || s[i] == '+')) i++;
         while (i < s.Length && char.IsDigit(s[i])) i++;
         if (i < s.Length && s[i] == '.') { i++; while (i < s.Length && char.IsDigit(s[i])) i++; }
         if (i < s.Length && (s[i] == 'e' || s[i] == 'E'))
         {
            var j = i + 1;
            if (j < s.Length && (s[j] == '-' || s[j] == '+')) j++;
            if (j < s.Length && char.IsDigit(s[j])) { while (j < s.Length && char.IsDigit(s[j])) j++; i = j; }
         }
         return double.TryParse(s.Substring(start, i - start), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : 0;
      }
   }

   /// <summary>One trade of the simulation (lite-C: TRADE*).</summary>
   public sealed class Trade
   {
      public int nID;
      public AssetData Asset;
      public string Algo;
      public bool Long;
      public int Lots;
      public int LotsTarget;
      public bool Pending, Open, Closed, Missed;
      public double EntryLevel;          // ask price level of a pending entry, 0 = market
      public bool EntryIsStop;           // else a limit
      public int EntryBars;              // bars the pending entry still lives
      public double StopRaw, TakeRaw, TrailRaw;   // as set by the script (distance or level)
      public double StopLimit, ProfitLimit, TrailLimit;   // ask price levels, 0 = none
      public double StopStart, StopDistance;
      public double TrailSlope, TrailLock, TrailStep, TrailSpeed;
      public double ExitLevel;           // exitLong/exitShort with a price
      public bool ExitIsStop;
      public bool ExitAtMarket;          // [STALE-QUOTE] leaves at the next price
      public double PriceOpen, PriceClose;   // ask price at the entry and the exit
      public double FillOpen, FillClose;     // the prices the trade was filled at
      public double Units;               // account currency per price unit
      public double Quantity;            // units of the asset
      public double Best;                // best ask price since the entry (highest long, lowest short)
      public double MaxAsk, MinAsk;
      public double Result;
      public double Margin, Risk;
      public int BarOpen, BarClose;
      public int Life;                   // LifeTime in bars, 0 = none
      public DateTime TimeOpen, TimeClose;
      public Tmf Manage;
      public double[] V;
      public int Event;                  // [TMF-EVENTS] 1 entry, 2 stop, 3 target hit: its function is asked now
      public int Mode;                   // what its function returned last (8 once per bar, 16 at events only)
      public int ExitReason;             // 1 stop, 2 target, 3 reverse / command, 4 life time, 5 end, 6 function
      public Ptr<double> TradeVar = new Ptr<double>(8);
      public Ptr<int> TradeInt = new Ptr<int>(16);

      public double Direction => Long ? 1 : -1;
      // members of the TRADE struct scripts read
      public double fEntryPrice => PriceOpen;
      public double fExitPrice => PriceClose;
      public double fResult => Result;
      public double fUnits => Units;
      public double fStopLimit => StopLimit;
      public double fTakeProfit => ProfitLimit;
      public double fProfitLimit => ProfitLimit;
      public Ptr<double> Skill => TradeVar;
      public int nLots => Lots;
      public int nBarOpen => BarOpen;
      public int nBarClose => BarClose;
      public double tEntryDate => TimeOpen.ToOADate();
      public double tExitDate => TimeClose.ToOADate();
      public double fArg_Get(int i) => V != null && i < V.Length ? V[i] : 0;
   }
}
