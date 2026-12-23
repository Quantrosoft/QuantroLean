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

namespace QuantroLean.SierraShim
{
   /// <summary>The functions the headers declare without a body: mathematics, text, dates, files in memory. Those of the chart
   /// and of trading come from the host.</summary>
   public static class Natives
   {
      public static readonly Dictionary<string, Native> All = Table();
      private static readonly DateTime s_zero = new DateTime(1899, 12, 30);

      public static int Days(DateTime day) => (int)(day.Date - s_zero).TotalDays;
      public static long Micros(DateTime t) => (t - s_zero).Ticks / 10;
      public static DateTime Time(long micros) => s_zero.AddTicks(micros * 10);

      private static double Round(double d) => Math.Round(d, MidpointRounding.AwayFromZero);
      private static string S(V v) => Machine.Text(v.P);
      private static V Address(Seg s) => new Ptr(s, 0);

      private static Dictionary<string, Native> Table()
      {
         var t = new Dictionary<string, Native>
         {
            ["fabs"] = (m, c, a) => Math.Abs(a[0].D), ["sqrt"] = (m, c, a) => Math.Sqrt(a[0].D), ["pow"] = (m, c, a) => Math.Pow(a[0].D, a[1].D),
            ["exp"] = (m, c, a) => Math.Exp(a[0].D), ["log"] = (m, c, a) => Math.Log(a[0].D), ["log10"] = (m, c, a) => Math.Log10(a[0].D),
            ["log2"] = (m, c, a) => Math.Log2(a[0].D), ["sin"] = (m, c, a) => Math.Sin(a[0].D), ["cos"] = (m, c, a) => Math.Cos(a[0].D),
            ["tan"] = (m, c, a) => Math.Tan(a[0].D), ["asin"] = (m, c, a) => Math.Asin(a[0].D), ["acos"] = (m, c, a) => Math.Acos(a[0].D),
            ["atan"] = (m, c, a) => Math.Atan(a[0].D), ["atan2"] = (m, c, a) => Math.Atan2(a[0].D, a[1].D), ["tanh"] = (m, c, a) => Math.Tanh(a[0].D),
            ["sinh"] = (m, c, a) => Math.Sinh(a[0].D), ["cosh"] = (m, c, a) => Math.Cosh(a[0].D), ["floor"] = (m, c, a) => Math.Floor(a[0].D),
            ["ceil"] = (m, c, a) => Math.Ceiling(a[0].D), ["round"] = (m, c, a) => Round(a[0].D), ["trunc"] = (m, c, a) => Math.Truncate(a[0].D),
            ["fmod"] = (m, c, a) => a[0].D % a[1].D, ["fmax"] = (m, c, a) => double.IsNaN(a[0].D) ? a[1].D : double.IsNaN(a[1].D) ? a[0].D : Math.Max(a[0].D, a[1].D),
            ["fmin"] = (m, c, a) => double.IsNaN(a[0].D) ? a[1].D : double.IsNaN(a[1].D) ? a[0].D : Math.Min(a[0].D, a[1].D),
            ["copysign"] = (m, c, a) => Math.CopySign(a[0].D, a[1].D), ["hypot"] = (m, c, a) => Math.Sqrt(a[0].D * a[0].D + a[1].D * a[1].D),
            ["cbrt"] = (m, c, a) => Math.Cbrt(a[0].D), ["rint"] = (m, c, a) => Math.Round(a[0].D), ["nearbyint"] = (m, c, a) => Math.Round(a[0].D),
            ["expm1"] = (m, c, a) => Math.Exp(a[0].D) - 1, ["log1p"] = (m, c, a) => Math.Log(1 + a[0].D),
            ["qs_isnan"] = (m, c, a) => double.IsNaN(a[0].D), ["qs_isinf"] = (m, c, a) => double.IsInfinity(a[0].D), ["qs_nan"] = (m, c, a) => double.NaN,
            ["rand"] = (m, c, a) => Next(m) % 32768, ["qs_random"] = (m, c, a) => Next(m), ["srand"] = (m, c, a) => { m.Random = (uint)a[0].L; return 0; },
            ["time"] = (m, c, a) =>
            {
               var now = Micros(m.Host.Now) / 1000000 - 25569L * 86400;
               if (a[0].S != null) a[0].S.V[(int)a[0].L] = now;
               return now;
            },

            // text
            ["strcmp"] = (m, c, a) => string.CompareOrdinal(S(a[0]), S(a[1])),
            ["strncmp"] = (m, c, a) => string.CompareOrdinal(S(a[0]), 0, S(a[1]), 0, (int)Math.Min(a[2].L, int.MaxValue)),
            ["_stricmp"] = (m, c, a) => string.Compare(S(a[0]), S(a[1]), StringComparison.OrdinalIgnoreCase),
            ["_strnicmp"] = (m, c, a) => string.Compare(S(a[0]), 0, S(a[1]), 0, (int)Math.Min(a[2].L, int.MaxValue), StringComparison.OrdinalIgnoreCase),
            ["strlen"] = (m, c, a) => S(a[0]).Length,
            ["strstr"] = (m, c, a) => At(a[0], S(a[0]).IndexOf(S(a[1]), StringComparison.Ordinal)),
            ["strchr"] = (m, c, a) => At(a[0], a[1].L == 0 ? S(a[0]).Length : S(a[0]).IndexOf((char)a[1].L)),
            ["strrchr"] = (m, c, a) => At(a[0], S(a[0]).LastIndexOf((char)a[1].L)),
            ["strcpy"] = (m, c, a) => { Machine.Put(a[0].P, S(a[1]), int.MaxValue); return a[0]; },
            ["strcat"] = (m, c, a) => { var had = S(a[0]); Machine.Put(new Ptr(a[0].S, (int)a[0].L + had.Length), S(a[1]), int.MaxValue); return a[0]; },
            ["strncpy"] = (m, c, a) => { var s = S(a[1]); if (s.Length >= a[2].L) { for (var i = 0; i < a[2].L; i++) a[0].S.V[a[0].L + i] = s[i]; } else Machine.Put(a[0].P, s, a[2].L); return a[0]; },
            ["strcpy_s"] = (m, c, a) => { Machine.Put(a[0].P, S(a[2]), a[1].L); return 0; },
            ["strncpy_s"] = (m, c, a) => { var s = S(a[2]); Machine.Put(a[0].P, a[3].L >= 0 && s.Length > a[3].L ? s.Substring(0, (int)a[3].L) : s, a[1].L); return 0; },
            ["strcat_s"] = (m, c, a) => { var had = S(a[0]); Machine.Put(new Ptr(a[0].S, (int)a[0].L + had.Length), S(a[2]), a[1].L - had.Length); return 0; },
            ["atoi"] = (m, c, a) => (int)Lead(S(a[0]), false, out _), ["atof"] = (m, c, a) => Lead(S(a[0]), true, out _),
            ["strtol"] = (m, c, a) => { var v = (long)Lead(S(a[0]), false, out var n); End(a, n); return v; },
            ["strtod"] = (m, c, a) => { var v = Lead(S(a[0]), true, out var n); End(a, n); return v; },
            ["sprintf"] = (m, c, a) => { var s = Machine.Format(S(a[1]), a, c.Types, 2); Machine.Put(a[0].P, s, int.MaxValue); return s.Length; },
            ["snprintf"] = (m, c, a) => { var s = Machine.Format(S(a[2]), a, c.Types, 3); if (a[0].S != null) Machine.Put(a[0].P, s, a[1].L); return s.Length; },
            ["_snprintf_s"] = (m, c, a) => { var s = Machine.Format(S(a[3]), a, c.Types, 4); Machine.Put(a[0].P, s, a[1].L); return s.Length; },
            ["vsnprintf"] = (m, c, a) => { var s = More(S(a[2]), a[3]); if (a[0].S != null) Machine.Put(a[0].P, s, a[1].L); return s.Length; },
            ["qs_vfprintf"] = (m, c, a) => m.Write((int)a[0].L, More(S(a[1]), a[2])),
            ["printf"] = (m, c, a) => 0,
            ["qs_fprintf"] = (m, c, a) => m.Write((int)a[0].L, Machine.Format(S(a[1]), a, c.Types, 2)),
            ["sscanf"] = (m, c, a) => Scan(S(a[0]), S(a[1]), a),
            ["toupper"] = (m, c, a) => char.ToUpperInvariant((char)a[0].L), ["tolower"] = (m, c, a) => char.ToLowerInvariant((char)a[0].L),
            ["isdigit"] = (m, c, a) => char.IsAsciiDigit((char)a[0].L), ["isalpha"] = (m, c, a) => char.IsAsciiLetter((char)a[0].L),
            ["isalnum"] = (m, c, a) => char.IsAsciiLetterOrDigit((char)a[0].L), ["isspace"] = (m, c, a) => a[0].L == 32 || a[0].L >= 9 && a[0].L <= 13,
            ["memset"] = (m, c, a) =>
            {
               if (a[1].L != 0 && a[2].L > 0) for (var i = 0; i < a[2].L; i++) a[0].P.Safe.V[a[0].L + i] = a[1].L;
               else a[0].P.Safe.Zero((int)a[0].L, (int)a[2].L);
               return a[0];
            },
            ["memcpy"] = (m, c, a) => { a[0].P.Safe.CopyFrom(a[1].P.Safe, (int)a[1].L, (int)a[0].L, (int)a[2].L); return a[0]; },
            ["memmove"] = (m, c, a) => { a[0].P.Safe.CopyFrom(a[1].P.Safe, (int)a[1].L, (int)a[0].L, (int)a[2].L); return a[0]; },

            // files
            ["qs_open"] = (m, c, a) => m.Open(S(a[0]), S(a[1])), ["qs_close"] = (m, c, a) => m.Close((int)a[0].L),
            ["qs_write"] = (m, c, a) => m.Write((int)a[0].L, S(a[1])), ["qs_getc"] = (m, c, a) => m.Read((int)a[0].L),
            ["qs_eof"] = (m, c, a) => m.End((int)a[0].L), ["qs_seek"] = (m, c, a) => m.Seek((int)a[0].L, a[1].L, (int)a[2].L),
            ["qs_tell"] = (m, c, a) => m.Tell((int)a[0].L), ["remove"] = (m, c, a) => m.Remove(S(a[0])), ["rename"] = (m, c, a) => m.Rename(S(a[0]), S(a[1])),

            // SCString: the object's one slot keeps the text
            ["qs_str_set"] = (m, c, a) => { Machine.String(a[0].P, S(a[1])); return 0; },
            ["qs_str_format"] = (m, c, a) =>
            {
               var text = Machine.Format(S(a[2]), a, c.Types, 3);
               Machine.String(a[0].P, a[1].L != 0 ? Machine.String(a[0].P) + text : text);
               return 0;
            },
            ["qs_str_chars"] = (m, c, a) => Address(Machine.Chars(Machine.String(a[0].P))), ["qs_str_len"] = (m, c, a) => Machine.String(a[0].P).Length,
            ["qs_str_add"] = (m, c, a) => { Machine.String(a[0].P, Machine.String(a[0].P) + S(a[1])); return 0; },
            ["qs_str_cmp"] = (m, c, a) => string.Compare(Machine.String(a[0].P), S(a[1]), a[2].L != 0 ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal),
            ["qs_str_left"] = (m, c, a) =>
            {
               var s = Machine.String(a[1].P);
               var from = (int)Math.Clamp(a[2].L, 0, s.Length);
               Machine.String(a[0].P, s.Substring(from, (int)Math.Clamp(a[3].L, 0, s.Length - from)));
               return 0;
            },
            ["qs_str_find"] = (m, c, a) => { var s = Machine.String(a[0].P); return a[2].L > s.Length ? -1 : s.IndexOf(S(a[1]), (int)Math.Max(0, a[2].L), StringComparison.Ordinal); },
            ["qs_str_case"] = (m, c, a) => { var s = Machine.String(a[0].P); Machine.String(a[0].P, a[1].L != 0 ? s.ToUpperInvariant() : s.ToLowerInvariant()); return 0; },
            ["qs_choice"] = (m, c, a) =>
            {
               var list = Machine.String(a[0].P).Split(';');
               Machine.String(a[2].P, a[1].L >= 0 && a[1].L < list.Length ? list[a[1].L] : "");
               return 0;
            },

            // dates
            ["qs_ymd"] = (m, c, a) =>
            {
               var d = s_zero.AddDays(Math.Clamp(a[0].L, 0, 2000000));
               (a[1].P.Safe.V[a[1].L], a[2].P.Safe.V[a[2].L], a[3].P.Safe.V[a[3].L]) = (d.Year, d.Month, d.Day);
               return 0;
            },
            ["qs_date"] = (m, c, a) =>
            {
               if (a[0].L < 1899 || a[0].L > 9000 || a[1].L < 1 || a[1].L > 12) return 0;
               return Days(new DateTime((int)a[0].L, (int)a[1].L, 1)) + (int)a[2].L - 1;
            },

            // arrays of the chart when the compiler could not take the short way
            ["qs_at"] = (m, c, a) => Item.At((Seg)a[0].P.Safe.Ref((int)a[0].L), (int)a[1].L), ["qs_time_at"] = (m, c, a) => Item.At((Seg)a[0].P.Safe.Ref((int)a[0].L), (int)a[1].L),
            ["qs_color_at"] = (m, c, a) => Item.At((Seg)a[0].P.Safe.Ref((int)a[0].L), (int)a[1].L),
            ["qs_size"] = (m, c, a) => ((Seg)a[0].P.Safe.Ref((int)a[0].L))?.Length ?? 0,

            // persistent variables
            ["qs_pint"] = (m, c, a) => Address(m.Persistent("i", (int)a[0].L, 1)), ["qs_pint64"] = (m, c, a) => Address(m.Persistent("l", (int)a[0].L, 1)),
            ["qs_pfloat"] = (m, c, a) => Address(m.Persistent("f", (int)a[0].L, 1)), ["qs_pdouble"] = (m, c, a) => Address(m.Persistent("d", (int)a[0].L, 1)),
            ["qs_ptime"] = (m, c, a) => Address(m.Persistent("t", (int)a[0].L, 1)), ["qs_pstring"] = (m, c, a) => Address(m.Persistent("s", (int)a[0].L, 1)),
            ["qs_ppointer"] = (m, c, a) => Address(m.Persistent("p", (int)a[0].L, 1)),
            // the variables stay where references point to them
            ["qs_pclear"] = (m, c, a) => { foreach (var s in m.Kept.Values) s.Zero(0, s.Length); return 0; },

            ["qs_note"] = (m, c, a) => { m.Notes.Add("the study asks for " + S(a[0])); return 0; },
            ["qs_unsupported"] = (m, c, a) => throw new SierraException("unsupported", S(a[0])),
         };
         t["_snprintf"] = t["sprintf_s"] = t["snprintf"];
         t["vsprintf_s"] = t["vsnprintf"];
         foreach (var name in new[] { "qs_ma", "qs_stddev", "qs_extreme", "qs_sum", "qs_cross", "qs_sar", "qs_adx", "qs_rsi", "qs_order", "qs_flatten", "qs_cancel", "qs_cancel_all",
                     "qs_modify", "qs_position", "qs_order_by_id", "qs_order_by_index", "qs_fills", "qs_fill", "qs_trades", "qs_trade", "qs_statistics", "qs_attached", "qs_error_text",
                     "qs_study_array", "qs_chart_base", "qs_chart_times", "qs_containing", "qs_nearest", "qs_first_of_date", "qs_trading_date", "qs_period_start", "qs_in_session",
                     "qs_ohlc", "qs_log", "qs_format_value", "qs_format_time", "qs_convert", "qs_vap_size", "qs_vap" })
            t[name] = (m, c, a) => (m.Host?.Find(c.Name) ?? throw new SierraException("unsupported", c.Name))(m, c, a);
         return t;
      }

