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
using System.Text.Json;

namespace QuantroLean.SierraShim
{
   /// <summary>A function of the study (or of the header) as executable nodes, compiled at its first call.</summary>
   public sealed class Fn
   {
      internal string Id, Name;
      internal JsonElement Decl;
      internal Scope Around;                                         // of a lambda
      internal bool Ready;
      internal int Slots;
      internal (int Slot, bool Reference)[] Params;
      internal bool More;                                            // ends in ...
      internal S Body;
      internal List<(X Value, int Offset, bool Reference)> Inits;    // of a constructor
      private readonly Machine _m;
      private readonly Stack<F> _frames = new Stack<F>();

      internal Fn(Machine m) { _m = m; }

      internal F Rent()
      {
         if (!Ready) _m.Compiler.Compile(this);
         if (_frames.Count > 0) return _frames.Pop();
         return new F { S = new Seg(Math.Max(1, Slots)) };
      }

      internal void Return(F g)
      {
         g.RS = null;
         g.Parent = null;
         g.More = null;
         _frames.Push(g);
      }

      internal void Take(F f, F g, X[] args)
      {
         for (var i = 0; i < Params.Length; i++)
            if (Params[i].Reference) X.Keep(args[i].P(f), g.S, Params[i].Slot);
            else args[i].Store(f, g.S, Params[i].Slot);
         if (!More) return;
         var n = args.Length - Params.Length;
         g.More = new V[n];
         g.MoreTypes = new T[n];
         for (var i = 0; i < n; i++)
         {
            var x = args[Params.Length + i];
            var s = new Seg(Math.Max(1, x.Type.Size));
            x.Store(f, s, 0);
            g.MoreTypes[i] = x.Type;
            g.More[i] = x.Type.Whole ? new Ptr(s, 0) : x.Type.Kind == K.Ptr ? new Ptr((Seg)s.Ref(0), (int)s.V[0]) : new V { L = s.V[0] };
         }
      }

      internal void Run(F g)
      {
         if (++_m.Depth > 400)
         {
            _m.Depth = 0;
            throw new SierraException("runtime", $"calls nested too deep in {Name}");
         }
         (g.RD, g.RL, g.RP) = (0, 0, default);
         if (Inits != null)
            foreach (var (value, offset, reference) in Inits)
               if (offset < 0) value.Into(g, g.This.S, g.This.O);
               else if (reference) X.Keep(value.P(g), g.This.S, g.This.O + offset);
               else value.Store(g, g.This.S, g.This.O + offset);
         Body.Do(g);
         _m.Depth--;
      }
   }

   internal sealed class Scope
   {
      public Fn Fn;
      public Scope Around;
      public int Slots;
      public readonly Dictionary<string, (int Slot, T Type, bool Reference, bool InPlace)> Locals = new Dictionary<string, (int, T, bool, bool)>();

      public int Take(int n)
      {
         var r = Slots;
         Slots += Math.Max(1, n);
         return r;
      }
   }

   public sealed class Compiler
   {
      private readonly Machine _m;
      private readonly Unit _u;
      private readonly Dictionary<string, Fn> _fns = new Dictionary<string, Fn>();
      private readonly Dictionary<string, (Seg Seg, T Type, bool Reference)> _globals = new Dictionary<string, (Seg, T, bool)>();
      private Scope _s;

      public Compiler(Machine m, Unit u) { _m = m; _u = u; }

      public Fn Function(string id)
      {
         var e = _u.Body(id);
         var key = Unit.Str(e, "id");
         if (!_fns.TryGetValue(key, out var fn)) _fns[key] = fn = new Fn(_m) { Id = key, Decl = e, Name = Unit.Str(e, "name") };
         return fn;
      }

      private static string Kind(JsonElement e) => Unit.Kind(e);
      private static JsonElement[] Inner(JsonElement e) => Unit.Inner(e);
      private static string Str(JsonElement e, string n) => Unit.Str(e, n);
      private static bool Glvalue(JsonElement e) => Str(e, "valueCategory") is "lvalue" or "xvalue";
      private static SierraException Not(string what) => new SierraException("unsupported", what);

