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
using System.IO;
using System.Linq;
using System.Text;

namespace QuantroLean.ProBuilderShim
{
   /// <summary>What a program cannot do here. Kind: syntax (the text is no program), unsupported (the platform knows it, the
   /// shim does not), missing_module (a called indicator is not there), config_required (a value the program leaves to its
   /// user), runtime, data.</summary>
   public sealed class PrtException : Exception
   {
      public string Kind { get; }
      public PrtException(string kind, string message) : base($"[PRT][{kind.ToUpperInvariant()}] {message}") { Kind = kind; }
   }

   internal enum T { Number, Name, String, Op, End }

   internal readonly struct Token
   {
      public readonly T Kind;
      public readonly string Text;                                // names in lower case
      public readonly double Value;
      public readonly int Line;
      public Token(T kind, string text, int line, double value = 0) { Kind = kind; Text = text; Line = line; Value = value; }
      public override string ToString() => Kind == T.End ? "the end" : "'" + Text + "'";
   }

   internal static class Lexer
   {
      public static List<Token> Read(string s)
      {
         var r = new List<Token>();
         var line = 1;
         for (var i = 0; i < s.Length;)
         {
            var c = s[i];
            if (c == '\u2013') c = '-';                         // a text editor's dash
            if (c == '\n') { line++; i++; continue; }
            if (char.IsWhiteSpace(c) || c == '\uFEFF') { i++; continue; }
            if (c == '/' && i + 1 < s.Length && s[i + 1] == '/') { while (i < s.Length && s[i] != '\n') i++; continue; }
            if (c == '/' && i + 1 < s.Length && s[i + 1] == '*')
            {
               var end = s.IndexOf("*/", i + 2, StringComparison.Ordinal);
               if (end < 0) throw new PrtException("syntax", $"line {line}: a comment without an end");
               for (; i < end + 2; i++) if (s[i] == '\n') line++;
               continue;
            }
            if (c == '"')
            {
               var end = s.IndexOf('"', i + 1);
               if (end < 0 || s.IndexOf('\n', i, end - i) >= 0) throw new PrtException("syntax", $"line {line}: a text without an end");
               r.Add(new Token(T.String, s.Substring(i + 1, end - i - 1), line));
               i = end + 1;
               continue;
            }
            if (IsDigit(c) || c == '.' && i + 1 < s.Length && IsDigit(s[i + 1]))
            {
               var a = i;
               while (i < s.Length && (IsDigit(s[i]) || s[i] == '.')) i++;
               if (!double.TryParse(s.AsSpan(a, i - a), NumberStyles.Float, CultureInfo.InvariantCulture, out var v))
                  throw new PrtException("syntax", $"line {line}: {s.Substring(a, i - a)} is no number");
               r.Add(new Token(T.Number, s.Substring(a, i - a), line, v));
               continue;
            }
            if (char.IsLetter(c) || c == '_')
            {
               var a = i;
               while (i < s.Length && (char.IsLetterOrDigit(s[i]) || s[i] == '_')) i++;
               // REM and the rest of its line are a remark, whatever signs it has
               if (i - a == 3 && string.Equals(s.Substring(a, 3), "rem", StringComparison.OrdinalIgnoreCase))
               {
                  while (i < s.Length && s[i] != '\n') i++;
                  continue;
               }
               r.Add(new Token(T.Name, s.Substring(a, i - a).ToLowerInvariant(), line));
               continue;
            }
            var two = i + 1 < s.Length ? s.Substring(i, 2) : "";
            if (two == "=<" || two == "=>") two = two == "=<" ? "<=" : ">=";
            if (two == "<>" || two == "<=" || two == ">=") { r.Add(new Token(T.Op, two, line)); i += 2; continue; }
            if ("=<>+-*/()[],%$".IndexOf(c) < 0) throw new PrtException("syntax", $"line {line}: unexpected '{c}'");
            r.Add(new Token(T.Op, c.ToString(), line));
            i++;
         }
         r.Add(new Token(T.End, "", line));
         return r;
      }

      private static bool IsDigit(char c) => c >= '0' && c <= '9';
   }

   internal abstract class Node { public int Line; }

   internal sealed class Num : Node { public double Value; }

