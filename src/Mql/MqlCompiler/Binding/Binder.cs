/* MIT License
Copyright (c) 2025 Quantrosoft Pte. Ltd.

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
using QuantroLean.Mql.Syntax;

namespace QuantroLean.Mql.Binding
{
    /// <summary>A binder finding, with file/line/column, the same shape as a syntax error.</summary>
    public sealed class MqlDiagnostic
    {
        public required string File { get; init; }
        public int Line { get; init; }
        public int Column { get; init; }
        public required string Message { get; init; }
        public override string ToString() => $"{File}({Line},{Column}): error: {Message}";
    }

    /// <summary>The result of binding one EA: its symbols, the inputs manifest and the recognised event handlers.</summary>
    public sealed class BoundProgram
    {
        public required MqlFile File { get; init; }
        public List<VariableSymbol> Globals { get; } = new List<VariableSymbol>();
        public List<VariableSymbol> Inputs { get; } = new List<VariableSymbol>();
        public List<FunctionSymbol> Functions { get; } = new List<FunctionSymbol>();
        public Dictionary<string, TypeSymbol> Types { get; } = new Dictionary<string, TypeSymbol>(StringComparer.Ordinal);
        /// <summary>Recognised event handlers by their MQL name (OnInit, OnTick, OnDeinit, ...).</summary>
        public Dictionary<string, FunctionDecl> EventHandlers { get; } = new Dictionary<string, FunctionDecl>(StringComparer.Ordinal);
        public List<MqlDiagnostic> Diagnostics { get; } = new List<MqlDiagnostic>();
        public bool HasErrors => Diagnostics.Count > 0;
    }

    /// <summary>
    /// The MQL binder. It is deliberately lenient for the first milestone: a name it cannot resolve is treated as a
    /// built-in function or a built-in constant (type <see cref="MqlType.Unknown"/>), not an error, because the full
    /// built-in catalogue is large and the code generator maps built-ins onto the runtime by reflection (a built-in
    /// with no runtime method is the one reported as unsupported, as in the Pine engine). What the binder establishes:
    /// user types, globals, functions, the inputs manifest, the event handlers, lexical scopes, and a best-effort type
    /// for each expression so code generation can honour MQL's integer-vs-floating division.
    /// </summary>
    public sealed class Binder
    {
        private readonly BoundProgram _program;
        private readonly string _file;

        // Event-handler names of MQL4 (incl. the legacy init/start/deinit) and MQL5.
        private static readonly HashSet<string> EventHandlerNames = new HashSet<string>(StringComparer.Ordinal)
        {
            "OnInit", "OnDeinit", "OnStart", "OnTick", "OnTimer", "OnTrade", "OnTradeTransaction",
            "OnChartEvent", "OnBookEvent", "OnCalculate", "OnTester", "OnTesterInit", "OnTesterDeinit",
            "OnTesterPass", "init", "deinit", "start",
        };

        private Binder(MqlFile file)
        {
            _file = file.FileName;
            _program = new BoundProgram { File = file };
        }

        public static BoundProgram Bind(MqlFile file)
        {
            var binder = new Binder(file);
            binder.Run(file);
            return binder._program;
        }

        private void Error(MqlSyntax at, string message) =>
            _program.Diagnostics.Add(new MqlDiagnostic { File = _file, Line = at.Line, Column = at.Column, Message = message });

        private void Run(MqlFile file)
        {
            var global = new Scope(null);

            // Pass 1: register every user type, global/input variable and function signature, so forward references
            // and mutual recursion resolve.
            foreach (var decl in file.Declarations)
            {
                switch (decl)
                {
                    case EnumDecl e: RegisterEnum(e, global); break;
                    case AggregateDecl a: RegisterAggregate(a, global); break;
                    case VariableDecl v: RegisterGlobalVariable(v, global); break;
                    case FunctionDecl f: RegisterFunction(f, global); break;
                }
            }

            // Pass 2: bind each function body against the global scope.
            foreach (var decl in file.Declarations)
            {
                if (decl is FunctionDecl { Body: not null } f)
                    BindFunctionBody(f, global);
                else if (decl is AggregateDecl a)
                    foreach (var m in a.Members)
                        if (m is FunctionDecl { Body: not null } method)
                            BindFunctionBody(method, global, a);
            }
        }

        // ---- Type resolution ------------------------------------------------------------------------------------

        private MqlType ResolveType(TypeRef type)
        {
            switch (type.Name)
            {
                case "void": return MqlType.Void;
                case "bool": return MqlType.Bool;
                case "char": return MqlType.Char;
                case "uchar": return MqlType.UChar;
                case "short": return MqlType.Short;
                case "ushort": return MqlType.UShort;
                case "int": return MqlType.Int;
                case "uint": return MqlType.UInt;
                case "long": return MqlType.Long;
                case "ulong": return MqlType.ULong;
                case "float": return MqlType.Float;
                case "double": return MqlType.Double;
                case "string": return MqlType.String;
                case "datetime": return MqlType.Datetime;
                case "color": return MqlType.Color;
            }
            if (_program.Types.TryGetValue(type.Name, out var ts)) return ts.Type;
            if (type.Name.StartsWith("ENUM_", StringComparison.Ordinal)) return MqlType.MakeEnum(type.Name);
            // An unknown type name: a built-in struct/class (MqlRates, CTrade, ...) or one from an unlinked #include.
            // Treat it as a named class so declarations and member access do not cascade errors.
            return MqlType.MakeClass(type.Name);
        }

        // ---- Pass 1 registration --------------------------------------------------------------------------------

        private void RegisterEnum(EnumDecl e, Scope global)
        {
            if (e.Name == null) return;    // an anonymous enum contributes only constants (handled leniently)
            var ts = new TypeSymbol { Name = e.Name, Kind = UserTypeKind.Enum };
            ts.Type = MqlType.MakeEnum(e.Name);
            _program.Types[e.Name] = ts;
        }

        private void RegisterAggregate(AggregateDecl a, Scope global)
        {
            if (_program.Types.ContainsKey(a.Name) && a.IsForward) return;
            var kind = a.Kind == AggregateKind.Class ? UserTypeKind.Class : UserTypeKind.Struct;
            var ts = new TypeSymbol { Name = a.Name, Kind = kind, BaseName = a.BaseName };
            ts.Type = a.Kind == AggregateKind.Class ? MqlType.MakeClass(a.Name) : MqlType.MakeStruct(a.Name);
            _program.Types[a.Name] = ts;
        }

        private void RegisterGlobalVariable(VariableDecl v, Scope global)
        {
            var type = ResolveType(v.Type);
            foreach (var d in v.Declarators)
            {
                var declType = d.ArrayDimensions.Count > 0 ? MqlType.MakeArray(type, d.ArrayDimensions.Count) : type;
                var sym = new VariableSymbol { Name = d.Name, Type = declType, Storage = v.Storage, IsGlobal = true };
                if (!global.Declare(sym)) { Error(d, $"'{d.Name}' is already declared"); continue; }
                _program.Globals.Add(sym);
                if (sym.IsInput) _program.Inputs.Add(sym);
            }
        }

        private void RegisterFunction(FunctionDecl f, Scope global)
        {
            // Methods (with a qualifier class, or declared inside an aggregate) are not global functions.
            if (f.QualifierClass != null) return;
            var ret = ResolveType(f.ReturnType);
            var ps = new List<VariableSymbol>();
            foreach (var p in f.Parameters)
            {
                var pt = ResolveType(p.Type);
                if (p.ArrayDimensions != null) pt = MqlType.MakeArray(pt, p.ArrayDimensions.Count);
                ps.Add(new VariableSymbol { Name = p.Name, Type = pt, IsParameter = true });
            }
            var fn = new FunctionSymbol { Name = f.Name, ReturnType = ret, Parameters = ps, Declaration = f };
            global.Replace(fn);   // a definition supersedes a prototype of the same name
            _program.Functions.Add(fn);

            if (EventHandlerNames.Contains(f.Name) && f.Body != null)
                _program.EventHandlers[f.Name] = f;
        }

        // ---- Pass 2 body binding --------------------------------------------------------------------------------

        private void BindFunctionBody(FunctionDecl f, Scope global, AggregateDecl? owner = null)
        {
            var scope = new Scope(global);
            // Members of the owning class are visible unqualified inside a method; registered leniently as Unknown.
            if (owner != null)
                foreach (var m in owner.Members)
                    if (m is VariableDecl fieldDecl)
                        foreach (var d in fieldDecl.Declarators)
                            scope.Declare(new VariableSymbol { Name = d.Name, Type = ResolveType(fieldDecl.Type) });
            foreach (var p in f.Parameters)
            {
                if (string.IsNullOrEmpty(p.Name)) continue;
                var pt = ResolveType(p.Type);
                if (p.ArrayDimensions != null) pt = MqlType.MakeArray(pt, p.ArrayDimensions.Count);
                scope.Declare(new VariableSymbol { Name = p.Name, Type = pt, IsParameter = true });
            }
            if (f.Body != null) BindBlock(f.Body, scope);
        }

        private void BindBlock(BlockStmt block, Scope parent)
        {
            var scope = new Scope(parent);
            foreach (var s in block.Statements) BindStatement(s, scope);
        }

        private void BindStatement(Statement stmt, Scope scope)
        {
            switch (stmt)
            {
                case BlockStmt b: BindBlock(b, scope); break;
                case VarDeclStmt v: BindLocalVariable(v.Declaration, scope); break;
                case ExpressionStmt e: BindExpression(e.Expression, scope); break;
                case IfStmt i:
                    BindExpression(i.Condition, scope);
                    BindStatement(i.Then, scope);
                    if (i.Else != null) BindStatement(i.Else, scope);
                    break;
                case ForStmt f:
                {
                    var inner = new Scope(scope);
                    if (f.Init != null) BindStatement(f.Init, inner);
                    if (f.Condition != null) BindExpression(f.Condition, inner);
                    if (f.Step != null) BindExpression(f.Step, inner);
                    BindStatement(f.Body, inner);
                    break;
                }
                case WhileStmt w: BindExpression(w.Condition, scope); BindStatement(w.Body, scope); break;
                case DoWhileStmt d: BindStatement(d.Body, scope); BindExpression(d.Condition, scope); break;
                case SwitchStmt sw:
                    BindExpression(sw.Subject, scope);
                    foreach (var c in sw.Cases)
                    {
                        if (c.Label != null) BindExpression(c.Label, scope);
                        var cs = new Scope(scope);
                        foreach (var s in c.Statements) BindStatement(s, cs);
                    }
                    break;
                case ReturnStmt r: if (r.Value != null) BindExpression(r.Value, scope); break;
                case DeleteStmt del: BindExpression(del.Operand, scope); break;
                case BreakStmt or ContinueStmt or EmptyStmt: break;
            }
        }

        private void BindLocalVariable(VariableDecl v, Scope scope)
        {
            var type = ResolveType(v.Type);
            foreach (var d in v.Declarators)
            {
                var declType = d.ArrayDimensions.Count > 0 ? MqlType.MakeArray(type, d.ArrayDimensions.Count) : type;
                if (d.Initializer != null) BindExpression(d.Initializer, scope);
                if (d.BraceInitializer != null) foreach (var e in d.BraceInitializer) BindExpression(e, scope);
                scope.Declare(new VariableSymbol { Name = d.Name, Type = declType, Storage = v.Storage });
            }
        }

        // Binds an expression and returns its best-effort type.
        private MqlType BindExpression(Expression expr, Scope scope)
        {
            switch (expr)
            {
                case LiteralExpr lit:
                    return lit.Kind switch
                    {
                        LiteralKind.Int => MqlType.Int,
                        LiteralKind.Float => MqlType.Double,
                        LiteralKind.String => MqlType.String,
                        LiteralKind.Char => MqlType.UShort,
                        LiteralKind.Color => MqlType.Color,
                        LiteralKind.DateTime => MqlType.Datetime,
                        LiteralKind.Bool => MqlType.Bool,
                        _ => MqlType.Unknown,   // NULL
                    };

                case NameExpr name:
                {
                    var sym = scope.Lookup(name.Name);
                    // An unresolved name is a built-in function or constant: type Unknown, not an error.
                    return sym is VariableSymbol vs ? vs.Type : MqlType.Unknown;
                }

                case ThisExpr: return MqlType.Unknown;

                case UnaryExpr u:
                {
                    var t = BindExpression(u.Operand, scope);
                    return u.Op == TokenKind.Not ? MqlType.Bool : t;
                }

                case BinaryExpr bin:
                {
                    var lt = BindExpression(bin.Left, scope);
                    var rt = BindExpression(bin.Right, scope);
                    return bin.Op switch
                    {
                        TokenKind.Equal or TokenKind.NotEqual or TokenKind.Less or TokenKind.LessEqual
                        or TokenKind.Greater or TokenKind.GreaterEqual or TokenKind.AndAnd or TokenKind.OrOr
                            => MqlType.Bool,
                        TokenKind.Comma => rt,
                        _ => ArithmeticResult(lt, rt),
                    };
                }

                case AssignExpr a:
                {
                    var tt = BindExpression(a.Target, scope);
                    BindExpression(a.Value, scope);
                    return tt;
                }

                case TernaryExpr tern:
                {
                    BindExpression(tern.Condition, scope);
                    var a = BindExpression(tern.Then, scope);
                    var b = BindExpression(tern.Else, scope);
                    return a.IsUnknown ? b : a;
                }

                case CallExpr call:
                {
                    foreach (var arg in call.Arguments) BindExpression(arg, scope);
                    if (call.Callee is NameExpr fn && scope.Lookup(fn.Name) is FunctionSymbol fs) return fs.ReturnType;
                    if (call.Callee is NameExpr) return MqlType.Unknown;   // a built-in call
                    BindExpression(call.Callee, scope);
                    return MqlType.Unknown;
                }

                case IndexExpr idx:
                {
                    var t = BindExpression(idx.Target, scope);
                    BindExpression(idx.Index, scope);
                    return t.Kind == MqlTypeKind.Array && t.Element != null
                        ? (t.Rank > 1 ? MqlType.MakeArray(t.Element, t.Rank - 1) : t.Element)
                        : MqlType.Unknown;
                }

                case MemberExpr mem:
                    BindExpression(mem.Target, scope);
                    return MqlType.Unknown;   // struct/class field types are resolved later

                case ScopeExpr: return MqlType.Unknown;

                case CastExpr cast:
                    BindExpression(cast.Operand, scope);
                    return ResolveType(cast.Type);

                case NewExpr nw:
                    foreach (var arg in nw.Arguments) BindExpression(arg, scope);
                    return MqlType.MakePointer(ResolveType(nw.Type));

                case SizeofExpr sz:
                    if (sz.Operand != null) BindExpression(sz.Operand, scope);
                    return MqlType.ULong;
            }
            return MqlType.Unknown;
        }

        // The usual arithmetic conversions, simplified: floating wins over integer (double over float), otherwise the
        // higher integer rank wins. An unknown operand yields unknown.
        private static MqlType ArithmeticResult(MqlType a, MqlType b)
        {
            if (a.IsUnknown || b.IsUnknown) return MqlType.Unknown;
            if (a.Kind == MqlTypeKind.String || b.Kind == MqlTypeKind.String) return MqlType.String;
            if (a.Kind == MqlTypeKind.Double || b.Kind == MqlTypeKind.Double) return MqlType.Double;
            if (a.Kind == MqlTypeKind.Float || b.Kind == MqlTypeKind.Float) return MqlType.Float;
            if (!a.IsInteger || !b.IsInteger) return MqlType.Unknown;
            return a.IntegerRank >= b.IntegerRank ? a : b;
        }
    }
}