      internal void Compile(Fn fn)
      {
         var before = _s;
         _s = new Scope { Fn = fn, Around = fn.Around };
         try
         {
            var parameters = new List<(int, bool)>();
            var inner = Inner(fn.Decl);
            JsonElement? body = null;
            foreach (var i in inner)
               if (Kind(i) == "ParmVarDecl")
               {
                  var t = _u.TypeOf(i);
                  if (t.Kind == K.Unknown) throw Not($"parameter type {t} of {fn.Name}");
                  var reference = t.Kind == K.Ref;
                  var slot = _s.Take(t.Size);
                  _s.Locals[Str(i, "id")] = (slot, reference ? t.To : t, reference, false);
                  parameters.Add((slot, reference));
               }
               else if (Kind(i) == "CompoundStmt") body = i;
            fn.Params = parameters.ToArray();
            fn.More = Unit.Flag(fn.Decl, "variadic");
            if (Kind(fn.Decl) == "CXXConstructorDecl")
            {
               fn.Inits = new List<(X, int, bool)>();
               var record = _u.Owner[fn.Id];
               _ = record.Size;
               foreach (var i in inner)
                  if (Kind(i) == "CXXCtorInitializer") fn.Inits.Add(Initializer(i, record));
            }
            if (body == null) throw Not($"function {fn.Name} without a body");
            fn.Body = Statement(body.Value);
            fn.Slots = _s.Slots;
            fn.Ready = true;
         }
         finally { _s = before; }
      }

      private (X, int, bool) Initializer(JsonElement i, Rec record)
      {
         var value = Inner(i)[0];
         if (i.TryGetProperty("delegatingInit", out _)) return (Expr(value), -1, false);
         if (i.TryGetProperty("baseInit", out var b))
         {
            var t = _u.Parse(Str(b, "desugaredQualType") ?? Str(b, "qualType"));
            return (Expr(value), record.BaseOffset(t.Rec.Name), false);
         }
         var id = Str(i.GetProperty("anyInit"), "id");
         var (type, offset) = record.ById[id];
         if (Kind(value) == "CXXDefaultInitExpr" && Inner(value).Length == 0) value = Inner(_u.FieldDecls[id]).Last();
         return (Expr(value), offset, type.Kind == K.Ref);
      }

      /// <summary>The variable a name outside of every function stands for, made at its first use.</summary>
      private (Seg Seg, T Type, bool Reference) Global(string id)
      {
         if (_globals.TryGetValue(id, out var g)) return g;
         if (!_u.Variables.TryGetValue(id, out var e)) throw Not("a variable of " + id);
         var t = _u.TypeOf(e);
         if (t.Kind == K.Unknown) throw Not($"type {t} of {Str(e, "name")}");
         var reference = t.Kind == K.Ref;
         g = _globals[id] = (new Seg(Math.Max(1, t.Size)), reference ? t.To : t, reference);
         var init = Inner(e).Where(i => Kind(i).EndsWith("Expr", StringComparison.Ordinal) || Kind(i).EndsWith("Literal", StringComparison.Ordinal)
                                        || Kind(i) == "ExprWithCleanups").ToArray();
         if (init.Length > 0)
         {
            var before = _s;
            _s = new Scope();
            try
            {
               var x = Expr(init[0]);
               var f = new F { S = new Seg(Math.Max(1, _s.Slots)) };
               if (reference) X.Keep(x.P(f), g.Seg, 0);
               else x.Store(f, g.Seg, 0);
            }
            finally { _s = before; }
         }
         return g;
      }

      // ---- statements -------------------------------------------------------------------------------------------------

      private S Statement(JsonElement e)
      {
         var s = StatementOf(e);
         s.In ??= _s.Fn?.Name ?? "";
         if (s.Offset == 0 && e.TryGetProperty("range", out var range) && range.TryGetProperty("begin", out var begin))
         {
            if (begin.TryGetProperty("expansionLoc", out var macro)) begin = macro;
            if (begin.TryGetProperty("offset", out var offset)) s.Offset = offset.GetInt32();
         }
         return s;
      }

