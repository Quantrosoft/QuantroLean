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
using System.Globalization;
using System.Text;
using QuantroLean.Mql.Binding;
using QuantroLean.Mql.Syntax;

namespace QuantroLean.Mql.CodeGen
{
    /// <summary>The generated C# of one EA, or the reason it could not be generated.</summary>
    public sealed class MqlEmitResult
    {
        public required string Source { get; init; }
        public required string TypeName { get; init; }
        public required bool Success { get; init; }
        public required IReadOnlyList<MqlDiagnostic> Diagnostics { get; init; }
    }

    /// <summary>
    /// Translates a bound MQL program to C# text that derives from <see cref="QuantroLean.Mql.Runtime.MqlProgram"/>.
    /// MQL is close to C#, so most of the tree maps almost one to one; the key choices are: MQL names are emitted
    /// verbatim (the runtime supplies built-ins and constants under those names, so a missing one surfaces as a C#
    /// error on the right line, not here); integer division and modulo carry over for free because the operand C#
    /// types match the MQL types; each event handler becomes a method plus an override of the matching
    /// <c>Dispatch*</c> hook. A construct the emitter cannot translate faithfully is reported with its MQL file, line
    /// and column, never emitted as a wrong approximation.
    /// </summary>
    public sealed class CSharpEmitter
    {
        private readonly BoundProgram _program;
        private readonly StringBuilder _sb = new StringBuilder();
        private readonly List<MqlDiagnostic> _diagnostics = new List<MqlDiagnostic>();
        private readonly string _file;
        private readonly string _typeName;
        private readonly HashSet<string> _classTypes;
        private readonly HashSet<string> _enumTypes;
        private int _indent;
        private TypeRef _currentReturnType;   // the enclosing function's return type, for NULL in a `return`
        // Scalar local/parameter types of the function currently being emitted, so an assignment to a local int from a
        // double expression gets the explicit cast MQL does implicitly (CS0266). Rebuilt per function body; MQL locals
        // are function-scoped and shadowing is rare, so a flat map is enough.
        private readonly Dictionary<string, TypeRef> _localTypes = new Dictionary<string, TypeRef>(StringComparer.Ordinal);

        private void BeginLocalScope(List<Parameter> parameters)
        {
            _localTypes.Clear();
            foreach (var p in parameters)
                if ((p.ArrayDimensions?.Count ?? 0) == 0 && p.Type != null)
                    _localTypes[p.Name] = p.Type;
        }

        private void RecordLocals(VariableDecl v)
        {
            foreach (var d in v.Declarators)
                if (d.ArrayDimensions.Count == 0)
                    _localTypes[d.Name] = v.Type;
        }

        private AggregateDecl _currentClass;   // the class whose method is being emitted (null for a free function)

        // Built once from the whole (include-spliced) program, so the hot paths below are dictionary lookups rather
        // than a full declaration scan per call / per assignment - a large library header (SmoothAlgorithms +
        // TradeAlgorithms, hundreds of methods) otherwise makes codegen quadratic and run away.
        private Dictionary<string, int[]> _userRefPositions;   // function/method simple name -> its ref-parameter positions
        private Dictionary<string, AggregateDecl> _aggregatesByName;

        private void BuildEmitIndexes()
        {
            _userRefPositions = new Dictionary<string, int[]>(StringComparer.Ordinal);
            _aggregatesByName = new Dictionary<string, AggregateDecl>(StringComparer.Ordinal);

            void AddRefs(string name, List<Parameter> ps)
            {
                if (name == null || _userRefPositions.ContainsKey(name)) return;   // first declaration of a name wins
                var list = new List<int>();
                for (int i = 0; i < ps.Count; i++)
                    if (EmitsRef(ps[i])) list.Add(i);
                _userRefPositions[name] = list.ToArray();
            }

            // Free functions first (a free function of a name is preferred over a method of the same name), then the
            // class methods (out-of-line `CFoo::Method` and in-class members), matching the old scan order.
            foreach (var fn in _program.Functions)
                if (fn.Declaration != null) AddRefs(fn.Name, fn.Declaration.Parameters);
            foreach (var decl in _program.File.Declarations)
            {
                if (decl is FunctionDecl fd && fd.QualifierClass != null) AddRefs(fd.Name, fd.Parameters);
                else if (decl is AggregateDecl agg)
                {
                    if (!_aggregatesByName.ContainsKey(agg.Name)) _aggregatesByName[agg.Name] = agg;
                    foreach (var m in agg.Members)
                        if (m is FunctionDecl mfd) AddRefs(mfd.Name, mfd.Parameters);
                }
            }
        }

        private TypeRef LocalOrGlobalType(string name) =>
            _localTypes.TryGetValue(name, out var t) ? t : (FieldType(name) ?? GlobalVarType(name));

        // The declared type of a scalar field of the current class or one of its base classes, or null. A smoothing-
        // library method assigns MathFloor(...) (a double) to an int member field; MQL truncates, C# needs the cast.
        private TypeRef FieldType(string name)
        {
            var c = _currentClass;
            var seen = new HashSet<string>(StringComparer.Ordinal);
            while (c != null && seen.Add(c.Name))
            {
                foreach (var m in c.Members)
                    if (m is VariableDecl v)
                        foreach (var d in v.Declarators)
                            if (d.Name == name && d.ArrayDimensions.Count == 0) return v.Type;
                c = c.BaseName != null ? FindAggregate(c.BaseName) : null;
            }
            return null;
        }

        private AggregateDecl FindAggregate(string name)
        {
            if (_aggregatesByName == null) BuildEmitIndexes();
            return _aggregatesByName.TryGetValue(name, out var a) ? a : null;
        }

        // Runtime standard-library classes: a scalar variable of such a type is default-constructed in MQL, so the
        // emitter adds `= new T()`. Value types (structs like MqlRates) and enums are left alone. Grows with the
        // runtime; user classes are added from the bound program.
        private static readonly HashSet<string> RuntimeClassTypes = new HashSet<string>(StringComparer.Ordinal)
        {
            "CTrade", "CSymbolInfo", "CPositionInfo", "COrderInfo", "CDealInfo", "CHistoryOrderInfo", "CAccountInfo",
        };

