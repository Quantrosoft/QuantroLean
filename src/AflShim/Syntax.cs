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

namespace QuantroLean.AflShim
{
   /// <summary>What stops a formula. Kind: syntax (the formula text), runtime (an error the platform reports too),
   /// unsupported (the shim lacks something), refused (it cannot run outside the platform), data (a symbol without data),
   /// include (a file the formula includes is missing), no_strategy (the text holds no trading rule).</summary>
   public sealed class AflException : Exception
   {
      public string Kind { get; }
      public AflException(string kind, string message) : base($"[AFL][{kind.ToUpperInvariant()}] {message}") { Kind = kind; }
   }

   internal enum Tok { Number, Text, Name, Op, End }

   internal struct Token
   {
      public Tok Kind;
      public string Text;
      public double Number;
      public int Line;
   }

   /// <summary>Splits a formula into tokens. Comments and preprocessor lines go; #include lines pull the file in.</summary>
   internal sealed class Lexer
   {
      private static readonly string[] s_ops =
      {
         "==", "!=", "<=", ">=", "&&", "||", "++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=",
         "+", "-", "*", "/", "%", "^", "<", ">", "=", "!", "&", "|", "(", ")", "[", "]", "{", "}", ",", ";", ":", ".", "?",
      };

      private readonly List<Token> _out = new List<Token>();
      private readonly Func<string, string> _include;
      private readonly HashSet<string> _included = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
      private int _depth;

      public Lexer(Func<string, string> include) { _include = include; }

      public List<Token> Run(string text)
      {
         Scan(text);
         _out.Add(new Token { Kind = Tok.End, Text = "end of the formula", Line = _out.Count > 0 ? _out[_out.Count - 1].Line : 1 });
         return _out;
      }

      private void Scan(string s)
      {
         int i = 0, line = 1, n = s.Length;
         while (i < n)
         {
            var c = s[i];
            if (c == '\n') { line++; i++; continue; }
            if (char.IsWhiteSpace(c) || c == '\0' || c == '\uFEFF') { i++; continue; }
            if (c == '/' && i + 1 < n && s[i + 1] == '/') { while (i < n && s[i] != '\n') i++; continue; }
            if (c == '/' && i + 1 < n && s[i + 1] == '*')
            {
               var end = s.IndexOf("*/", i + 2, StringComparison.Ordinal);
               if (end < 0) end = n - 2;
               line += s.AsSpan(i, end + 2 - i).Count('\n');
               i = end + 2;
               continue;
            }
            if (c == '<' && i + 1 < n && s[i + 1] == '%')
               throw new AflException("refused", $"line {line}: a script block <% ... %> needs the platform's scripting host");
            if (c == '#') { i = Directive(s, i, line); continue; }
            if (c == '"') { i = Text(s, i, ref line); continue; }
            if (char.IsDigit(c) || c == '.' && i + 1 < n && char.IsDigit(s[i + 1])) { i = Number(s, i, line); continue; }
            if (char.IsLetter(c) || c == '_')
            {
               var j = i + 1;
               while (j < n && (char.IsLetterOrDigit(s[j]) || s[j] == '_')) j++;
               _out.Add(new Token { Kind = Tok.Name, Text = s.Substring(i, j - i), Line = line });
               i = j;
               continue;
            }
            if (c == '\'' && (i + 2 < n && s[i + 2] == '\'' && s[i + 1] != '\\' || i + 3 < n && s[i + 1] == '\\' && s[i + 3] == '\''))
            {
               // a character stands for its number
               var plain = s[i + 1] != '\\';
               var code = plain ? s[i + 1] : s[i + 2] == 'n' ? '\n' : s[i + 2] == 't' ? '\t' : s[i + 2] == 'r' ? '\r' : s[i + 2];
               _out.Add(new Token { Kind = Tok.Number, Text = code.ToString(), Number = code, Line = line });
               i += plain ? 3 : 4;
               continue;
            }
            var op = s_ops.FirstOrDefault(o => string.CompareOrdinal(s, i, o, 0, o.Length) == 0)
                     ?? throw new AflException("syntax", $"line {line}: unexpected character '{c}'");
            _out.Add(new Token { Kind = Tok.Op, Text = op, Line = line });
            i += op.Length;
         }
      }