      private S StatementOf(JsonElement e)
      {
         switch (Kind(e))
         {
            case "CompoundStmt": return new Many(Inner(e).Select(Statement).ToArray());
            case "DeclStmt": return new Many(Inner(e).Where(i => Kind(i) == "VarDecl").Select(Variable).ToArray());
            case "ReturnStmt":
            {
               var inner = Inner(e);
               if (inner.Length == 0) return new Give(null, false);
               return new Give(Returned(inner[0]) ?? Expr(inner[0]), Glvalue(inner[0]));
            }
            case "IfStmt":
            {
               var inner = Inner(e).ToList();
               var before = new List<S>();
               if (Unit.Flag(e, "hasInit")) { before.Add(Statement(inner[0])); inner.RemoveAt(0); }
               if (Unit.Flag(e, "hasVar")) { before.Add(Statement(inner[0])); inner.RemoveAt(0); }
               var x = new If(Expr(inner[0]), Statement(inner[1]), inner.Count > 2 ? Statement(inner[2]) : null);
               if (before.Count == 0) return x;
               before.Add(x);
               return new Many(before.ToArray());
            }
            case "ForStmt":
            {
               var i = Inner(e);
               return new Loop(Is(i[0]) ? Statement(i[0]) : null, Is(i[2]) ? Expr(i[2]) : null, Is(i[3]) ? Expr(i[3]) : null, null, Statement(i[4]), false);
            }
            case "WhileStmt":
            {
               var i = Inner(e);
               if (Unit.Flag(e, "hasVar")) throw Not("a variable in the condition of while");
               return new Loop(null, Expr(i[0]), null, null, Statement(i[1]), false);
            }
            case "DoStmt":
            {
               var i = Inner(e);
               return new Loop(null, Expr(i[1]), null, null, Statement(i[0]), true);
            }
            case "CXXForRangeStmt":
            {
               var i = Inner(e);
               var init = new Many(new[] { i[0], i[1], i[2], i[3] }.Where(Is).Select(Statement).ToArray());
               var test = Expr(i[4]);
               var step = Expr(i[5]);
               var each = Statement(i[6]);
               return new Loop(init, test, step, each, Statement(i[7]), false);
            }
            case "SwitchStmt": return SwitchOf(e);
            case "CaseStmt":
            case "DefaultStmt": throw Not("case inside a nested block");
            case "BreakStmt": return new Jump(Go.Break);
            case "ContinueStmt": return new Jump(Go.Continue);
            case "NullStmt": return new Many(Array.Empty<S>());
            case "AttributedStmt": return Statement(Inner(e).Last());
            default: return new Effect(Expr(e));
         }
      }

      /// <summary>The local object a function returns: it lives at the caller's place from the start, no copy constructor runs.</summary>
      private X Returned(JsonElement e)
      {
         while (Kind(e) is "ExprWithCleanups" or "CXXBindTemporaryExpr") e = Inner(e)[^1];
         if (Kind(e) != "CXXConstructExpr" || Inner(e) is not { Length: 1 } args) return null;
         var of = args[0];
         while (Kind(of) is "ImplicitCastExpr" or "ParenExpr") of = Inner(of)[0];
         if (Kind(of) != "DeclRefExpr") return null;
         var t = _u.TypeOf(e);
         return _s.Locals.TryGetValue(Str(of.GetProperty("referencedDecl"), "id"), out var v) && v.InPlace && !v.Reference && v.Type.Kind == K.Rec && v.Type.Rec == t.Rec
            ? new Load(new Local(v.Slot, v.Type), t) : null;
      }

      private static bool Is(JsonElement e) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty("kind", out _);

      private S SwitchOf(JsonElement e)
      {
         var inner = Inner(e).ToList();
         var before = new List<S>();
         if (Unit.Flag(e, "hasInit")) { before.Add(Statement(inner[0])); inner.RemoveAt(0); }
         if (Unit.Flag(e, "hasVar")) { before.Add(Statement(inner[0])); inner.RemoveAt(0); }
         var on = Expr(inner[0]);
         var cases = new Dictionary<long, int>();
         var other = -1;
         var list = new List<S>();
         foreach (var s in Inner(inner[1]))
         {
            var at = s;
            while (Kind(at) is "CaseStmt" or "DefaultStmt")
            {
               if (Kind(at) == "DefaultStmt") other = list.Count;
               else cases[Expr(Inner(at)[0]).L(null)] = list.Count;
               at = Inner(at).Last();
            }
            list.Add(Statement(at));
         }
         before.Add(new Switch(on, cases, other, list.ToArray()));
         return before.Count == 1 ? before[0] : new Many(before.ToArray());
      }

      private S Variable(JsonElement e)
      {
         var t = _u.TypeOf(e);
         var name = Str(e, "name");
         if (t.Kind == K.Unknown) throw Not($"type {t} of {name}");
         var id = Str(e, "id");
         var init = Str(e, "init") != null ? Inner(e).First(i => !Kind(i).EndsWith("Attr", StringComparison.Ordinal) && !Kind(i).EndsWith("Comment", StringComparison.Ordinal)) : (JsonElement?)null;
         var reference = t.Kind == K.Ref;
         if (Str(e, "storageClass") == "static" || Str(e, "tls") != null)
         {
            var g = (Seg: new Seg(Math.Max(1, t.Size)), Type: reference ? t.To : t, Reference: reference);
            _globals[id] = g;
            return new DeclareStatic(g.Seg, init == null ? null : Expr(init.Value), reference);
         }
         if (Str(e, "storageClass") == "extern") return new Many(Array.Empty<S>());
         var slot = _s.Take(t.Size);
         _s.Locals[id] = (slot, reference ? t.To : t, reference, Unit.Flag(e, "nrvo"));
         return new Declare(slot, t.Size, init == null ? null : Expr(init.Value), reference);
      }