        // Built-in functions with by-reference scalar output arguments (0-based positions). An MQL `&` output needs a
        // C# `ref` at the call site; array outputs do not (an array is already a reference). Only scalar outputs here.
        private static readonly Dictionary<string, int[]> BuiltinRefArgs = new Dictionary<string, int[]>(StringComparer.Ordinal)
        {
            ["SymbolInfoDouble"] = new[] { 2 },
            ["SymbolInfoInteger"] = new[] { 2 },
            ["SymbolInfoString"] = new[] { 2 },
            ["OrderCalcMargin"] = new[] { 4 },
            ["OrderCalcProfit"] = new[] { 5 },
            // CopyRates/CopyBuffer resize their destination array, so it is passed by ref.
            ["CopyRates"] = new[] { 4 },
            ["CopyBuffer"] = new[] { 4 },
            // TimeToStruct fills the MqlDateTime out parameter; StructToTime takes it by ref in MQL.
            ["TimeToStruct"] = new[] { 1 },
            ["StructToTime"] = new[] { 0 },
            // String/array built-ins that take a string& / array& (the ref is filtered by arg count, so the
            // non-ref overloads - e.g. SeriesInfoInteger/GlobalVariableGet/TimeCurrent without the out arg - are safe).
            ["ArrayResize"] = new[] { 0 },
            ["StringReplace"] = new[] { 0 },
            ["StringSplit"] = new[] { 2 },
            ["StringTrimLeft"] = new[] { 0 },
            ["StringTrimRight"] = new[] { 0 },
            ["StringToUpper"] = new[] { 0 },
            ["StringToLower"] = new[] { 0 },
            ["StringSetCharacter"] = new[] { 0 },
            ["StringAdd"] = new[] { 0 },
            ["SeriesInfoInteger"] = new[] { 3 },
            ["GlobalVariableGet"] = new[] { 1 },
            ["TimeCurrent"] = new[] { 0 },
            ["TimeLocal"] = new[] { 0 },
            // The low-level trade calls take the request and the result by ref.
            ["OrderSend"] = new[] { 0, 1 },
            ["OrderSendAsync"] = new[] { 0, 1 },
            ["OrderCheck"] = new[] { 0, 1 },
            // Timeseries copies resize their destination buffer; ZeroMemory and the tick/session fills take an out var.
            ["CopyClose"] = new[] { 4 },
            ["CopyOpen"] = new[] { 4 },
            ["CopyHigh"] = new[] { 4 },
            ["CopyLow"] = new[] { 4 },
            ["CopyTickVolume"] = new[] { 4 },
            ["CopyRealVolume"] = new[] { 4 },
            ["CopySpread"] = new[] { 4 },
            ["CopyTime"] = new[] { 4 },
            ["ZeroMemory"] = new[] { 0 },
            ["ArrayRemove"] = new[] { 0 },
            ["ArrayFree"] = new[] { 0 },
            ["SymbolInfoTick"] = new[] { 1 },
            // CopyTicks/CopyTicksRange fill their tick array (arg 2); the File/Socket readers and
            // SymbolInfoMarginRate fill out-parameters; TimeGMT/TimeTradeServer have a struct-out overload.
            ["CopyTicks"] = new[] { 1 },
            ["CopyTicksRange"] = new[] { 1 },
            ["FileFindFirst"] = new[] { 1 },
            ["FileFindNext"] = new[] { 1 },
            ["SocketRead"] = new[] { 1 },
            ["SymbolInfoMarginRate"] = new[] { 2, 3 },
            ["TimeGMT"] = new[] { 0 },
            ["TimeTradeServer"] = new[] { 0 },
            ["SymbolInfoSessionTrade"] = new[] { 3, 4 },
            ["SymbolInfoSessionQuote"] = new[] { 3, 4 },
            ["PositionGetDouble"] = new[] { 1 },
            ["PositionGetInteger"] = new[] { 1 },
            ["StringToCharArray"] = new[] { 1 },
            ["WebRequest"] = new[] { 4, 5, 6 },
            ["SymbolExist"] = new[] { 1 },
        };

        private static readonly HashSet<int> EmptyRefs = new HashSet<int>();

        // Global variables whose initialiser calls a function (e.g. datetime t = TimeCurrent();) cannot be initialised
        // in the static holder G, where instance/Env built-ins are not in scope. Their assignment is deferred to
        // DispatchInit, which runs as an instance method before OnInit - exactly when MQL initialises globals.
        private readonly List<string> _deferredGlobalInits = new List<string>();

        // True when an expression contains a function call anywhere (so it is not a compile-time constant and, as a
        // global initialiser, must run at init time through an instance method rather than in static class G).
        private static bool ContainsCall(Expression e)
        {
            switch (e)
            {
                case null: return false;
                case CallExpr: return true;
                case UnaryExpr u: return ContainsCall(u.Operand);
                case BinaryExpr b: return ContainsCall(b.Left) || ContainsCall(b.Right);
                case AssignExpr a: return ContainsCall(a.Target) || ContainsCall(a.Value);
                case TernaryExpr t: return ContainsCall(t.Condition) || ContainsCall(t.Then) || ContainsCall(t.Else);
                case IndexExpr ix: return ContainsCall(ix.Target) || ContainsCall(ix.Index);
                case MemberExpr m: return ContainsCall(m.Target);
                case CastExpr c: return ContainsCall(c.Operand);
                case NewExpr nw: { foreach (var a in nw.Arguments) if (ContainsCall(a)) return true; return false; }
                default: return false;
            }
        }

        // Names that are an MQL4 predefined variable and an MQL5 same-name function at once (Bars/Point/Digits). As a
        // bare value the emitter uses the variable (property); as a call it keeps the name (method).
        private static readonly HashSet<string> VarOrMethodNames = new HashSet<string>(StringComparer.Ordinal)
        { "Bars", "Point", "Digits" };

        // Built-ins whose by-ref positions apply only at one exact argument count: the MQL5 two-argument trade calls
        // (request&, result&). The MQL4 same-named forms take many by-value arguments and must get no ref.
        private static readonly Dictionary<string, int> RefArgsExactCount = new Dictionary<string, int>(StringComparer.Ordinal)
        {
            ["OrderSend"] = 2,
            ["OrderSendAsync"] = 2,
            ["OrderCheck"] = 2,
        };

        private CSharpEmitter(BoundProgram program)
        {
            _program = program;
            _file = program.File.FileName;
            _typeName = "QuantroLean.Mql.Generated." + SafeClassName(program.File.FileName);
            _classTypes = new HashSet<string>(RuntimeClassTypes, StringComparer.Ordinal);
            _enumTypes = new HashSet<string>(StringComparer.Ordinal);
            foreach (var t in program.Types.Values)
            {
                if (t.Kind == UserTypeKind.Class) _classTypes.Add(t.Name);
                else if (t.Kind == UserTypeKind.Enum) _enumTypes.Add(t.Name);
            }
        }

        public static MqlEmitResult Emit(BoundProgram program)
        {
            var e = new CSharpEmitter(program);
            return e.Run();
        }

        private void Error(MqlSyntax at, string message) =>
            _diagnostics.Add(new MqlDiagnostic { File = _file, Line = at.Line, Column = at.Column, Message = message });