      private int Text(string s, int i, ref int line)
      {
         var start = line;
         var text = new StringBuilder();
         for (i++; ; i++)
         {
            if (i >= s.Length) throw new AflException("syntax", $"line {start}: the string does not end");
            var c = s[i];
            if (c == '"') break;
            if (c == '\n') line++;
            if (c == '\\' && i + 1 < s.Length)
            {
               c = s[++i];
               text.Append(c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c);
               continue;
            }
            text.Append(c);
         }
         _out.Add(new Token { Kind = Tok.Text, Text = text.ToString(), Line = start });
         return i + 1;
      }

      private int Number(string s, int i, int line)
      {
         var j = i;
         while (j < s.Length && char.IsDigit(s[j])) j++;
         if (j < s.Length && s[j] == '.') { j++; while (j < s.Length && char.IsDigit(s[j])) j++; }
         if (j < s.Length && (s[j] == 'e' || s[j] == 'E'))
         {
            var k = j + 1;
            if (k < s.Length && (s[k] == '+' || s[k] == '-')) k++;
            if (k < s.Length && char.IsDigit(s[k]))
            {
               while (k < s.Length && char.IsDigit(s[k])) k++;
               j = k;
            }
         }
         _out.Add(new Token
         {
            Kind = Tok.Number, Text = s.Substring(i, j - i), Line = line,
            Number = double.Parse(s.AsSpan(i, j - i), NumberStyles.Float, CultureInfo.InvariantCulture),
         });
         return j;
      }

      private int Directive(string s, int i, int line)
      {
         var end = s.IndexOf('\n', i);
         if (end < 0) end = s.Length;
         var text = s.Substring(i, end - i).Trim();
         if (text.StartsWith("#pragma", StringComparison.OrdinalIgnoreCase)) return end;
         if (!text.StartsWith("#include", StringComparison.OrdinalIgnoreCase))
            throw new AflException("syntax", $"line {line}: unknown directive {text}");
         var once = text.StartsWith("#include_once", StringComparison.OrdinalIgnoreCase);
         // the name ends with its bracket or quote: more code may follow on the line
         var at = i + (once ? "#include_once".Length : "#include".Length);
         while (at < end && char.IsWhiteSpace(s[at])) at++;
         string name;
         if (at < end && s[at] == '@')
         {
            var j = at + 1;
            while (j < end && (char.IsLetterOrDigit(s[j]) || s[j] == '_')) j++;
            throw new AflException("no_strategy", $"line {line}: the text shows the results of another formula ({s.Substring(at, j - at)})");
         }
         var close = at < end && s[at] == '<' ? '>' : at < end && s[at] == '"' ? '"' : '\0';
         var stop = close == '\0' ? -1 : s.IndexOf(close, at + 1);
         if (stop < 0 || stop > end) throw new AflException("syntax", $"line {line}: #include without a file name");
         name = s.Substring(at + 1, stop - at - 1).Trim();
         if (!once || _included.Add(name))
         {
            if (++_depth > 50) throw new AflException("include", $"line {line}: {name} includes itself");
            Scan(_include(name) ?? throw new AflException("include", $"line {line}: the formula includes {name}, which is not there"));
            _depth--;
         }
         return stop + 1;
      }
   }