      private static long Next(Machine m)
      {
         m.Random = m.Random * 1103515245 + 12345;
         return m.Random >> 1;
      }

      private static V At(V text, int i) => i < 0 ? default(Ptr) : new Ptr(text.S, (int)text.L + i);

      private static void End(V[] a, int used)
      {
         if (a[1].S != null) X.Keep(new Ptr(a[0].S, (int)a[0].L + used), a[1].S, (int)a[1].L);
      }

      /// <summary>The number a text begins with, 0 without one.</summary>
      private static double Lead(string s, bool real, out int used)
      {
         var i = 0;
         while (i < s.Length && char.IsWhiteSpace(s[i])) i++;
         var from = i;
         if (i < s.Length && s[i] is '-' or '+') i++;
         while (i < s.Length && char.IsAsciiDigit(s[i])) i++;
         if (real)
         {
            if (i < s.Length && s[i] == '.') { i++; while (i < s.Length && char.IsAsciiDigit(s[i])) i++; }
            if (i < s.Length && s[i] is 'e' or 'E')
            {
               var k = i + 1;
               if (k < s.Length && s[k] is '-' or '+') k++;
               if (k < s.Length && char.IsAsciiDigit(s[k])) { while (k < s.Length && char.IsAsciiDigit(s[k])) k++; i = k; }
            }
         }
         used = i;
         if (double.TryParse(s.AsSpan(from, i - from), NumberStyles.Float, CultureInfo.InvariantCulture, out var v)) return v;
         used = 0;
         return 0;
      }