      // ---- expressions ------------------------------------------------------------------------------------------------

      private X Expr(JsonElement e)
      {
         var kind = Kind(e);
         switch (kind)
         {
            case "ParenExpr":
            case "ConstantExpr":
            case "ExprWithCleanups":
            case "CXXBindTemporaryExpr":
            case "SubstNonTypeTemplateParmExpr":
            case "CXXRewrittenBinaryOperator":
            case "CXXDefaultInitExpr":
            case "CXXDefaultArgExpr":
            case "OpaqueValueExpr":
               var one = Inner(e);
               if (one.Length == 0) throw Not(kind + " without its expression");
               return Expr(one[^1]);
            case "IntegerLiteral": return new Num(long.TryParse(Str(e, "value"), out var l) ? l : (long)ulong.Parse(Str(e, "value")), _u.TypeOf(e));
            case "FloatingLiteral": return new Num(double.Parse(Str(e, "value"), NumberStyles.Float, CultureInfo.InvariantCulture), T.Double);
            case "CharacterLiteral": return new Num(e.GetProperty("value").GetInt64(), _u.TypeOf(e));
            case "CXXBoolLiteralExpr": return new Num(e.GetProperty("value").GetBoolean() ? 1L : 0L, T.Bool);
            case "CXXNullPtrLiteralExpr":
            case "GNUNullExpr":
            case "ImplicitValueInitExpr":
            case "CXXScalarValueInitExpr": return new Zero(_u.TypeOf(e));
            case "StringLiteral": return new Fixed(new Ptr(Text(Str(e, "value")), 0), _u.TypeOf(e));
            case "PredefinedExpr": return Expr(Inner(e)[0]);
            case "DeclRefExpr": return Name(e);
            case "CXXThisExpr":
            {
               var depth = 0;
               for (var s = _s; s.Around != null; s = s.Around) depth++;
               return new This(depth, _u.TypeOf(e));
            }
            case "MemberExpr": return Member(e);
            case "ArraySubscriptExpr":
            {
               var i = Inner(e);
               var (a, b) = (Expr(i[0]), Expr(i[1]));
               if (a.Type.Kind != K.Ptr) (a, b) = (b, a);
               var t = _u.TypeOf(e);
               return new Element(a, b, t.Size, t);
            }
            case "ImplicitCastExpr":
            case "CStyleCastExpr":
            case "CXXStaticCastExpr":
            case "CXXFunctionalCastExpr":
            case "CXXReinterpretCastExpr":
            case "CXXConstCastExpr":
            case "BuiltinBitCastExpr": return CastOf(e);
            case "UnaryOperator": return UnaryOf(e);
            case "BinaryOperator": return Binary(e);
            case "CompoundAssignOperator":
            {
               var i = Inner(e);
               var op = Str(e, "opcode")[0];
               var common = e.TryGetProperty("computeResultType", out var c) ? _u.Parse(Str(c, "desugaredQualType") ?? Str(c, "qualType")) : _u.TypeOf(i[0]);
               return new Change(Expr(i[0]), Expr(i[1]), op, common);
            }
            case "ConditionalOperator":
            {
               var i = Inner(e);
               return new Choice(Expr(i[0]), Expr(i[1]), Expr(i[2]), _u.TypeOf(e));
            }
            case "UnaryExprOrTypeTraitExpr":
            {
               // [SIZE-IN-SLOTS] one per number, whatever it takes in C++: memset, memcpy and element counts agree with it
               var of = e.TryGetProperty("argType", out var a) ? _u.Parse(Str(a, "desugaredQualType") ?? Str(a, "qualType")) : _u.TypeOf(Inner(e)[0]);
               return new Num((long)Math.Max(1, of.Kind == K.Ref ? of.To.Size : of.Size), _u.TypeOf(e));
            }
            case "MaterializeTemporaryExpr":
            {
               var x = Expr(Inner(e)[0]);
               return new Placed(x, _s.Take(x.Type.Size));
            }
            case "CallExpr": return CallOf(e);
            case "CXXMemberCallExpr": return Method(e);
            case "CXXOperatorCallExpr": return Operator(e);
            case "CXXConstructExpr":
            case "CXXTemporaryObjectExpr": return Construct(e);
            case "InitListExpr": return List(e);
            case "CXXNewExpr": return NewOf(e);
            case "CXXDeleteExpr": return new Drop(Expr(Inner(e)[0]));
            case "LambdaExpr":
            {
               var record = Inner(e).First(i => Kind(i) == "CXXRecordDecl");
               foreach (var i in Inner(record))
                  if (Kind(i) == "CXXMethodDecl" && Str(i, "name") == "operator()") Function(Str(i, "id")).Around = _s;
               return new Closure(_u.TypeOf(e));
            }
            case "CXXStdInitializerListExpr":
            {
               var x = Expr(Inner(e)[0]);
               return new Filled(new (X, int, bool)[] { (x, 0, true), (new Num((long)x.Type.Count, T.Int), 1, false) }, _u.TypeOf(e));
            }
            case "ArrayInitLoopExpr":
            {
               var x = Expr(Inner(e)[0]);
               return new Copy(_m, x, _u.TypeOf(e));
            }
            default: throw Not("expression " + kind);
         }
      }

