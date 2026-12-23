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
using System.Linq;

namespace QuantroLean.ProBuilderShim
{
   /// <summary>A variable or a word of the platform: its value now and at the close of every bar before.</summary>
   internal sealed class Slot
   {
      public string Name;
      public bool Platform;
      public double Now;
      public readonly List<double> Past = new List<double>();

      /// <summary>The value n bars ago. Before the first bar a variable is 0, a price that of the first bar.</summary>
      public double Back(int n) => n <= 0 ? Now : n <= Past.Count ? Past[Past.Count - n] : !Platform ? 0 : Past.Count > 0 ? Past[0] : Now;
   }

   /// <summary>What the programs of a run know of the chart and of the strategy's position.</summary>
   internal interface IPrtWorld
   {
      double Word(string name);
      /// <summary>DOPEN(n) ..., TRADEPRICE(n), TRADEINDEX(n), POSITIONPERF(n).</summary>
      double Of(string name, int n);
      PrtProgram Indicator(string name);
      void Submit(Order order, double quantity, double price);
      void Protect(Protect rule, double value, double trail);
      void Quit();
      void Note(string text);
   }

   /// <summary>Runs a program once per closed bar. A variable that is not set on a bar keeps its value; the call of a function
   /// that the bar's run did not come by is evaluated at the end of the run, so every series has a value on every bar
   /// [WHOLE-SERIES].</summary>
   internal sealed class Interpreter
   {
      private enum Flow { Next, Break, Continue, Stop }

      public readonly PrtProgram Program;
      private readonly IPrtWorld _world;
      private readonly bool _trades;
      private double[] _returned = Array.Empty<double>();
      private bool _closing;                                       // evaluating what the run left out

      public Interpreter(PrtProgram program, IPrtWorld world, bool trades)
      {
         Program = program;
         _world = world;
         _trades = trades;
         foreach (var c in program.Sites.OfType<CallNode>())
         {
            // the values go to the variables in the order their author listed them on the platform: the text does not say it
            if (c.Params.Count > 0) throw new PrtException("unsupported", $"line {c.Line}: CALL {c.Name} with values for its variables");
            c.Program = new Interpreter(world.Indicator(c.Name), world, false);
         }
      }

      /// <summary>Sets a variable the program does not set itself: an input its user chooses.</summary>
      public void Give(string name, double value)
      {
         if (!Program.Slots.TryGetValue(name.ToLowerInvariant(), out var slot) || slot.Platform)
            throw new PrtException("runtime", $"the program has no variable {name}");
         slot.Now = value;
      }

      /// <summary>One run over the bar that just closed; the values of RETURN.</summary>
      public double[] Bar()
      {
         _returned = Array.Empty<double>();
         foreach (var s in Program.Slots.Values)
            if (s.Platform) s.Now = _world.Word(s.Name);
         foreach (var s in Program.Sites) { s.Done = false; Array.Copy(s.Prev, s.Now, s.Now.Length); }
         Run(Program.Body);
         _closing = true;
         foreach (var s in Program.Sites)
         {
            if (!s.Done) Value(s);
            s.X.Add(s.NowX);
            s.V.Add(s.NowV);
            Array.Copy(s.Now, s.Prev, s.Now.Length);
         }
         _closing = false;
         foreach (var s in Program.Slots.Values) s.Past.Add(s.Now);
         return _returned;
      }

      private static bool True(double v) => v != 0 && !double.IsNaN(v);

      private Flow Run(List<Stmt> body)
      {
         foreach (var s in body)
         {
            var f = One(s);
            if (f != Flow.Next) return f;
         }
         return Flow.Next;
      }

      private Flow One(Stmt stmt)
      {
         switch (stmt)
         {
            case Assign s:
               if (s.Once && s.Spent) return Flow.Next;
               s.Spent = true;
               var v = Value(s.Value);
               s.To[0].Slot.Now = v;
               if (s.To.Count > 1)
               {
                  var all = ((CallNode)s.Value).Values;
                  if (all.Length < s.To.Count)
                     throw new PrtException("runtime", $"line {s.Line}: the indicator returns {all.Length} values, {s.To.Count} are read");
                  for (var i = 1; i < s.To.Count; i++) s.To[i].Slot.Now = all[i];
               }
               return Flow.Next;
            case If s:
               foreach (var (condition, then) in s.Cases)
                  if (True(Value(condition))) return Run(then);
               return s.Else == null ? Flow.Next : Run(s.Else);
            case For s:
            {
               var to = Value(s.To);
               var rounds = 0;
               for (var i = Value(s.From); s.Down ? i >= to : i <= to; i = s.Var.Slot.Now + (s.Down ? -1 : 1))
               {
                  s.Var.Slot.Now = i;
                  var f = Run(s.Body);
                  if (f == Flow.Break) break;
                  if (f == Flow.Stop) return f;
                  if (++rounds > 1000000) throw new PrtException("runtime", $"line {s.Line}: a loop without an end");
               }
               return Flow.Next;
            }
            case While s:
               for (var rounds = 0; True(Value(s.Condition)); rounds++)
               {
                  var f = Run(s.Body);
                  if (f == Flow.Break) break;
                  if (f == Flow.Stop) return f;
                  if (rounds > 1000000) throw new PrtException("runtime", $"line {s.Line}: a loop without an end");
               }
               return Flow.Next;
            case Jump s:
               return s.Break ? Flow.Break : Flow.Continue;
            case Return s:
               _returned = s.Values.Select(Value).ToArray();
               return Flow.Stop;
            case Quit _:
               if (_trades) _world.Quit();
               return Flow.Stop;
            case Order s:
               if (_trades) _world.Submit(s, s.Quantity == null ? double.NaN : Value(s.Quantity), s.Price == null ? 0 : Value(s.Price));
               return Flow.Next;
            case Protect s:
               if (_trades) _world.Protect(s, s.Value == null ? double.NaN : Value(s.Value), s.TrailValue == null ? 0 : Value(s.TrailValue));
               return Flow.Next;
            default:
               throw new PrtException("unsupported", $"line {stmt.Line}: {stmt.GetType().Name}");
         }
      }