   /// <summary>A variable of the program, or a word of the platform with a value per bar (close, barindex, onmarket).</summary>
   internal sealed class Word : Node { public string Name; public bool Platform; public Slot Slot; public int Frame; }

   internal sealed class Unary : Node { public string Op; public Node A; }

   internal sealed class Binary : Node { public string Op; public Node A, B; }

   /// <summary>A node with a history of its own: the platform keeps the series of every function call and expression a
   /// program reads back, whether the bar's run of the program came by it or not.</summary>
   internal abstract class Site : Node
   {
      public int Frame;                                           // the time frame its bars are of [TIME-FRAMES]
      public readonly List<double> X = new List<double>();        // the argument, bar by bar
      public readonly List<double> V = new List<double>();        // the value, bar by bar
      public double NowX, NowV;
      public double[] Prev = new double[8], Now = new double[8];  // what a recursive function keeps
      public bool Done;                                           // evaluated on the running bar
   }

   internal sealed class Back : Site { public Node A, Index; }     // (expression)[n], function(...)[n]

   internal sealed class Func : Site { public string Name; public List<Node> Params, Args; }

   internal sealed class CallNode : Site { public string Name; public List<Node> Params; public Interpreter Program; public double[] Values = Array.Empty<double>(); }

   internal abstract class Stmt { public int Line; }

   internal sealed class Assign : Stmt { public List<Word> To; public Node Value; public bool Once, Spent; }

   internal sealed class If : Stmt { public List<(Node Condition, List<Stmt> Body)> Cases = new List<(Node, List<Stmt>)>(); public List<Stmt> Else; }

   internal sealed class For : Stmt { public Word Var; public Node From, To; public bool Down; public List<Stmt> Body; }

   internal sealed class While : Stmt { public Node Condition; public List<Stmt> Body; }

   internal sealed class Jump : Stmt { public bool Break; }

   internal sealed class Return : Stmt { public List<Node> Values = new List<Node>(); }

   internal sealed class Quit : Stmt { }

   /// <summary>[TIME-FRAMES] From here on the program reads the bars of another time frame; Index 0 is the chart's own.</summary>
   internal sealed class Turn : Stmt { public int Index; }

   /// <summary>A time frame of the program: seconds, and whether only its finished bars count (UPDATEONCLOSE).</summary>
   internal readonly struct TimeFrame
   {
      public readonly int Seconds;
      public readonly bool OnClose;
      public TimeFrame(int seconds, bool onClose) { Seconds = seconds; OnClose = onClose; }
   }

   /// <summary>BUY / SELL / SELLSHORT / EXITSHORT; Type: market, limit or stop.</summary>
   internal sealed class Order : Stmt { public string Verb, Unit, Rounding, Type; public Node Quantity, Price; }

   /// <summary>SET STOP / SET TARGET: Mode with its unit in front (loss, ploss, %loss, $loss, profit ..., price, breakeven),
   /// or none and only the trailing part.</summary>
   internal sealed class Protect : Stmt { public bool Stop; public string Mode, Trail; public Node Value, TrailValue; }

   /// <summary>One ProBuilder program: the syntax tree with the variables' slots, ready to run once.</summary>
   public sealed class PrtProgram
   {
      internal List<Stmt> Body = new List<Stmt>();
      internal readonly Dictionary<string, Slot> Slots = new Dictionary<string, Slot>(StringComparer.Ordinal);
      internal readonly List<Site> Sites = new List<Site>();
      internal readonly List<TimeFrame> Frames = new List<TimeFrame> { default };   // the first is the chart's own
      internal readonly Dictionary<string, Node> Settings = new Dictionary<string, Node>(StringComparer.Ordinal);
      internal readonly HashSet<string> Assigned = new HashSet<string>(StringComparer.Ordinal);
      /// <summary>The order words of the program (buy, sellshort ...).</summary>
      public SortedSet<string> Orders { get; } = new SortedSet<string>(StringComparer.Ordinal);
      /// <summary>The indicators it calls by name.</summary>
      public SortedSet<string> Calls { get; } = new SortedSet<string>(StringComparer.Ordinal);
      /// <summary>The variables it reads and never sets: the ones the platform's user optimizes or forgot.</summary>
      public IEnumerable<string> Unset => Slots.Where(s => !s.Value.Platform && !Assigned.Contains(s.Key)).Select(s => s.Key).OrderBy(s => s);
      /// <summary>The line of the document the program begins at, and the programs of the document that are this one but for
      /// the size of their orders [SAME-BUT-SIZE].</summary>
      public int FirstLine { get; private set; } = 1;
      public int OtherSizes { get; private set; }

