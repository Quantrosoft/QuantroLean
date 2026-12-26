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
   /// <summary>A value of the language: a number, an array with one element per bar, a text or an object. The empty value
   /// (Null) is NaN: it passes through arithmetic and comparisons, and no condition is true for it [NULL].</summary>
   public readonly struct V
   {
      public readonly double N;
      public readonly double[] A;
      public readonly object O;

      public V(double number) { N = number; A = null; O = null; }
      public V(double[] array) { N = 0; A = array; O = null; }
      public V(object other) { N = 0; A = null; O = other; }

      public static readonly V Null = new V(double.NaN);
      public static implicit operator V(double number) => new V(number);
      public static implicit operator V(double[] array) => new V(array);
      public static implicit operator V(string text) => new V((object)text);
      public static implicit operator V(bool flag) => new V(flag ? 1.0 : 0.0);

      public bool IsArray => A != null;
      public bool IsText => O is string;
      public bool IsNumber => A == null && O == null;

      public string Kind => A != null ? "array" : O is string ? "text" : O != null ? "object" : "number";
   }

   internal enum Flow { Next, Break, Continue, Return }

   internal abstract class Node
   {
      public int Line;
      public virtual V Eval(Interp x) => throw new AflException("syntax", $"line {Line}: a statement where a value is needed");
      public virtual Flow Exec(Interp x) { Eval(x); return Flow.Next; }
   }

   internal sealed class NumberNode : Node
   {
      public double Value;
      public override V Eval(Interp x) => Value;
   }

   internal sealed class TextNode : Node
   {
      public string Value;
      public override V Eval(Interp x) => Value;
   }

   internal sealed class VarNode : Node
   {
      public string Name;
      public int Slot;
      public bool Local;

      public override V Eval(Interp x)
      {
         var cells = Local ? x.Locals : x.Globals;
         ref var cell = ref cells[Slot];
         if (!cell.Set)
         {
            if (!Local && x.Reserved(Name, out var value)) { cell.Set = true; cell.Value = value; }
            else if (!Local && x.Program.Unset.Contains(Name)) { cell.Set = true; cell.Value = V.Null; }
            else throw new AflException("runtime", $"line {Line}: variable '{Name}' used without having been initialized");
         }
         cell.Owned = false;                    // the array is now also in the hands of whoever asked for it
         return cell.Value;
      }

      /// <summary>The cell without giving its array away: for one element of it.</summary>
      public ref Cell At(Interp x)
      {
         var cells = Local ? x.Locals : x.Globals;
         ref var cell = ref cells[Slot];
         if (!cell.Set && !Local && x.Reserved(Name, out var value)) { cell.Set = true; cell.Value = value; }
         return ref cell;
      }
   }

   /// <summary>A variable's place. Owned: no other variable or value shares the array, so an element may change in place.</summary>
   internal struct Cell
   {
      public V Value;
      public bool Set, Owned;
   }

   internal sealed class IndexNode : Node
   {
      public Node Array, Index;

      public int Position(Interp x)
      {
         var i = x.Number(Index.Eval(x), Line, "an array index");
         if (double.IsNaN(i)) throw new AflException("runtime", $"line {Line}: the array index is Null");
         var at = (int)i;
         if (at < 0 || at >= x.Count) throw new AflException("runtime", $"line {Line}: subscript {at} out of range (0..{x.Count - 1})");
         return at;
      }

      public override V Eval(Interp x)
      {
         V value;
         if (Array is VarNode v)
         {
            ref var cell = ref v.At(x);
            if (!cell.Set) throw new AflException("runtime", $"line {Line}: variable '{v.Name}' used without having been initialized");
            value = cell.Value;
         }
         else
            value = Array.Eval(x);
         var at = Position(x);
         if (value.IsArray) return value.A[at];
         if (value.IsNumber) return value;                      // a number stands for the same value on every bar
         throw new AflException("runtime", $"line {Line}: [] on a {value.Kind}");
      }
   }

   internal sealed class AssignNode : Node
   {
      public Node Target, Value;
      public char Op;             // '=' or the operator of a combined assignment
      public bool OldValue;       // i++ gives the value before the step

      private static V Combine(Interp x, char op, V left, V right, int line) => op == '=' ? right : Maths.Binary(x, op.ToString(), left, right, line);

      public override V Eval(Interp x)
      {
         if (Target is VarNode v)
         {
            var right = Value.Eval(x);
            var before = Op == '=' ? default : v.Eval(x);
            var after = Combine(x, Op, before, right, Line);
            ref var cell = ref v.At(x);
            cell.Value = after;
            cell.Set = true;
            cell.Owned = false;
            if (!v.Local) x.Touched(v.Name);
            return OldValue ? before : after;
         }
         if (Target is IndexNode index && index.Array is VarNode av)
         {
            var right = Value.Eval(x);
            var at = index.Position(x);
            ref var cell = ref av.At(x);
            if (!cell.Set) { cell.Value = Maths.Fill(x.Count, double.NaN); cell.Set = cell.Owned = true; }
            else if (cell.Value.IsNumber) { cell.Value = Maths.Fill(x.Count, cell.Value.N); cell.Owned = true; }
            else if (!cell.Value.IsArray) throw new AflException("runtime", $"line {Line}: [] on a {cell.Value.Kind}");
            else if (!cell.Owned) { cell.Value = (double[])cell.Value.A.Clone(); cell.Owned = true; }
            double before = cell.Value.A[at];
            var after = x.Number(Combine(x, Op, before, right, Line), Line, "an array element");
            cell.Value.A[at] = after;
            if (!av.Local) x.Touched(av.Name);
            return OldValue ? before : after;
         }
         if (Target is MemberNode member) return member.Eval(x);
         throw new AflException("syntax", $"line {Line}: the left side of '=' is not a variable");
      }
   }

   internal sealed class UnaryNode : Node
   {
      public char Op;
      public Node Value;

      public override V Eval(Interp x)
      {
         var v = Value.Eval(x);
         if (v.O != null) throw new AflException("runtime", $"line {Line}: '{Op}' on a {v.Kind}");
         if (v.A == null) return Op == '-' ? -v.N : double.IsNaN(v.N) ? double.NaN : v.N == 0 ? 1 : 0;
         var r = new double[v.A.Length];
         if (Op == '-') for (var i = 0; i < r.Length; i++) r[i] = -v.A[i];
         else for (var i = 0; i < r.Length; i++) r[i] = double.IsNaN(v.A[i]) ? double.NaN : v.A[i] == 0 ? 1 : 0;
         return r;
      }
   }

   internal sealed class BinaryNode : Node
   {
      public string Op;
      public Node Left, Right;

      public override V Eval(Interp x)
      {
         var left = Left.Eval(x);
         if (left.IsNumber)
         {
            // two numbers: the right side only runs when it decides
            if (Op == "&&" && left.N == 0) return 0;
            if (Op == "||" && left.N != 0 && !double.IsNaN(left.N)) return 1;
         }
         return Maths.Binary(x, Op, left, Right.Eval(x), Line);
      }
   }

   internal sealed class CallNode : Node
   {
      public string Name;
      public Node[] Args;
      private Func<Interp, V[], V> _function;

      public override V Eval(Interp x)
      {
         if (x.Program.Functions.TryGetValue(Name, out var user))
         {
            var values = new V[Args.Length];
            for (var i = 0; i < values.Length; i++) values[i] = Args[i].Eval(x);
            return x.Call(user, values, Line);
         }
         if (x.Program.NotNeeded.Contains(Name))
         {
            x.World.Note($"[NOT-NEEDED] {Name}() is not there; no signal depends on it");
            return V.Null;
         }
         if (_function == null && !Library.Functions.TryGetValue(Name, out _function))
            throw new AflException("unsupported", $"line {Line}: function {Name}()");
         var args = new V[Args.Length];
         for (var i = 0; i < args.Length; i++) args[i] = Args[i].Eval(x);
         x.Line = Line;
         try { return _function(x, args); }
         catch (IndexOutOfRangeException) { throw new AflException("runtime", $"line {Line}: {Name}() has too few arguments"); }
      }
   }

   /// <summary>typeof(): "undefined" for a name that was never set, else what its value is, or that it is a function [TYPEOF].</summary>
   internal sealed class TypeofNode : Node
   {
      public Node Value;
      public string Name;        // the name alone, null for a longer expression

      public override V Eval(Interp x)
      {
         V value;
         if (Name != null && Value is VarNode v)
         {
            ref var cell = ref v.At(x);
            if (!cell.Set)
               return x.Program.Functions.ContainsKey(Name) ? "user function" : Library.Functions.ContainsKey(Name) ? "function" : "undefined";
            value = cell.Value;
         }
         else
            value = Value.Eval(x);
         return value.IsArray ? "array" : value.IsText ? "string" : value.IsNumber ? "number" : "object";
      }
   }

   internal sealed class MemberNode : Node
   {
      public Node Object;
      public string Name;
      public Node[] Args;
      public override V Eval(Interp x) => throw new AflException("refused", $"line {Line}: a method of an object of the platform (.{Name})");
   }

   internal sealed class ExprNode : Node
   {
      public Node Value;
      public override Flow Exec(Interp x) { Value.Eval(x); return Flow.Next; }
   }

   internal sealed class BlockNode : Node
   {
      public readonly List<Node> Body = new List<Node>();

      public override Flow Exec(Interp x)
      {
         foreach (var s in Body)
         {
            var flow = s.Exec(x);
            if (flow != Flow.Next) return flow;
         }
         return Flow.Next;
      }
   }

   internal sealed class IfNode : Node
   {
      public Node Test, Then, Else;

      public override Flow Exec(Interp x) =>
         x.True(Test.Eval(x), Line) ? Then?.Exec(x) ?? Flow.Next : Else?.Exec(x) ?? Flow.Next;
   }

   internal sealed class LoopNode : Node
   {
      public Node Init, Test, Step, Body;
      public bool BodyFirst;

      public override Flow Exec(Interp x)
      {
         Init?.Eval(x);
         for (var first = BodyFirst; first || Test == null || x.True(Test.Eval(x), Line); first = false)
         {
            x.Step(Line);
            var flow = Body?.Exec(x) ?? Flow.Next;
            if (flow == Flow.Break) break;
            if (flow == Flow.Return) return flow;
            Step?.Eval(x);
         }
         return Flow.Next;
      }
   }

   internal sealed class SwitchNode : Node
   {
      public Node Value;
      public readonly List<(Node Value, int At)> Cases = new List<(Node, int)>();
      public readonly List<Node> Body = new List<Node>();
      public int Default = -1;

      public override Flow Exec(Interp x)
      {
         var value = Value.Eval(x);
         var at = Default;
         foreach (var (test, start) in Cases)
         {
            var c = test.Eval(x);
            if (value.IsText || c.IsText ? value.IsText && c.IsText && (string)value.O == (string)c.O
                                         : x.Number(value, Line, "a switch value") == x.Number(c, Line, "a case value"))
            {
               at = start;
               break;
            }
         }
         if (at < 0) return Flow.Next;
         for (var i = at; i < Body.Count; i++)
         {
            var flow = Body[i].Exec(x);
            if (flow == Flow.Break) break;
            if (flow != Flow.Next) return flow;
         }
         return Flow.Next;
      }
   }

   internal sealed class JumpNode : Node
   {
      public Flow Flow;
      public Node Value;

      public override Flow Exec(Interp x)
      {
         if (Flow == Flow.Return) x.Result = Value?.Eval(x) ?? V.Null;
         return Flow;
      }
   }

   internal sealed class FunctionNode
   {
      public string Name;
      public int Line, Parameters, Locals;
      public BlockNode Body;
   }

   /// <summary>The bars a formula sees: arrays of one length, oldest first. Times are the bars' starts in the exchange's
   /// time zone.</summary>
   public sealed class AflBars
   {
      public double[] O, H, L, C, V, Oi;
      public DateTime[] Start;
      public int Count => C.Length;
   }

   /// <summary>What a run of a formula needs from its surroundings.</summary>
   public interface IAflWorld
   {
      string Symbol { get; }
      /// <summary>The bar interval in seconds (86400 for daily bars).</summary>
      int Interval { get; }
      double TickSize { get; }
      double MarginDeposit { get; }
      /// <summary>First bar of the test (index into the bars); the bars before it are history.</summary>
      int TestStart { get; }
      /// <summary>The start of the bar that follows the last one, to tell whether that one completes a longer bar.</summary>
      DateTime NextStart { get; }
      /// <summary>Another symbol's bars on the same time axis, or null when there is no data for it.</summary>
      AflBars Foreign(string symbol);
      /// <summary>The value a run gives to a parameter instead of the formula's default, or null.</summary>
      string Parameter(string name);
      void Note(string text);
   }

   /// <summary>Runs a parsed formula once over a set of bars.</summary>
   public sealed class Interp
   {
      internal readonly AflProgram Program;
      internal readonly Cell[] Globals;
      internal Cell[] Locals;
      internal V Result;
      internal int Line;
      public AflBars Bars { get; private set; }
      public IAflWorld World { get; private set; }
      /// <summary>The settings the formula made: options, delays, stops, the backtest mode.</summary>
      public AflSettings Settings { get; private set; }
      public int Count { get; private set; }
      private long _steps;
      private int _depth;
      internal int FrameSeconds;                              // 0 = the base time frame
      internal readonly Dictionary<string, double[]> Composites = new Dictionary<string, double[]>(StringComparer.OrdinalIgnoreCase);

      // a loop that never ends stops the run instead of the machine
      private const long MaxSteps = 400_000_000;

      public Interp(AflProgram program)
      {
         Program = program;
         Globals = new Cell[program.Globals.Count];
      }

      /// <summary>[STATIC-VARIABLES] What StaticVarSet() stored; numbers and texts stay from one run of the formula to the next.</summary>
      internal readonly Dictionary<string, V> Statics = new Dictionary<string, V>(StringComparer.OrdinalIgnoreCase);
      private readonly Dictionary<string, V> _dynamic = new Dictionary<string, V>(StringComparer.OrdinalIgnoreCase);

      /// <summary>A global variable whose name a text gives.</summary>
      internal void PutDynamic(string name, V value)
      {
         _dynamic[name] = value;
         Put(name.ToLowerInvariant(), value);
      }

      internal V GetDynamic(string name)
      {
         var low = name.ToLowerInvariant();
         if (Program.Globals.TryGetValue(low, out var slot) && Globals[slot].Set) return Get(low);
         return _dynamic.TryGetValue(name, out var value) ? value : Reserved(low, out value) ? value : V.Null;
      }

      /// <summary>The pass fills the composites only: one that is not there yet reads as empty.</summary>
      internal bool Scan { get; private set; }
      internal bool Scanned { get; private set; }

      /// <summary>One pass of the formula over the bars.</summary>
      public void Run(AflBars bars, IAflWorld world)
      {
         Composites.Clear();
         if (!Scanned)
            try
            {
               Pass(bars, world);
               return;
            }
            catch (AflException e) when (e.Kind == "composite")
            {
               // [COMPOSITE-SCAN] the formula reads a composite before it writes it: its user runs it as a scan first, the
               // backtest then reads what the scan stored
               Scanned = true;
               Composites.Clear();
            }
         Scan = true;
         Pass(bars, world);
         Scan = false;
         Pass(bars, world);
      }

      private void Pass(AflBars bars, IAflWorld world)
      {
         Bars = bars;
         World = world;
         Count = bars.Count;
         Settings = new AflSettings();
         System.Array.Clear(Globals);
         _dynamic.Clear();
         foreach (var key in Statics.Where(e => e.Value.IsArray).Select(e => e.Key).ToList()) Statics.Remove(key);
         Locals = null;
         FrameSeconds = 0;
         _steps = 0;
         _depth = 0;
         foreach (var s in Program.Body)
            if (s.Exec(this) == Flow.Return) break;
      }

      internal V Call(FunctionNode f, V[] args, int line)
      {
         if (args.Length != f.Parameters)
            throw new AflException("runtime", $"line {line}: {f.Name}() has {f.Parameters} parameters, the call gives {args.Length}");
         if (++_depth > 200) throw new AflException("runtime", $"line {line}: {f.Name}() calls itself without end");
         var outer = Locals;
         var cells = new Cell[f.Locals];
         for (var i = 0; i < args.Length; i++) cells[i] = new Cell { Value = args[i], Set = true };
         Locals = cells;
         Result = V.Null;
         f.Body.Exec(this);
         Locals = outer;
         _depth--;
         return Result;
      }

      internal void Step(int line)
      {
         if (++_steps > MaxSteps) throw new AflException("runtime", $"line {line}: a loop without end");
      }

      internal double Number(V v, int line, string what)
      {
         if (v.IsNumber) return v.N;
         throw new AflException("runtime", $"line {line}: {what} must be a number, not {v.Kind}");
      }

      internal bool True(V v, int line)
      {
         if (!v.IsNumber) throw new AflException("runtime", $"line {line}: a condition requires a number, not {v.Kind}");
         return v.N != 0 && !double.IsNaN(v.N);
      }

      /// <summary>A price array of the current time frame.</summary>
      internal double[] Price(string name) => Array(Get(name));

      internal V Get(string name)
      {
         if (Program.Globals.TryGetValue(name, out var slot) && Globals[slot].Set)
         {
            Globals[slot].Owned = false;
            return Globals[slot].Value;
         }
         return Reserved(name, out var value) ? value : V.Null;
      }

      internal void Put(string name, V value)
      {
         if (!Program.Globals.TryGetValue(name, out var slot)) return;      // the formula never reads it
         Globals[slot] = new Cell { Value = value, Set = true };
      }

      internal void Touched(string name)
      {
         if (name == "positionsize") Settings.SizeSet = true;
      }

      internal double[] Array(V v)
      {
         if (v.IsArray) return v.A;
         if (v.IsNumber) return Maths.Fill(Count, v.N);
         throw new AflException("runtime", $"line {Line}: an array is needed, not {v.Kind}");
      }

      /// <summary>The names the platform sets before the formula runs. Their value here is the one a formula reads that did
      /// not set them.</summary>
      internal bool Reserved(string name, out V value)
      {
         switch (name)
         {
            case "o": value = Prices().O; return true;
            case "h": value = Prices().H; return true;
            case "l": value = Prices().L; return true;
            case "c": value = Prices().C; return true;
            case "v": value = Prices().V; return true;
            case "oi": value = Prices().Oi; return true;
            case "avg": case "average": case "a":           // the oldest formulas write A for the average
            {
               var p = Prices();
               var avg = new double[Count];
               for (var i = 0; i < Count; i++) avg[i] = (p.H[i] + p.L[i] + p.C[i]) / 3;
               value = avg;
               return true;
            }
            case "aux1": case "aux2":
               World.Note($"[NO-AUX] the data have no field {name}");
               value = new double[Count];
               return true;
            case "buy": case "sell": case "short": case "cover": value = 0; return true;
            // trade prices as the platform presets them: its settings trade on the close
            case "buyprice": case "sellprice": case "shortprice": case "coverprice": value = Prices().C; return true;
            case "positionsize": value = -100; return true;
            case "positionscore": value = 1; return true;
            case "ticksize": value = World.TickSize; return true;
            case "roundlotsize": value = 1; return true;
            case "pointvalue": value = 1; return true;
            case "margindeposit": value = World.MarginDeposit; return true;
            case "barcount": value = Count; return true;
            case "filter": case "exclude": case "maxgraph": value = 0; return true;
            case "title": case "tooltip": value = ""; return true;
         }
         return IsConstant(name, out value);
      }

      private AflBars _frame;
      internal AflBars Prices() => FrameSeconds == 0 ? Bars : _frame;

      internal void SetFrame(int seconds, AflBars bars)
      {
         FrameSeconds = seconds;
         _frame = bars;
         // the price variables follow the time frame
         foreach (var name in s_prices)
            if (Program.Globals.TryGetValue(name, out var slot)) Globals[slot] = default;
      }

      private static readonly string[] s_prices = { "o", "h", "l", "c", "v", "oi", "avg" };

      private static readonly HashSet<string> s_reserved = new HashSet<string>
      {
         "o", "h", "l", "c", "v", "oi", "avg", "buy", "sell", "short", "cover", "buyprice", "sellprice", "shortprice", "coverprice",
         "positionsize", "positionscore", "ticksize", "roundlotsize", "pointvalue", "margindeposit", "barcount", "filter", "exclude",
         "maxgraph", "title", "tooltip",
      };

      internal static bool IsReserved(string name) => s_reserved.Contains(name);
      internal static bool IsConstant(string name) => IsConstant(name, out _);

      private static readonly Dictionary<string, double> s_constants = new Dictionary<string, double>
      {
         ["true"] = 1, ["false"] = 0, ["null"] = double.NaN,
         ["stoptypeloss"] = 0, ["stoptypeprofit"] = 1, ["stoptypetrailing"] = 2, ["stoptypetrail"] = 2, ["stoptypenbar"] = 3,
         ["stopmodedisable"] = 0, ["stopmodepercent"] = 1, ["stopmodebars"] = 1, ["stopmodepoint"] = 2, ["stopmoderisk"] = 3,
         ["spsnochange"] = 0, ["spsvalue"] = 1, ["spspercentofequity"] = 2, ["spspercentofposition"] = 3, ["spsshares"] = 4,
         ["backtestregular"] = 0, ["backtestregularraw"] = 1, ["backtestregularrawmulti"] = 2, ["backtestregularraw2"] = 3,
         ["backtestregularraw2multi"] = 4, ["backtestrotational"] = 5,
         ["sigscalein"] = AflSettings.ScaleIn, ["sigscaleout"] = AflSettings.ScaleOut,
         ["in1minute"] = 60, ["in5minute"] = 300, ["in15minute"] = 900, ["inhourly"] = 3600, ["indaily"] = 86400,
         ["inweekly"] = 432001, ["inmonthly"] = 2160001, ["inquarterly"] = 6480001, ["inyearly"] = 25920001,
         ["expandlast"] = 0, ["expandfirst"] = 1, ["expandpoint"] = 2,
         ["compresslast"] = 0, ["compressopen"] = 1, ["compresshigh"] = 2, ["compresslow"] = 3, ["compressvolume"] = 4,
         ["actionindicator"] = 1, ["actioncommentary"] = 2, ["actionscan"] = 3, ["actionexplore"] = 4, ["actionbacktest"] = 5,
         ["actionportfolio"] = 6, ["formatdatetime"] = 1, ["formatchar"] = 2,
         ["categorymarket"] = 0, ["categorygroup"] = 1, ["categorysector"] = 2, ["categoryindustry"] = 3, ["categorywatchlist"] = 4,
         ["categoryfavorite"] = 5, ["categoryindex"] = 6, ["categorygics"] = 7, ["categoryicb"] = 8, ["sbrall"] = 1000000,
         ["atcflagresetvalues"] = 1, ["atcflagcompositegroup"] = 2, ["atcflagtimestamp"] = 4, ["atcflagenableinbacktest"] = 8,
         ["atcflagenableinexplore"] = 16, ["atcflagenableinindicator"] = 128, ["atcflagdeletevalues"] = 256, ["atcflagdefaults"] = 7,
         // events of buttons and fields: none ever comes, GuiGetEvent() gives 0
         ["notifyclicked"] = 1, ["notifysetfocus"] = 2, ["notifykillfocus"] = 4, ["notifyhitreturn"] = 8, ["notifyeditchange"] = 16,
         ["notifyselchange"] = 32, ["notifymouseenter"] = 64, ["notifymouseleave"] = 128,
      };

      // what only draws: colours, line styles, marks, chart objects
      private static readonly string[] s_drawing = { "color", "style", "shape", "chart", "gfx", "graph", "mask" };

      private static bool IsConstant(string name, out V value)
      {
         if (s_constants.TryGetValue(name, out var number)) { value = number; return true; }
         foreach (var prefix in s_drawing)
            if (name.Length > prefix.Length - 1 && name.StartsWith(prefix, StringComparison.Ordinal)) { value = 0; return true; }
         value = V.Null;
         return false;
      }
   }

   /// <summary>One stop of ApplyStop.</summary>
   public sealed class AflStop
   {
      public int Type, Mode, ExitAtStop, ReEntryDelay, ValidFrom, ValidTo = -1;
      public double[] Amount;
      public bool Volatile;
   }

   /// <summary>What a formula sets for the backtest.</summary>
   public sealed class AflSettings
   {
      public const double ScaleIn = 99998, ScaleOut = 99999;
      public int BuyDelay, SellDelay, ShortDelay, CoverDelay;
      public readonly AflStop[] Stops = new AflStop[4];
      public readonly Dictionary<string, double> Options = new Dictionary<string, double>(StringComparer.OrdinalIgnoreCase);
      public int Mode;
      public bool SizeSet;
      /// <summary>What SetPositionSize() left, in the ranges of PositionSize.</summary>
      public V Size = -100;

      public double Option(string name, double preset) => Options.TryGetValue(name, out var value) ? value : preset;
      public bool SameBarExit => Option("AllowSameBarExit", 1) != 0;
      public bool StopsAtOnce => Option("ActivateStopsImmediately", 0) != 0;
      public bool ReverseExits => Option("ReverseSignalForcesExit", 1) != 0;
      public int HoldMinBars => (int)Option("HoldMinBars", 0);
      public bool Futures => Option("FuturesMode", 0) != 0;
   }
}