      private static Seg Text(string literal)
      {
         var b = new StringBuilder();
         var i = literal.IndexOf('"') + 1;
         for (; i < literal.Length - 1; i++)
         {
            var c = literal[i];
            if (c != '\\') { b.Append(c); continue; }
            c = literal[++i];
            switch (c)
            {
               case 'n': b.Append('\n'); break;
               case 't': b.Append('\t'); break;
               case 'r': b.Append('\r'); break;
               case 'a': b.Append('\a'); break;
               case 'b': b.Append('\b'); break;
               case 'f': b.Append('\f'); break;
               case 'v': b.Append('\v'); break;
               case 'x':
                  var x = 0;
                  while (i + 1 < literal.Length - 1 && Uri.IsHexDigit(literal[i + 1])) x = x * 16 + Convert.ToInt32(literal[++i].ToString(), 16);
                  b.Append((char)x);
                  break;
               case >= '0' and <= '7':
                  var o = c - '0';
                  for (var k = 0; k < 2 && literal[i + 1] is >= '0' and <= '7'; k++) o = o * 8 + (literal[++i] - '0');
                  b.Append((char)o);
                  break;
               default: b.Append(c); break;
            }
         }
         return Machine.Chars(b.ToString());
      }

      private X Name(JsonElement e)
      {
         var d = e.GetProperty("referencedDecl");
         var id = Str(d, "id");
         switch (Str(d, "kind"))
         {
            case "EnumConstantDecl": return new Num(_u.Constants[id], T.Int);
            case "FunctionDecl":
            case "CXXMethodDecl": return new Fixed(new Ptr(Pointer(id), 0), new T { Kind = K.Func, Name = Str(d, "name") });
         }
         var depth = 0;
         for (var s = _s; s != null; s = s.Around, depth++)
            if (s.Locals.TryGetValue(id, out var v))
            {
               if (depth > 0) return new Outer(depth, v.Slot, v.Reference, v.Type);
               return v.Reference ? new LocalRef(v.Slot, v.Type) : new Local(v.Slot, v.Type);
            }
         var g = Global(id);
         var at = new Fixed(new Ptr(g.Seg, 0), g.Type);
         return g.Reference ? new Follow(at, g.Type) : at;
      }

      private readonly Dictionary<Fn, Seg> _pointers = new Dictionary<Fn, Seg>();

      private Seg Pointer(string id)
      {
         var fn = Function(id);
         if (!_pointers.TryGetValue(fn, out var s)) _pointers[fn] = s = new Seg(1) { Tag = fn };
         return s;
      }

      private X Member(JsonElement e)
      {
         var id = Str(e, "referencedMemberDecl");
         var inner = Inner(e);
         if (_u.FieldDecls.ContainsKey(id))
         {
            var of = Expr(inner[0]);
            var record = _u.Owner[id];
            _ = record.Size;
            var (t, offset) = record.ById[id];
            if (t.Kind == K.Ref) return new Follow(new Field(of, offset, t), t.To);
            return new Field(of, offset, t);
         }
         if (_u.Variables.ContainsKey(id))
         {
            var g = Global(id);
            return new Fixed(new Ptr(g.Seg, 0), g.Type);
         }
         if (_u.Constants.TryGetValue(id, out var c)) return new Num(c, T.Int);
         throw Not("member " + Str(e, "name"));
      }