        private MqlEmitResult Run()
        {
            string className = SafeClassName(_program.File.FileName);

            Line("// <auto-generated> from " + System.IO.Path.GetFileName(_file) + " by the QuantroLean MQL compiler.");
            Line("#nullable disable");
            Line("#pragma warning disable");
            Line("using System;");
            Line("using QuantroLean.Mql.Runtime;");
            Line("using static QuantroLean.Mql.Runtime.MqlConstants;");
            // The built-in enum members (SYMBOL_BID, ORDER_TYPE_BUY, PERIOD_H1, ...) are const ints imported here so
            // an EA names them unqualified, the way MQL does.
            Line("using static QuantroLean.Mql.Runtime.MqlEnums;");
            Line("using static QuantroLean.Mql.Runtime.MqlColors;");
            Line("using static QuantroLean.Mql.Runtime.MqlErrors;");
            Line("using static QuantroLean.Mql.Runtime.MqlConv;");
            // The EA's own globals, inputs, #defines and enums live in the holder G, imported so every generated
            // class sees them unqualified, the way MQL globals are visible everywhere.
            Line("using static QuantroLean.Mql.Generated.G;");
            Line("");
            Line("namespace QuantroLean.Mql.Generated");
            OpenBrace();

            // Global holder G: #define macros, user enums and the global/input variables as static members, so every
            // generated class sees them unqualified (MQL globals are visible everywhere, not just in the EA class).
            Line("internal static class G");
            OpenBrace();
            EmitDefines();
            foreach (var decl in _program.File.Declarations)
                if (decl is EnumDecl en) EmitEnumConstants(en);
            foreach (var decl in _program.File.Declarations)
                if (decl is VariableDecl v)
                    EmitFieldDeclaration(v, asStatic: true);
            CloseBrace();
            Line("");

            // User structs and classes (top-level C# types).
            foreach (var decl in _program.File.Declarations)
                if (decl is AggregateDecl agg && !agg.IsForward) EmitAggregate(agg);

            // The EA class: the free functions (event handlers and helpers) as methods.
            Line("public sealed class " + className + " : MqlProgram");
            OpenBrace();
            foreach (var decl in _program.File.Declarations)
                if (decl is FunctionDecl f && f.QualifierClass == null)
                    EmitMethod(f, instanceMember: true);

            EmitDispatchers();

            CloseBrace();   // class
            CloseBrace();   // namespace

            string source = _sb.ToString();
            bool success = _diagnostics.Count == 0;
            return new MqlEmitResult
            {
                Source = source,
                TypeName = _typeName,
                Success = success,
                Diagnostics = _diagnostics,
            };
        }

        // ---- Event dispatch overrides ----------------------------------------------------------------------------

        private void EmitDispatchers()
        {
            bool hasInit = _program.EventHandlers.TryGetValue("OnInit", out var init);
            if (hasInit || _deferredGlobalInits.Count > 0)
            {
                Line("public override int DispatchInit()");
                OpenBrace();
                // Globals with a function-call initialiser are assigned here (as MQL does, before OnInit).
                foreach (var gi in _deferredGlobalInits) Line(gi);
                if (!hasInit) Line("return INIT_SUCCEEDED;");
                else if (init.ReturnType.Name == "void") { Line("OnInit();"); Line("return INIT_SUCCEEDED;"); }
                else Line("return OnInit();");
                CloseBrace();
            }
            if (_program.EventHandlers.ContainsKey("OnStart"))
            {
                Line("public override void DispatchTick() { OnStart(); }");   // a script's OnStart maps onto one tick
            }
            if (_program.EventHandlers.ContainsKey("OnTick"))
                Line("public override void DispatchTick() { OnTick(); }");
            if (_program.EventHandlers.TryGetValue("OnDeinit", out var deinit))
            {
                Line("public override void DispatchDeinit(int reason)");
                OpenBrace();
                Line(deinit.Parameters.Count > 0 ? "OnDeinit(reason);" : "OnDeinit();");
                CloseBrace();
            }
            if (_program.EventHandlers.ContainsKey("OnTimer"))
                Line("public override void DispatchTimer() { OnTimer(); }");
        }

        // ---- #define object-like macros --------------------------------------------------------------------------

        private void EmitDefines()
        {
            foreach (var decl in _program.File.Declarations)
            {
                if (decl is not PreprocessorDecl p || p.Kind != "define") continue;
                string body = p.Text.Substring("define".Length).Trim();
                if (body.Length == 0) continue;
                int i = 0;
                while (i < body.Length && (char.IsLetterOrDigit(body[i]) || body[i] == '_')) i++;
                string name = body.Substring(0, i);
                if (name.Length == 0) continue;
                if (i < body.Length && body[i] == '(') continue;   // a function-like macro: not handled here
                string value = body.Substring(i).Trim();
                string decl2 = DefineConst(name, value);
                if (decl2 != null) Line(decl2);
            }
        }

        // An object-like #define becomes a C# const when its value is a plain literal; a non-trivial macro is skipped
        // (a use of it then surfaces as a C# error on the MQL line, the unsupported-built-in way).
        private string DefineConst(string name, string value)
        {
            if (value.Length == 0) return $"public const int {name} = 1;";
            if (value.StartsWith("\"")) return $"public const string {name} = {value};";
            if (value.StartsWith("0x") || value.StartsWith("0X"))
            {
                if (long.TryParse(value.Substring(2), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out long h))
                    return (h >= int.MinValue && h <= int.MaxValue) ? $"public const int {name} = {value};" : $"public const long {name} = {value};";
            }
            if (long.TryParse(value, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long l))
                return (l >= int.MinValue && l <= int.MaxValue) ? $"public const int {name} = {value};" : $"public const long {name} = {value};";
            if (double.TryParse(value.TrimEnd('f', 'F'), NumberStyles.Float, CultureInfo.InvariantCulture, out _))
                return $"public const double {name} = {FloatLiteral(value)};";
            return null;
        }

        // ---- Calls (with by-reference output arguments) ----------------------------------------------------------

        // MQL basic type names usable as a function-style cast `type(expr)` (== (type)expr).
        private static readonly HashSet<string> CastTypeNames = new HashSet<string>(StringComparer.Ordinal)
        { "bool", "char", "uchar", "short", "ushort", "int", "uint", "color", "long", "ulong", "datetime",
          "float", "double", "string" };

        private string EmitCall(CallExpr c)
        {
            // MQL function-style type cast: int(x) / double(x) / datetime(x) / ENUM_ORDER_TYPE(x) / ... is (type)(x),
            // not a call. A cast target is a reserved type word or an enum type name (ENUM_* or a user enum), never a
            // user function name, so matching the name is unambiguous.
            if (c.Callee is NameExpr castName && c.Arguments.Count == 1 &&
                (CastTypeNames.Contains(castName.Name)
                 || castName.Name.StartsWith("ENUM_", StringComparison.Ordinal)
                 || _enumTypes.Contains(castName.Name)))
            {
                // MQL allows (string)number / (string)bool (C# does not): route a string cast through the runtime
                // formatter. (bool)x and (int)boolExpr also have no C# cast, so route them through B()/I(). Every
                // other cast is a plain C# cast.
                if (castName.Name == "string") return "MqlStr(" + Expr(c.Arguments[0]) + ")";
                if (castName.Name == "bool") return "MqlConv.B(" + Expr(c.Arguments[0]) + ")";
                if (IsBoolExpr(c.Arguments[0]) && NumericTypeNames.Contains(castName.Name)) return "MqlConv.I(" + Expr(c.Arguments[0]) + ")";
                return "(" + MapType(castName.Name) + ")(" + Expr(c.Arguments[0]) + ")";
            }
            // Bars/Point/Digits as a call are the MQL5 methods; the bare-name mapping to the MQL4 predefined variable
            // (a property) applies only to the value use, so keep the callee name here.
            string callee = (c.Callee is NameExpr cn && VarOrMethodNames.Contains(cn.Name)) ? cn.Name : Expr(c.Callee);
            string name = c.Callee switch { NameExpr ne => ne.Name, MemberExpr me => me.Name, _ => null };
            var refs = name != null ? RefPositions(name, c.Arguments.Count) : EmptyRefs;
            var parts = new List<string>();
            for (int i = 0; i < c.Arguments.Count; i++)
            {
                // A bare NULL argument becomes MqlNull.Null, which converts implicitly to whatever numeric/string
                // parameter the overload has (MQL's NULL is 0 / "" / null by context); a ref argument keeps plain null.
                string a = (!refs.Contains(i) && c.Arguments[i] is LiteralExpr { Kind: LiteralKind.Null })
                    ? "MqlNull.Null" : Expr(c.Arguments[i]);
                parts.Add((refs.Contains(i) ? "ref " : "") + a);
            }
            return callee + "(" + string.Join(", ", parts) + ")";
        }