   /// <summary>A parsed formula: its statements, the user's functions and the slots of the global variables.</summary>
   public sealed class AflProgram
   {
      internal List<Node> Body;
      internal readonly Dictionary<string, FunctionNode> Functions = new Dictionary<string, FunctionNode>(StringComparer.OrdinalIgnoreCase);
      internal readonly Dictionary<string, int> Globals = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
      /// <summary>Global variables the formula assigns (lower case, price names in their short form).</summary>
      public readonly HashSet<string> Assigned = new HashSet<string>();
      /// <summary>Variables the formula reads.</summary>
      public readonly HashSet<string> Read = new HashSet<string>();
      /// <summary>[NOT-NEEDED] Functions that are not there and that no signal depends on: they give Null.</summary>
      public readonly HashSet<string> NotNeeded = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
      /// <summary>[NOT-NEEDED] Variables nothing in the formula sets and no signal depends on, in a formula of a plug-in: they are Null.</summary>
      public readonly HashSet<string> Unset = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
      /// <summary>Platform functions the formula calls (lower case).</summary>
      public readonly HashSet<string> Calls = new HashSet<string>();

      public static AflProgram Parse(string text, Func<string, string> include)
      {
         var program = new AflProgram();
         var tokens = new Lexer(include).Run(text);
         new Parser(program, tokens).Run();
         var missing = program.Calls.Where(c => !Knows(program, c) || Library.Refused.Contains(c) && !program.Functions.ContainsKey(c)).ToList();
         if (missing.Count == 0) return program;
         var needed = new Needed(tokens);
         program.NotNeeded.UnionWith(missing.Where(c => !needed.Signal(c)));
         // a plug-in also sets variables of the formula
         if (program.NotNeeded.Count > 0)
            program.Unset.UnionWith(program.Read.Where(v => !program.Assigned.Contains(v) && !Interp.IsReserved(v) && !Interp.IsConstant(v) && !needed.Signal(v)));
         return program;
      }

      /// <summary>The text of a formula file: UTF-16 with a mark, UTF-8, else the Western code page the editor writes.</summary>
      public static string ReadText(string path)
      {
         var raw = File.ReadAllBytes(path);
         string text;
         if (raw.Length > 1 && raw[0] == 0xFF && raw[1] == 0xFE) text = Encoding.Unicode.GetString(raw, 2, raw.Length - 2);
         else
         {
            try { text = new UTF8Encoding(false, true).GetString(raw); }
            catch (DecoderFallbackException) { text = Encoding.Latin1.GetString(raw); }
         }
         return text.Replace("\r\n", "\n").Replace('\r', '\n');
      }

      /// <summary>Can the shim run a function of this name in this formula?</summary>
      public static bool Knows(AflProgram program, string name) => program.Functions.ContainsKey(name) || Library.Functions.ContainsKey(name);

      internal int Slot(string name)
      {
         if (!Globals.TryGetValue(name, out var slot)) Globals[name] = slot = Globals.Count;
         return slot;
      }
   }

   internal sealed class Parser
   {
      // the long and the short names of the price arrays are the same variable
      private static readonly Dictionary<string, string> s_alias = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
      {
         ["open"] = "o", ["high"] = "h", ["low"] = "l", ["close"] = "c", ["volume"] = "v", ["openint"] = "oi", ["average"] = "avg",
      };

      internal static string Short(string name) => s_alias.TryGetValue(name, out var s) ? s : name;

      private readonly AflProgram _p;
      private readonly List<Token> _t;
      private int _i;
      private Dictionary<string, int> _locals;      // of the function being read
      private HashSet<string> _forcedGlobal;

      public Parser(AflProgram program, List<Token> tokens) { _p = program; _t = tokens; }

      private Token Cur => _t[_i];

      private AflException Error(string message) => new AflException("syntax", $"line {Cur.Line}: {message}");

      private bool Is(string op) => Cur.Kind == Tok.Op && Cur.Text == op;
      private bool IsName(string word) => Cur.Kind == Tok.Name && string.Equals(Cur.Text, word, StringComparison.OrdinalIgnoreCase);

      private bool Take(string op)
      {
         if (!Is(op)) return false;
         _i++;
         return true;
      }