      public static string ReadText(string path)
      {
         var bytes = File.ReadAllBytes(path);
         try { return new UTF8Encoding(false, true).GetString(bytes); }
         catch (DecoderFallbackException) { return Encoding.Latin1.GetString(bytes); }
      }

      public static PrtProgram Parse(string text) => new Parser(Lexer.Read(text)).Program();

      /// <summary>[CODE-IN-TEXT] The trading programs of a document. A text that is a program as a whole is one; otherwise
      /// (a description with its code, a markdown file) the parts between lines of dashes, equal signs or code fences are
      /// tried, and those that are programs with an order count.</summary>
      public static List<PrtProgram> Find(string text)
      {
         var lines = text.Replace("\r\n", "\n").Replace('\r', '\n').Split('\n');
         PrtException first = null;
         PrtProgram Try(int a, int b)
         {
            // the lines before stay as empty ones: an error names the line of the document
            var part = new string('\n', a) + string.Join("\n", lines.Skip(a).Take(b - a).Select(l => l.StartsWith("#", StringComparison.Ordinal) ? "" : l));
            try
            {
               var p = Parse(part);
               p.FirstLine = a + 1;
               return p;
            }
            catch (PrtException e) when (e.Kind == "syntax") { first ??= e; return null; }
         }
         var whole = Try(0, lines.Length);
         if (whole != null) return whole.Orders.Count > 0 ? new List<PrtProgram> { whole } : new List<PrtProgram>();
         var r = new List<(string Shape, PrtProgram Program)>();
         for (int a = 0, i = 0; i <= lines.Length; i++)
         {
            var l = i < lines.Length ? lines[i].Trim() : "```";
            if (!l.StartsWith("```", StringComparison.Ordinal) && (l.Length < 5 || l.Trim('-', '=', '_', '*').Length > 0)) continue;
            if (i > a)
            {
               var p = Try(a, i);
               if (p != null && p.Orders.Count > 0)
               {
                  var shape = Shape(string.Join("\n", lines.Skip(a).Take(i - a)));
                  var same = r.FirstOrDefault(x => x.Shape == shape).Program;
                  if (same != null) same.OtherSizes++;
                  else r.Add((shape, p));
               }
            }
            a = i + 1;
         }
         // a setting at the begin of a line: this was meant to be a program
         if (r.Count == 0 && lines.Any(l => l.TrimStart().StartsWith("defparam ", StringComparison.OrdinalIgnoreCase))) throw first;
         return r.Select(x => x.Program).ToList();
      }

      /// <summary>The program's words without the number behind an order's verb.</summary>
      private static string Shape(string text)
      {
         var t = Lexer.Read(text);
         return string.Join(" ", t.Select((x, i) => i > 0 && x.Kind == T.Number && Parser.Verbs.Contains(t[i - 1].Text) ? "#" : x.Text));
      }

      private sealed class Parser
      {
         public static readonly HashSet<string> Verbs = new HashSet<string> { "buy", "sell", "sellshort", "exitshort" };
         private static readonly HashSet<string> s_units = new HashSet<string> { "share", "shares", "contract", "contracts", "lot", "lots", "perpoint", "cash" };
         private static readonly HashSet<string> s_ends = new HashSet<string> { "endif", "else", "elsif", "next", "wend" };
         private readonly List<Token> _t;
         private readonly PrtProgram _p = new PrtProgram();
         private int _i, _depth, _frame;

         public Parser(List<Token> tokens) { _t = tokens; }

         private Token Now => _t[_i];
         private bool Is(string text) => (Now.Kind == T.Op || Now.Kind == T.Name) && Now.Text == text;
         private bool Take(string text) { if (!Is(text)) return false; _i++; return true; }
         private PrtException Error(string message) => new PrtException("syntax", $"line {Now.Line}: {message}");
         private void Need(string text) { if (!Take(text)) throw Error($"{text.ToUpperInvariant()} expected, not {Now}"); }

         public PrtProgram Program()
         {
            _p.Body = Block();
            if (Now.Kind != T.End) throw Error($"unexpected {Now}");
            return _p;
         }