        private static readonly HashSet<string> NumericTypeNames = new HashSet<string>(StringComparer.Ordinal)
        { "int", "uint", "long", "ulong", "short", "ushort", "char", "uchar", "color", "datetime", "double", "float" };

        // The declared type of a top-level (global/input) scalar variable, or null. Best-effort: locals are not
        // resolved here (no scope), which is enough for the MQL bool<->int coercion the emitter needs.
        private TypeRef GlobalVarType(string name)
        {
            foreach (var decl in _program.File.Declarations)
                if (decl is VariableDecl v)
                    foreach (var d in v.Declarators)
                        if (d.Name == name && d.ArrayDimensions.Count == 0) return v.Type;
            return null;
        }

        // MQL assigns a bool to an integer variable (intVar = false -> 0). When the value is bool-valued and the
        // target type is numeric, wrap it with I(...). Returns the emitted value expression.
        private static readonly HashSet<string> IntegerTypeNames = new HashSet<string>(StringComparer.Ordinal)
        { "int", "uint", "long", "ulong", "short", "ushort", "char", "uchar", "color", "datetime" };

        private string CoerceValue(TypeRef targetType, Expression value, bool isArray = false)
        {
            string v = Expr(value);
            if (targetType != null && IsBoolExpr(value) && NumericTypeNames.Contains(targetType.Name)) return "MqlConv.I(" + v + ")";
            // The mirror case: a numeric value assigned to a bool (MQL: bool flag = someInt;). B's overloads cover
            // bool/int/long/double/object, so wrapping is safe whatever the value already is (CS0029 int -> bool).
            if (!isArray && targetType != null && targetType.Name == "bool") return "MqlConv.B(" + v + ")";
            // MQL assigns a double to an int by truncation (input int level = 25.0;); C# needs the cast made explicit.
            // A scalar integer target gets a cast - harmless when the value is already that integer; never for arrays.
            if (!isArray && targetType != null && IntegerTypeNames.Contains(targetType.Name))
                return "(" + MapType(targetType.Name) + ")(" + v + ")";
            return v;
        }

        private string AssignValue(Expression target, Expression value) =>
            CoerceValue(target is NameExpr n ? LocalOrGlobalType(n.Name) : null, value);

        private static string CompoundBinOp(TokenKind op) => op switch
        {
            TokenKind.PlusAssign => "+", TokenKind.MinusAssign => "-", TokenKind.StarAssign => "*",
            TokenKind.SlashAssign => "/", TokenKind.PercentAssign => "%", TokenKind.AmpAssign => "&",
            TokenKind.PipeAssign => "|", TokenKind.CaretAssign => "^", TokenKind.ShlAssign => "<<",
            TokenKind.ShrAssign => ">>", _ => null,
        };

        // Emit an assignment expression without the outer parentheses. A plain `=` coerces the value to the target
        // type (CoerceValue). A compound assignment to an integer variable - int x; x /= 2.0; - is rejected by C#
        // (the double result does not implicitly narrow to int) although MQL truncates, so rewrite it as
        // x = (int)(x op value). Only for a simple NameExpr target, which is side-effect-free to evaluate twice.
        private string EmitAssignExpr(AssignExpr a)
        {
            if (a.Op == TokenKind.Assign)
                return Expr(a.Target) + " = " + AssignValue(a.Target, a.Value);
            if (a.Target is NameExpr n)
            {
                var t = LocalOrGlobalType(n.Name);
                string bin = CompoundBinOp(a.Op);
                if (t != null && bin != null && IntegerTypeNames.Contains(t.Name))
                    return Expr(a.Target) + " = (" + MapType(t.Name) + ")(" + Expr(a.Target) + " " + bin + " " + Expr(a.Value) + ")";
            }
            return Expr(a.Target) + " " + OpText(a.Op) + " " + Expr(a.Value);
        }

        // An operand that is an int in C# but stands in for a boolean in MQL: an int literal (0/1) or MQL's TRUE/FALSE
        // (#define TRUE 1 / FALSE 0), as in `boolFunc() == TRUE`. Compared with a bool operand it needs the bool side
        // widened to int (I(...)).
        private static bool IsIntBoolOperand(Expression e) =>
            e is LiteralExpr { Kind: LiteralKind.Int }
            || (e is NameExpr n && (n.Name == "TRUE" || n.Name == "FALSE"));

        private static bool IsComparison(TokenKind op) =>
            op is TokenKind.Equal or TokenKind.NotEqual or TokenKind.Less or TokenKind.LessEqual
                or TokenKind.Greater or TokenKind.GreaterEqual;

        // Best-effort: is this expression bool-valued? (bool literal, !, a comparison/logical op, or a call of a user
        // function declared to return bool). Used only to reconcile MQL's bool/int mixing in comparisons.
        private bool IsBoolExpr(Expression e)
        {
            switch (e)
            {
                case LiteralExpr lit: return lit.Kind == LiteralKind.Bool;
                case UnaryExpr u: return u.Op == TokenKind.Not;
                case BinaryExpr b:
                    return b.Op is TokenKind.Equal or TokenKind.NotEqual or TokenKind.Less or TokenKind.LessEqual
                        or TokenKind.Greater or TokenKind.GreaterEqual or TokenKind.AndAnd or TokenKind.OrOr;
                case CallExpr c when c.Callee is NameExpr fn:
                    foreach (var f in _program.Functions)
                        if (f.Name == fn.Name && f.Declaration != null)
                            return f.Declaration.ReturnType.Name == "bool";
                    return false;
                default: return false;
            }
        }

        // An MQL `&` parameter is emitted as C# `ref` only when it is a mutable reference: a non-const scalar
        // out/inout, or a non-const resizable `&array[]`. A `const &` is read-only input - a scalar passed by
        // value, an array passed as a plain (already shared) C# array - so it gets no `ref`, which also lets a
        // const& take a default value and be called with an expression.
        private static bool EmitsRef(Parameter p) => p.IsReference && !p.IsConst;

        private HashSet<int> RefPositions(string name, int argCount)
        {
            // A non-const `&x` / resizable `&array[]` parameter emits `ref` (see EmitsRef), so the call must pass ref;
            // a `const &` is read-only input and stays by value. Free functions and class methods (a call `obj.Method`
            // carries the method's simple name) are both in the prebuilt index - without the method entries a method's
            // ref params go unmatched at the call (CS1620), the dominant blocker for the smoothing-library EAs.
            if (_userRefPositions == null) BuildEmitIndexes();
            if (_userRefPositions.TryGetValue(name, out var userPositions))
            {
                var set = new HashSet<int>();
                foreach (int i in userPositions)
                    if (i < argCount) set.Add(i);
                return set;
            }
            // OrderSend/OrderSendAsync/OrderCheck exist in both an MQL5 form (request&, result&: two by-ref args) and
            // an MQL4 form (symbol, cmd, volume, ... : eleven by-value args). The ref positions apply only to the MQL5
            // form, so a call with another argument count takes none (otherwise OrderSend(Symbol(), OP_SELL, ...) would
            // wrongly pass its first two by-value args as ref, CS1510).
            if (RefArgsExactCount.TryGetValue(name, out var reqCount) && argCount != reqCount)
                return EmptyRefs;
            if (BuiltinRefArgs.TryGetValue(name, out var positions))
            {
                var set = new HashSet<int>();
                foreach (var p in positions) if (p < argCount) set.Add(p);
                return set;
            }
            return EmptyRefs;
        }

