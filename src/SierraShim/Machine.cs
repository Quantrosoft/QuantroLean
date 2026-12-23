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
using System.Text;

namespace QuantroLean.SierraShim
{
   /// <summary>What runs a study: its compiled functions, and what they keep between calls. A study reaches nothing but the
   /// functions of <see cref="Natives"/>: no process, no network, no file of the computer [NO-FILES].</summary>
   public sealed class Machine
   {
      public readonly Unit Unit;
      public readonly Compiler Compiler;
      public readonly Dictionary<(string Kind, int Key), Seg> Kept = new Dictionary<(string, int), Seg>();   // persistent variables
      public readonly HashSet<string> Notes = new HashSet<string>();
      public IStudyHost Host;
      internal int Depth;
      internal F Frame;
      internal uint Random = 1;

      private sealed class OpenFile { public StringBuilder Text; public int At; }
      private readonly Dictionary<string, StringBuilder> _files = new Dictionary<string, StringBuilder>(StringComparer.OrdinalIgnoreCase);
      private readonly Dictionary<int, OpenFile> _open = new Dictionary<int, OpenFile>();

      public Machine(Unit unit)
      {
         Unit = unit;
         Compiler = new Compiler(this, Unit);
      }

      /// <summary>What a function without parameters returns, as an integer.</summary>
      public long Number(string id)
      {
         var fn = Compiler.Function(id);
         var g = fn.Rent();
         Depth = 0;
         fn.Run(g);
         var r = g.RL;
         fn.Return(g);
         return r;
      }

      /// <summary>Calls an exported study function: its one parameter is the study interface.</summary>
      public void Study(Fn fn, Ptr sc)
      {
         var g = fn.Rent();
         X.Keep(sc, g.S, fn.Params[0].Slot);
         Depth = 0;
         fn.Run(g);
         fn.Return(g);
      }

      /// <summary>An object of a type of the header, made by its constructor.</summary>
      public Ptr Make(string type)
      {
         var t = Unit.Record(type);
         var s = new Seg(Math.Max(1, t.Size));
         foreach (var i in Unit.Inner(t.Rec.Decl))
            if (Unit.Kind(i) == "CXXConstructorDecl" && !Unit.Inner(i).Any(p => Unit.Kind(p) == "ParmVarDecl") && Unit.Inner(Unit.Body(Unit.Str(i, "id"))).Any(b => Unit.Kind(b) == "CompoundStmt"))
            {
               var fn = Compiler.Function(Unit.Str(i, "id"));
               var g = fn.Rent();
               g.This = new Ptr(s, 0);
               fn.Run(g);
               fn.Return(g);
               break;
            }
         return new Ptr(s, 0);
      }

      internal void Copy(T t, Seg from, int a, Seg to, int b, bool assign)
      {
         if (from == to && a == b) return;
         if (t.Kind == K.Array)
         {
            var n = t.To.Size;
            for (var i = 0; i < t.Count; i++) Copy(t.To, from, a + i * n, to, b + i * n, assign);
            return;
         }
         if (t.Kind != K.Rec) { to.CopyFrom(from, a, b, t.Size); return; }
         var r = t.Rec;
         var size = r.Size;
         if (r.Plain) { to.CopyFrom(from, a, b, size); return; }
         var own = assign ? r.CopyAssign : r.CopyCtor;
         if (own != null)
         {
            if (!assign) to.Zero(b, size);
            var fn = Compiler.Function(own);
            var g = fn.Rent();
            g.This = new Ptr(to, b);
            X.Keep(new Ptr(from, a), g.S, fn.Params[0].Slot);
            fn.Run(g);
            fn.Return(g);
            return;
         }
         foreach (var (rec, offset) in r.Bases) Copy(new T { Kind = K.Rec, Rec = rec }, from, a + offset, to, b + offset, assign);
         foreach (var (_, _, type, offset) in r.Fields) Copy(type, from, a + offset, to, b + offset, assign);
      }

      public Seg Persistent(string kind, int key, int size)
      {
         if (!Kept.TryGetValue((kind, key), out var s)) Kept[(kind, key)] = s = new Seg(size);
         return s;
      }

      // ---- text -------------------------------------------------------------------------------------------------------

      public static Seg Chars(string text)
      {
         var s = new Seg(text.Length + 1);
         for (var i = 0; i < text.Length; i++) s.V[i] = text[i] < 128 ? text[i] : (sbyte)text[i];
         return s;
      }