      private X CastOf(JsonElement e)
      {
         var x = Expr(Inner(e).Last());
         var t = _u.TypeOf(e);
         switch (Str(e, "castKind"))
         {
            case "LValueToRValue": return x is Local v ? new LoadLocal(v.Slot, t.Kind == K.Unknown ? x.Type : t) : new Load(x, t.Kind == K.Unknown ? x.Type : t);
            case "NoOp":
            case "ConstructorConversion":
            case "UserDefinedConversion":
            case "FunctionToPointerDecay":
            case "BuiltinFnToFnPtr":
            case "LValueBitCast":
            case "Dependent": return x;
            case "FloatingCast": return x;
            case "ArrayToPointerDecay":
            case "BitCast": return new Cast(x, To.Same, t);
            case "IntegralCast": return t.Kind == K.Bool ? new Cast(x, To.BoolOfInt, t) : t.Bits == x.Type.Bits && t.Unsigned == x.Type.Unsigned ? x : new Cast(x, To.Int, t);
            case "IntegralToFloating": return new Cast(x, To.FromInt, t);
            case "FloatingToIntegral": return new Cast(x, To.FromDouble, t);
            case "IntegralToBoolean": return new Cast(x, To.BoolOfInt, T.Bool);
            case "FloatingToBoolean": return new Cast(x, To.BoolOfDouble, T.Bool);
            case "PointerToBoolean": return new Cast(x, To.BoolOfPtr, T.Bool);
            case "PointerToIntegral": return new Cast(x, To.PtrToInt, t);
            case "NullToPointer":
            case "IntegralToPointer": return new Zero(t);
            case "ToVoid": return new Drop(x);
            case "UncheckedDerivedToBase":
            case "DerivedToBase":
            {
               var from = x.Type.Kind == K.Ptr ? x.Type.To : x.Type;
               var to = t.Kind == K.Ptr ? t.To : t;
               var offset = from.Rec.BaseOffset(to.Rec.Name);
               return new Cast(x, To.Base, t, offset);
            }
            default: throw Not("cast " + Str(e, "castKind"));
         }
      }

      private X UnaryOf(JsonElement e)
      {
         var x = Expr(Inner(e)[0]);
         var t = _u.TypeOf(e);
         var op = Str(e, "opcode");
         switch (op)
         {
            case "*": return new Cast(x, To.Same, t);
            case "&": return new Cast(x, To.Same, t);
            case "++": return new Step(x, 1, Unit.Flag(e, "isPostfix"));
            case "--": return new Step(x, -1, Unit.Flag(e, "isPostfix"));
            case "!": return new Unary(x, '!', T.Bool);
            case "-": case "+": case "~": return new Unary(x, op[0], t);
            default: throw Not("operator " + op);
         }
      }

      private X Binary(JsonElement e)
      {
         var i = Inner(e);
         var op = Str(e, "opcode");
         var a = Expr(i[0]);
         var b = Expr(i[1]);
         var t = _u.TypeOf(e);
         switch (op)
         {
            case "=": return new Assign(a, b);
            case ",": return new Comma(a, b);
            case "&&": return new Logic(a, b, true);
            case "||": return new Logic(a, b, false);
            case "<": return new Compare(a, b, Cmp.Lt);
            case ">": return new Compare(a, b, Cmp.Gt);
            case "<=": return new Compare(a, b, Cmp.Le);
            case ">=": return new Compare(a, b, Cmp.Ge);
            case "==": return new Compare(a, b, Cmp.Eq);
            case "!=": return new Compare(a, b, Cmp.Ne);
            case "+" when t.Kind == K.Ptr:
               return a.Type.Kind == K.Ptr ? new PtrMove(a, b, t.To.Size) : new PtrMove(b, a, t.To.Size);
            case "-" when a.Type.Kind == K.Ptr:
               return b.Type.Kind == K.Ptr ? new PtrGap(a, b, Math.Max(1, a.Type.To.Size), t) : new PtrMove(a, b, -t.To.Size);
            default: return new Math2(a, b, op[0], t);
         }
      }

      private X NewOf(JsonElement e)
      {
         var t = _u.TypeOf(e);
         X count = null, init = null;
         var inner = Inner(e);
         var first = 0;
         if (Unit.Flag(e, "isArray")) count = Expr(inner[first++]);
         for (var i = first; i < inner.Length; i++)
            if (Kind(inner[i]) is "CXXConstructExpr" or "InitListExpr" or "ImplicitValueInitExpr" || !Unit.Flag(e, "isPlacement"))
            {
               if (Kind(inner[i]) == "CXXConstructExpr" && _u.TypeOf(inner[i]) is { Kind: K.Rec } r && r.Rec.Name == "nothrow_t") continue;
               init = count != null && Kind(inner[i]) == "CXXConstructExpr" ? Construct(inner[i], t.To) : Expr(inner[i]);
            }
         return new New(count, init, t.To, t);
      }