        // ---- Declarations ----------------------------------------------------------------------------------------

        // An MQL enum (named or anonymous) becomes global const ints: the type is an int (MapType), the members are
        // unqualified const fields of the EA class. A member with no value follows the previous one; a plain-literal
        // value resets the running counter, as in MQL.
        private void EmitEnumConstants(EnumDecl e)
        {
            long next = 0;
            foreach (var m in e.Members)
            {
                if (m.Value != null)
                {
                    string v = Expr(m.Value);
                    Line($"public const int {Id(m.Name)} = {v};");
                    if (long.TryParse(v, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long lv)) next = lv + 1;
                    else next++;
                }
                else
                {
                    Line($"public const int {Id(m.Name)} = {next};");
                    next++;
                }
            }
            if (e.Members.Count > 0) Line("");
        }

        private void EmitAggregate(AggregateDecl a)
        {
            string keyword = a.Kind == AggregateKind.Class ? "class" : "struct";
            // A class derives from MqlProgram (unless it already has a base), so its methods reach the global MQL
            // built-ins the way the EA class does. A struct is a plain C# value type (it cannot inherit).
            string baseClause = a.Kind == AggregateKind.Class
                ? " : " + (a.BaseName ?? "MqlProgram")
                : (a.BaseName != null ? " : " + a.BaseName : "");
            Line($"public {keyword} {a.Name}{baseClause}");
            OpenBrace();
            _currentClass = a;   // so a method body can see this class's (and its bases') field types for coercion

            // Fields and nested enums.
            foreach (var m in a.Members)
            {
                if (m is VariableDecl field) EmitFieldDeclaration(field);
                else if (m is EnumDecl en) EmitEnumConstants(en);
            }
            // Methods defined in the class body, then the out-of-line definitions (top-level, qualified by this class).
            foreach (var m in a.Members)
                if (m is FunctionDecl method && method.Body != null)
                    EmitClassMethod(method, a.Name);
            foreach (var decl in _program.File.Declarations)
                if (decl is FunctionDecl outOfLine && outOfLine.QualifierClass == a.Name && outOfLine.Body != null)
                    EmitClassMethod(outOfLine, a.Name);

            _currentClass = null;
            CloseBrace();
            Line("");
        }

        // A method of a class: a constructor (name == class), a destructor (~class), or a normal method.
        private void EmitClassMethod(FunctionDecl f, string className)
        {
            if (f.Body == null) return;   // a prototype; its definition emits the body
            if (f.Name == className) { EmitConstructor(f, className); return; }
            if (f.Name == "~" + className) { EmitDestructor(f, className); return; }
            EmitMethod(f, instanceMember: true);
        }

        private void EmitConstructor(FunctionDecl f, string className)
        {
            Line($"public {className}({Parameters(f.Parameters)})");
            BeginLocalScope(f.Parameters);
            // MQL runs the member-initializer list (`: m_a(0), m_handle(INVALID_HANDLE)`) before the body. Emit each as
            // an assignment at the start of the body, so a member set there (e.g. a handle seeded to INVALID_HANDLE
            // that Init() then tests) holds its value and is not left at C#'s default.
            OpenBrace();
            foreach (var (name, value) in f.MemberInits)
                if (value != null) Line($"{Id(name)} = {Expr(value)};");
            if (f.Body != null) foreach (var s in f.Body.Statements) EmitStatement(s);
            CloseBrace();
        }

        // MQL runs a destructor at object destruction; C# has no deterministic equivalent. Emit it as a plain method
        // that is not called automatically (example EAs' destructors release indicator handles, which the run tears
        // down anyway). A deterministic teardown can be added when the corpus needs it.
        private void EmitDestructor(FunctionDecl f, string className)
        {
            Line($"public void _MqlDtor()");
            BeginLocalScope(f.Parameters);
            EmitBlock(f.Body);
        }

        private void EmitFieldDeclaration(VariableDecl v, bool asStatic = false)
        {
            bool isConst = (v.Storage & VarStorage.Const) != 0;
            bool wantStatic = asStatic || (v.Storage & VarStorage.Static) != 0;
            string prefix = "public ";   // every field must be reachable through `using static G`; `public const` is valid
            string modifiers = (!isConst && wantStatic) ? "static " : "";
            foreach (var d in v.Declarators)
            {
                string type = TypeName(v.Type, d.ArrayDimensions.Count);
                // A scalar global whose initialiser calls a function runs at init time, not in static class G.
                bool defer = asStatic && !isConst && d.Initializer != null
                    && d.ArrayDimensions.Count == 0 && ContainsCall(d.Initializer);
                var line = new StringBuilder();
                line.Append(prefix).Append(modifiers);
                if (isConst) line.Append("const ");
                line.Append(type).Append(' ').Append(Id(d.Name));
                if (d.Initializer != null && !defer) line.Append(" = ").Append(CoerceValue(v.Type, d.Initializer, d.ArrayDimensions.Count > 0));
                else if (d.BraceInitializer != null) line.Append(" = ").Append(BraceInit(v.Type, d));
                else if (d.ArrayDimensions.Count > 0) line.Append(" = ").Append(NewArray(v.Type, d));
                else if (!isConst && d.ArrayDimensions.Count == 0 && _classTypes.Contains(v.Type.Name))
                    line.Append(" = new ").Append(MapType(v.Type.Name)).Append("()");
                line.Append(';');
                Line(line.ToString());
                if (defer)
                    _deferredGlobalInits.Add("G." + Id(d.Name) + " = " + CoerceValue(v.Type, d.Initializer, false) + ";");
            }
        }

        private void EmitMethod(FunctionDecl f, bool instanceMember)
        {
            if (f.Body == null) return;   // a prototype produces nothing; the definition emits the body
            var sb = new StringBuilder();
            // Handlers and user functions are instance methods; they may call built-ins and read predefined vars.
            sb.Append("public ");
            if (f.IsStatic) sb.Append("static ");
            if (f.IsVirtual) sb.Append("virtual ");
            sb.Append(TypeName(f.ReturnType, 0)).Append(' ').Append(Id(f.Name)).Append('(');
            sb.Append(Parameters(f.Parameters)).Append(')');
            Line(sb.ToString());
            var prevReturn = _currentReturnType;
            _currentReturnType = f.ReturnType;
            BeginLocalScope(f.Parameters);
            EmitBlock(f.Body);
            _currentReturnType = prevReturn;
        }

        private string Parameters(List<Parameter> parameters)
        {
            var parts = new List<string>();
            foreach (var p in parameters)
            {
                var sb = new StringBuilder();
                if (EmitsRef(p)) sb.Append("ref ");
                int rank = p.ArrayDimensions?.Count ?? 0;
                sb.Append(TypeName(p.Type, rank)).Append(' ').Append(Id(p.Name));
                if (p.DefaultValue != null && !EmitsRef(p)) sb.Append(" = ").Append(Expr(p.DefaultValue));
                parts.Add(sb.ToString());
            }
            return string.Join(", ", parts);
        }