      public static string Text(Ptr p)
      {
         if (p.S == null) return "";
         var b = new StringBuilder();
         for (var i = p.O; i < p.S.Length && p.S.V[i] != 0; i++) b.Append((char)(byte)p.S.V[i]);
         return b.ToString();
      }

      public static void Put(Ptr to, string text, long room)
      {
         var n = (int)Math.Min(text.Length, Math.Max(0, room - 1));
         var s = to.Safe;
         if (to.O + n >= s.Length) throw new SierraException("runtime", "text written behind the end of its buffer");
         for (var i = 0; i < n; i++) s.V[to.O + i] = text[i] < 128 ? text[i] : (sbyte)text[i];
         if (room > 0) s.V[to.O + n] = 0;
      }

      public static string String(Ptr p) => (string)p.Safe.Ref(p.O) ?? "";
      public static void String(Ptr p, string text) => p.Safe.SetRef(p.O, text);

      /// <summary>printf's rules for the conversions the studies use.</summary>
      public static string Format(string f, V[] a, T[] types, int next)
      {
         var b = new StringBuilder();
         for (var i = 0; i < f.Length; i++)
         {
            if (f[i] != '%') { b.Append(f[i]); continue; }
            if (++i >= f.Length) break;
            if (f[i] == '%') { b.Append('%'); continue; }
            var (left, plus, zero, space, sharp) = (false, false, false, false, false);
            for (; i < f.Length && "-+0 #".IndexOf(f[i]) >= 0; i++)
               switch (f[i]) { case '-': left = true; break; case '+': plus = true; break; case '0': zero = true; break; case ' ': space = true; break; default: sharp = true; break; }
            int Number()
            {
               if (i < f.Length && f[i] == '*') { i++; return next < a.Length ? (int)a[next++].L : 0; }
               var n = 0;
               for (; i < f.Length && char.IsAsciiDigit(f[i]); i++) n = n * 10 + f[i] - '0';
               return n;
            }
            var width = Number();
            var precision = -1;
            if (i < f.Length && f[i] == '.') { i++; precision = Number(); }
            var wide = false;
            for (; i < f.Length && ("hlLzjtw".IndexOf(f[i]) >= 0 || f[i] == 'I'); i++)
            {
               if (f[i] == 'l' && i + 1 < f.Length && f[i + 1] == 'l' || f[i] == 'z') wide = true;
               if (f[i] == 'I' && i + 2 < f.Length && f[i + 1] == '6') { wide = true; i += 2; }
            }
            if (i >= f.Length) break;
            var c = f[i];
            var v = next < a.Length ? a[next] : default;
            var t = next < a.Length ? types[next] : T.Int;
            next++;
            string text;
            if (c == 's')
               text = t.Kind == K.Rec ? (string)v.S.Ref((int)v.L) ?? "" : t.Kind == K.Ptr || t.Kind == K.Array ? Text(v.P) : "(null)";
            else if (c == 'c') text = ((char)(byte)v.L).ToString();
            else if (c == 'p') text = v.S == null ? "0000000000000000" : v.L.ToString("X16", CultureInfo.InvariantCulture);
            else
            {
               double d;
               long l;
               if (t.Kind == K.Rec) { l = v.S.V[(int)v.L]; d = l / 86400000000.0; l = (long)d; }       // a date and time: days
               else if (t.Kind == K.Float) { d = v.D; l = T.Int.FromDouble(d); }
               else { l = v.L; d = t.ToDouble(l); }
               text = c is 'd' or 'i' ? (wide ? l : (int)l).ToString(CultureInfo.InvariantCulture)
                  : c == 'u' ? (wide ? (ulong)l : (uint)l).ToString(CultureInfo.InvariantCulture)
                  : c is 'x' or 'X' ? (wide ? (ulong)l : (uint)l).ToString(c == 'x' ? "x" : "X", CultureInfo.InvariantCulture)
                  : c is 'f' or 'F' or 'e' or 'E' or 'g' or 'G' ? Real(d, c, precision, sharp) : throw new SierraException("unsupported", "conversion %" + c);
               if (c is 'd' or 'i' or 'u' && precision > 0)
               {
                  var minus = text[0] == '-' ? "-" : "";
                  text = minus + text.Substring(minus.Length).PadLeft(precision, '0');
               }
               if (text[0] != '-') text = (plus ? "+" : space ? " " : "") + text;
               if (zero && !left && text.Length < width)
               {
                  var sign = text[0] is '-' or '+' or ' ' ? text.Substring(0, 1) : "";
                  text = sign + text.Substring(sign.Length).PadLeft(width - sign.Length, '0');
               }
            }
            if (c == 's' && precision >= 0 && text.Length > precision) text = text.Substring(0, precision);
            b.Append(left ? text.PadRight(width) : text.PadLeft(width));
         }
         return b.ToString();
      }