      private bool TakeName(string word)
      {
         if (!IsName(word)) return false;
         _i++;
         return true;
      }

      private void Need(string op)
      {
         if (!Take(op)) throw Error($"expected '{op}', found '{Cur.Text}'");
      }

      private string Name()
      {
         if (Cur.Kind != Tok.Name) throw Error($"expected a name, found '{Cur.Text}'");
         return _t[_i++].Text;
      }

      public void Run()
      {
         var body = new List<Node>();
         while (Cur.Kind != Tok.End)
         {
            var s = Statement();
            if (s != null) body.Add(s);
         }
         _p.Body = body;
      }

      private Node Statement()
      {
         var line = Cur.Line;
         if (Take(";")) return null;
         if (Is("{")) return Block();
         if (Cur.Kind == Tok.Name)
         {
            switch (Cur.Text.ToLowerInvariant())
            {
               case "if":
               {
                  _i++;
                  Need("(");
                  var test = Expr();
                  Need(")");
                  var then = Statement();
                  var other = TakeName("else") ? Statement() : null;
                  return new IfNode { Line = line, Test = test, Then = then, Else = other };
               }
               case "while":
               {
                  _i++;
                  Need("(");
                  var test = Expr();
                  Need(")");
                  return new LoopNode { Line = line, Test = test, Body = Statement() };
               }
               case "do":
               {
                  _i++;
                  var body = Statement();
                  if (!TakeName("while")) throw Error("expected 'while'");
                  Need("(");
                  var test = Expr();
                  Need(")");
                  Take(";");
                  return new LoopNode { Line = line, Test = test, Body = body, BodyFirst = true };
               }
               case "for":
               {
                  _i++;
                  Need("(");
                  var init = Is(";") ? null : Expr();
                  Need(";");
                  var test = Is(";") ? null : Expr();
                  Need(";");
                  var step = Is(")") ? null : Expr();
                  Need(")");
                  return new LoopNode { Line = line, Init = init, Test = test, Step = step, Body = Statement() };
               }
               case "switch": return Switch(line);
               case "break": _i++; End(); return new JumpNode { Line = line, Flow = Flow.Break };
               case "continue": _i++; End(); return new JumpNode { Line = line, Flow = Flow.Continue };
               case "return":
               {
                  _i++;
                  var value = Is(";") ? null : Expr();
                  End();
                  return new JumpNode { Line = line, Flow = Flow.Return, Value = value };
               }
               case "function":
               case "procedure": Function(line); return null;
               case "local":
               case "global":
                  if (_t[_i + 1].Kind == Tok.Name) { Scope(); return null; }
                  break;
            }
         }
         var e = Expr();
         End();
         return new ExprNode { Line = line, Value = e };
      }

      private void End()
      {
         if (Take(";") || Cur.Kind == Tok.End) return;
         throw Error($"expected ';', found '{Cur.Text}'");
      }

      private BlockNode Block()
      {
         var block = new BlockNode { Line = Cur.Line };
         Need("{");
         while (!Take("}"))
         {
            if (Cur.Kind == Tok.End) throw Error("a '}' is missing");
            var s = Statement();
            if (s != null) block.Body.Add(s);
         }
         return block;
      }

      private Node Switch(int line)
      {
         _i++;
         Need("(");
         var node = new SwitchNode { Line = line, Value = Expr() };
         Need(")");
         Need("{");
         while (!Take("}"))
         {
            if (Cur.Kind == Tok.End) throw Error("a '}' is missing");
            if (TakeName("case"))
            {
               node.Cases.Add((Expr(), node.Body.Count));
               Need(":");
            }
            else if (TakeName("default"))
            {
               node.Default = node.Body.Count;
               Need(":");
            }
            else
            {
               var s = Statement();
               if (s != null) node.Body.Add(s);
            }
         }
         return node;
      }