        // ---- Statements ------------------------------------------------------------------------------------------

        private void EmitBlock(BlockStmt block)
        {
            OpenBrace();
            foreach (var s in block.Statements) EmitStatement(s);
            CloseBrace();
        }

        private void EmitStatement(Statement stmt)
        {
            switch (stmt)
            {
                case BlockStmt b: EmitBlock(b); break;
                case VarDeclStmt v: EmitLocalDeclaration(v.Declaration); break;
                case ExpressionStmt e: Line(StatementExpr(e.Expression) + ";"); break;
                case EmptyStmt: Line(";"); break;
                case BreakStmt: Line("break;"); break;
                case ContinueStmt: Line("continue;"); break;
                case ReturnStmt r: Line(r.Value != null ? "return " + ReturnValue(r.Value) + ";" : "return;"); break;
                case DeleteStmt d: Line("/* delete */ " + Expr(d.Operand) + " = default;"); break;
                case IfStmt i: EmitIf(i); break;
                case ForStmt f: EmitFor(f); break;
                case WhileStmt w: Line("while (" + Cond(w.Condition) + ")"); EmitStatementBody(w.Body); break;
                case DoWhileStmt dw: EmitDoWhile(dw); break;
                case SwitchStmt sw: EmitSwitch(sw); break;
                default: Error(stmt, "unsupported statement " + stmt.GetType().Name); break;
            }
        }

        private void EmitIf(IfStmt i)
        {
            Line("if (" + Cond(i.Condition) + ")");
            EmitStatementBody(i.Then);
            if (i.Else != null)
            {
                Line("else");
                EmitStatementBody(i.Else);
            }
        }

        private void EmitFor(ForStmt f)
        {
            string init = f.Init switch
            {
                null => "",
                ExpressionStmt es => StatementExpr(es.Expression),
                VarDeclStmt vd => InlineDeclaration(vd.Declaration),
                _ => "",
            };
            string cond = f.Condition != null ? Cond(f.Condition) : "";
            string step = f.Step != null ? StatementExpr(f.Step) : "";
            Line($"for ({init}; {cond}; {step})");
            EmitStatementBody(f.Body);
        }

        private void EmitDoWhile(DoWhileStmt dw)
        {
            Line("do");
            EmitStatementBody(dw.Body);
            Line("while (" + Cond(dw.Condition) + ");");
        }

        private void EmitSwitch(SwitchStmt sw)
        {
            Line("switch (" + Expr(sw.Subject) + ")");
            OpenBrace();
            for (int i = 0; i < sw.Cases.Count; i++)
            {
                var c = sw.Cases[i];
                Line(c.Label != null ? "case " + Expr(c.Label) + ":" : "default:");
                _indent++;
                foreach (var s in c.Statements) EmitStatement(s);
                // MQL (C semantics) lets a case fall through; C# forbids it on a non-empty section. A section with
                // statements that does not already break/return/continue must either flow into the next label (emit a
                // goto, since C# only allows implicit fall-through from an EMPTY label) or, if it is the last one,
                // break out of the switch (CS8070).
                if (c.Statements.Count > 0 && !EndsControlFlow(c.Statements[c.Statements.Count - 1]))
                {
                    if (i + 1 < sw.Cases.Count)
                    {
                        var next = sw.Cases[i + 1];
                        Line(next.Label != null ? "goto case " + Expr(next.Label) + ";" : "goto default;");
                    }
                    else Line("break;");
                }
                _indent--;
            }
            CloseBrace();
        }

        // Emits a return value. MQL's NULL is `#define NULL 0`, so a bare NULL returned from a numeric or string
        // function is that type's zero, not a C# null reference (which C# rejects for a value type, CS0037).
        private string ReturnValue(Expression value)
        {
            if (value is LiteralExpr { Kind: LiteralKind.Null } && _currentReturnType != null)
            {
                string t = _currentReturnType.Name;
                if (t == "bool") return "false";
                if (t == "string") return "\"\"";
                if (NumericTypeNames.Contains(t)) return "0";
            }
            // Coerce to the function's return type the way an assignment/declaration does, so `return doubleExpr;` from
            // an int function gets the truncating cast MQL applies implicitly (CS0266), and a bool/int return mismatch
            // is reconciled (CS0029). A null, void or object/struct return type leaves the expression unchanged.
            return CoerceValue(_currentReturnType, value);
        }

        // True when a statement definitely ends the current control-flow path (so no fall-through code is needed).
        private static bool EndsControlFlow(Statement s) => s switch
        {
            BreakStmt or ContinueStmt or ReturnStmt => true,
            BlockStmt b => b.Statements.Count > 0 && EndsControlFlow(b.Statements[b.Statements.Count - 1]),
            _ => false,
        };

        // Emits a statement as a braced body unless it already is a block (so `if(x) y();` becomes `{ y(); }`).
        private void EmitStatementBody(Statement s)
        {
            if (s is BlockStmt b) EmitBlock(b);
            else { OpenBrace(); EmitStatement(s); CloseBrace(); }
        }

        private void EmitLocalDeclaration(VariableDecl v)
        {
            RecordLocals(v);
            foreach (var d in v.Declarators)
            {
                string type = TypeName(v.Type, d.ArrayDimensions.Count);
                var line = new StringBuilder();
                if ((v.Storage & VarStorage.Static) != 0) line.Append("/* static */ ");
                line.Append(type).Append(' ').Append(Id(d.Name));
                if (d.Initializer != null) line.Append(" = ").Append(CoerceValue(v.Type, d.Initializer, d.ArrayDimensions.Count > 0));
                else if (d.BraceInitializer != null) line.Append(" = ").Append(BraceInit(v.Type, d));
                else if (d.ArrayDimensions.Count > 0) line.Append(" = ").Append(NewArray(v.Type, d));
                else if (d.ArrayDimensions.Count == 0 && _classTypes.Contains(v.Type.Name))
                    line.Append(" = new ").Append(MapType(v.Type.Name)).Append("()");
                else if (d.ArrayDimensions.Count == 0)
                    // MQL zero-initialises a local; C# does not, so a plain `MqlDateTime t;` fails definite-assignment
                    // when passed by ref. Default-initialise to match MQL and satisfy C#.
                    line.Append(" = default");
                line.Append(';');
                Line(line.ToString());
            }
        }

        // A single-declarator inline declaration for a for-init (`int i = 0`).
        private string InlineDeclaration(VariableDecl v)
        {
            if (v.Declarators.Count != 1) { Error(v, "a for-init needs exactly one declarator"); return ""; }
            RecordLocals(v);
            var d = v.Declarators[0];
            string type = TypeName(v.Type, d.ArrayDimensions.Count);
            string s = type + " " + d.Name;
            // Coerce the initializer to the declared type the same way a block-level local declaration does, so a
            // for-init like `for(int i = MathMax(a,b); ...)` (MathMax returns double) gets the truncating cast (CS0266).
            if (d.Initializer != null) s += " = " + CoerceValue(v.Type, d.Initializer, d.ArrayDimensions.Count > 0);
            return s;
        }