      private int Index(Node n)
      {
         var v = Value(n);
         if (double.IsNaN(v) || v < 0)
         {
            if (_closing) return 0;
            throw new PrtException("runtime", $"line {n.Line}: a value {v} bars back does not exist");
         }
         return (int)Math.Min(v, int.MaxValue);
      }

      /// <summary>The value of a node on the bar before.</summary>
      private static double Before(Node n) => n switch
      {
         Num x => x.Value,
         Word x => x.Slot.Back(1),
         Site x => x.V.Count > 0 ? x.V[x.V.Count - 1] : x.NowV,
         _ => throw new InvalidOperationException(n.GetType().Name),
      };

      private double Value(Node node)
      {
         switch (node)
         {
            case Num n: return n.Value;
            case Word n: return n.Slot.Now;
            case Unary n:
               var a = Value(n.A);
               return n.Op == "-" ? -a : True(a) ? 0 : 1;
            case Binary n: return Combine(n);
            case Back n:
            {
               var back = Index(n.Index);
               double v;
               if (n.A is Word w) v = w.Slot.Back(back);
               else
               {
                  n.NowX = Value(n.A);
                  v = back == 0 ? n.NowX : n.X.Count == 0 ? n.NowX : n.X[Math.Max(0, n.X.Count - back)];
               }
               n.NowV = v;
               n.Done = true;
               return v;
            }
            case Func n:
            {
               var p = new double[n.Params.Count];
               for (var i = 0; i < p.Length; i++) p[i] = Value(n.Params[i]);
               var x = new double[n.Args.Count];
               for (var i = 0; i < x.Length; i++) x[i] = Value(n.Args[i]);
               Array.Copy(n.Prev, n.Now, n.Now.Length);
               n.NowX = x.Length > 0 ? x[0] : _world.Word("close");
               n.NowV = Library.Call(n, p, x, _world, _closing);
               n.Done = true;
               return n.NowV;
            }
            case CallNode n:
               if (!n.Done)
               {
                  n.Values = n.Program.Bar();
                  n.NowV = n.Values.Length > 0 ? n.Values[0] : 0;
                  n.Done = true;
               }
               return n.NowV;
            default: throw new InvalidOperationException(node.GetType().Name);
         }
      }

      private double Combine(Binary n)
      {
         // AND / OR read both sides: a function on the right has its bar either way, and an expression has no other effect
         var a = Value(n.A);
         var b = Value(n.B);
         switch (n.Op)
         {
            case "+": return a + b;
            case "-": return a - b;
            case "*": return a * b;
            case "/":
               if (b != 0) return a / b;
               _world.Note($"[DIV-ZERO] line {n.Line} divides by zero on some bars: no value, every comparison with it is false");
               return double.NaN;
            case "mod": return b == 0 ? double.NaN : a - b * Math.Floor(a / b);
            case "and": return True(a) && True(b) ? 1 : 0;
            case "or": return True(a) || True(b) ? 1 : 0;
            case "xor": return True(a) != True(b) ? 1 : 0;
            case "=": return a == b ? 1 : 0;
            case "<>": return !double.IsNaN(a) && !double.IsNaN(b) && a != b ? 1 : 0;
            case "<": return a < b ? 1 : 0;
            case ">": return a > b ? 1 : 0;
            case "<=": return a <= b ? 1 : 0;
            case ">=": return a >= b ? 1 : 0;
            case "over": return a > b && Before(n.A) <= Before(n.B) ? 1 : 0;
            case "under": return a < b && Before(n.A) >= Before(n.B) ? 1 : 0;
            default: throw new InvalidOperationException(n.Op);
         }
      }
   }
}