         private List<Stmt> Block()
         {
            _depth++;
            var r = new List<Stmt>();
            while (Now.Kind != T.End && !(Now.Kind == T.Name && s_ends.Contains(Now.Text)))
            {
               var line = Now.Line;
               var s = Statement();
               if (s != null) { s.Line = line; r.Add(s); }
            }
            _depth--;
            return r;
         }

         private Stmt Statement()
         {
            if (Now.Kind != T.Name) throw Error($"a statement cannot begin with {Now}");
            var word = Now.Text;
            if (Verbs.Contains(word)) return OrderOf();
            switch (word)
            {
               case "defparam":
               {
                  _i++;
                  var name = NameOf();
                  Need("=");
                  _p.Settings[name] = Expression();
                  return null;
               }
               case "if":
               {
                  var s = new If();
                  do
                  {
                     _i++;
                     var c = Expression();
                     Need("then");
                     s.Cases.Add((c, Block()));
                  } while (Is("elsif"));
                  if (Take("else")) s.Else = Block();
                  Need("endif");
                  return s;
               }
               case "for":
               {
                  _i++;
                  var s = new For { Var = Target() };
                  Need("=");
                  s.From = Expression();
                  if (Take("downto")) s.Down = true; else Need("to");
                  s.To = Expression();
                  Take("do");
                  s.Body = Block();
                  Need("next");
                  return s;
               }
               case "while":
               {
                  _i++;
                  var s = new While { Condition = Expression() };
                  Take("do");
                  s.Body = Block();
                  Need("wend");
                  return s;
               }
               case "break": _i++; return new Jump { Break = true };
               case "continue": _i++; return new Jump();
               case "quit": _i++; return new Quit();
               case "set": return ProtectOf();
               case "timeframe" when _t[_i + 1].Text == "(": return TurnOf();
               case "return":
               {
                  _i++;
                  var s = new Return();
                  do { s.Values.Add(Expression()); Style(); } while (Take(","));
                  return s;
               }
               case "graph":
               case "graphonprice":
                  // drawn for the reader of a backtest; what it reads is a value the program has anyway
                  _i++;
                  Expression();
                  Style();
                  return null;
               case "once":
               {
                  _i++;
                  var s = AssignOf();
                  s.Once = true;
                  return s;
               }
            }
            if (word.StartsWith("draw", StringComparison.Ordinal) && _t[_i + 1].Text == "(")
            {
               _i++;
               Parenthesis();
               Style();
               return null;
            }
            return AssignOf();
         }

         private static readonly Dictionary<string, int> s_lengths = new Dictionary<string, int>
         {
            ["second"] = 1, ["seconds"] = 1, ["minute"] = 60, ["minutes"] = 60, ["hour"] = 3600, ["hours"] = 3600, ["hourly"] = 3600,
            ["day"] = PrtConfig.Day, ["days"] = PrtConfig.Day, ["daily"] = PrtConfig.Day, ["week"] = PrtConfig.Week, ["weeks"] = PrtConfig.Week,
            ["weekly"] = PrtConfig.Week,
         };

         /// <summary>TIMEFRAME(default), TIMEFRAME(1 hour), TIMEFRAME(daily, updateonclose).</summary>
         private Turn TurnOf()
         {
            if (_depth > 1) throw new PrtException("unsupported", $"line {Now.Line}: TIMEFRAME inside another statement");
            _i++;
            Need("(");
            var seconds = 0;
            if (!Take("default"))
            {
               var count = 1.0;
               if (Now.Kind == T.Number) count = _t[_i++].Value;
               var unit = NameOf();
               if (!s_lengths.TryGetValue(unit, out var length)) throw new PrtException("unsupported", $"line {Now.Line}: TIMEFRAME of {count} {unit}");
               seconds = (int)(count * length);
               if (seconds < 60 || seconds > PrtConfig.Day && seconds != PrtConfig.Week) throw new PrtException("unsupported", $"line {Now.Line}: TIMEFRAME of {count} {unit}");
            }
            var onClose = false;
            if (Take(",")) { if (Take("updateonclose")) onClose = true; else Need("default"); }
            Need(")");
            _frame = seconds == 0 ? 0 : _p.Frames.FindIndex(1, f => f.Seconds == seconds && f.OnClose == onClose);
            if (_frame < 0) { _frame = _p.Frames.Count; _p.Frames.Add(new TimeFrame(seconds, onClose)); }
            return new Turn { Index = _frame };
         }