      private void Scope()
      {
         var global = IsName("global");
         _i++;
         do
         {
            var name = Name();
            if (_locals == null) _p.Slot(Canonical(name));
            else if (global) { _forcedGlobal.Add(name); _locals.Remove(name); _p.Slot(Canonical(name)); }
            else if (!_locals.ContainsKey(name)) _locals[name] = _locals.Count;
         } while (Take(","));
         End();
      }

      private void Function(int line)
      {
         _i++;
         if (_locals != null) throw Error("a function inside a function");
         var node = new FunctionNode { Line = line, Name = Name() };
         _locals = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
         _forcedGlobal = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
         Need("(");
         while (!Take(")"))
         {
            var name = Name();
            _locals[name] = _locals.Count;
            node.Parameters++;
            if (!Is(")")) Need(",");
         }
         _p.Functions[node.Name] = node;      // before the body: the call inside it is then an error of the run, not of the text
         node.Body = Block();
         node.Locals = _locals.Count;
         _locals = null;
         _forcedGlobal = null;
      }

      private static string Canonical(string name) => s_alias.TryGetValue(name, out var shorter) ? shorter : name.ToLowerInvariant();

      /// <summary>[SCOPE] A name first used outside of a function is global; one first used inside is local to it. The
      /// platform's own variables are global everywhere.</summary>
      private VarNode Variable(string name, int line)
      {
         var plain = Canonical(name);
         if (_locals != null && !_forcedGlobal.Contains(name))
         {
            if (_locals.TryGetValue(name, out var local)) return new VarNode { Line = line, Name = plain, Slot = local, Local = true };
            if (!_p.Globals.ContainsKey(plain) && !Interp.IsReserved(plain) && !Interp.IsConstant(plain))
            {
               _locals[name] = local = _locals.Count;
               return new VarNode { Line = line, Name = plain, Slot = local, Local = true };
            }
         }
         return new VarNode { Line = line, Name = plain, Slot = _p.Slot(plain) };
      }

      private Node Expr() => Or();

      /// <summary>[ASSIGN-ANYWHERE] An assignment is an expression that starts at its variable: `A AND B = 1` sets B to 1.
      /// Everything after the sign belongs to the value.</summary>
      private Node Assignment(Node target)
      {
         var op = Cur.Text;
         if (Cur.Kind != Tok.Op || op != "=" && !(op.Length == 2 && op[1] == '=' && "+-*/%&|".IndexOf(op[0]) >= 0)) return null;
         var line = _t[_i++].Line;
         var node = new AssignNode { Line = line, Target = target, Value = Expr(), Op = op == "=" ? '=' : op[0] };
         MarkAssigned(target);
         return node;
      }

      private void MarkAssigned(Node target)
      {
         var v = target as VarNode ?? (target as IndexNode)?.Array as VarNode;
         if (v != null && !v.Local) _p.Assigned.Add(v.Name);
      }

      private Node Binary(Func<Node> next, params string[] ops)
      {
         var left = next();
         while (Cur.Kind == Tok.Op && Array.IndexOf(ops, Cur.Text) >= 0)
         {
            var line = Cur.Line;
            var op = _t[_i++].Text;
            left = new BinaryNode { Line = line, Op = op, Left = left, Right = next() };
         }
         return left;
      }

      private Node Or()
      {
         var left = And();
         while (Is("||") || IsName("or"))
         {
            var line = _t[_i++].Line;
            left = new BinaryNode { Line = line, Op = "||", Left = left, Right = And() };
         }
         return left;
      }

      private Node And()
      {
         var left = Not();
         while (Is("&&") || IsName("and"))
         {
            var line = _t[_i++].Line;
            left = new BinaryNode { Line = line, Op = "&&", Left = left, Right = Not() };
         }
         return left;
      }

      private Node Not()
      {
         if (!Is("!") && !IsName("not")) return BitOr();
         var line = _t[_i++].Line;
         return new UnaryNode { Line = line, Op = '!', Value = Not() };
      }