      // ---- objects ----------------------------------------------------------------------------------------------------

      private X Construct(JsonElement e, T of = null)
      {
         var t = of ?? _u.TypeOf(e);
         var element = t;
         var count = 1;
         while (element.Kind == K.Array) { count *= element.Count; element = element.To; }
         if (element.Kind != K.Rec) throw Not("constructor of " + t);
         var record = element.Rec;
         var type = Str(e.GetProperty("ctorType"), "desugaredQualType") ?? Str(e.GetProperty("ctorType"), "qualType");
         var written = Str(e.GetProperty("ctorType"), "qualType");
         var args = Inner(e);
         JsonElement? found = null;
         foreach (var i in Unit.Inner(record.Decl).SelectMany(d => Kind(d) == "FunctionTemplateDecl" ? Inner(d) : new[] { d }))
         {
            if (Kind(i) != "CXXConstructorDecl") continue;
            var it = Str(i.GetProperty("type"), "desugaredQualType") ?? Str(i.GetProperty("type"), "qualType");
            if (it == type || it == written || Str(i.GetProperty("type"), "qualType") == written) { found = i; break; }
         }
         if (found is JsonElement c)
         {
            var p = Inner(c).Where(x => Kind(x) == "ParmVarDecl").ToArray();
            var isCopy = p.Length == 1 && _u.TypeOf(p[0]) is { Kind: K.Ref, To: { Kind: K.Rec } } r && r.To.Rec == record;
            var id = Str(c, "id");
            var own = Inner(_u.Body(id)).Any(x => Kind(x) == "CompoundStmt") && !Unit.Flag(c, "isImplicit") && Str(c, "explicitlyDefaulted") == null;
            if (isCopy && !own) return new Copy(_m, Expr(args[0]), t);
            if (own || Inner(_u.Body(id)).Any(x => Kind(x) == "CXXCtorInitializer"))
               return new Build(Function(id), args.Select(Expr).ToArray(), count, record.Size, t);
         }
         else if (args.Length > 0)
         {
            // a copy the compiler makes and the tree does not list
            if (args.Length == 1 && _u.TypeOf(args[0]) is { Kind: K.Rec } a && a.Rec == record) return new Copy(_m, Expr(args[0]), t);
            throw Not($"constructor {written} of {record.Name}");
         }
         return new Build(null, null, count, record.Size, t);
      }

      private X List(JsonElement e)
      {
         var t = _u.TypeOf(e);
         var values = Inner(e);
         JsonElement? filler = null;
         if (e.TryGetProperty("array_filler", out var a) && a.ValueKind == JsonValueKind.Array)
         {
            var all = a.EnumerateArray().ToArray();
            filler = all[0];
            values = all.Skip(1).ToArray();
         }
         if (values.Length == 1 && t.Kind == K.Array && Kind(values[0]) == "StringLiteral") return Expr(values[0]);
         var parts = new List<(X, int, bool)>();
         if (t.Kind == K.Array)
         {
            var n = t.To.Size;
            for (var i = 0; i < values.Length; i++)
               if (Kind(values[i]) != "ImplicitValueInitExpr") parts.Add((Expr(values[i]), i * n, false));
            if (filler is JsonElement f && Kind(f) != "ImplicitValueInitExpr")
               for (var i = values.Length; i < t.Count; i++) parts.Add((Expr(f), i * n, false));
         }
         else if (t.Kind == K.Rec)
         {
            _ = t.Rec.Size;
            var at = 0;
            foreach (var b in t.Rec.Bases)
               if (at < values.Length) parts.Add((Expr(values[at++]), b.Offset, false));
            foreach (var field in t.Rec.Fields)
            {
               if (at >= values.Length) break;
               var v = values[at++];
               if (Kind(v) == "CXXDefaultInitExpr" && Inner(v).Length == 0) v = Inner(_u.FieldDecls[field.Id]).Last();
               if (Kind(v) != "ImplicitValueInitExpr") parts.Add((Expr(v), field.Offset, field.Type.Kind == K.Ref));
            }
         }
         else if (values.Length > 0) parts.Add((Expr(values[0]), 0, false));
         return new Filled(parts.ToArray(), t);
      }

      // ---- calls ------------------------------------------------------------------------------------------------------

      private static JsonElement Bare(JsonElement e)
      {
         while (Kind(e) is "ImplicitCastExpr" or "ParenExpr") e = Inner(e)[0];
         return e;
      }