         /// <summary>COLOURED(r,g,b), STYLE(...) and AS "name" behind a value: how it is drawn.</summary>
         private void Style()
         {
            while (true)
            {
               if (Take("as")) { if (Now.Kind != T.String) throw Error("a name in quotes expected"); _i++; }
               else if (Is("coloured") || Is("colored") || Is("style")) { _i++; if (Is("(")) Parenthesis(); else Expression(); }
               else return;
            }
         }

         private void Parenthesis()
         {
            var depth = 0;
            do
            {
               if (Now.Kind == T.End) throw Error("a parenthesis without an end");
               if (Is("(")) depth++;
               else if (Is(")")) depth--;
               _i++;
            } while (depth > 0);
         }

         private string NameOf()
         {
            if (Now.Kind != T.Name) throw Error($"a name expected, not {Now}");
            return _t[_i++].Text;
         }

         private Word Target()
         {
            var line = Now.Line;
            var name = NameOf();
            if (Library.IsWord(name) || Library.IsFunction(name)) throw new PrtException("syntax", $"line {line}: {name} is a word of the platform");
            _p.Assigned.Add(name);
            return WordOf(name, line);
         }

         private Word WordOf(string name, int line)
         {
            var platform = Library.IsWord(name);
            // a price is another one in every time frame, a variable of the program is one and the same
            var key = platform && _frame > 0 ? name + "@" + _frame : name;
            if (!_p.Slots.TryGetValue(key, out var slot)) _p.Slots[key] = slot = new Slot { Name = name, Platform = platform, Frame = platform ? _frame : 0 };
            return new Word { Name = name, Platform = platform, Slot = slot, Line = line, Frame = _frame };
         }

         private Assign AssignOf()
         {
            // the shape first: prose must not be taken for the names of a program
            var k = _i;
            while (_t[k].Kind == T.Name && _t[k + 1].Text == "," && _t[k + 1].Kind == T.Op) k += 2;
            if (_t[k].Kind != T.Name || _t[k + 1].Kind != T.Op || _t[k + 1].Text != "=") throw Error($"unexpected {Now}");
            var s = new Assign { To = new List<Word>() };
            do s.To.Add(Target()); while (Take(","));
            Need("=");
            s.Value = Expression();
            if (s.To.Count > 1 && !(s.Value is CallNode)) throw Error("only CALL gives several values");
            return s;
         }

         private Order OrderOf()
         {
            var s = new Order { Verb = NameOf() };
            _p.Orders.Add(s.Verb);
            if (!Is("at"))
            {
               s.Quantity = Expression();
               if (Now.Kind == T.Name && s_units.Contains(Now.Text)) s.Unit = NameOf();
               if (Is("roundedup") || Is("roundeddown")) s.Rounding = NameOf();
            }
            Need("at");
            if (Take("market")) { s.Type = "market"; Take("nextbaropen"); return s; }
            s.Price = Expression();
            if (Is("limit") || Is("stop")) s.Type = NameOf();
            else throw Error($"LIMIT or STOP expected, not {Now}");
            return s;
         }

         private static readonly string[] s_modes = { "loss", "profit", "trailing" };

         /// <summary>A mode with its unit: LOSS, pLOSS, %LOSS, $LOSS.</summary>
         private string Mode(params string[] words)
         {
            var k = _i;
            var unit = "";
            if (_t[k].Kind == T.Op && (_t[k].Text == "%" || _t[k].Text == "$")) unit = _t[k++].Text;
            if (_t[k].Kind != T.Name) return null;
            var name = _t[k].Text;
            if (unit == "" && name.Length > 1 && name[0] == 'p' && words.Contains(name.Substring(1))) { _i = k + 1; return name; }
            if (!words.Contains(name)) return null;
            _i = k + 1;
            return unit + name;
         }

