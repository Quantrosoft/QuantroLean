/*
MIT License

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
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Microsoft.CodeAnalysis.CSharp;
using QuantroLean.Pine.Binding;
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Runtime;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.CodeGen
{
    /// <summary>The C# text of one script and what the generator could not translate.</summary>
    public sealed class EmitResult
    {
        public required string Source { get; init; }
        public required string TypeName { get; init; }
        public required IReadOnlyList<PineDiagnostic> Diagnostics { get; init; }
        public bool Success => Diagnostics.Count == 0;
    }

    /// <summary>
    /// Translates a bound script into one C# class derived from <see cref="PineScript"/> (design: src/Pine/README.md,
    /// "Code generation and Roslyn"). Values: int and float are <c>double</c> (na = NaN), bool is <c>bool</c>, string
    /// <c>string</c> (na = null), color <see cref="PineColor"/>, objects references (na = null). Global variables are
    /// fields; a variable whose history is read is a <see cref="Series{T}"/>; `var` is a guarded initializer; every
    /// stateful built-in call site owns a <see cref="CallState"/>; a user function instance is a method whose call
    /// sites each own a state object when the instance keeps state. Built-ins are the static methods of
    /// <see cref="P"/> found by reflection: a built-in without one is reported as unsupported, never approximated.
    /// </summary>
    public sealed class CSharpEmitter
    {
        public const string Namespace = "QuantroLean.Pine.Generated";
        public const string ClassName = "PineScriptImpl";

        private readonly BoundScript _script;
        private readonly string _file;
        private readonly List<PineDiagnostic> _diagnostics = new List<PineDiagnostic>();
        private readonly HashSet<(SyntaxNode, string)> _historic = new HashSet<(SyntaxNode, string)>();
        private readonly Dictionary<(SyntaxNode, string), VarInfo> _globals = new Dictionary<(SyntaxNode, string), VarInfo>();
        private readonly Dictionary<FunctionInstance, InstanceInfo> _instances = new Dictionary<FunctionInstance, InstanceInfo>(ReferenceEqualityComparer.Instance);
        private readonly Dictionary<CallExpression, PineInput> _inputs = new Dictionary<CallExpression, PineInput>(ReferenceEqualityComparer.Instance);
        private readonly Dictionary<string, string> _colorFields = new Dictionary<string, string>(StringComparer.Ordinal);
        private readonly Dictionary<string, string> _builtinHistory = new Dictionary<string, string>(StringComparer.Ordinal);
        private readonly List<string> _scriptFields = new List<string>();
        private readonly HashSet<string> _scriptFieldNames = new HashSet<string>(StringComparer.Ordinal);
        private readonly List<string> _endBar = new List<string>();
        /// <summary>The evaluations of request call sites evaluated apart in the global statement being emitted.</summary>
        private readonly List<string> _evaluators = new List<string>();
        private readonly StringBuilder _requestMethods = new StringBuilder();
        private int _temp;

        private static readonly Dictionary<string, MethodInfo[]> s_methods = typeof(P)
            .GetMethods(BindingFlags.Public | BindingFlags.Static)
            .GroupBy(m => m.Name)
            .ToDictionary(g => g.Key, g => g.ToArray(), StringComparer.Ordinal);

        private static readonly HashSet<string> s_constants = new HashSet<string>(
            typeof(K).GetFields(BindingFlags.Public | BindingFlags.Static).Select(f => f.Name), StringComparer.Ordinal);

        private static readonly HashSet<string> s_contextMembers = new HashSet<string>(
            typeof(PineContext).GetProperties(BindingFlags.Public | BindingFlags.Instance).Select(p => p.Name)
                .Concat(typeof(PineContext).GetMethods(BindingFlags.Public | BindingFlags.Instance).Select(m => m.Name)),
            StringComparer.Ordinal);

        private CSharpEmitter(BoundScript script)
        {
            _script = script;
            _file = Path.GetFileName(script.Syntax.FileName).Replace("\"", "'");
            _naBools = script.Version <= 5 && TellsNaBools(script);
            foreach (var input in script.Inputs)
                _inputs[input.Call] = input;
        }

        /// <summary>Up to v5 a bool can be na (<see cref="PineBool"/>). Conditions, `and`, `or` and `not` take na for false,
        /// so a script sees the difference only where it compares a bool, tests or replaces na, or turns a bool into a text
        /// or a number. Only such a script is written with PineBool; the others keep the bool of C#, which is the same
        /// calculation and the shorter code.</summary>
        private readonly bool _naBools;

        /// <summary>The body being written follows v6, where no bool is na: library code of that version in a script up to
        /// v5.</summary>
        private bool _knownBools;

        private static readonly HashSet<string> s_boolReaders = new HashSet<string>(StringComparer.Ordinal)
        {
            "na", "nz", "fixnan", "int", "float", "str.tostring", "str.format", "log.info", "log.warning", "log.error",
            "array.includes", "array.indexof", "array.lastindexof", "array.join", "plot", "v4.tostring",
        };

        private static bool TellsNaBools(BoundScript script)
        {
            foreach (var table in script.Instances.Select(i => i.Table).Prepend(script.Global))
            {
                bool HoldsBool(Expression e) => table[e]?.Type is { } t
                    && (t.Kind == TypeKind.Bool || t.Kind is TypeKind.Array or TypeKind.Matrix && t.Arguments[0].Kind == TypeKind.Bool);
                foreach (var (expression, info) in table.All)
                    switch (expression)
                    {
                        case BinaryExpression { Operator: BinaryOperator.Equal or BinaryOperator.NotEqual } b when HoldsBool(b.Left) || HoldsBool(b.Right):
                        case SwitchExpression { Subject: { } subject } when HoldsBool(subject):
                        case CallExpression call when info.Target is CatalogFunction f && s_boolReaders.Contains(f.Name)
                                                      && (call.Arguments.Any(a => HoldsBool(a.Value))
                                                          || call.Callee is MemberAccessExpression m && HoldsBool(m.Target)):
                            return true;
                    }
            }
            return false;
        }

        /// <summary>Translates a script the binder accepted (no errors, nothing unsupported).</summary>
        public static EmitResult Emit(BoundScript script)
        {
            var emitter = new CSharpEmitter(script);
            string source = emitter.EmitScript();
            return new EmitResult { Source = source, TypeName = Namespace + "." + ClassName, Diagnostics = emitter._diagnostics };
        }

        // --- the script class ------------------------------------------------------------------------------------

        private string EmitScript()
        {
            FindHistoricVariables();

            var declare = new Writer(3);
            var onBar = new Writer(3);
            var global = new Body { Table = _script.Global, W = onBar, Owner = "" };
            // The global variables are fields; a function reads those declared before it, so they exist first.
            foreach (var declaration in _script.Syntax.Statements.OfType<VariableDeclaration>())
                foreach (var symbol in _script.Global.Declared(declaration).Where(s => s.IsGlobal))
                    DeclareVar(symbol, global);

            var functions = new StringBuilder();
            var stateClasses = new StringBuilder();
            int index = 0;
            foreach (var instance in _script.Instances.OrderBy(i => i.Function.Order).ThenBy(i => i.Function.Instances.IndexOf(i)))
            {
                var info = new InstanceInfo { Method = "F" + (++index) + "_" + instance.Function.Name, StateClass = "S" + index + "_" + instance.Function.Name };
                _instances[instance] = info;
                EmitInstance(instance, info, functions, stateClasses);
            }
            _knownBools = false;

            // With request.security() or request.security_lower_tf() calls, a requested context runs only the global
            // statements of its slice (PineContext.Runs), and evaluates the expressions of its call sites that are
            // evaluated apart before their statements.
            bool planned = _script.Requests is { Sites.Count: > 0 };
            var statements = _script.Syntax.Statements;
            for (int k = 0; k < statements.Count; k++)
            {
                var statement = statements[k];
                if (IsDeclarationStatement(statement))
                {
                    global.W = declare;
                    foreach (var constant in DeclarationConstants(statement))
                        EmitStatement(constant, global, null);
                    EmitStatement(statement, global, null);
                    global.W = onBar;
                    continue;
                }
                if (!planned || statement is not (VariableDeclaration or Reassignment or CompoundAssignment or ExpressionStatement))
                {
                    EmitStatement(statement, global, null);
                    continue;
                }
                var body = new Writer(onBar.Indent + 1);
                global.W = body;
                _evaluators.Clear();
                EmitStatement(statement, global, null);
                global.W = onBar;
                foreach (var evaluator in _evaluators)
                    onBar.Line(evaluator);
                onBar.Open($"if (C.Runs({k}))");
                onBar.Raw(body.Text);
                onBar.Close();
            }
            foreach (var field in global.Fields)
                _scriptFields.Add(field);

            var sb = new StringBuilder();
            sb.AppendLine("// <auto-generated> by QuantroLean.Pine.CodeGen from " + _file + " </auto-generated>");
            sb.AppendLine("#nullable disable");
            sb.AppendLine("#pragma warning disable");
            sb.AppendLine("using System;");
            sb.AppendLine("using System.Collections.Generic;");
            sb.AppendLine("using QuantroLean.Pine.Runtime;");
            sb.AppendLine();
            sb.AppendLine("namespace " + Namespace);
            sb.AppendLine("{");
            sb.AppendLine("    public sealed class " + ClassName + " : PineScript");
            sb.AppendLine("    {");
            EmitUserTypes(sb);
            foreach (var color in _colorFields)
                sb.AppendLine($"        private static readonly PineColor {color.Value} = PineColor.FromHex({Str(color.Key)});");
            foreach (var field in _scriptFields)
                sb.AppendLine("        " + field);
            if (planned)
                EmitRequestPlan(sb, _script.Requests!);
            sb.Append(stateClasses);
            sb.AppendLine();
            sb.AppendLine("        public override void Declare()");
            sb.AppendLine("        {");
            sb.Append(declare.Text);
            sb.AppendLine("#line default");
            sb.AppendLine("        }");
            sb.AppendLine();
            sb.AppendLine("        public override void OnBar()");
            sb.AppendLine("        {");
            sb.Append(onBar.Text);
            sb.AppendLine("#line default");
            sb.AppendLine("        }");
            sb.AppendLine();
            sb.AppendLine("        public override void EndBar()");
            sb.AppendLine("        {");
            foreach (var line in _endBar)
                sb.AppendLine("            " + line);
            sb.AppendLine("        }");
            if (_shares && global.Keeps.Count > 0)
                EmitKeep(sb, "        ", "public override void", global.Keeps);
            sb.Append(functions);
            sb.Append(_requestMethods);
            sb.AppendLine("    }");
            sb.AppendLine("}");
            return sb.ToString();
        }

        /// <summary>The compiler's plan of the requested contexts as a static field of the script class.</summary>
        private static void EmitRequestPlan(StringBuilder sb, RequestFlow.Result plan)
        {
            static string Ints(IEnumerable<int> values) => "new int[] { " + string.Join(", ", values) + " }";
            static string Jagged(IEnumerable<int[]> rows) => "new int[][] { " + string.Join(", ", rows.Select(Ints)) + " }";
            string refusals = "new string[] { " + string.Join(", ", plan.SiteRefusal.Select(r => r is null ? "null" : Str(r))) + " }";
            sb.AppendLine($"        private static readonly RequestPlan s_requestPlan = new RequestPlan({plan.StatementCount}, "
                + $"{Jagged(plan.GroupStatements)}, {Jagged(plan.GroupSites)}, {Jagged(plan.GroupFeeding)}, "
                + $"{Ints(plan.SiteGroup)}, {Ints(plan.SiteLimit)}, {refusals}, "
                + $"{Ints(plan.SiteReach)}, {Ints(plan.SiteCounted.Select(c => c ? 1 : 0))}, {Ints(plan.SiteOwn.Select(o => o ? 1 : 0))}, {(plan.AsTheyRun ? "true" : "false")});");
            sb.AppendLine("        public override RequestPlan Requests => s_requestPlan;");
        }

        /// <summary>The declaration statement (`indicator()`, `strategy()`, `study()`, `library()`): it runs once,
        /// before the first bar.</summary>
        private bool IsDeclarationStatement(Statement statement) =>
            statement is ExpressionStatement { Expression: CallExpression call }
            && _script.Global[call]?.Target is CatalogFunction f
            && f.Name is "indicator" or "strategy" or "study" or "library";

        /// <summary>
        /// The global declarations the declaration statement reads, directly or through other globals, in their order:
        /// it runs before the first bar (Declare), so their constant values are assigned there first. TradingView takes
        /// only constants there (the arguments are const); a global that is not a declaration of a constant is refused.
        /// A `var` or `varip` one counts when its value is const and nothing assigns it a value that is not (the
        /// binder's qualifier stays const then): TradingView compiles the published v5 indicator "Pivot Parallel
        /// Channel by [livetrend]", which declares `var MAX_BARS_BACK = 5000` and passes it as `max_bars_back`. Declare
        /// assigns its value under a guard of its own, and the declaration on the first bar assigns the same constant.
        /// </summary>
        private List<VariableDeclaration> DeclarationConstants(Statement statement)
        {
            var found = new Dictionary<VariableDeclaration, int>();
            var seen = new HashSet<VariableSymbol>();
            void Scan(SyntaxNode node)
            {
                foreach (var child in Children(node))
                {
                    if (child is NameExpression name && _script.Global[name]?.Target is VariableSymbol { IsGlobal: true } s && seen.Add(s))
                    {
                        if (s.Declaration is VariableDeclaration d && _script.Syntax.Statements.Contains(d)
                            && !d.IsTuple && s.Qualifier == Qualifier.Const && _script.Global[d.Initializer]?.Qualifier == Qualifier.Const)
                        {
                            found[d] = s.DeclarationOrder;
                            Scan(d);
                        }
                        else
                            Unsupported(child, $"the declaration statement reads '{s.Name}', which is not a declared constant");
                    }
                    Scan(child);
                }
            }
            Scan(statement);
            return found.OrderBy(kv => kv.Value).Select(kv => kv.Key).ToList();
        }

        private void EmitUserTypes(StringBuilder sb)
        {
            foreach (var statement in _script.Syntax.Statements)
            {
                if (statement is TypeDefinition t && _script.Types.TryGetValue(t.Name, out var udt))
                {
                    string cls = UdtClass(udt);
                    bool owner = _shares && Collects(PineType.Of(udt));
                    sb.AppendLine($"        public sealed class {cls}{(owner ? " : IPineOwner" : "")}");
                    sb.AppendLine("        {");
                    // Field defaults are set by new() (Constructor), not here: a published script declares
                    // `float o = open`, a default that reads the bar new() runs on (the evaluation at new() is not
                    // measured yet).
                    foreach (var field in udt.Fields)
                    {
                        string cs = CsType(field.Type);
                        // A `varip` field keeps what an execution TradingView discards wrote (PineVaripAttribute).
                        sb.AppendLine($"            {(field.IsVarip ? "[PineVarip] " : "")}public {cs} @{field.Name} = {NaOf(cs)};");
                    }
                    sb.AppendLine($"            public {cls} __Copy() => ({cls})MemberwiseClone();");
                    if (owner)
                        EmitKeep(sb, "            ", "public void", udt.Fields.Where(f => Collects(f.Type)).Select(f => $"owners.Slot(ref @{f.Name});"));
                    if (udt.Fields.Any(f => f.Type.IsCollection))
                    {
                        sb.AppendLine($"            public {cls} __Copy(PineContext C)");
                        sb.AppendLine("            {");
                        foreach (var field in udt.Fields.Where(f => f.Type.IsCollection))
                            sb.AppendLine($"                C.Own(@{field.Name});");
                        sb.AppendLine("                return __Copy();");
                        sb.AppendLine("            }");
                    }
                    sb.AppendLine($"            public override string ToString() => \"{udt.Name}\";");
                    sb.AppendLine("        }");
                }
                else if (statement is EnumDefinition e && _script.Enums.TryGetValue(e.Name, out var enumType))
                {
                    string cls = EnumClass(enumType);
                    sb.AppendLine($"        public sealed class {cls}");
                    sb.AppendLine("        {");
                    sb.AppendLine("            public readonly string Name, Title;");
                    sb.AppendLine($"            private {cls}(string name, string title) {{ Name = name; Title = title; }}");
                    sb.AppendLine("            public override string ToString() => Title;");
                    foreach (var member in e.Members)
                    {
                        string title = member.Title is LiteralExpression { Kind: LiteralKind.String } l ? l.Text : member.Name;
                        sb.AppendLine($"            public static readonly {cls} @{member.Name} = new {cls}({Str(member.Name)}, {Str(title)});");
                    }
                    sb.AppendLine("        }");
                }
            }
        }

        // --- collections that live from bar to bar ------------------------------------------------------------------

        /// <summary>A variable or field may take an array, a matrix or a map that something else holds: the script gets the
        /// methods by which <c>PineOwners</c> gives each its own when a bar closes.</summary>
        private bool _shares;

        private readonly Dictionary<UserType, bool> _collects = new Dictionary<UserType, bool>();

        /// <summary>Whether a value of the type is a collection or an object that can reach one through its fields.</summary>
        private bool Collects(PineType type)
        {
            if (type.IsCollection)
                return true;
            if (type.Udt is not { } udt)
                return false;
            if (_collects.TryGetValue(udt, out bool known))
                return known;
            _collects[udt] = false;   // a type that refers to itself reaches no more through that than through the others
            bool collects = udt.Fields.Any(f => Collects(f.Type));
            // A type found on the way while this one was open may have got its answer too early.
            if (collects)
                foreach (var other in _collects.Where(o => !o.Value).Select(o => o.Key).ToList())
                    _collects.Remove(other);
            return _collects[udt] = collects;
        }

        private static void EmitKeep(StringBuilder sb, string indent, string head, IEnumerable<string> slots)
        {
            sb.AppendLine($"{indent}{head} Keep(PineOwners owners)");
            sb.AppendLine(indent + "{");
            foreach (var slot in slots)
                sb.AppendLine(indent + "    " + slot);
            sb.AppendLine(indent + "}");
        }

        /// <summary>The value a variable or field that lives from bar to bar takes: a collection is counted.</summary>
        private string Kept(string value, PineType type, Expression source, Body b)
        {
            if (!type.IsCollection)
                return value;
            _shares |= !IsNew(source, b);
            return $"C.Own({value})";
        }

        /// <summary>The value is na or a collection that a built-in makes for this call (array.concat() returns its first
        /// array).</summary>
        private static bool IsNew(Expression value, Body b) =>
            value is NameExpression { Name: "na" } && b.Table[value]?.Target is null
            || value is CallExpression && b.Table[value]?.Target is CatalogFunction f && f.Name != "array.concat"
                && !f.Name.StartsWith("request.", StringComparison.Ordinal);

        // --- function instances -----------------------------------------------------------------------------------

        private void EmitInstance(FunctionInstance instance, InstanceInfo info, StringBuilder functions, StringBuilder stateClasses)
        {
            var definition = instance.Function.Definition;
            _knownBools = VersionOf(definition) >= 6;
            var w = new Writer(3);
            var body = new Body { Table = instance.Table, W = w, Owner = "st.", Instance = instance };

            var parameters = new List<string>();
            for (int i = 0; i < definition.Parameters.Count; i++)
            {
                var p = definition.Parameters[i];
                var type = instance.Parameters[i].Type;
                string cs = CsType(type);
                string name = body.Local("p_" + p.Name);
                parameters.Add(cs + " " + name);
                var symbol = instance.Table.Declared(p).FirstOrDefault();
                var v = new VarInfo { Access = name, CsType = cs, Type = type };
                if (_historic.Contains((p, p.Name)))
                {
                    string series = body.Field($"Series<{cs}>", "h_" + p.Name, $"new Series<{cs}>(held: true)");
                    v.HistorySeries = "st." + series;
                    w.Line($"st.{series}.Set(C.Bar, {name});");
                }
                body.Vars[(p, p.Name)] = v;
            }

            var result = instance.Result.Type;
            string resultCs = result.Kind == TypeKind.Void ? "void" : CsType(result);
            Sink? sink = null;
            w.Line($"#line {definition.Line} \"{FileOf(definition)}\"");
            if (resultCs != "void")
            {
                w.Line($"{resultCs} __r = {NaOf(resultCs)};");
                sink = new Sink("__r", result);
            }
            EmitBlock(definition.Body, body, sink);
            if (resultCs != "void")
                w.Line("return __r;");

            if (body.Fields.Count > 0)
            {
                info.HasState = true;
                stateClasses.AppendLine($"        private sealed class {info.StateClass}");
                stateClasses.AppendLine("        {");
                foreach (var field in body.Fields)
                    stateClasses.AppendLine("            " + (field.StartsWith(VaripMark, StringComparison.Ordinal)
                        ? VaripMark + "public " + field.Substring(VaripMark.Length) : "public " + field));
                info.Keeps = body.Keeps.Count > 0;
                if (info.Keeps)
                    EmitKeep(stateClasses, "            ", "public void", body.Keeps);
                stateClasses.AppendLine("        }");
                parameters.Insert(0, info.StateClass + " st");
            }

            functions.AppendLine();
            functions.AppendLine($"        private {resultCs} {info.Method}({string.Join(", ", parameters)})");
            functions.AppendLine("        {");
            functions.Append(w.Text);
            functions.AppendLine("#line default");
            functions.AppendLine("        }");
        }

        // --- variables with history --------------------------------------------------------------------------------

        /// <summary>Marks every variable, parameter and loop counter read with the history operator.</summary>
        private void FindHistoricVariables()
        {
            void Scan(SyntaxNode node, BindingTable table)
            {
                foreach (var child in Children(node))
                {
                    if (child is HistoryExpression h && h.Target is NameExpression && table[h.Target]?.Target is VariableSymbol s)
                        _historic.Add((s.Declaration, s.Name));
                    if (child is not FunctionDefinition)
                        Scan(child, table);
                }
            }
            Scan(_script.Syntax, _script.Global);
            foreach (var instance in _script.Instances)
                Scan(instance.Function.Definition.Body, instance.Table);
        }

        private static IEnumerable<SyntaxNode> Children(SyntaxNode node)
        {
            switch (node)
            {
                case ScriptNode s: return s.Statements;
                case Block b: return b.Statements;
                case VariableDeclaration d: return new SyntaxNode[] { d.Initializer };
                case Reassignment r: return new SyntaxNode[] { r.Target, r.Value };
                case CompoundAssignment c: return new SyntaxNode[] { c.Target, c.Value };
                case ExpressionStatement e: return new SyntaxNode[] { e.Expression };
                case BinaryExpression b: return new SyntaxNode[] { b.Left, b.Right };
                case UnaryExpression u: return new SyntaxNode[] { u.Operand };
                case ConditionalExpression c: return new SyntaxNode[] { c.Condition, c.WhenTrue, c.WhenFalse };
                case MemberAccessExpression m: return new SyntaxNode[] { m.Target };
                case HistoryExpression h: return new SyntaxNode[] { h.Target, h.Offset };
                case CallExpression c: return new SyntaxNode[] { c.Callee }.Concat(c.Arguments.Select(a => a.Value));
                case TupleExpression t: return t.Elements;
                case IfExpression i: return i.Else is null ? new SyntaxNode[] { i.Condition, i.Then } : new SyntaxNode[] { i.Condition, i.Then, i.Else };
                case ForToExpression f: return f.Step is null ? new SyntaxNode[] { f.From, f.To, f.Body } : new SyntaxNode[] { f.From, f.To, f.Step, f.Body };
                case ForInExpression f: return new SyntaxNode[] { f.Iterable, f.Body };
                case WhileExpression w: return new SyntaxNode[] { w.Condition, w.Body };
                case SwitchExpression s: return (s.Subject is null ? Array.Empty<SyntaxNode>() : new SyntaxNode[] { s.Subject })
                    .Concat(s.Cases.SelectMany(c => c.Pattern is null ? new SyntaxNode[] { c.Body } : new SyntaxNode[] { c.Pattern, c.Body }));
                case OnceExpression o: return o.Condition is null ? new SyntaxNode[] { o.Body } : new SyntaxNode[] { o.Condition, o.Body };
                default: return Array.Empty<SyntaxNode>();
            }
        }

        /// <summary>The node and every node below it.</summary>
        private static IEnumerable<SyntaxNode> Descendants(SyntaxNode node) =>
            new[] { node }.Concat(Children(node).SelectMany(Descendants));

        // --- statements -------------------------------------------------------------------------------------------

        private void EmitBlock(Block block, Body b, Sink? sink)
        {
            if (block.Statements.Count == 0 && sink is not null)
                b.W.Line($"{sink.Var} = {NaOf(CsType(sink.Type))};");
            for (int i = 0; i < block.Statements.Count; i++)
                EmitStatement(block.Statements[i], b, i == block.Statements.Count - 1 ? sink : null);
        }

        private void EmitStatement(Statement statement, Body b, Sink? sink)
        {
            if (statement is FunctionDefinition or TypeDefinition or EnumDefinition or ImportStatement)
            {
                if (sink is not null)
                    b.W.Line($"{sink.Var} = {NaOf(CsType(sink.Type))};");
                return;
            }
            b.W.Line($"#line {statement.Line} \"{FileOf(statement)}\"");
            switch (statement)
            {
                case VariableDeclaration d:
                {
                    var last = EmitDeclaration(d, b);
                    if (sink is not null)
                        b.W.Line($"{sink.Var} = {Conv(last, sink.Type)};");
                    break;
                }
                case Reassignment r:
                {
                    var value = EmitAssignment(r.Target, r.Value, null, b);
                    if (sink is not null)
                        b.W.Line($"{sink.Var} = {Conv(value, sink.Type)};");
                    break;
                }
                case CompoundAssignment c:
                {
                    var value = EmitAssignment(c.Target, c.Value, c.Operator, b);
                    if (sink is not null)
                        b.W.Line($"{sink.Var} = {Conv(value, sink.Type)};");
                    break;
                }
                case ExpressionStatement e:
                    EmitExpressionStatement(e.Expression, b, sink);
                    break;
                case BreakStatement:
                    b.W.Line("break;");
                    break;
                case ContinueStatement:
                    b.W.Line("continue;");
                    break;
                default:
                    Unsupported(statement, $"statement {statement.GetType().Name}");
                    break;
            }
        }

        private void EmitExpressionStatement(Expression expression, Body b, Sink? sink)
        {
            switch (expression)
            {
                case IfExpression i:
                    EmitIf(i, b, sink);
                    return;
                case SwitchExpression s:
                    EmitSwitch(s, b, sink);
                    return;
                case ForToExpression f:
                    EmitForTo(f, b, sink);
                    return;
                case ForInExpression f:
                    EmitForIn(f, b, sink);
                    return;
                case WhileExpression wh:
                    EmitWhile(wh, b, sink);
                    return;
                case OnceExpression o:
                    EmitOnce(o, b, sink);
                    return;
                // `cond ? log.info(...) : na` as a statement (published scripts): a branch without a value runs as a
                // statement, the way C#'s ?: evaluates only the chosen branch.
                case ConditionalExpression c when sink is null
                    && (b.Table[c.WhenTrue]?.Type.Kind == TypeKind.Void || b.Table[c.WhenFalse]?.Type.Kind == TypeKind.Void):
                {
                    var hoisted = Hoist(new[] { c.WhenTrue, c.WhenFalse }, b);
                    b.W.Open($"if ({Cond(EmitExpr(c.Condition, b))})");
                    EmitBranchStatement(c.WhenTrue, b);
                    b.W.Close();
                    b.W.Open("else");
                    EmitBranchStatement(c.WhenFalse, b);
                    b.W.Close();
                    Release(hoisted, b);
                    return;
                }
            }
            var code = EmitExpr(expression, b);
            if (sink is not null)
                b.W.Line($"{sink.Var} = {Conv(code, sink.Type)};");
            else if (code.Type.Kind == TypeKind.Void || code.IsStatement)
                b.W.Line(code.Text + ";");
            else
                b.W.Line($"_ = {code.Text};");
        }

        /// <summary>A branch of a `?:` statement: nothing for an na literal, otherwise the expression as a statement.</summary>
        private void EmitBranchStatement(Expression branch, Body b)
        {
            if (branch is NameExpression { Name: "na" } && b.Table[branch]?.Target is null)
                return;
            EmitExpressionStatement(branch, b, null);
        }

        /// <summary>Declares the names of a declaration and returns the value of the last one.</summary>
        private Code EmitDeclaration(VariableDeclaration d, Body b)
        {
            var targets = new List<(VarInfo Info, int Index)>();
            for (int i = 0; i < d.Names.Count; i++)
            {
                if (d.Names[i] == "_")
                    continue;
                var symbol = b.Table.Declared(d).LastOrDefault(s => s.Name == d.Names[i]);
                if (symbol is null)
                {
                    Unsupported(d, $"'{d.Names[i]}' was not declared by the binder");
                    return new Code("default", PineType.Any);
                }
                targets.Add((DeclareVar(symbol, b), i));
            }
            if (targets.Count == 0)
            {
                var value = EmitExpr(d.Initializer, b);
                b.W.Line(value.Type.Kind == TypeKind.Void || value.IsStatement ? value.Text + ";" : $"_ = {value.Text};");
                return value;
            }

            // A C# local declared inside the `var` guard would not be visible after it; `var` variables are fields.
            foreach (var t in targets.Where(t => t.Info.IsLocal && d.Mode == DeclarationMode.None))
                b.W.Line($"{t.Info.CsType} {t.Info.Access};");

            string? flag = null;
            if (d.Mode != DeclarationMode.None)
            {
                flag = b.Field("bool", "i_" + d.Names[0], null, d.Mode == DeclarationMode.Varip);
                b.W.Open($"if (!{b.Owner}{flag})");
            }
            Code? tuple = null;
            if (d.IsTuple)
            {
                var init = EmitExpr(d.Initializer, b);
                if (init.Type.Kind != TypeKind.Tuple)
                {
                    Unsupported(d, "a tuple declaration of a value whose type is not a known tuple");
                    return new Code("default", PineType.Any);
                }
                string tmp = Temp();
                b.W.Line($"var {tmp} = {init.Text};");
                // The value of the declaration is the tuple: the binder types a function ending in one as returning it.
                tuple = new Code(tmp, init.Type)
                {
                    Elements = init.Type.Elements.Select((e, i) => new Code($"{tmp}.Item{i + 1}", e.Type)).ToList(),
                };
                foreach (var (info, index) in targets)
                    Store(info, Conv(new Code($"{tmp}.Item{index + 1}", init.Type.Elements[index].Type), info.Type), d.Initializer, b);
            }
            else
            {
                var init = EmitExpr(d.Initializer, b);
                Store(targets[0].Info, Conv(init, targets[0].Info.Type), d.Initializer, b);
            }
            if (flag is not null)
            {
                b.W.Line($"{b.Owner}{flag} = true;");
                b.W.Close();
                var carried = targets.Where(t => t.Info.IsSeries).ToList();
                if (carried.Count > 0)
                {
                    b.W.Open("else");
                    foreach (var (info, _) in carried)
                        b.W.Line($"{info.Access}.Set(C.Bar, {info.Access}.Current);");
                    b.W.Close();
                }
            }
            if (tuple is not null && flag is null)
                return tuple;
            var lastInfo = targets[targets.Count - 1].Info;
            return new Code(Read(lastInfo), lastInfo.Type);
        }

        private VarInfo DeclareVar(VariableSymbol symbol, Body b)
        {
            var key = (symbol.Declaration, symbol.Name);
            if ((symbol.IsGlobal ? _globals : b.Vars).TryGetValue(key, out var existing))
                return existing;
            string cs = CsType(symbol.Type);
            bool historic = _historic.Contains(key);
            bool persistent = symbol.Mode != DeclarationMode.None, varip = symbol.Mode == DeclarationMode.Varip;
            var info = new VarInfo { CsType = cs, Type = symbol.Type, IsSeries = historic, Persists = persistent };
            if (symbol.IsGlobal || b.Instance is null && (persistent || historic))
            {
                string name = ScriptField(historic ? $"Series<{cs}>" : cs, (symbol.IsGlobal ? "g_" : "b_") + symbol.Name,
                    historic ? $"new Series<{cs}>(held: true)" : NaOf(cs), varip);
                info.Access = name;
                (symbol.IsGlobal ? _globals : b.Vars)[key] = info;
                KeepSlot(info, name, b);
                return info;
            }
            if (persistent || historic)
            {
                string name = b.Field(historic ? $"Series<{cs}>" : cs, "v_" + symbol.Name, historic ? $"new Series<{cs}>(held: true)" : NaOf(cs), varip);
                info.Access = b.Owner + name;
                KeepSlot(info, name, b);
            }
            else
            {
                info.Access = b.Local("l_" + symbol.Name);
                info.IsLocal = true;
            }
            b.Vars[key] = info;
            return info;
        }

        private void KeepSlot(VarInfo info, string field, Body b)
        {
            if (info.Persists && Collects(info.Type))
                b.Keeps.Add($"owners.Slot({(info.IsSeries ? "" : "ref ")}{field});");
        }

        private VarInfo? Lookup(VariableSymbol symbol, Body b)
        {
            var key = (symbol.Declaration, symbol.Name);
            if (b.Vars.TryGetValue(key, out var info))
                return info;
            if (_globals.TryGetValue(key, out info))
                return info;
            return null;
        }

        private static string Read(VarInfo info) => info.IsSeries ? info.Access + ".Current" : info.Access;

        private void Store(VarInfo info, string value, Expression source, Body b)
        {
            if (info.Persists)
                value = Kept(value, info.Type, source, b);
            if (info.IsSeries)
                b.W.Line($"{info.Access}.Set(C.Bar, {value});");
            else
                b.W.Line($"{info.Access} = {value};");
        }

        private Code EmitAssignment(Expression target, Expression valueExpression, CompoundOperator? op, Body b)
        {
            switch (target)
            {
                case NameExpression n when b.Table[n]?.Target is VariableSymbol symbol:
                {
                    var info = Lookup(symbol, b);
                    if (info is null)
                    {
                        Unsupported(n, $"the variable '{n.Name}' is not known here");
                        return new Code("default", PineType.Any);
                    }
                    var value = op is CompoundOperator o
                        ? Compound(o, new Code(Read(info), info.Type), valueExpression, symbol.Type, b.Table[n]?.Qualifier ?? Qualifier.Series, VersionOf(target), b)
                        : EmitExpr(valueExpression, b);
                    Store(info, Conv(value, info.Type), valueExpression, b);
                    return new Code(Read(info), info.Type);
                }
                case MemberAccessExpression m when b.Table[m]?.Target is UserField field:
                {
                    var obj = EmitExpr(m.Target, b);
                    string access = $"G.Obj({obj.Text}, {Str(field.Name)}).@{field.Name}";
                    var value = op is CompoundOperator o
                        ? Compound(o, new Code(access, field.Type), valueExpression, field.Type, Qualifier.Series, VersionOf(target), b)
                        : EmitExpr(valueExpression, b);
                    b.W.Line($"{access} = {Kept(Conv(value, field.Type), field.Type, valueExpression, b)};");
                    return new Code(access, field.Type);
                }
                case MemberAccessExpression m when b.Table[m.Target]?.Type is { Kind: TypeKind.Named, Name: "chart.point" }
                                                   && m.Member is "time" or "index" or "price":
                {
                    var fieldType = m.Member == "price" ? PineType.Float : PineType.Int;
                    var obj = EmitExpr(m.Target, b);
                    string access = $"G.Obj({obj.Text}, {Str(m.Member)}).{m.Member}";
                    var value = op is CompoundOperator o
                        ? Compound(o, new Code(access, fieldType), valueExpression, fieldType, Qualifier.Series, VersionOf(target), b)
                        : EmitExpr(valueExpression, b);
                    // A value written to a field of an undefined point is lost, and the script runs on (measured on TradingView,
                    // helenananaa/pine-compat-runtime, "point" 41, v5 and v6).
                    string point = Temp(), written = Temp();
                    b.W.Line($"var {point} = {obj.Text};");
                    b.W.Line($"var {written} = {Conv(value, fieldType)};");
                    b.W.Line($"if ({point} is not null)");
                    b.W.Line($"    {point}.{m.Member} = {written};");
                    return new Code(access, fieldType);
                }
                case TupleExpression t when op is null:
                {
                    var value = EmitExpr(valueExpression, b);
                    if (value.Type.Kind != TypeKind.Tuple)
                    {
                        Unsupported(t, "a tuple assignment of a value whose type is not a known tuple");
                        return value;
                    }
                    string tmp = Temp();
                    b.W.Line($"var {tmp} = {value.Text};");
                    for (int i = 0; i < t.Elements.Count; i++)
                    {
                        if (t.Elements[i] is NameExpression { Name: "_" })
                            continue;
                        if (t.Elements[i] is NameExpression e && b.Table[e]?.Target is VariableSymbol s && Lookup(s, b) is { } info)
                            Store(info, Conv(new Code($"{tmp}.Item{i + 1}", value.Type.Elements[i].Type), info.Type), valueExpression, b);
                        else
                            Unsupported(t.Elements[i], "a tuple element that is not a variable");
                    }
                    return new Code(tmp, value.Type);
                }
                default:
                    Unsupported(target, "an assignment to this target");
                    return new Code("default", PineType.Any);
            }
        }

        private static BinaryOperator ToBinary(CompoundOperator o) => o switch
        {
            CompoundOperator.Add => BinaryOperator.Add,
            CompoundOperator.Subtract => BinaryOperator.Subtract,
            CompoundOperator.Multiply => BinaryOperator.Multiply,
            CompoundOperator.Divide => BinaryOperator.Divide,
            _ => BinaryOperator.Modulo,
        };

        // --- control flow ------------------------------------------------------------------------------------------

        private void EmitIf(IfExpression i, Body b, Sink? sink)
        {
            var later = new List<Expression>();
            for (var next = i; next.Else?.Statements is [ExpressionStatement { Expression: IfExpression { ElseIf: true } chained }]; next = chained)
                later.Add(chained.Condition);
            var hoisted = Hoist(later, b);
            string condition = Cond(EmitExpr(i.Condition, b));
            b.W.Open($"if ({condition})");
            EmitBlock(i.Then, b, sink);
            b.W.Close();
            if (i.Else is not null)
            {
                b.W.Open("else");
                EmitBlock(i.Else, b, sink);
                b.W.Close();
            }
            else if (sink is not null)
            {
                b.W.Open("else");
                b.W.Line($"{sink.Var} = {NaOf(CsType(sink.Type))};");
                b.W.Close();
            }
            Release(hoisted, b);
        }

        private void EmitSwitch(SwitchExpression s, Body b, Sink? sink)
        {
            Code? subject = null;
            if (s.Subject is not null)
            {
                var value = EmitExpr(s.Subject, b);
                string tmp = Temp();
                b.W.Line($"var {tmp} = {value.Text};");
                subject = new Code(tmp, value.Type);
            }
            var hoisted = Hoist(s.Cases.Skip(1).Select(c => c.Pattern).OfType<Expression>(), b);
            EmitCases(s, 0, subject, b, sink);
            Release(hoisted, b);
        }

        /// <summary>The cases from <paramref name="index"/> on as an if/else chain: a pattern is evaluated only when
        /// the earlier ones did not match; the default case ends the chain; without one the value is na.</summary>
        private void EmitCases(SwitchExpression s, int index, Code? subject, Body b, Sink? sink)
        {
            if (index == s.Cases.Count)
            {
                if (sink is not null)
                    b.W.Line($"{sink.Var} = {NaOf(CsType(sink.Type))};");
                return;
            }
            var c = s.Cases[index];
            if (c.Pattern is null)
            {
                EmitBlock(c.Body, b, sink);
                return;
            }
            var pattern = EmitExpr(c.Pattern, b);
            string test = Cond(subject is null ? pattern : Equal(subject, pattern, negate: false));
            b.W.Open($"if ({test})");
            EmitBlock(c.Body, b, sink);
            b.W.Close();
            if (index + 1 < s.Cases.Count || sink is not null)
            {
                b.W.Open("else");
                EmitCases(s, index + 1, subject, b, sink);
                b.W.Close();
            }
        }

        /// <summary>
        /// `for i = from to to [by step]`: the counter runs toward `to` (down when `from` is above it) by the step,
        /// accumulated and checked against `to` with Pine's comparison tolerance (<c>G.Le</c> / <c>G.Ge</c>). `to` is
        /// read once in v5 and before every iteration from v6 on (migration guide to v6, "Dynamic for loop
        /// boundaries"). An na `to` prevents iteration (user manual v5 and v6, Language / Loops: "the header's final
        /// counter value is na, which prevents iteration"): both comparisons with it are false. Measured on
        /// TradingView by PyneSys (PyneCore core/pine_range.py, v4 to v6): a step of zero or below is a runtime error,
        /// also on a descending loop (the step is the size, the direction comes from `from` and `to`); an na step is no
        /// error: the counter turns na after the first iteration and the loop ends; `for i = 1.0 to 0.1 by 0.3` runs
        /// four times. An na start stops the run as refused (<c>C.LoopBound</c>, not measured).
        /// </summary>
        private void EmitForTo(ForToExpression f, Body b, Sink? sink)
        {
            var symbol = b.Table.Declared(f).FirstOrDefault();
            string counter = b.Local("l_" + f.Counter);
            var info = new VarInfo { Access = counter, CsType = "double", Type = PineType.Int, IsLocal = true };
            if (symbol is not null)
            {
                if (_historic.Contains((symbol.Declaration, symbol.Name)))
                    Unsupported(f, "the history of a loop counter");
                b.Vars[(symbol.Declaration, symbol.Name)] = info;
            }
            string from = Temp(), to = Temp(), step = Temp(), up = Temp();
            b.W.Line($"double {from} = C.LoopBound({Num(EmitExpr(f.From, b))});");
            // From v6 on the bound is an expression of the loop's own condition: nothing of it moves before the loop.
            bool stay = b.Stay;
            b.Stay = stay || VersionOf(f) >= 6;
            var toCode = EmitExpr(f.To, b);
            b.Stay = stay;
            b.W.Line($"double {to} = {Num(toCode)};");
            b.W.Line($"double {step} = {(f.Step is null ? "1d" : Num(EmitExpr(f.Step, b)))};");
            b.W.Line($"if ({step} <= 0) throw new PineRuntimeException({step} == 0 ? \"The 'by' step of a for loop is 0.\" : \"The 'by' step of a for loop is negative: \" + {step} + \".\");");
            b.W.Line($"bool {up} = {from} <= {to};");
            string bound = VersionOf(f) >= 6 ? Num(toCode) : to;
            b.W.Open($"for (double {counter} = {from}; {up} ? G.Le({counter}, {bound}) : G.Ge({counter}, {bound}); {counter} += {up} ? {step} : -{step})");
            b.W.Line("C.LoopStep();");
            EmitBlock(f.Body, b, sink);
            b.W.Close();
        }

        private void EmitForIn(ForInExpression f, Body b, Sink? sink)
        {
            var iterable = EmitExpr(f.Iterable, b);
            var symbols = b.Table.Declared(f);
            string item = Temp();
            string source;
            var names = new List<(string Name, string Value, PineType Type)>();
            switch (iterable.Type.Kind)
            {
                case TypeKind.Array:
                {
                    var element = iterable.Type.Arguments[0];
                    if (f.Targets.Count == 1)
                    {
                        source = $"PineIterate.Values({iterable.Text})";
                        names.Add((f.Targets[0], item, element));
                    }
                    else
                    {
                        source = $"PineIterate.Indexed({iterable.Text})";
                        names.Add((f.Targets[0], item + ".Item1", PineType.Int));
                        names.Add((f.Targets[1], item + ".Item2", element));
                    }
                    break;
                }
                case TypeKind.Map when f.Targets.Count == 2:
                    source = $"PineIterate.Pairs({iterable.Text})";
                    names.Add((f.Targets[0], item + ".Item1", iterable.Type.Arguments[0]));
                    names.Add((f.Targets[1], item + ".Item2", iterable.Type.Arguments[1]));
                    break;
                case TypeKind.Matrix:
                {
                    var row = PineType.ArrayOf(iterable.Type.Arguments[0]);
                    if (f.Targets.Count == 1)
                    {
                        source = $"PineIterate.Rows({iterable.Text})";
                        names.Add((f.Targets[0], item, row));
                    }
                    else
                    {
                        source = $"PineIterate.IndexedRows({iterable.Text})";
                        names.Add((f.Targets[0], item + ".Item1", PineType.Int));
                        names.Add((f.Targets[1], item + ".Item2", row));
                    }
                    break;
                }
                default:
                    Unsupported(f, $"a for...in loop over {iterable.Type}");
                    return;
            }
            b.W.Open($"foreach (var {item} in {source})");
            b.W.Line("C.LoopStep();");
            foreach (var (name, value, type) in names)
            {
                if (name == "_")
                    continue;
                var symbol = symbols.FirstOrDefault(s => s.Name == name);
                string local = b.Local("l_" + name);
                string cs = CsType(symbol?.Type ?? type);
                b.W.Line($"{cs} {local} = {value};");
                if (symbol is not null)
                {
                    if (_historic.Contains((symbol.Declaration, symbol.Name)))
                        Unsupported(f, "the history of a loop variable");
                    b.Vars[(symbol.Declaration, symbol.Name)] = new VarInfo { Access = local, CsType = cs, Type = symbol.Type, IsLocal = true };
                }
            }
            EmitBlock(f.Body, b, sink);
            b.W.Close();
        }

        private void EmitWhile(WhileExpression wh, Body b, Sink? sink)
        {
            b.W.Open("while (true)");
            b.W.Line("C.LoopStep();");
            string condition = Cond(EmitExpr(wh.Condition, b));
            b.W.Line($"if (!({condition})) break;");
            EmitBlock(wh.Body, b, sink);
            b.W.Close();
        }

        // reference v6, `once` (read 10.12.2026): the block executes when the condition (default true) is true; "After
        // the local block executes for the first time on a closed bar, it does not execute again on any subsequent
        // bars, regardless of the condition", and every bar of a run is closed (an execution after an order fill is
        // rolled back with the script's state, as the reference says for an open bar). The condition is evaluated on
        // every bar; one that calls a function is refused, since whether TradingView still evaluates it after the
        // block ran is not documented. Whether the block can run a second time on the bar it ran on (a `once` in a
        // loop) is not documented either: that refuses the run.
        private void EmitOnce(OnceExpression o, Body b, Sink? sink)
        {
            if (o.Condition is not null && Descendants(o.Condition).Any(n => n is CallExpression))
            {
                Unsupported(o, "`once` with a condition that calls a function (whether TradingView evaluates it after the block ran is not documented)");
                return;
            }
            string ran = b.Field("int", "once", "-1");
            string condition = Temp();
            b.W.Line($"bool {condition} = {(o.Condition is null ? "true" : Cond(EmitExpr(o.Condition, b)))};");
            b.W.Open($"if ({condition} && {b.Owner}{ran} == C.Bar)");
            b.W.Line("throw new PineNotSupportedException(\"`once` with a true condition again on the bar its block ran on (whether it runs again there is not documented)\");");
            b.W.Close();
            b.W.Open($"if ({condition} && {b.Owner}{ran} < 0)");
            b.W.Line($"{b.Owner}{ran} = C.Bar;");
            EmitBlock(o.Body, b, sink);
            b.W.Close();
            if (sink is not null)
            {
                b.W.Open("else");
                b.W.Line($"{sink.Var} = {NaOf(CsType(sink.Type))};");
                b.W.Close();
            }
        }

        // --- expressions -------------------------------------------------------------------------------------------

        /// <summary>
        /// The history of an expression, `(a + b)[1]`, moves on with every run of its statement, also where the
        /// statement's value does not need it: in a branch of `?:`, right of `and` / `or`, in the condition of an
        /// `else if` or a later `switch` case. PyneSys verified this bar by bar on TradingView (v6; PyneCore
        /// transformers/inline_series_hoist.py). These histories are therefore evaluated before the statement; the block
        /// of an `if` is a statement of its own and keeps the bars it does not run on. The expression of a requested
        /// context stays where it is, it runs there.
        /// </summary>
        private List<HistoryExpression> Hoist(IEnumerable<Expression> lazy, Body b)
        {
            var hoisted = new List<HistoryExpression>();
            if (b.Stay)
                return hoisted;
            foreach (var h in lazy.SelectMany(e => ExpressionHistories(e, b)).Where(h => !b.Hoisted.ContainsKey(h)).ToList())
            {
                var code = EmitExpr(h, b);
                string value = Temp();
                b.W.Line($"{CsType(code.Type)} {value} = {code.Text};");
                b.Hoisted[h] = new Code(value, code.Type);
                hoisted.Add(h);
            }
            return hoisted;
        }

        private static void Release(List<HistoryExpression> hoisted, Body b)
        {
            foreach (var h in hoisted)
                b.Hoisted.Remove(h);
        }

        /// <summary>The outermost histories in <paramref name="node"/> that a call site keeps (not those of variables
        /// and built-in variables, which have their own).</summary>
        private static IEnumerable<HistoryExpression> ExpressionHistories(SyntaxNode node, Body b)
        {
            if (node is HistoryExpression h && !(h.Target is NameExpression or MemberAccessExpression && b.Table[h.Target]?.Target is VariableSymbol or string))
                return new[] { h };
            if (node is IfExpression or SwitchExpression or ForToExpression or ForInExpression or WhileExpression or OnceExpression
                || node is CallExpression call && b.Table[call]?.Target is CatalogFunction { Name: var name } && name.StartsWith("request.", StringComparison.Ordinal))
                return Array.Empty<HistoryExpression>();
            return Children(node).SelectMany(n => ExpressionHistories(n, b));
        }

        private Code EmitExpr(Expression e, Body b)
        {
            _lastExpr = e;
            var info = b.Table[e];
            var type = info?.Type ?? PineType.Any;
            // A variable is read: its declaration has embedded the constant.
            if (info is { Qualifier: Qualifier.Const, Type.Kind: TypeKind.Float } && e is not NameExpression
                && ConstantFolder.TryFold(e, b.Table, _script.Global, _script.Reassigned, out var constant)
                && constant is double number && double.IsFinite(number))
                return new Code(Number(ConstantFolder.Embed(number)), PineType.Float);
            switch (e)
            {
                case LiteralExpression l:
                    return Literal(l);
                case NameExpression n:
                    if (n.Name == "na" && info?.Target is null)
                        return new Code("double.NaN", PineType.Na);
                    if (info?.Target is VariableSymbol symbol)
                    {
                        var v = Lookup(symbol, b);
                        if (v is null)
                        {
                            Unsupported(n, $"the variable '{n.Name}' is not known here");
                            return new Code("default", type);
                        }
                        return new Code(Read(v), symbol.Type);
                    }
                    if (info?.Target is string builtin)
                        return BuiltinVariable(builtin, type, n, b);
                    Unsupported(n, $"'{n.Name}' (an imported library or a value of unknown type)");
                    return new Code("default", type);
                case MemberAccessExpression m:
                    return Member(m, info, b);
                case HistoryExpression h:
                {
                    if (b.Hoisted.TryGetValue(h, out var evaluated))
                        return evaluated;
                    var past = History(h, info, b);
                    return past.Type.Kind == TypeKind.Color ? new Code(past.Text + ".Stored", past.Type) : past;
                }
                case UnaryExpression u:
                {
                    var operand = EmitExpr(u.Operand, b);
                    return u.Operator switch
                    {
                        UnaryOperator.Not => Bool($"(!{Cond(operand)})"),
                        UnaryOperator.Minus => new Code($"(-{Num(operand)})", type),
                        _ => operand.Type.Kind == TypeKind.String ? operand : new Code($"(+{Num(operand)})", type),
                    };
                }
                case BinaryExpression bin when bin.Operator == BinaryOperator.Add && IsSum(bin.Right, b) && IsNumber(b.Table[bin.Left]?.Type):
                    return Add(EmitExpr(bin.Left, b), bin.Right, type, VersionOf(bin), b);
                case BinaryExpression bin:
                {
                    var hoisted = bin.Operator is BinaryOperator.And or BinaryOperator.Or && VersionOf(bin) >= 6
                        ? Hoist(new[] { bin.Right }, b) : new List<HistoryExpression>();
                    var left = EmitExpr(bin.Left, b);
                    var right = EmitExpr(bin.Right, b);
                    Release(hoisted, b);
                    return Binary(bin.Operator, left, right, type, b.Table[bin.Left]?.Qualifier ?? Qualifier.Series, b.Table[bin.Right]?.Qualifier ?? Qualifier.Series, VersionOf(bin));
                }
                case ConditionalExpression c:
                {
                    var hoisted = Hoist(new[] { c.WhenTrue, c.WhenFalse }, b);
                    string condition = Cond(EmitExpr(c.Condition, b));
                    var whenTrue = EmitExpr(c.WhenTrue, b);
                    var whenFalse = EmitExpr(c.WhenFalse, b);
                    Release(hoisted, b);
                    var t = type.Kind == TypeKind.Na ? PineType.Float : type;
                    return new Code($"({condition} ? {Conv(whenTrue, t)} : {Conv(whenFalse, t)})", t);
                }
                case CallExpression call:
                    return Call(call, info, b);
                case TupleExpression t:
                {
                    var elements = t.Elements.Select(x => EmitExpr(x, b)).ToList();
                    if (elements.Count == 1 && type.Kind == TypeKind.Tuple && type.Elements.Count == 1)
                        return new Code($"new {CsType(type)}({Conv(elements[0], type.Elements[0].Type)})", type) { Elements = elements };
                    return new Code("(" + string.Join(", ", elements.Select(x => x.Text)) + ")", type) { Elements = elements };
                }
                case IfExpression or SwitchExpression or ForToExpression or ForInExpression or WhileExpression or OnceExpression:
                {
                    if (type.Kind == TypeKind.Void)
                    {
                        Unsupported(e, "the value of a block that has none");
                        return new Code("default", type);
                    }
                    string cs = CsType(type);
                    string tmp = Temp();
                    b.W.Line($"{cs} {tmp} = {NaOf(cs)};");
                    EmitExpressionStatement(e, b, new Sink(tmp, type));
                    return new Code(tmp, type);
                }
                default:
                    Unsupported(e, $"expression {e.GetType().Name}");
                    return new Code("default", type);
            }
        }

        private Code Literal(LiteralExpression l)
        {
            switch (l.Kind)
            {
                case LiteralKind.Int:
                case LiteralKind.Float:
                {
                    double value = double.Parse(l.Text, NumberStyles.Float, CultureInfo.InvariantCulture);
                    return new Code(Number(value), l.Kind == LiteralKind.Int ? PineType.Int : PineType.Float);
                }
                case LiteralKind.Bool:
                    return Bool(l.Text == "true" ? "true" : "false");
                case LiteralKind.String:
                    return new Code(Str(l.Text), PineType.String);
                default:
                {
                    if (!_colorFields.TryGetValue(l.Text, out var field))
                        _colorFields[l.Text] = field = "__c" + (_colorFields.Count + 1);
                    return new Code(field, PineType.Color);
                }
            }
        }

        private static string Number(double value)
        {
            if (double.IsPositiveInfinity(value))
                return "double.PositiveInfinity";
            string text = value.ToString("R", CultureInfo.InvariantCulture) + "d";
            return value < 0 ? "(" + text + ")" : text;
        }

        private static string Str(string text) => SymbolDisplay.FormatLiteral(text, quote: true);

        /// <summary>A built-in variable: a constant of <see cref="K"/>, a member of the context, or a named constant
        /// whose value is the text after its last dot (`strategy.long` is "long", `plot.style_line` "style_line").</summary>
        // [OWN-TA-VARIABLE] The state of this read of a ta.* variable, null where it reads the script's series.
        private static string? OwnState(string path, Body b) =>
            b.Instance is { } f && StateAnalyzer.HasOwnState(path, f.Function.Definition)
                ? b.Owner + b.Field("CallState", "cs_" + path.Replace('.', '_'), "new CallState()") : null;

        private Code BuiltinVariable(string path, PineType type, SyntaxNode node, Body b)
        {
            var value = ReadBuiltin(path, type, node);
            if (OwnState(path, b) is { } own)
                return new Code($"C.OwnTaVariable({own}, {Str(path)}, {value.Text})", type);
            return type.Kind == TypeKind.Bool && value.Text != "default" ? Bool(value.Text) : value;
        }

        private Code ReadBuiltin(string path, PineType type, SyntaxNode node)
        {
            string name = path.Replace('.', '_');
            // timeframe.period is "D" up to v5 and "1D" in v6 (Bars.cs, Timeframe.Period): library code of another
            // version than the script's reads it with its own version's form.
            if (name is "timeframe_period" or "timeframe_main_period" && VersionOf(node) != _script.Version)
                return new Code($"C.{(name == "timeframe_period" ? "TimeframePeriod" : "MainTimeframePeriod")}({VersionOf(node)})", type);
            if (s_constants.Contains(name))
                return new Code("K." + name + (name is "color_red" or "color_teal" or "color_yellow" && VersionOf(node) >= 6 ? "_v6" : ""), type);
            if (s_contextMembers.Contains(name))
                return new Code("C." + name, type);
            // A constant of a string-valued enumeration stands for itself; a variable (syminfo.isin) is never its own name.
            bool constant = BuiltinCatalog.Default.TryGetVariable(path, out var declared) && declared.Qualifier == Qualifier.Const;
            if (constant && (type.Kind == TypeKind.Named && CsType(type) == "string" || type.Kind == TypeKind.String && path.Contains('.'))
                && !path.StartsWith("runtime.calculation.mode.", StringComparison.Ordinal))
                return new Code(Str(ConstantText(path)), type);
            Unsupported(node, $"the built-in variable '{path}' is not implemented");
            return new Code("default", type);
        }

        /// <summary>The value of a named constant. extend.* are "n", "r", "l" and "b" (v4 to v6) and alert.freq_* the name without
        /// its "freq_" (measured on TradingView, helenananaa/pine-compat-runtime, MIT, docs/evidence, "extend" 40 and "alert
        /// frequency" 39).</summary>
        private static string ConstantText(string path)
        {
            string name = path.Substring(path.LastIndexOf('.') + 1);
            return path.StartsWith("extend.", StringComparison.Ordinal) ? name.Substring(0, 1)
                : path.StartsWith("alert.freq_", StringComparison.Ordinal) ? name.Substring("freq_".Length) : name;
        }

        private Code Member(MemberAccessExpression m, ExpressionInfo? info, Body b)
        {
            var type = info?.Type ?? PineType.Any;
            switch (info?.Target)
            {
                case string builtin:
                    return BuiltinVariable(builtin, type, m, b);
                case EnumType enumType:
                    return new Code($"{EnumClass(enumType)}.@{m.Member}", type);
                case UserField field:
                    return new Code($"G.Obj({EmitExpr(m.Target, b).Text}, {Str(field.Name)}).@{field.Name}", field.Type);
            }
            var target = b.Table[m.Target];
            if (target?.Type is { Kind: TypeKind.Named, Name: "chart.point" })
                return new Code($"G.Obj({EmitExpr(m.Target, b).Text}, {Str(m.Member)}).{m.Member}", type);
            Unsupported(m, $"the member '{m.Member}' (an imported library or a value of unknown type)");
            return new Code("default", type);
        }

        /// <summary>The calls array.from(na, ...) whose place asks for an array of numbers.</summary>
        private readonly HashSet<CallExpression> _naArrays = new HashSet<CallExpression>();

        private Code History(HistoryExpression h, ExpressionInfo? info, Body b)
        {
            var type = info?.Type ?? PineType.Any;
            string offset = Num(EmitExpr(h.Offset, b));
            var target = b.Table[h.Target];
            if (h.Target is NameExpression && target?.Target is VariableSymbol symbol)
            {
                var v = Lookup(symbol, b);
                if (v?.HistorySeries is not null)
                    return new Code($"{v.HistorySeries}.Get({offset})", symbol.Type);
                if (v is not null && v.IsSeries)
                    return new Code($"{v.Access}.Get({offset})", symbol.Type);
                Unsupported(h, $"the history of '{symbol.Name}'");
                return new Code("default", type);
            }
            if (target?.Target is string builtin && (h.Target is NameExpression || h.Target is MemberAccessExpression))
            {
                string name = builtin.Replace('.', '_');
                if (s_contextMembers.Contains(name + "_h"))
                    return OwnState(builtin, b) is { } own ? new Code($"C.OwnTaHistory({own}, {Str(builtin)}, C.{name}_h({offset}))", type) : new Code($"C.{name}_h({offset})", type);
                var current = BuiltinVariable(builtin, type, h, b);
                if (!_builtinHistory.TryGetValue(name, out var series))
                {
                    string cs = CsType(type);
                    series = ScriptField($"Series<{cs}>", "bh_" + name, $"new Series<{cs}>()");
                    _builtinHistory[name] = series;
                    _endBar.Add($"{series}.Set(C.Bar, {current.Text});");
                }
                return new Code($"G.BuiltinAt({series}, {offset}, {current.Text})", type);
            }
            var value = EmitExpr(h.Target, b);
            string csType = CsType(type);
            string field = b.Field($"Series<{csType}>", "eh", $"new Series<{csType}>(held: true)");
            return new Code($"G.Hist({b.Owner}{field}, C.Bar, {Conv(value, type)}, {offset})", type);
        }

        // --- operators ----------------------------------------------------------------------------------------------

        /// <summary>The Pine version whose rules apply to <paramref name="node"/>: a linked library's own version for
        /// its code, else the script's (<see cref="ScriptNode.LibraryVersions"/>).</summary>
        private int VersionOf(SyntaxNode node) => _script.Syntax.VersionOf(node);

        private static bool IsNumber(PineType? type) => type?.Kind is TypeKind.Int or TypeKind.Float;

        /// <summary>`+` or `-` of two numbers that is calculated on every bar.</summary>
        private static bool IsSum(Expression e, Body b) =>
            e is BinaryExpression { Operator: BinaryOperator.Add or BinaryOperator.Subtract } s && b.Table[e]?.Qualifier == Qualifier.Series
            && IsNumber(b.Table[s.Left]?.Type) && IsNumber(b.Table[s.Right]?.Type);

        /// <summary>A number plus a sum or a difference is added from left to right, parentheses or not: `x + (a - b)`
        /// and `x += a - b` are `(x + a) - b`. The other operators keep their grouping (`x - (a - b)`, `x -= a - b`), and so
        /// does a sum of constants. Measured on TradingView in v5 and v6 with 1e16 (Tealstreet/tealscript-oracle, "compound
        /// operator generalization", "compound additive grouping").</summary>
        private Code Add(Code left, Expression right, PineType type, int version, Body b)
        {
            if (!IsSum(right, b))
                return Binary(BinaryOperator.Add, left, EmitExpr(right, b), type, Qualifier.Series, b.Table[right]?.Qualifier ?? Qualifier.Series, version);
            var sum = (BinaryExpression)right;
            var first = Add(left, sum.Left, type, version, b);
            return sum.Operator == BinaryOperator.Add
                ? Add(first, sum.Right, type, version, b)
                : Binary(BinaryOperator.Subtract, first, EmitExpr(sum.Right, b), type, Qualifier.Series, b.Table[sum.Right]?.Qualifier ?? Qualifier.Series, version);
        }

        /// <summary>The value of `target op= right`.</summary>
        private Code Compound(CompoundOperator op, Code target, Expression right, PineType type, Qualifier targetQualifier, int version, Body b) =>
            ToBinary(op) == BinaryOperator.Add && IsNumber(target.Type) && IsSum(right, b)
                ? Add(target, right, type, version, b)
                : Binary(ToBinary(op), target, EmitExpr(right, b), type, targetQualifier, Qualifier.Series, version);

        private Code Binary(BinaryOperator op, Code left, Code right, PineType type, Qualifier leftQualifier, Qualifier rightQualifier, int version)
        {
            switch (op)
            {
                case BinaryOperator.And:
                    return Bool($"({Cond(left)} {(version >= 6 ? "&&" : "&")} {Cond(right)})");
                case BinaryOperator.Or:
                    return Bool($"({Cond(left)} {(version >= 6 ? "||" : "|")} {Cond(right)})");
                // Constant colors up to v5 also compare by the function that made them (PineColor.NaCast).
                case BinaryOperator.Equal or BinaryOperator.NotEqual when version <= 5 && leftQualifier == Qualifier.Const && rightQualifier == Qualifier.Const
                    && left.Type.Kind == TypeKind.Color && right.Type.Kind == TypeKind.Color:
                    return Bool($"PineColor.{(op == BinaryOperator.Equal ? "ConstEqual" : "ConstUnequal")}({left.Text}, {right.Text})",
                        x => $"PineBool.Colors({left.Text}, {right.Text}, {x})");
                case BinaryOperator.Equal:
                    return Equal(left, right, negate: false);
                case BinaryOperator.NotEqual:
                    return Equal(left, right, negate: true);
                case BinaryOperator.Less:
                case BinaryOperator.LessEqual:
                case BinaryOperator.Greater:
                case BinaryOperator.GreaterEqual:
                {
                    string symbol = op switch
                    {
                        BinaryOperator.Less => "<",
                        BinaryOperator.LessEqual => "<=",
                        BinaryOperator.Greater => ">",
                        _ => ">=",
                    };
                    if (left.Type.Kind == TypeKind.String || right.Type.Kind == TypeKind.String)
                        return Bool($"(string.CompareOrdinal({left.Text}, {right.Text}) {symbol} 0)");
                    // Numbers compare with TradingView's tolerance (G.Epsilon).
                    string compare = op switch
                    {
                        BinaryOperator.Less => "Lt",
                        BinaryOperator.LessEqual => "Le",
                        BinaryOperator.Greater => "Gt",
                        _ => "Ge",
                    };
                    return Compare(compare, left, right);
                }
                case BinaryOperator.Add when left.Type.Kind == TypeKind.String || right.Type.Kind == TypeKind.String:
                    return new Code($"Op.Concat({Conv(left, PineType.String)}, {Conv(right, PineType.String)})", PineType.String);
                case BinaryOperator.Add or BinaryOperator.Subtract when type is { Kind: TypeKind.Named, Name: "plot_display" or "plot_simple_display" or "text_format" }:
                    return new Code($"Op.{(op == BinaryOperator.Add ? "Union" : "Without")}({left.Text}, {right.Text})", type);
                case BinaryOperator.Divide when version <= 5 && left.Type.Kind == TypeKind.Int && right.Type.Kind == TypeKind.Int
                                                && leftQualifier == Qualifier.Const && rightQualifier == Qualifier.Const:
                    return new Code($"Op.IntDiv({left.Text}, {right.Text})", PineType.Int);
                default:
                {
                    string symbol = op switch
                    {
                        BinaryOperator.Add => "+",
                        BinaryOperator.Subtract => "-",
                        BinaryOperator.Multiply => "*",
                        BinaryOperator.Divide => "/",
                        _ => "%",
                    };
                    var result = type.Kind is TypeKind.Int or TypeKind.Float or TypeKind.Any ? type : PineType.Float;
                    return new Code($"({Num(left)} {symbol} {Num(right)})", result);
                }
            }
        }

        /// <summary>`==` / `!=`. Numbers compare with TradingView's tolerance (<c>G.Eq</c>, <c>G.Ne</c>): na equals
        /// nothing, and `!=` with a na operand is false as well.</summary>
        private Code Equal(Code left, Code right, bool negate)
        {
            var lk = left.Type.Kind;
            var rk = right.Type.Kind;
            bool numeric = (lk is TypeKind.Int or TypeKind.Float or TypeKind.Na) && (rk is TypeKind.Int or TypeKind.Float or TypeKind.Na);
            if (numeric)
                return Compare(negate ? "Ne" : "Eq", left, right);
            var type = lk == TypeKind.Na ? right.Type : left.Type;
            string l = Conv(left, type), r = Conv(right, type);
            if (lk == TypeKind.Bool && rk is TypeKind.Int or TypeKind.Float || rk == TypeKind.Bool && lk is TypeKind.Int or TypeKind.Float)
            {
                l = Num(left);
                r = Num(right);
            }
            else if (type.Kind == TypeKind.Bool && ThreeBools)
                return new Code($"PineBool.{(negate ? "Ne" : "Eq")}({l}, {r})", PineType.Bool);
            // The na string is "" (see Lib.na(string)), so it equals "" and itself.
            if (type.Kind == TypeKind.String)
                return Bool(negate ? $"!G.StrEq({l}, {r})" : $"G.StrEq({l}, {r})");
            if (type.Kind == TypeKind.Color)
                return Bool($"({l} {(negate ? "!=" : "==")} {r})", x => $"PineBool.Colors({l}, {r}, {x})");
            return Bool($"({l} {(negate ? "!=" : "==")} {r})");
        }

        /// <summary>Whether the body being written has bools that can be na.</summary>
        private bool ThreeBools => _naBools && !_knownBools;

        /// <summary>The code of a condition written as a bool of C#. In a script with <see cref="PineBool"/> its value is
        /// that bool, or what <paramref name="orNa"/> makes of it where the answer can be na.</summary>
        private Code Bool(string condition, Func<string, string>? orNa = null) =>
            !_naBools ? new Code(condition, PineType.Bool)
            : new Code(orNa is not null && ThreeBools ? orNa(condition) : $"PineBool.Of({condition})", PineType.Bool) { Condition = condition };

        /// <summary>A comparison of two numbers; na when one of them is na and a bool can be na.</summary>
        private Code Compare(string compare, Code left, Code right)
        {
            string operands = $"({Num(left)}, {Num(right)})";
            return Bool("G." + compare + operands, _ => "PineBool." + compare + operands);
        }

        private string Cond(Code c) => c.Type.Kind switch
        {
            TypeKind.Bool => c.Condition ?? c.Text,
            TypeKind.Na => "false",
            _ => $"Op.Bool({c.Text})",
        };

        private static string Num(Code c) => c.Type.Kind switch
        {
            TypeKind.Na => "double.NaN",
            TypeKind.Bool => $"Op.Num({c.Text})",
            _ => c.Text,
        };

        /// <summary>The code of a value converted to a type: na becomes the type's na, a number a condition (v4/v5),
        /// a tuple literal element by element.</summary>
        private string Conv(Code c, PineType to)
        {
            var from = c.Type;
            if (from.Kind == TypeKind.Na)
                return NaOf(CsType(to));
            switch (to.Kind)
            {
                case TypeKind.Any:
                case TypeKind.Union:
                case TypeKind.TypeParameter:
                case TypeKind.Na:
                case TypeKind.Void:
                    return c.Text;
                case TypeKind.Bool when from.IsNumeric:
                    return ThreeBools ? $"PineBool.From({c.Text})" : $"Op.Bool({c.Text})";
                case TypeKind.Int or TypeKind.Float when from.Kind == TypeKind.Bool:
                    return $"Op.Num({c.Text})";
                case TypeKind.Array or TypeKind.Matrix when from.Kind == to.Kind && Concrete(from.Arguments[0])
                    && Concrete(to.Arguments[0]) && CsType(from.Arguments[0]) != CsType(to.Arguments[0]):
                    // The binder lets a collection of numbers stand where one of bools is expected (a published script passes
                    // `array.new_float(7)` to an `array<bool>` field). Whether TradingView converts the elements of a copy
                    // or keeps the same collection is not measured yet: refused, never approximated.
                    if (_lastExpr is not null)
                        Unsupported(_lastExpr, $"an {from.Name}<{from.Arguments[0].Name}> where an {to.Name}<{to.Arguments[0].Name}> is expected"
                            + " (TradingView's conversion of the elements is not measured yet)");
                    return c.Text;
                case TypeKind.Tuple when c.Elements is not null && c.Elements.Count >= to.Elements.Count:
                    return to.Elements.Count == 1
                        ? $"new {CsType(to)}({Conv(c.Elements[0], to.Elements[0].Type)})"
                        : "(" + string.Join(", ", to.Elements.Select((e, i) => Conv(c.Elements[i], e.Type))) + ")";
            }
            if (from.Kind == TypeKind.Any)
                return $"(({CsType(to)})({c.Text}))";
            return c.Text;
        }

        // An argument that str.format() or log.*() prints by its type, which the value does not show at run time: an element
        // of an array<int> as an integer and one of an array<float> as Java's Double.toString (1.0) (PyneCore t05_string
        // test_018, measured), both doubles, so an array<int> is marked; an na string, null like other nas, as "".
        private string FormatArgument(Code x, PineType to) =>
            x.Type.Kind == TypeKind.Array && x.Type.Arguments.Count == 1 && x.Type.Arguments[0].Kind == TypeKind.Int ? $"P.IntElements({Conv(x, to)})"
            : x.Type.Kind == TypeKind.String ? $"(({Conv(x, to)}) ?? \"\")"
            : Conv(x, to);

        // --- calls --------------------------------------------------------------------------------------------------

        private Code Call(CallExpression call, ExpressionInfo? info, Body b)
        {
            var type = info?.Type ?? PineType.Any;
            var args = new List<(string? Name, Expression Value)>();
            if (call.Callee is MemberAccessExpression m && b.Table[m.Target] is not null && info?.Target is not UserType)
                args.Add((null, m.Target));
            else if (call.Callee is MemberAccessExpression m2 && info?.Target is UserType && m2.Member == "copy" && b.Table[m2.Target] is not null)
                args.Add((null, m2.Target));
            args.AddRange(call.Arguments.Select(a => (a.Name, a.Value)));

            switch (info?.Target)
            {
                case CatalogFunction f:
                    if (_inputs.TryGetValue(call, out var input))
                        return Input(call, f, input, args, type, b);
                    return Builtin(call, f, args, type, b);
                case FunctionInstance instance:
                    return UserCall(call, instance, args, b);
                case UserType udt:
                    return Constructor(call, udt, args, b);
                default:
                    Unsupported(call, "a call of an imported library's function or of a value of unknown type");
                    return new Code("default", type);
            }
        }

        private Code Constructor(CallExpression call, UserType udt, List<(string? Name, Expression Value)> args, Body b)
        {
            string member = call.Callee is MemberAccessExpression m ? m.Member : "new";
            var type = PineType.Of(udt);
            if (member == "copy")
            {
                var source = EmitExpr(args[0].Value, b);
                bool counted = udt.Fields.Any(f => f.Type.IsCollection);
                _shares |= counted;
                return new Code($"G.Copied({source.Text}).__Copy({(counted ? "C" : "")})", type);
            }
            var assignments = new List<string>();
            var given = new HashSet<string>(StringComparer.Ordinal);
            int position = 0;
            foreach (var (name, value) in args)
            {
                var field = name is null ? (position < udt.Fields.Count ? udt.Fields[position++] : null) : udt.Field(name);
                if (field is null)
                    continue;
                // A field given twice (by name, or by position and by name) is not measured on TradingView.
                if (!given.Add(field.Name))
                {
                    Unsupported(call, $"{udt.Name}.new() given the field '{field.Name}' twice (not measured on TradingView)");
                    continue;
                }
                assignments.Add($"@{field.Name} = {Kept(Conv(EmitExpr(value, b), field.Type), field.Type, value, b)}");
            }
            // The defaults of the fields new() was not given, in the global scope the type was declared in.
            var definition = _script.Syntax.Statements.OfType<TypeDefinition>().FirstOrDefault(d => d.Name == udt.Name);
            if (definition is not null)
                foreach (var field in udt.Fields)
                    if (!given.Contains(field.Name)
                        && definition.Fields.FirstOrDefault(f => f.Name == field.Name)?.Default is { } fieldDefault)
                        assignments.Add($"@{field.Name} = {Kept(Conv(EmitExpr(fieldDefault, b.WithTable(_script.Global)), field.Type), field.Type, fieldDefault, b.WithTable(_script.Global))}");
            return new Code($"new {UdtClass(udt)} {{ {string.Join(", ", assignments)} }}", type);
        }

        private Code UserCall(CallExpression call, FunctionInstance instance, List<(string? Name, Expression Value)> args, Body b)
        {
            var info = _instances[instance];
            var parameters = instance.Function.Definition.Parameters;
            var assigned = new Expression?[parameters.Count];
            int next = 0;
            foreach (var (name, value) in args)
            {
                int index = name is null ? next++ : parameters.FindIndex(p => p.Name == name);
                if (index >= 0 && index < parameters.Count)
                    assigned[index] = value;
            }
            var values = new List<string>();
            if (info.HasState)
            {
                string field = b.Field(info.StateClass, "u_" + instance.Function.Name, $"new {info.StateClass}()");
                values.Add(b.Owner + field);
                if (info.Keeps)
                    b.Keeps.Add(field + ".Keep(owners);");
            }
            for (int i = 0; i < parameters.Count; i++)
            {
                Code value;
                if (assigned[i] is { } argument)
                    value = EmitExpr(argument, b);
                else if (parameters[i].Default is { } fallback)
                    value = EmitExpr(fallback, b.WithTable(_script.Global));
                else
                {
                    Unsupported(call, $"the argument '{parameters[i].Name}' is missing");
                    value = new Code("default", PineType.Any);
                }
                values.Add(Conv(value, instance.Parameters[i].Type));
            }
            var result = instance.Result.Type;
            return new Code($"{info.Method}({string.Join(", ", values)})", result) { IsStatement = true };
        }

        private Code Input(CallExpression call, CatalogFunction f, PineInput input, List<(string? Name, Expression Value)> args, PineType type, Body b)
        {
            int defvalIndex = f.Parameters.ToList().FindIndex(p => p.Name == "defval");
            Expression? defval = null;
            int position = 0;
            foreach (var (name, argument) in args)
            {
                int index = name is null ? position++ : f.Parameters.ToList().FindIndex(p => p.Name == name);
                if (index == defvalIndex)
                    defval = argument;
            }
            if (defval is null)
            {
                Unsupported(call, $"{f.Name}() without a default value");
                return new Code("default", type);
            }
            var value = EmitExpr(defval, b);
            if (input.IsSource)
                return new Code($"C.InputSource({Str(input.Key)}, {Num(value)})", PineType.Float);
            if (f.Name == "input.symbol")
                return new Code($"C.InputSymbol({Str(input.Key)}, {Conv(value, PineType.String)})", PineType.String);
            if (type.Kind == TypeKind.Bool)
                return Bool($"C.Input<bool>({Str(input.Key)}, {Conv(value, type)})");
            string cs = CsType(type);
            return new Code($"C.Input<{cs}>({Str(input.Key)}, {Conv(value, type)})", type);
        }

        /// <summary>The type casts of the catalog, `color(x)` and the like.</summary>
        private static readonly string[] s_collections = { "array.", "matrix.", "map." };

        private static readonly HashSet<string> s_casts = new HashSet<string>(StringComparer.Ordinal)
        {
            "int", "float", "bool", "string", "color", "line", "label", "box", "table", "linefill", "polyline",
        };

        private Code Builtin(CallExpression call, CatalogFunction f, List<(string? Name, Expression Value)> args, PineType type, Body b)
        {
            string name = f.Name.Replace('.', '_');
            if (_naArrays.Contains(call))
                type = PineType.ArrayOf(PineType.Float);
            // v4 rsi(x, y): the overload with a float y is a different function (see P.v4_rsi_ratio)
            if (f.Name == "v4.rsi" && f.Parameters[1].Type.Type.Kind == TypeKind.Float)
                name = "v4_rsi_ratio";
            // A sort or a binary search of objects: a function of its own that takes the field as a lambda.
            UserField? sortField = null;
            if (f.ObjectParameters.Count > 0 && f.Parameters.Any(p => p.Name == "sort_field"))
            {
                if (!_script.SortFields.TryGetValue((call, b.Table), out sortField))
                {
                    Unsupported(call, $"{f.Name}() on objects whose type the compiler does not know");
                    return new Code("default", type);
                }
                name += "_by";
            }
            if (!s_methods.TryGetValue(name, out var methods))
            {
                Unsupported(call, $"the built-in '{f.Name}' is not implemented");
                return new Code("default", type);
            }
            var parameters = f.Parameters;
            var assigned = new List<(Expression Value, Code Code)>?[parameters.Count];
            var byName = new bool[parameters.Count];
            int next = 0;
            RequestFlow.Site? site = null;
            if (f.Name is "request.security" or "request.security_lower_tf")
            {
                if (_script.Requests is not { } plan || !plan.Sites.TryGetValue((call, b.Table), out site))
                {
                    Unsupported(call, $"'{f.Name}' outside the compiler's plan of the requested contexts");
                    return new Code("default", type);
                }
            }
            foreach (var (argName, value) in args)
            {
                int index;
                if (argName is null)
                {
                    if (next >= parameters.Count)
                    {
                        Unsupported(call, $"too many arguments for '{f.Name}'");
                        return new Code("default", type);
                    }
                    index = next;
                    if (!parameters[next].Variadic)
                        next++;
                }
                else
                {
                    index = -1;
                    for (int i = 0; i < parameters.Count; i++)
                        if (parameters[i].Name == argName)
                            index = i;
                    if (index < 0)
                    {
                        Unsupported(call, $"'{f.Name}' has no parameter '{argName}'");
                        return new Code("default", type);
                    }
                }
                // An argument given twice (by position and by name, or twice by name) compiles on TradingView. Measured:
                // a v5 strategy() given an argument twice by name takes the last value. PyneSys' "Pyne in the Wild"
                // report verified the strategies "AI Volume Supertrend - Strategy [presentTrading]" (eaTIyEty) and
                // "Double AI Super Trend Trading - Strategy [PresentTrading]" (hLZPT7it) trade by trade and bit-exact
                // against TradingView; both pass default_qty_type = strategy.cash and then default_qty_type =
                // strategy.percent_of_equity (default_qty_value = 10), and PyneComp compiled them with percent of
                // equity. Which value any other call uses is not measured: it runs only when both are the same code.
                bool twice = !parameters[index].Variadic && assigned[index] is not null;
                bool lastWins = twice && argName is not null && byName[index] && f.Name == "strategy" && VersionOf(call) == 5;
                byName[index] = argName is not null;
                if (twice && site is not null && parameters[index].Name == "expression")
                {
                    Unsupported(call, $"'{f.Name}' given the argument 'expression' twice (which one TradingView requests is not measured)");
                    return new Code("default", type);
                }
                // array.from(na, na, na) where a numeric array is asked for is an array of floats: array.standardize() of it has
                // three na elements (measured on TradingView, Tealstreet/tealscript-oracle, v6).
                if (value is CallExpression { Arguments.Count: > 0 } from && b.Table[from]?.Target is CatalogFunction { Name: "array.from" }
                    && from.Arguments.All(a => b.Table[a.Value]?.Type is { Kind: TypeKind.Na })
                    && parameters[index].Type.Type is { Kind: TypeKind.Array } wanted
                    && (wanted.Arguments[0].Kind == TypeKind.Float
                        || wanted.Arguments[0].Kind == TypeKind.Union && wanted.Arguments[0].Arguments.All(t => t.Kind is TypeKind.Int or TypeKind.Float)))
                    _naArrays.Add(from);
                // A requested expression runs in the requested context: it becomes a lambda (a method of the script
                // when it is evaluated apart).
                Code code = site is not null && parameters[index].Name == "expression"
                    ? site.Evaluated ? EmitRequestMethod(value, b, site.Number) : EmitLambda(value, b)
                    : EmitExpr(value, b);
                if (twice && !lastWins && assigned[index]![0].Code.Text != code.Text)
                {
                    Unsupported(call, $"'{f.Name}' given the argument '{parameters[index].Name}' twice with different values (which one TradingView uses is not measured)");
                    return new Code("default", type);
                }
                if (parameters[index].Variadic)
                    (assigned[index] ??= new List<(Expression, Code)>()).Add((value, code));
                else
                    assigned[index] = new List<(Expression, Code)> { (value, code) };
            }

            if (s_casts.Contains(f.Name) && parameters.Count == 1 && assigned[0] is { Count: 1 } castArgument
                && castArgument[0].Code.Type.Kind == TypeKind.Na)
                return new Code(f.Name != "color" ? NaOf(CsType(type)) : VersionOf(call) >= 6 ? "PineColor.NaCast" : "PineColor.FromBytes(0, 0, 0, 0)", type);

            var bindings = new Dictionary<string, PineType>(StringComparer.Ordinal);
            for (int i = 0; i < parameters.Count; i++)
                if (assigned[i] is { } list)
                    foreach (var (_, code) in list)
                        Unify(parameters[i].Type.Type, code.Type, bindings);
            Unify(f.Return.Type, type, bindings);
            // Explicit type arguments win over the arguments' types: v5 `array.new<bool>(n, 0.)` is an array of bools
            // whose initial value is the number converted (the binder bound the call's type from the type arguments).
            if (call.TypeArguments.Count > 0 && call.TypeArguments.Count == f.TypeParameters.Count)
            {
                var fromCall = new Dictionary<string, PineType>(StringComparer.Ordinal);
                Unify(f.Return.Type, type, fromCall);
                foreach (var (parameter, bound) in fromCall)
                    bindings[parameter] = bound;
            }
            // An na literal whose type nothing determines (`matrix.trace(na)`, `array.size(na)`) is not measured on
            // TradingView: refused.
            for (int i = 0; i < parameters.Count; i++)
                if (assigned[i] is { } given && given.Any(a => a.Code.Type.Kind == TypeKind.Na)
                    && Substitute(parameters[i].Type.Type, bindings) is { } expectedType
                    && (expectedType.Kind == TypeKind.TypeParameter
                        || expectedType.Kind is TypeKind.Array or TypeKind.Matrix or TypeKind.Map && expectedType.Arguments.Any(Undetermined)))
                {
                    Unsupported(call, $"{f.Name}() with an na argument '{parameters[i].Name}' whose type nothing determines (not measured on TradingView)");
                    return new Code("default", type);
                }
            // The reference gives str.format()'s arguments as int/float/bool/string; the text of an untyped na literal
            // there is not measured on TradingView.
            if (f.Name == "str.format" && assigned.Skip(1).Any(list => list is not null && list.Any(a => a.Code.Type.Kind == TypeKind.Na)))
            {
                Unsupported(call, "str.format() with an na literal argument (its text on TradingView is not measured)");
                return new Code("default", type);
            }

            bool takesContext = methods.Any(mi => mi.GetParameters() is { Length: > 0 } ps && ps[0].ParameterType == typeof(PineContext));
            bool takesState = methods.Any(mi => mi.GetParameters().Any(p => p.ParameterType == typeof(CallState)));
            var parts = new List<string>();
            if (takesContext)
                parts.Add("C");
            string? state = null;
            if (takesState)
                parts.Add(state = b.Owner + b.Field("CallState", "cs_" + name, "new CallState()"));
            // A call site evaluated apart: its expression is evaluated before its statement on every bar of a
            // requested context made for it (RequestFlow).
            if (site is { Evaluated: true } && state is not null)
                _evaluators.Add($"if (C.Evaluates({site.Number})) C.Record({state}, __req{site.Number}());");
            var variadic = new List<string>();
            var request = new List<string>();
            bool formats = f.Name is "str.format" or "log.info" or "log.warning" or "log.error";
            // The arguments are evaluated in the order they are written here. Up to v4 `when`, which the catalog appends, comes
            // where the signature of that time has it.
            var order = Enumerable.Range(0, parameters.Count).ToList();
            if (_script.Syntax.UpgradedFrom is not null && order.FindIndex(i => parameters[i].Name == "when") is >= 0 and var whenAt
                && order.FindIndex(i => LegacyUpgrader.AfterWhen(f.Name).Contains(parameters[i].Name)) is >= 0 and var after && after < whenAt)
            {
                order.RemoveAt(whenAt);
                order.Insert(after, whenAt);
            }
            // array.new(initial_value = x) and matrix.new(initial_value = x): the sizes are 0 (reference).
            if (name is "array_new" or "matrix_new" && assigned[^1] is not null)
                for (int i = 0; i < parameters.Count - 1; i++)
                    if (assigned[i] is null)
                        parts.Add($"@{parameters[i].Name}: 0");
            foreach (int i in order)
            {
                if (sortField is not null && parameters[i].Name == "sort_field")
                    parts.Add($"@sort_field: x => x.@{sortField.Name}");
                if (assigned[i] is not { } list || sortField is not null && parameters[i].Name == "sort_field")
                    continue;
                var expected = sortField is not null && parameters[i].Name == "val" ? sortField.Type : Substitute(parameters[i].Type.Type, bindings);
                if (parameters[i].Variadic)
                {
                    variadic.AddRange(list.Select(x => formats ? FormatArgument(x.Code, expected) : Conv(x.Code, expected)));
                    continue;
                }
                // array.some() and array.every() read an array of numbers as conditions (Library/Arrays.cs).
                bool conditions = f.Name is "array.some" or "array.every" && list[0].Code.Type is { Kind: TypeKind.Array } numbers
                    && numbers.Arguments[0].IsNumeric;
                parts.Add($"@{parameters[i].Name}: {(conditions ? list[0].Code.Text : formats && i > 0 ? FormatArgument(list[0].Code, expected) : Conv(list[0].Code, expected))}");
                if (site is { Registers: true } && parameters[i].Name is "symbol" or "timeframe" or "currency" or "calc_bars_count")
                    request.Add(parts[^1]);
            }
            parts.AddRange(variadic);
            if (site is not null)
            {
                parts.Add($"@site: {site.Number}");
                if (site.Evaluated)
                    parts.Add("@evaluated: true");
                // The request of a call under a condition, for calc_bars_count: known before the first bar.
                if (site.Registers && _script.Requests!.SiteCounted.Contains(true))
                    _evaluators.Add($"if (C.Registers) C.Register({site.Number}, {(f.Name == "request.security" ? "false" : "true")}, {string.Join(", ", request)});");
            }

            string generic = "";
            // Explicit type arguments only when every overload is generic: `nz` has typed overloads beside its generic one.
            var genericMethod = methods.All(mi => mi.IsGenericMethodDefinition) ? methods[0] : null;
            if (genericMethod is not null && f.TypeParameters.Count == genericMethod.GetGenericArguments().Length
                && f.TypeParameters.All(t => bindings.TryGetValue(t, out var bound) && !bound.IsGeneric && bound.Kind is not (TypeKind.Na or TypeKind.Any)))
                generic = "<" + string.Join(", ", f.TypeParameters.Select(t => CsType(bindings[t]))) + ">";

            var result = type.Kind == TypeKind.Void ? PineType.Void : type;
            // color.new and color.rgb of constants cut their arguments otherwise than those of a series (Library/Core.cs),
            // and colors compare by where they come from (PineColor.NaCast). math.round() of constants rounds twice.
            bool makesColor = name is "color_new" or "color_rgb", statement = true;
            if ((makesColor || name == "math_round") && args.All(a => b.Table[a.Value]?.Qualifier == Qualifier.Const))
                name += "_const";
            // ta.linreg keeps its window otherwise when the length is a series, whatever its values (Library/Ta.cs).
            if (name == "ta_linreg" && assigned[1] is { } length && b.Table[length[0].Value]?.Qualifier == Qualifier.Series)
                name += "_series";
            // bool() of a constant is exact, that of a series has the tolerance of the comparisons (Op.Bool).
            if (name == "bool" && assigned[0]![0].Code.Type.IsNumeric && b.Table[assigned[0]![0].Value]?.Qualifier == Qualifier.Const)
                parts[0] = $"Op.NotZero({parts[0]})";
            if (_naBools && name == "array_new_bool" || ThreeBools && (name is "ta_crossover" or "ta_crossunder" or "ta_cross"
                || name == "bool" && assigned[0]![0].Code.Type.IsNumeric))
                name += "_na";
            string text = $"P.@{name}{generic}({string.Join(", ", parts)})";
            if (makesColor && VersionOf(call) <= 5)
                (text, statement) = (text + (f.Name == "color.rgb" ? ".MadeRgb" : ".Made"), false);
            else if (type.Kind == TypeKind.Color && s_collections.Any(c => f.Name.StartsWith(c, StringComparison.Ordinal)))
                (text, statement) = (text + ".Stored", false);
            if (f.Return.Type.Kind == TypeKind.Array && type.Kind == TypeKind.Tuple
                && f.Return.Type.Arguments[0].Kind == TypeKind.TypeParameter
                && bindings.TryGetValue(f.Return.Type.Arguments[0].Name, out var row) && row.Kind == TypeKind.Tuple)
                text = $"G.Unzip<{CsType(row)}, {CsType(type)}>({text})";
            if (_naBools && result.Kind == TypeKind.Bool)
                return new Code($"PineBool.Of({text}){(_knownBools ? ".Known" : "")}", result) { IsStatement = !_knownBools, Condition = text };
            return new Code(text, result) { IsStatement = statement };
        }

        /// <summary>The `expression` argument of request.security() and request.security_lower_tf(): a lambda the
        /// runtime calls in the requested context.</summary>
        private Code EmitLambda(Expression value, Body b)
        {
            var saved = b.W;
            var inner = new Writer(saved.Indent + 1);
            b.W = inner;
            var code = EmitExpr(value, b);
            b.W = saved;
            var type = code.Type.Kind == TypeKind.Na ? PineType.Float : code.Type;
            string text = Conv(code, type);
            if (inner.Text.Length == 0)
                return new Code($"() => {text}", type) { LambdaOf = type };
            var sb = new StringBuilder();
            sb.AppendLine("() => {");
            sb.Append(inner.Text);
            sb.Append(new string(' ', saved.Indent * 4)).Append("    return ").Append(text).Append("; }");
            return new Code(sb.ToString(), type) { LambdaOf = type };
        }

        /// <summary>The `expression` argument of a call site evaluated apart: a method of the script, called before the
        /// call's statement in a requested context made for it, and by the lambda the call passes.</summary>
        private Code EmitRequestMethod(Expression value, Body b, int number)
        {
            var saved = b.W;
            var inner = new Writer(3);
            b.W = inner;
            var code = EmitExpr(value, b);
            b.W = saved;
            var type = code.Type.Kind == TypeKind.Na ? PineType.Float : code.Type;
            string text = Conv(code, type);
            string method = "__req" + number;
            _requestMethods.AppendLine();
            _requestMethods.AppendLine($"        private {CsType(type)} {method}()");
            _requestMethods.AppendLine("        {");
            _requestMethods.Append(inner.Text);
            _requestMethods.AppendLine($"            return {text};");
            _requestMethods.AppendLine("#line default");
            _requestMethods.AppendLine("        }");
            return new Code($"() => {method}()", type) { LambdaOf = type };
        }

        private static void Unify(PineType parameter, PineType argument, Dictionary<string, PineType> bindings)
        {
            switch (parameter.Kind)
            {
                case TypeKind.TypeParameter:
                    if (argument.Kind is TypeKind.Na or TypeKind.Any or TypeKind.Void)
                        return;
                    if (!bindings.TryGetValue(parameter.Name, out var bound) || bound.Kind == TypeKind.Int && argument.Kind == TypeKind.Float)
                        bindings[parameter.Name] = argument;
                    return;
                case TypeKind.Array:
                case TypeKind.Matrix:
                case TypeKind.Map:
                    if (argument.Kind == parameter.Kind)
                        for (int i = 0; i < parameter.Arguments.Count && i < argument.Arguments.Count; i++)
                            Unify(parameter.Arguments[i], argument.Arguments[i], bindings);
                    return;
                case TypeKind.Tuple:
                    if (argument.Kind == TypeKind.Tuple)
                        for (int i = 0; i < parameter.Elements.Count && i < argument.Elements.Count; i++)
                            Unify(parameter.Elements[i].Type, argument.Elements[i].Type, bindings);
                    return;
                case TypeKind.Union:
                    foreach (var alternative in parameter.Arguments.Where(a => a.IsGeneric))
                        Unify(alternative, argument, bindings);
                    return;
            }
        }

        private static PineType Substitute(PineType type, Dictionary<string, PineType> bindings)
        {
            switch (type.Kind)
            {
                case TypeKind.TypeParameter:
                    return bindings.TryGetValue(type.Name, out var bound) ? bound : type;
                case TypeKind.Array:
                    return PineType.ArrayOf(Substitute(type.Arguments[0], bindings));
                case TypeKind.Matrix:
                    return PineType.MatrixOf(Substitute(type.Arguments[0], bindings));
                case TypeKind.Map:
                    return PineType.MapOf(Substitute(type.Arguments[0], bindings), Substitute(type.Arguments[1], bindings));
                default:
                    return type;
            }
        }

        // --- types --------------------------------------------------------------------------------------------------

        private string CsType(PineType t)
        {
            switch (t.Kind)
            {
                case TypeKind.Int:
                case TypeKind.Float:
                case TypeKind.Na:
                    return "double";
                case TypeKind.Bool:
                    return _naBools ? "PineBool" : "bool";
                case TypeKind.String:
                    return "string";
                case TypeKind.Color:
                    return "PineColor";
                case TypeKind.Void:
                    return "void";
                case TypeKind.Array:
                    return $"PineArray<{CsType(t.Arguments[0])}>";
                case TypeKind.Matrix:
                    return $"PineMatrix<{CsType(t.Arguments[0])}>";
                case TypeKind.Map:
                    return $"PineMap<{CsType(t.Arguments[0])}, {CsType(t.Arguments[1])}>";
                case TypeKind.Tuple:
                    return t.Elements.Count == 1
                        ? $"ValueTuple<{CsType(t.Elements[0].Type)}>"
                        : "(" + string.Join(", ", t.Elements.Select(e => CsType(e.Type))) + ")";
                case TypeKind.Udt:
                    return UdtClass(t.Udt!);
                case TypeKind.Enum:
                    return EnumClass(t.Enum!);
                case TypeKind.Named:
                    return t.Name switch
                    {
                        "line" => "PineLine",
                        "label" => "PineLabel",
                        "box" => "PineBox",
                        "table" => "PineTable",
                        "linefill" => "PineLinefill",
                        "polyline" => "PinePolyline",
                        "chart.point" => "PineChartPoint",
                        "plot" => "PinePlot",
                        "hline" => "PineHline",
                        "footprint" => "PineFootprint",
                        "volume_row" => "PineVolumeRow",
                        "plot_display" or "plot_simple_display" or "text_format" => "double",
                        _ => "string",
                    };
                default:
                    return "dynamic";
            }
        }

        private string NaOf(string cs) => cs switch
        {
            "double" => "double.NaN",
            "bool" => "false",
            "PineBool" => ThreeBools ? "PineBool.Na" : "PineBool.False",
            "PineColor" => "PineColor.Na",
            "dynamic" => "(dynamic)double.NaN",
            "void" => "default",
            _ when cs.StartsWith("(", StringComparison.Ordinal) || cs.StartsWith("ValueTuple", StringComparison.Ordinal) => $"Na<{cs}>.Value",
            _ => $"({cs})null",
        };

        private static string UdtClass(UserType udt) => "U_" + udt.Name;

        private static string EnumClass(EnumType e) => "E_" + e.Name;

        // --- names, fields, diagnostics ------------------------------------------------------------------------------

        private string Temp() => "__t" + (++_temp);

        /// <summary>The expression emitted last: where a conversion found deep in <see cref="Conv"/> is reported.</summary>
        private Expression? _lastExpr;

        private static bool Concrete(PineType t) =>
            t.Kind is TypeKind.Int or TypeKind.Float or TypeKind.Bool or TypeKind.String or TypeKind.Color;

        /// <summary>A type that names no single type: a type parameter, a union or any, also inside a collection.</summary>
        private static bool Undetermined(PineType t) =>
            t.Kind is TypeKind.TypeParameter or TypeKind.Union or TypeKind.Any || t.Arguments.Any(Undetermined);

        /// <summary>The attribute of a field a `varip` declaration owns: an execution of a bar that TradingView
        /// discards (calc_on_order_fills) does not roll it back (PineVaripAttribute).</summary>
        private const string VaripMark = "[PineVarip] ";

        private string ScriptField(string type, string name, string? init, bool varip = false)
        {
            // A parameter may be named like a built-in (`is_newbar(timeframe.period) => ...` compiles on TradingView: a
            // published script); the dot is not valid in a C# name.
            name = name.Replace('.', '_');
            string unique = name;
            for (int k = 2; !_scriptFieldNames.Add(unique); k++)
                unique = name + "_" + k;
            _scriptFields.Add($"{(varip ? VaripMark : "")}private {type} {unique}{(init is null ? "" : " = " + init)};");
            return unique;
        }

        /// <summary>The file name a `#line` directive gives for a node: the script's, or the library's a linked node
        /// comes from.</summary>
        private string FileOf(SyntaxNode node) =>
            node.SourceFile is null ? _file : Path.GetFileName(node.SourceFile).Replace("\"", "'");

        private void Unsupported(SyntaxNode node, string message) =>
            _diagnostics.Add(new PineDiagnostic
            {
                File = node.SourceFile ?? _script.Syntax.FileName,
                Line = node.Line,
                Column = node.Column,
                Severity = DiagnosticSeverity.Unsupported,
                Message = message,
            });

        // --- helper types -------------------------------------------------------------------------------------------

        private sealed class InstanceInfo
        {
            public required string Method { get; init; }
            public required string StateClass { get; init; }
            public bool HasState { get; set; }
            /// <summary>The state class has the method <c>Keep</c> (<see cref="Body.Keeps"/>).</summary>
            public bool Keeps { get; set; }
        }

        private sealed class VarInfo
        {
            /// <summary>The C# expression of the storage: a field, a state field (`st.x`) or a local.</summary>
            public string Access { get; set; } = "";
            public string CsType { get; init; } = "double";
            public PineType Type { get; init; } = PineType.Any;
            /// <summary>The storage is a <see cref="Series{T}"/> (the variable's history is read).</summary>
            public bool IsSeries { get; set; }
            /// <summary>A C# local that the declaration statement declares.</summary>
            public bool IsLocal { get; set; }
            /// <summary>Declared with `var` or `varip`.</summary>
            public bool Persists { get; init; }
            /// <summary>A parameter read with history: the series its value is recorded in at entry.</summary>
            public string? HistorySeries { get; set; }
        }

        private sealed record Sink(string Var, PineType Type);

        private sealed class Code
        {
            public string Text { get; }
            public PineType Type { get; }
            public List<Code>? Elements { get; init; }
            /// <summary>A call that can stand alone as a C# statement.</summary>
            public bool IsStatement { get; init; }
            /// <summary>The same condition as a bool of C#, where the value is a <see cref="PineBool"/>.</summary>
            public string? Condition { get; init; }
            public PineType? LambdaOf { get; init; }
            public Code(string text, PineType type)
            {
                Text = text;
                Type = type;
            }
            public override string ToString() => Text;
        }

        /// <summary>One body being generated: the global code or a function instance.</summary>
        private sealed class Body
        {
            public required BindingTable Table { get; init; }
            public required Writer W { get; set; }
            /// <summary>The prefix of the body's state fields: "" for the script's own fields, "st." in a function.</summary>
            public required string Owner { get; init; }
            public FunctionInstance? Instance { get; init; }
            public Dictionary<(SyntaxNode, string), VarInfo> Vars { get; private set; } = new Dictionary<(SyntaxNode, string), VarInfo>();
            public List<string> Fields { get; private set; } = new List<string>();
            /// <summary>One statement per state field that can hold a collection from bar to bar: it hands the field to
            /// <c>PineOwners</c>.</summary>
            public List<string> Keeps { get; private set; } = new List<string>();
            /// <summary>The histories evaluated before the statement in work (<see cref="Hoist"/>).</summary>
            public Dictionary<HistoryExpression, Code> Hoisted { get; } = new Dictionary<HistoryExpression, Code>();
            /// <summary>The expression in work runs again and again (a loop's bound): nothing of it is evaluated before.</summary>
            public bool Stay { get; set; }
            private HashSet<string> _fieldNames = new HashSet<string>(StringComparer.Ordinal);
            private HashSet<string> _locals = new HashSet<string>(StringComparer.Ordinal);

            /// <summary>Adds a state field; returns its unique name.</summary>
            public string Field(string type, string name, string? init, bool varip = false)
            {
                string unique = name;
                for (int k = 2; !_fieldNames.Add(unique); k++)
                    unique = name + "_" + k;
                Fields.Add($"{(varip ? VaripMark : "")}{type} {unique}{(init is null ? "" : " = " + init)};");
                return unique;
            }

            public string Local(string name)
            {
                name = name.Replace('.', '_'); // see ScriptField: a parameter named like a built-in
                string unique = name;
                for (int k = 2; !_locals.Add(unique); k++)
                    unique = name + "_" + k;
                return unique;
            }

            /// <summary>The same body reading another table (a parameter's default is bound in the global one).</summary>
            public Body WithTable(BindingTable table) => new Body
            {
                Table = table,
                W = W,
                Owner = Owner,
                Instance = Instance,
                Vars = Vars,
                Fields = Fields,
                Keeps = Keeps,
                Stay = Stay,
                _fieldNames = _fieldNames,
                _locals = _locals,
            };
        }

        private sealed class Writer
        {
            private readonly StringBuilder _sb = new StringBuilder();
            public int Indent { get; private set; }
            public Writer(int indent) => Indent = indent;
            public string Text => _sb.ToString();

            public void Line(string text)
            {
                if (text.StartsWith("#", StringComparison.Ordinal))
                    _sb.AppendLine(text);
                else
                    _sb.Append(' ', Indent * 4).AppendLine(text);
            }

            /// <summary>Appends text another writer produced at this writer's indentation plus one.</summary>
            public void Raw(string text) => _sb.Append(text);

            public void Open(string header)
            {
                if (header.Length > 0)
                    Line(header);
                Line("{");
                Indent++;
            }

            public void Close()
            {
                Indent--;
                Line("}");
            }
        }
    }
}