      private Node BitOr() => Binary(BitAnd, "|");
      private Node BitAnd() => Binary(Equal, "&");
      private Node Equal() => Binary(Relation, "==", "!=");
      private Node Relation() => Binary(Sum, "<", ">", "<=", ">=");
      private Node Sum() => Binary(Product, "+", "-");
      private Node Product() => Binary(Unary, "*", "/", "%");

      private Node Unary()
      {
         var line = Cur.Line;
         if (Take("-")) return new UnaryNode { Line = line, Op = '-', Value = Unary() };
         if (Take("+")) return Unary();
         if (Is("!") || IsName("not")) { _i++; return new UnaryNode { Line = line, Op = '!', Value = Unary() }; }
         if (Is("++") || Is("--"))
         {
            var op = _t[_i++].Text[0];
            var target = Unary();
            MarkAssigned(target);
            return new AssignNode { Line = line, Target = target, Op = op, Value = new NumberNode { Value = 1 } };
         }
         return Power();
      }

      private Node Power()
      {
         var left = Postfix();
         if (!Is("^")) return left;
         var line = _t[_i++].Line;
         // the exponent may carry a sign: 2^-1
         return new BinaryNode { Line = line, Op = "^", Left = left, Right = Is("-") ? Unary() : Power() };
      }

      private Node Postfix()
      {
         var e = Primary();
         while (true)
         {
            var line = Cur.Line;
            if (Take("["))
            {
               var index = Expr();
               Need("]");
               e = new IndexNode { Line = line, Array = e, Index = index };
            }
            else if (Is("++") || Is("--"))
            {
               var op = _t[_i++].Text[0];
               MarkAssigned(e);
               return new AssignNode { Line = line, Target = e, Op = op, Value = new NumberNode { Value = 1 }, OldValue = true };
            }
            else if ((e is VarNode || e is IndexNode || e is MemberNode { Args: null }) && Assignment(e) is Node assignment)
               return assignment;
            else if (Take("."))
            {
               var name = Name();
               e = Take("(") ? new MemberNode { Line = line, Object = e, Name = name, Args = Args() }
                             : new MemberNode { Line = line, Object = e, Name = name };
            }
            else
               return e;
         }
      }

      private Node[] Args()
      {
         var args = new List<Node>();
         while (!Take(")"))
         {
            args.Add(Expr());
            if (!Is(")")) Need(",");
         }
         return args.ToArray();
      }

      /// <summary>typeof(name) asks what a name is without reading it, so it may be one that was never set [TYPEOF].</summary>
      private Node TypeOf(Token t)
      {
         Need("(");
         Node value;
         string name = null;
         if (Cur.Kind == Tok.Name && _t[_i + 1].Text == ")")
         {
            name = Cur.Text.ToLowerInvariant();
            value = Variable(Cur.Text, Cur.Line);
            _i++;
         }
         else
            value = Expr();
         Need(")");
         return new TypeofNode { Line = t.Line, Value = value, Name = name };
      }

      private Node Primary()
      {
         var t = Cur;
         switch (t.Kind)
         {
            case Tok.Number: _i++; return new NumberNode { Line = t.Line, Value = t.Number };
            case Tok.Text: _i++; return new TextNode { Line = t.Line, Value = t.Text };
            case Tok.Name:
               _i++;
               if (Is("(") && t.Text.Equals("typeof", StringComparison.OrdinalIgnoreCase)) return TypeOf(t);
               if (Take("("))
               {
                  _p.Calls.Add(t.Text.ToLowerInvariant());
                  return new CallNode { Line = t.Line, Name = t.Text.ToLowerInvariant(), Args = Args() };
               }
               var v = Variable(t.Text, t.Line);
               if (!v.Local && !(Is("=") || Is("["))) _p.Read.Add(v.Name);
               return v;
            default:
               if (Take("("))
               {
                  var e = Expr();
                  Need(")");
                  return e;
               }
               throw Error($"unexpected '{t.Text}'");
         }
      }
   }
}