        private string BraceInit(TypeRef type, Declarator d)
        {
            // A scalar struct brace-init (MqlTradeRequest req = {0};) just zero-initialises the struct in MQL; C# has
            // no positional struct literal, so default-initialise it (a brace-init carrying real field values is rare
            // and would need the field names - a later refinement; default keeps it compiling and zeroed).
            if (d.ArrayDimensions.Count == 0) return "default";
            var parts = new List<string>();
            foreach (var e in d.BraceInitializer!) parts.Add(Expr(e));
            return "new " + TypeName(type, d.ArrayDimensions.Count) + " { " + string.Join(", ", parts) + " }";
        }

        private string NewArray(TypeRef type, Declarator d)
        {
            // A dynamic MQL array starts empty; sizes, when given, are emitted. Multi-dim handled minimally.
            var sizes = new List<string>();
            foreach (var dim in d.ArrayDimensions) sizes.Add(dim != null ? Expr(dim) : "0");
            return "new " + TypeName(type, 0) + "[" + string.Join(", ", sizes) + "]";
        }

        // ---- Expressions -----------------------------------------------------------------------------------------

        // An expression used as a statement (or a for-init/step): the outer parentheses that Expr() adds for
        // precedence would make C# reject `(i++);` or `(x += 1);`, so strip them at this top level.
        private string StatementExpr(Expression e)
        {
            switch (e)
            {
                case AssignExpr a:
                    return EmitAssignExpr(a);
                case UnaryExpr u when u.Op == TokenKind.Increment || u.Op == TokenKind.Decrement:
                    return u.IsPostfix ? Expr(u.Operand) + OpText(u.Op) : OpText(u.Op) + Expr(u.Operand);
                case BinaryExpr b when b.Op == TokenKind.Comma:
                    return StatementExpr(b.Left) + ", " + StatementExpr(b.Right);
                default:
                    return Expr(e);
            }
        }

        private string Expr(Expression e)
        {
            switch (e)
            {
                case LiteralExpr lit: return Literal(lit);
                // MQL4 predefined variables that are MQL5 functions of the same name -> their property form.
                case NameExpr n when n.Name == "Bars": return "BarsCount";
                case NameExpr n when n.Name == "Point": return "_Point";
                case NameExpr n when n.Name == "Digits": return "_Digits";
                case NameExpr n: return Id(n.Name);
                case ThisExpr: return "this";
                case UnaryExpr u: return Unary(u);
                case BinaryExpr b when b.Op == TokenKind.AndAnd || b.Op == TokenKind.OrOr:
                    return "(" + Cond(b.Left) + " " + OpText(b.Op) + " " + Cond(b.Right) + ")";
                case BinaryExpr b when IsComparison(b.Op):
                {
                    // MQL mixes bool with int (false==0, true==1). When a bool-valued operand is compared with an
                    // integer literal or the MQL TRUE/FALSE constant (both int: `boolFunc() == TRUE`), C# rejects
                    // bool==int, so wrap the bool side as int with I(...). (A broader bool-vs-non-bool rule was tried
                    // and regressed: IsBoolExpr does not match C#'s own inference closely enough, so it mis-wraps.)
                    string l = Expr(b.Left), r = Expr(b.Right);
                    if (IsBoolExpr(b.Left) && IsIntBoolOperand(b.Right)) l = "MqlConv.I(" + l + ")";
                    else if (IsBoolExpr(b.Right) && IsIntBoolOperand(b.Left)) r = "MqlConv.I(" + r + ")";
                    return "(" + l + " " + OpText(b.Op) + " " + r + ")";
                }
                case BinaryExpr b: return "(" + Expr(b.Left) + " " + OpText(b.Op) + " " + Expr(b.Right) + ")";
                case AssignExpr a: return "(" + EmitAssignExpr(a) + ")";
                case TernaryExpr t: return "(" + Cond(t.Condition) + " ? " + Expr(t.Then) + " : " + Expr(t.Else) + ")";
                case CallExpr c: return EmitCall(c);
                case IndexExpr ix: return Expr(ix.Target) + "[" + Expr(ix.Index) + "]";
                case MemberExpr m: return Expr(m.Target) + "." + Id(m.Name);
                case ScopeExpr sc: return sc.Qualifier != null ? sc.Qualifier + "." + sc.Name : sc.Name;
                case CastExpr cast:
                    // MQL's (string)number / (string)bool has no C# equivalent; route it through the runtime formatter.
                    if (cast.Type.Name == "string") return "MqlStr(" + Expr(cast.Operand) + ")";
                    if (cast.Type.Name == "bool") return "MqlConv.B(" + Expr(cast.Operand) + ")";
                    if (IsBoolExpr(cast.Operand) && NumericTypeNames.Contains(cast.Type.Name)) return "MqlConv.I(" + Expr(cast.Operand) + ")";
                    return "(" + TypeName(cast.Type, 0) + ")(" + Expr(cast.Operand) + ")";
                case NewExpr nw: return "new " + TypeName(nw.Type, 0) + "(" + Args(nw.Arguments) + ")";
                case SizeofExpr sz: return "sizeof(" + (sz.Type != null ? TypeName(sz.Type, 0) : "int") + ")";
                default: Error(e, "unsupported expression " + e.GetType().Name); return "default";
            }
        }

        private string Unary(UnaryExpr u)
        {
            // Logical not takes a truthy operand (MQL: !expr is true when expr is zero).
            if (u.Op == TokenKind.Not) return "(!" + Cond(u.Operand) + ")";
            string operand = Expr(u.Operand);
            string op = OpText(u.Op);
            return u.IsPostfix ? "(" + operand + op + ")" : "(" + op + operand + ")";
        }

        // A value used as a truth test (if/while/for/do condition, &&/|| operand, ! operand, ?: condition). The
        // runtime's B overloads turn a non-zero int/long/double or a non-null object into true, as MQL does.
        private string Cond(Expression e) => "MqlConv.B(" + Expr(e) + ")";

        private string Args(List<Expression> args)
        {
            var parts = new List<string>();
            foreach (var a in args) parts.Add(Expr(a));
            return string.Join(", ", parts);
        }

        private string Literal(LiteralExpr lit)
        {
            switch (lit.Kind)
            {
                case LiteralKind.Int: return IntLiteral(lit.Text);
                case LiteralKind.Float: return FloatLiteral(lit.Text);
                case LiteralKind.String: return "\"" + EscapeString(lit.Text) + "\"";
                case LiteralKind.Char: return CharLiteral(lit.Text);
                case LiteralKind.Bool: return lit.Text;   // "true"/"false"
                case LiteralKind.Null: return "null";
                case LiteralKind.Color: return ColorLiteral(lit.Text);
                case LiteralKind.DateTime: return DateTimeLiteral(lit.Text);
                default: return lit.Text;
            }
        }

        // MQL int is 32-bit; a literal that overflows int is a uint there (bit pattern preserved in +/* arithmetic, as
        // in an FNV hash 2166136261). C# rejects it in an int context (CS0221), so wrap it to its int bit pattern;
        // a literal too big even for uint is emitted as a C# long.
        private static string IntLiteral(string text)
        {
            string t = text.Trim();
            bool hex = t.StartsWith("0x", StringComparison.OrdinalIgnoreCase);
            var style = hex ? System.Globalization.NumberStyles.HexNumber : System.Globalization.NumberStyles.Integer;
            string digits = hex ? t.Substring(2) : t;
            if (int.TryParse(digits, style, CultureInfo.InvariantCulture, out _)) return t;
            if (uint.TryParse(digits, style, CultureInfo.InvariantCulture, out _)) return "unchecked((int)" + t + "u)";
            if (long.TryParse(digits, style, CultureInfo.InvariantCulture, out _)) return t + "L";
            if (ulong.TryParse(digits, style, CultureInfo.InvariantCulture, out _)) return "unchecked((long)" + t + "UL)";
            return t;
        }