      private static string More(string format, V list)
      {
         var (a, types) = ((V[], T[]))((Seg)list.P.Safe.Ref((int)list.L) ?? list.S).Tag;
         return Machine.Format(format, a, types, 0);
      }

      private static int Scan(string s, string f, V[] a)
      {
         var (at, next, done) = (0, 2, 0);
         for (var i = 0; i < f.Length; i++)
         {
            if (char.IsWhiteSpace(f[i])) { while (at < s.Length && char.IsWhiteSpace(s[at])) at++; continue; }
            if (f[i] != '%')
            {
               if (at >= s.Length || s[at] != f[i]) return done;
               at++;
               continue;
            }
            i++;
            while (i < f.Length && (char.IsAsciiDigit(f[i]) || f[i] is 'l' or 'h')) i++;
            var rest = s.Substring(at);
            if (f[i] is 'd' or 'i' or 'u' or 'f' or 'g')
            {
               var v = Lead(rest, f[i] is 'f' or 'g', out var used);
               if (used == 0) return done;
               at += used;
               var p = a[next++].P;
               if (f[i] is 'f' or 'g') p.Safe.Double(p.O, v); else p.Safe.V[p.O] = (long)v;
            }
            else if (f[i] == 's')
            {
               while (at < s.Length && char.IsWhiteSpace(s[at])) at++;
               var from = at;
               while (at < s.Length && !char.IsWhiteSpace(s[at])) at++;
               if (at == from) return done;
               Machine.Put(a[next++].P, s.Substring(from, at - from), int.MaxValue);
            }
            else throw new SierraException("unsupported", "sscanf %" + f[i]);
            done++;
         }
         return done;
      }
   }
}