         private Protect ProtectOf()
         {
            Need("set");
            var s = new Protect { Stop = Is("stop") };
            if (!s.Stop && !Is("target")) throw Error($"STOP or TARGET expected, not {Now}");
            _i++;
            if (Take("breakeven")) { s.Mode = "breakeven"; if (Now.Kind == T.Number && Now.Value == 0) s.Value = Expression(); return s; }
            if (Take("price")) { s.Mode = "price"; s.Value = Expression(); return s; }
            var mode = Mode(s_modes) ?? throw Error($"unexpected {Now} behind SET {(s.Stop ? "STOP" : "TARGET")}");
            if (mode.EndsWith("trailing", StringComparison.Ordinal))
            {
               if (!s.Stop) throw Error("a target does not trail");
               s.Trail = mode;
               s.TrailValue = Expression();
               return s;
            }
            s.Mode = mode;
            s.Value = Expression();
            if (s.Stop) { s.Trail = Mode("trailing"); if (s.Trail != null) s.TrailValue = Expression(); }
            return s;
         }

         private Node Expression() => Or();

         private Node Chain(Func<Node> next, params string[] ops)
         {
            var a = next();
            while ((Now.Kind == T.Op || Now.Kind == T.Name) && ops.Contains(Now.Text))
            {
               var op = Now;
               _i++;
               a = new Binary { Op = op.Text, A = a, B = next(), Line = op.Line };
            }
            return a;
         }

         private Node Or() => Chain(And, "or", "xor");
         private Node And() => Chain(Not, "and");

         private Node Not()
         {
            var line = Now.Line;
            return Take("not") ? new Unary { Op = "not", A = Not(), Line = line } : Compare();
         }

         private Node Compare()
         {
            var a = Chain(Sum, "=", "<>", "<", ">", "<=", ">=");
            while (Is("crosses"))
            {
               var line = Now.Line;
               _i++;
               var op = Is("over") ? "over" : Is("under") ? "under" : throw Error($"OVER or UNDER expected, not {Now}");
               _i++;
               a = new Binary { Op = op, A = Series(a), B = Series(Sum()), Line = line };
            }
            return a;
         }

         /// <summary>A node whose value on the bar before can be read.</summary>
         private Node Series(Node a) => a is Num || a is Word || a is Site ? a : Add(new Back { A = a, Index = new Num(), Line = a.Line });

         private Node Sum() => Chain(Product, "+", "-");
         private Node Product() => Chain(Sign, "*", "/", "mod");

         private Node Sign()
         {
            var line = Now.Line;
            if (Take("-")) return new Unary { Op = "-", A = Sign(), Line = line };
            return Take("+") ? Sign() : Primary();
         }

         private TSite Add<TSite>(TSite site) where TSite : Site { site.Frame = _frame; _p.Sites.Add(site); return site; }

         private List<Node> List(string end)
         {
            var r = new List<Node>();
            if (Take(end)) return r;
            do r.Add(Expression()); while (Take(","));
            Need(end);
            return r;
         }

         private Node Primary()
         {
            var t = Now;
            Node r;
            if (t.Kind == T.Number) { _i++; return new Num { Value = t.Value, Line = t.Line }; }
            if (Take("(")) { r = Expression(); Need(")"); }
            else if (Take("call"))
            {
               if (Now.Kind != T.String) throw Error("the name of an indicator in quotes expected");
               var name = _t[_i++].Text;
               _p.Calls.Add(name);
               r = new CallNode { Name = name, Params = Take("[") ? List("]") : new List<Node>(), Line = t.Line };
               if (Take("(")) List(")");                         // the price a called indicator is applied to: the chart's own
               Add((CallNode)r);
            }
            else if (t.Kind == T.Name)
            {
               _i++;
               if (Library.IsFunction(t.Text))
               {
                  var f = new Func { Name = t.Text, Line = t.Line, Params = new List<Node>(), Args = new List<Node>() };
                  if (Library.HasParameters(t.Text) && Take("[")) f.Params = List("]");
                  if (Take("(")) f.Args = List(")");
                  Library.Check(f);
                  r = Add(f);
               }
               else
               {
                  if (Is("(") || Library.Reserved.Contains(t.Text))
                     throw new PrtException(Is("(") || Is("[") ? "unsupported" : "syntax", $"line {t.Line}: {t.Text}");
                  r = WordOf(t.Text, t.Line);
               }
            }
            else throw Error($"a value expected, not {t}");
            if (!Take("[")) return r;
            var index = Expression();
            Need("]");
            return Add(new Back { A = r, Index = index, Line = t.Line });
         }
      }
   }
}