      private static string Real(double d, char c, int precision, bool sharp)
      {
         if (double.IsNaN(d)) return "nan";
         if (double.IsInfinity(d)) return d > 0 ? "inf" : "-inf";
         if (precision < 0) precision = 6;
         var inv = CultureInfo.InvariantCulture;
         if (c is 'f' or 'F') return d.ToString("F" + precision, inv);
         string Exp(int p)
         {
            var s = d.ToString((c is 'e' or 'g' ? "0." : "0.") + new string('0', p) + (c is 'E' or 'G' ? "E+00" : "e+00"), inv);
            return p == 0 ? s.Replace(".", "") : s;
         }
         if (c is 'e' or 'E') return Exp(precision);
         if (precision == 0) precision = 1;
         if (d == 0) return "0";
         var x = (int)Math.Floor(Math.Log10(Math.Abs(d)));
         if (Math.Round(Math.Abs(d) / Math.Pow(10, x), precision - 1) >= 10) x++;
         var r = x < -4 || x >= precision ? Exp(precision - 1) : d.ToString("F" + Math.Max(0, precision - 1 - x), inv);
         if (sharp) return r;
         var tail = r.IndexOf('e') >= 0 ? r.Substring(r.IndexOf('e')) : r.IndexOf('E') >= 0 ? r.Substring(r.IndexOf('E')) : "";
         r = r.Substring(0, r.Length - tail.Length);
         return (r.IndexOf('.') >= 0 ? r.TrimEnd('0').TrimEnd('.') : r) + tail;
      }

      // ---- files, in memory [NO-FILES] ----------------------------------------------------------------------------------

      internal int Open(string name, string mode)
      {
         if (mode.StartsWith("r", StringComparison.Ordinal) && !_files.ContainsKey(name)) return 0;
         if (mode.StartsWith("w", StringComparison.Ordinal) || !_files.TryGetValue(name, out var text)) _files[name] = text = new StringBuilder();
         Notes.Add("[NO-FILES] the study's files stay in memory");
         var h = _open.Count == 0 ? 1 : _open.Keys.Max() + 1;
         _open[h] = new OpenFile { Text = text, At = mode[0] == 'a' ? text.Length : 0 };
         return h;
      }

      internal int Close(int h) => _open.Remove(h) ? 0 : -1;

      internal int Write(int h, string text)
      {
         if (!_open.TryGetValue(h, out var f)) return -1;
         if (f.Text.Length > 4_000_000) f.Text.Clear();              // a log nobody reads
         f.Text.Append(text);
         f.At = f.Text.Length;
         return text.Length;
      }

      internal int Read(int h) => _open.TryGetValue(h, out var f) && f.At < f.Text.Length ? f.Text[f.At++] : -1;
      internal bool End(int h) => !_open.TryGetValue(h, out var f) || f.At >= f.Text.Length;
      internal long Tell(int h) => _open.TryGetValue(h, out var f) ? f.At : -1;

      internal int Seek(int h, long to, int from)
      {
         if (!_open.TryGetValue(h, out var f)) return -1;
         f.At = (int)Math.Clamp((from == 0 ? 0 : from == 1 ? f.At : f.Text.Length) + to, 0, f.Text.Length);
         return 0;
      }

      internal int Remove(string name) => _files.Remove(name) ? 0 : -1;

      internal int Rename(string from, string to)
      {
         if (!_files.Remove(from, out var f)) return -1;
         _files[to] = f;
         return 0;
      }
   }

   /// <summary>The chart and the trading a study asks for.</summary>
   public interface IStudyHost
   {
      DateTime Now { get; }                                          // of the data, in the chart's time zone
      Native Find(string name);                                      // a function of the chart or of trading
   }
}