      private X CallOf(JsonElement e)
      {
         var inner = Inner(e);
         var callee = Bare(inner[0]);
         string id = null;
         if (Kind(callee) == "DeclRefExpr" && callee.GetProperty("referencedDecl") is var d && Str(d, "kind") is "FunctionDecl" or "CXXMethodDecl")
            id = Str(callee.GetProperty("referencedDecl"), "id");
         else if (Kind(callee) == "MemberExpr" && _u.Functions.ContainsKey(Str(callee, "referencedMemberDecl"))) id = Str(callee, "referencedMemberDecl");
         var args = inner.Skip(1).ToArray();
         if (id != null) return Invoke(id, null, args, e);
         var which = Expr(inner[0]);
         return new CallBy(which, args.Select(Expr).ToArray(), _u.TypeOf(e), Glvalue(e));
      }

      private X Method(JsonElement e)
      {
         var inner = Inner(e);
         var callee = Bare(inner[0]);
         if (Kind(callee) != "MemberExpr") throw Not("call through a member pointer");
         return Invoke(Str(callee, "referencedMemberDecl"), Expr(Inner(callee)[0]), inner.Skip(1).ToArray(), e);
      }

      private X Operator(JsonElement e)
      {
         var inner = Inner(e);
         var d = Bare(inner[0]).GetProperty("referencedDecl");
         var id = Str(d, "id");
         if (Str(d, "kind") != "CXXMethodDecl") return Invoke(id, null, inner.Skip(1).ToArray(), e);
         return Invoke(id, Expr(inner[1]), inner.Skip(2).ToArray(), e);
      }

      private X Invoke(string id, X self, JsonElement[] args, JsonElement e)
      {
         var t = _u.TypeOf(e);
         var address = Glvalue(e);
         if (!_u.Functions.TryGetValue(id, out var decl)) throw Not("an unknown function");
         var body = _u.Body(id);
         var name = Str(decl, "name");
         _u.Owner.TryGetValue(id, out var owner);
         var written = Inner(body).Any(i => Kind(i) == "CompoundStmt");
         if (owner != null && self != null)
         {
            if (name == "operator[]" || name == "ElementAt")
            {
               // the arrays of a chart, by far the most frequent call of a study
               if (owner.Name is "SCFloatArray" or "SCDateTimeArray" or "SCColorArray") return new Item(self, 0, Expr(args[0]), t);
               if (owner.Name == "SCSubgraph") return new Item(self, owner.At("Data"), Expr(args[0]), t);
            }
            if (name == "operator=" && (!written || Unit.Flag(decl, "isImplicit") || Str(decl, "explicitlyDefaulted") != null))
               return new Copy(_m, self, Expr(args[0]));
            if (name == "qs_reset") return new Reset(self, owner.Size);
            if (owner.Name.Length == 0 && name == "operator()")
               return new Call(Function(id), self, args.Select(Expr).ToArray(), t, address, true, t.Whole ? _s.Take(t.Size) : 0);
         }
         if (written) return new Call(Function(id), self, args.Select(Expr).ToArray(), t, address, false, t.Whole && !address ? _s.Take(t.Size) : 0);
         var parameters = Inner(decl).Where(i => Kind(i) == "ParmVarDecl").ToArray();
         var values = args.Select(Expr).ToArray();
         if (name == "__builtin_va_start") return new VaStart(values[0]);
         if (name == "__builtin_va_end") return new Zero(T.Void);
         var byAddress = new bool[values.Length];
         for (var i = 0; i < values.Length; i++) byAddress[i] = i < parameters.Length && _u.TypeOf(parameters[i]).Kind == K.Ref;
         Natives.All.TryGetValue(name, out var native);
         return new NativeCall(_m, name, native, values, byAddress, address ? new T { Kind = K.Ref, To = t } : t) is var call && address ? new Cast(call, To.Same, t) : call;
      }

      private sealed class Reset : X
      {
         private readonly X _of;
         private readonly int _size;
         public Reset(X of, int size) { _of = of; _size = size; Type = T.Void; }
         public override void Run(F f)
         {
            var p = _of.P(f);
            p.Safe.Zero(p.O, _size);
         }
      }

      private sealed class VaStart : X
      {
         private readonly X _list;
         public VaStart(X list) { _list = list; Type = T.Void; }
         public override void Run(F f)
         {
            var p = _list.P(f);
            p.Safe.SetRef(p.O, new Seg(1) { Tag = (f.More, f.MoreTypes) });
         }
      }
   }
}