        private static string FloatLiteral(string text)
        {
            // Strip a trailing f/F (MQL float suffix) and make C# read it as a double. MQL allows C-style "2." and
            // ".5"; in C# "2." is "2" followed by member access, so pad the missing fraction/integer digit with 0.
            string t = text.TrimEnd('f', 'F');
            if (!t.Contains('.') && !t.Contains('e') && !t.Contains('E')) t += ".0";
            // dot right before the exponent: "2.e5" -> "2.0e5"
            int de = t.IndexOf(".e", StringComparison.Ordinal);
            if (de < 0) de = t.IndexOf(".E", StringComparison.Ordinal);
            if (de >= 0) t = t.Substring(0, de + 1) + "0" + t.Substring(de + 1);
            if (t.EndsWith(".")) t += "0";            // trailing dot: "2." -> "2.0"
            if (t.StartsWith(".")) t = "0" + t;       // leading dot:  ".5" -> "0.5"
            if (t.StartsWith("-.")) t = "-0" + t.Substring(1);
            return t;
        }

        private string CharLiteral(string decoded)
        {
            // MQL char literal is a 16-bit value; the lexer stored its decoded text. Emit its numeric code.
            if (decoded.Length == 0) return "0";
            return ((int)decoded[0]).ToString(CultureInfo.InvariantCulture);
        }

        private string ColorLiteral(string text)
        {
            // C'r,g,b' -> MetaTrader packs as r | g<<8 | b<<16. Named colors are not handled yet.
            var parts = text.Split(',');
            if (parts.Length == 3
                && int.TryParse(parts[0].Trim(), out int r)
                && int.TryParse(parts[1].Trim(), out int g)
                && int.TryParse(parts[2].Trim(), out int b))
                return (r | (g << 8) | (b << 16)).ToString(CultureInfo.InvariantCulture);
            return "0";
        }

        private string DateTimeLiteral(string text)
        {
            // D'2024.01.02 12:30:00' -> seconds since 1970 (UTC). A lone date or time is accepted.
            if (DateTime.TryParse(text.Replace('.', '-'), CultureInfo.InvariantCulture,
                    DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out var dt))
                return ((long)(dt - DateTime.UnixEpoch).TotalSeconds).ToString(CultureInfo.InvariantCulture);
            return "0";
        }

        private static string EscapeString(string s)
        {
            var sb = new StringBuilder();
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default: sb.Append(c); break;
                }
            }
            return sb.ToString();
        }

        private static string OpText(TokenKind op) => op switch
        {
            TokenKind.Plus => "+", TokenKind.Minus => "-", TokenKind.Star => "*", TokenKind.Slash => "/",
            TokenKind.Percent => "%", TokenKind.Increment => "++", TokenKind.Decrement => "--",
            TokenKind.Equal => "==", TokenKind.NotEqual => "!=", TokenKind.Less => "<", TokenKind.LessEqual => "<=",
            TokenKind.Greater => ">", TokenKind.GreaterEqual => ">=",
            TokenKind.AndAnd => "&&", TokenKind.OrOr => "||", TokenKind.Not => "!",
            TokenKind.Amp => "&", TokenKind.Pipe => "|", TokenKind.Caret => "^", TokenKind.Tilde => "~",
            TokenKind.Shl => "<<", TokenKind.Shr => ">>",
            TokenKind.Assign => "=", TokenKind.PlusAssign => "+=", TokenKind.MinusAssign => "-=",
            TokenKind.StarAssign => "*=", TokenKind.SlashAssign => "/=", TokenKind.PercentAssign => "%=",
            TokenKind.AmpAssign => "&=", TokenKind.PipeAssign => "|=", TokenKind.CaretAssign => "^=",
            TokenKind.ShlAssign => "<<=", TokenKind.ShrAssign => ">>=",
            _ => "?",
        };

        // ---- Types -----------------------------------------------------------------------------------------------

        private string TypeName(TypeRef type, int arrayRank)
        {
            string baseName = MapType(type.Name);
            if (arrayRank <= 0) return baseName;
            return baseName + "[" + new string(',', arrayRank - 1) + "]";
        }

        // MQL mixes all integer and enum types freely (an enum is an int; char..ulong convert implicitly both ways),
        // which a C# enum and C#'s stricter integer rules forbid. So every MQL enum (built-in or user) maps to int,
        // and the integer family collapses to two widths: the int-sized types to int, the 8-byte ones to long. This
        // keeps MQL's free mixing working in C#. (A narrowing like `int x = longExpr` that MQL allows still needs a
        // cast; that is added where the corpus hits it.)
        private string MapType(string mql)
        {
            if (mql.StartsWith("ENUM_", StringComparison.Ordinal)) return "int";   // a built-in runtime enum
            if (_enumTypes.Contains(mql)) return "int";                            // a user enum
            switch (mql)
            {
                case "void": return "void";
                case "bool": return "bool";
                case "char": case "uchar": case "short": case "ushort":
                case "int": case "uint": case "color": return "int";
                case "long": case "ulong": case "datetime": return "long";
                case "float": case "double": return "double";
                case "string": return "string";
                default: return mql;   // a user struct/class or a runtime type, by its own name
            }
        }

        // ---- Output plumbing -------------------------------------------------------------------------------------

        private static string SafeClassName(string fileName)
        {
            string name = System.IO.Path.GetFileNameWithoutExtension(fileName);
            var sb = new StringBuilder("Expert_");
            foreach (char c in name) sb.Append(char.IsLetterOrDigit(c) ? c : '_');
            return sb.ToString();
        }

        // C# reserved words. An MQL identifier that is one (base, event, lock, object, params, ref, ...) is legal in
        // MQL but not in C#; emit it with the @ prefix so it stays a plain name, consistently at declaration and use.
        private static readonly HashSet<string> CsKeywords = new HashSet<string>(StringComparer.Ordinal)
        {
            "abstract","as","base","bool","break","byte","case","catch","char","checked","class","const","continue",
            "decimal","default","delegate","do","double","else","enum","event","explicit","extern","false","finally",
            "fixed","float","for","foreach","goto","if","implicit","in","int","interface","internal","is","lock","long",
            "namespace","new","null","object","operator","out","override","params","private","protected","public",
            "readonly","ref","return","sbyte","sealed","short","sizeof","stackalloc","static","string","struct","switch",
            "this","throw","true","try","typeof","uint","ulong","unchecked","unsafe","ushort","using","virtual","void",
            "volatile","while",
        };

        private static string Id(string name) => CsKeywords.Contains(name) ? "@" + name : name;

        private void Line(string text)
        {
            if (text.Length == 0) { _sb.Append('\n'); return; }
            _sb.Append(' ', _indent * 4).Append(text).Append('\n');
        }

        private void OpenBrace() { Line("{"); _indent++; }
        private void CloseBrace() { _indent--; Line("}"); }
    }
}
