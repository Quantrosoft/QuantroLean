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
using System.Linq;
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>
    /// The binder's second part, run on the bound script of the last pass: numbers the state every body keeps across
    /// bars (<see cref="StateLayout"/>) and builds the inputs manifest (<see cref="PineInput"/>).
    /// <para>
    /// Pine keeps state per call site: every call of a stateful built-in has its own (two `ta.sma(close, 10)` calls
    /// keep two averages), and so has every call of a user function whose body holds state, so the slots of an
    /// instance's body are a record each call site owns; a call reached through two call paths therefore has two
    /// records. A history read `x[n]` makes `x` keep its values (the longest constant offset sizes the buffer, a
    /// non-constant offset makes it grow), `var` / `varip` keep a variable's value into the next bar, `once` keeps
    /// whether its block ran. The `expression` argument of a `request.*()` call runs in the requested context, so its
    /// slots are nested in the request's slot.
    /// </para>
    /// </summary>
    public sealed class StateAnalyzer
    {
        private readonly BindingTable _globalTable;
        private readonly Dictionary<FunctionInstance, StateLayout?> _instanceLayouts = new Dictionary<FunctionInstance, StateLayout?>(ReferenceEqualityComparer.Instance);
        private readonly StateLayout _global = new StateLayout();
        private readonly Dictionary<VariableSymbol, StateSlot> _variables = new Dictionary<VariableSymbol, StateSlot>(ReferenceEqualityComparer.Instance);
        private readonly Dictionary<string, StateSlot> _builtinHistory = new Dictionary<string, StateSlot>(StringComparer.Ordinal);
        private readonly HashSet<VariableSymbol> _reassigned = new HashSet<VariableSymbol>(ReferenceEqualityComparer.Instance);
        private readonly List<(CallExpression Call, CatalogFunction Function, BindingTable Table)> _inputCalls = new List<(CallExpression, CatalogFunction, BindingTable)>();
        private readonly List<(CallExpression Call, CatalogFunction Function, BindingTable Table)> _sortCalls = new List<(CallExpression, CatalogFunction, BindingTable)>();
        private readonly HashSet<CallExpression> _inputSeen = new HashSet<CallExpression>(ReferenceEqualityComparer.Instance);
        private readonly Dictionary<CallExpression, string> _assignedTo = new Dictionary<CallExpression, string>(ReferenceEqualityComparer.Instance);

        // The body being walked: its table, the layout of its own variables, and the layout calls go to (the body's,
        // or a request's nested one).
        private BindingTable _table;
        private StateLayout _body;
        private StateLayout _current;
        /// <summary>The function whose body is walked, null in the global code.</summary>
        private FunctionDefinition? _function;

        private StateAnalyzer(BindingTable globalTable)
        {
            _globalTable = globalTable;
            _table = globalTable;
            _body = _global;
            _current = _global;
        }

        internal sealed record Analysis(StateLayout Global, IReadOnlyList<PineInput> Inputs,
            IReadOnlyDictionary<(CallExpression, BindingTable), UserField> SortFields, IReadOnlySet<VariableSymbol> Reassigned,
            IReadOnlyList<(SyntaxNode Node, DiagnosticSeverity Severity, string Message)> Findings);

        internal static Analysis Analyze(ScriptNode script, BindingTable globalTable, IReadOnlyList<FunctionInstance> instances)
        {
            var analyzer = new StateAnalyzer(globalTable);
            analyzer.WalkStatements(script.Statements);
            // An instance only other instances call is reached through them; this covers any left.
            foreach (var instance in instances)
                analyzer.LayoutOf(instance);
            var inputs = analyzer.BuildInputs();
            var fields = analyzer.ResolveSortFields(out var findings);
            return new Analysis(analyzer._global, inputs, fields, analyzer._reassigned, findings);
        }

        // ---------------------------------------------------------------------------------------------------------
        // Which built-ins keep state per call site

        /// <summary>
        /// True for a built-in that keeps state per call site. Every `ta.*()` function: the reference describes each
        /// over the source's last `length` bars or since an event (`ta.sma`, `ta.barssince`, `ta.valuewhen`,
        /// `ta.cum`, `ta.change` compares with the source's previous value), and TradingView's compiler warns that a
        /// `ta.*()` call in a local block "should be called on each calculation for consistency". `math.sum` ("sliding
        /// sum of last length values"), `fixnan` (replaces na with the previous nearest non-na value) and
        /// `timeframe.change` (true on the first bar of a new period, so it compares with its previous call) keep
        /// state the same way, and so do the v4 helpers of ta functions (`v4.rsi`, `v4.rma`, `v4.ema`, `v4.valuewhen`).
        /// Every `request.*()` call is a data request of its own.
        /// </summary>
        public static bool IsStateful(string function) =>
            function.StartsWith("ta.", StringComparison.Ordinal)
            || function.StartsWith("request.", StringComparison.Ordinal)
            || function is "math.sum" or "fixnan" or "timeframe.change" or "v4.rsi" or "v4.rma" or "v4.ema" or "v4.valuewhen";

        private static bool IsInput(string function) =>
            function == "input" || function.StartsWith("input.", StringComparison.Ordinal);

        // ---------------------------------------------------------------------------------------------------------
        // Walk

        /// <summary>The layout of an instance, walked on first use; null while it is being walked (Pine functions
        /// cannot be recursive, so this happens only on a script the binder rejected).</summary>
        /// <summary>[OWN-TA-VARIABLE] Whether a built-in variable has a state per call site in this function: ta.vwap and
        /// ta.accdist in every function, the other ta.* variables with a state in an exported one (measured, see the
        /// runtime's OwnTaVariable).</summary>
        internal static bool HasOwnState(string builtin, FunctionDefinition function) =>
            builtin is "ta.vwap" or "ta.accdist"
            || function.IsExport && builtin is "ta.nvi" or "ta.obv" or "ta.pvi" or "ta.pvt" or "ta.wad";

        private void Variable(Expression read)
        {
            if (_function is not null && _table[read]?.Target is string builtin && HasOwnState(builtin, _function))
                _current.Add(new StateSlot { Kind = StateSlotKind.BuiltinCall, Node = read, Name = builtin });
        }

        private StateLayout? LayoutOf(FunctionInstance instance)
        {
            if (_instanceLayouts.TryGetValue(instance, out var known))
                return known;
            _instanceLayouts[instance] = null;
            var layout = new StateLayout();
            var (savedTable, savedBody, savedCurrent, savedFunction) = (_table, _body, _current, _function);
            (_table, _body, _current, _function) = (instance.Table, layout, layout, instance.Function.Definition);
            try
            {
                WalkStatements(instance.Function.Definition.Body.Statements);
            }
            finally
            {
                (_table, _body, _current, _function) = (savedTable, savedBody, savedCurrent, savedFunction);
            }
            _instanceLayouts[instance] = layout;
            instance.State = layout;
            return layout;
        }

        private void WalkStatements(IEnumerable<Statement> statements)
        {
            foreach (var statement in statements)
                WalkStatement(statement);
        }

        private void WalkStatement(Statement statement)
        {
            switch (statement)
            {
                case VariableDeclaration d:
                    if (!d.IsTuple && d.Initializer is CallExpression initCall)
                        _assignedTo.TryAdd(initCall, d.Names[0]);
                    WalkExpression(d.Initializer);
                    if (d.Mode != DeclarationMode.None)
                        foreach (var symbol in _table.Declared(d))
                            VariableSlot(symbol, d);
                    break;
                case Reassignment r:
                    NoteReassigned(r.Target);
                    if (r.Value is CallExpression valueCall && r.Target is NameExpression target)
                        _assignedTo.TryAdd(valueCall, target.Name);
                    WalkExpression(r.Target, isTarget: true);
                    WalkExpression(r.Value);
                    break;
                case CompoundAssignment c:
                    NoteReassigned(c.Target);
                    WalkExpression(c.Target, isTarget: true);
                    WalkExpression(c.Value);
                    break;
                case ExpressionStatement e:
                    WalkExpression(e.Expression);
                    break;
                // Function, type and enum definitions hold no state themselves (a function's is walked per
                // instance); imports, break and continue none at all.
            }
        }

        private void NoteReassigned(Expression target)
        {
            if (target is NameExpression && _table[target]?.Target is VariableSymbol symbol)
                _reassigned.Add(symbol);
        }

        private void WalkBlock(Block? block)
        {
            if (block is not null)
                WalkStatements(block.Statements);
        }

        private void WalkExpression(Expression? expression, bool isTarget = false)
        {
            switch (expression)
            {
                case null:
                case LiteralExpression:
                    break;
                case NameExpression n:
                    Variable(n);
                    break;
                case MemberAccessExpression m:
                    Variable(m);
                    WalkExpression(m.Target, isTarget);
                    break;
                case HistoryExpression h:
                    WalkExpression(h.Target);
                    WalkExpression(h.Offset);
                    History(h);
                    break;
                case UnaryExpression u:
                    WalkExpression(u.Operand);
                    break;
                case BinaryExpression b:
                    WalkExpression(b.Left);
                    WalkExpression(b.Right);
                    break;
                case ConditionalExpression c:
                    WalkExpression(c.Condition);
                    WalkExpression(c.WhenTrue);
                    WalkExpression(c.WhenFalse);
                    break;
                case CallExpression c:
                    WalkCall(c);
                    break;
                case TupleExpression t:
                    foreach (var element in t.Elements)
                        WalkExpression(element);
                    break;
                case IfExpression i:
                    WalkExpression(i.Condition);
                    WalkBlock(i.Then);
                    WalkBlock(i.Else);
                    break;
                case ForToExpression f:
                    WalkExpression(f.From);
                    WalkExpression(f.To);
                    WalkExpression(f.Step);
                    if (f.CounterMode != DeclarationMode.None)
                        foreach (var symbol in _table.Declared(f))
                            VariableSlot(symbol, f);
                    WalkBlock(f.Body);
                    break;
                case ForInExpression f:
                    WalkExpression(f.Iterable);
                    if (f.CounterMode != DeclarationMode.None)
                        foreach (var symbol in _table.Declared(f))
                            VariableSlot(symbol, f);
                    WalkBlock(f.Body);
                    break;
                case WhileExpression w:
                    WalkExpression(w.Condition);
                    WalkBlock(w.Body);
                    break;
                case SwitchExpression s:
                    WalkExpression(s.Subject);
                    foreach (var switchCase in s.Cases)
                    {
                        WalkExpression(switchCase.Pattern);
                        WalkBlock(switchCase.Body);
                    }
                    break;
                case OnceExpression o:
                    _current.Add(new StateSlot { Kind = StateSlotKind.Once, Node = o, Name = "once" });
                    WalkExpression(o.Condition);
                    WalkBlock(o.Body);
                    break;
            }
        }

        private void WalkCall(CallExpression c)
        {
            WalkExpression(c.Callee);
            var target = _table[c]?.Target;
            var function = target as CatalogFunction;
            Expression? requested = null;
            if (function is not null && function.Name.StartsWith("request.", StringComparison.Ordinal))
                requested = ArgumentsOf(function, c).GetValueOrDefault("expression");
            foreach (var argument in c.Arguments)
                if (!ReferenceEquals(argument.Value, requested))
                    WalkExpression(argument.Value);

            switch (target)
            {
                case CatalogFunction f when IsStateful(f.Name):
                {
                    StateLayout? nested = null;
                    if (requested is not null)
                    {
                        nested = new StateLayout();
                        var saved = _current;
                        _current = nested;
                        try
                        {
                            WalkExpression(requested);
                        }
                        finally
                        {
                            _current = saved;
                        }
                    }
                    _current.Add(new StateSlot { Kind = StateSlotKind.BuiltinCall, Node = c, Name = f.Name, Function = f, Nested = nested });
                    break;
                }
                case CatalogFunction f when IsInput(f.Name):
                    if (_inputSeen.Add(c))
                        _inputCalls.Add((c, f, _table));
                    break;
                case CatalogFunction { ObjectParameters.Count: > 0 } f when f.Parameters.Any(p => p.Name == "sort_field"):
                    _sortCalls.Add((c, f, _table));
                    break;
                case CatalogFunction { Name: "max_bars_back" } f:
                    MaxBarsBack(f, c);
                    break;
                case FunctionInstance instance:
                    if (LayoutOf(instance) is { IsEmpty: false })
                        _current.Add(new StateSlot { Kind = StateSlotKind.UserCall, Node = c, Name = instance.Function.Name, Instance = instance });
                    break;
            }
        }

        /// <summary>The arguments of a built-in call by parameter name, matched as the binder matches them
        /// (positional in order, a variadic parameter takes the rest, then by name); the receiver of a method call is the
        /// first.</summary>
        private static Dictionary<string, Expression> ArgumentsOf(CatalogFunction f, CallExpression c, Expression? receiver = null)
        {
            var result = new Dictionary<string, Expression>(StringComparer.Ordinal);
            int next = 0;
            if (receiver is not null)
                result[f.Parameters[next++].Name] = receiver;
            foreach (var argument in c.Arguments)
            {
                if (argument.Name is not null)
                {
                    result.TryAdd(argument.Name, argument.Value);
                    continue;
                }
                if (next >= f.Parameters.Count)
                    break;
                var parameter = f.Parameters[next];
                result.TryAdd(parameter.Name, argument.Value);
                if (!parameter.Variadic)
                    next++;
            }
            return result;
        }

        // --- slots ------------------------------------------------------------------------------------------------

        /// <summary>The slot of a variable, in the layout of the body that declares it (a global's in the global
        /// layout, also when a function reads it).</summary>
        private StateSlot VariableSlot(VariableSymbol symbol, SyntaxNode node)
        {
            if (_variables.TryGetValue(symbol, out var slot))
                return slot;
            var layout = symbol.IsGlobal ? _global : _body;
            slot = layout.Add(new StateSlot { Kind = StateSlotKind.Variable, Node = symbol.Declaration, Name = symbol.Name, Variable = symbol, Mode = symbol.Mode });
            _variables[symbol] = slot;
            return slot;
        }

        private void History(HistoryExpression h)
        {
            var target = _table[h.Target];
            if (target is null)
                return;
            StateSlot slot;
            if (h.Target is NameExpression && target.Target is VariableSymbol symbol)
                slot = VariableSlot(symbol, h);
            else if (h.Target is NameExpression or MemberAccessExpression && target.Target is string builtin)
            {
                if (!_builtinHistory.TryGetValue(builtin, out slot!))
                    _builtinHistory[builtin] = slot = _global.Add(new StateSlot { Kind = StateSlotKind.BuiltinHistory, Node = h, Name = builtin });
            }
            else
                slot = _current.Add(new StateSlot { Kind = StateSlotKind.ExpressionHistory, Node = h, Name = ConstantFolder.Text(h.Target) });

            if (ConstantFolder.TryFold(h.Offset, _table, _globalTable, _reassigned, out var value) && value is long offset && offset >= 0)
                slot.Lookback = (int)Math.Min(Math.Max(slot.Lookback, offset), int.MaxValue);
            else
                slot.DynamicLookback = true;
        }

        /// <summary>`max_bars_back(var, num)` sizes the history buffer of a variable or built-in series
        /// (reference).</summary>
        private void MaxBarsBack(CatalogFunction f, CallExpression c)
        {
            var arguments = ArgumentsOf(f, c);
            if (arguments.GetValueOrDefault("var") is not { } variable || arguments.GetValueOrDefault("num") is not { } num)
                return;
            if (!ConstantFolder.TryFold(num, _table, _globalTable, _reassigned, out var value) || value is not long size || size < 0)
                return;
            StateSlot? slot = null;
            var info = _table[variable];
            if (variable is NameExpression && info?.Target is VariableSymbol symbol)
                slot = VariableSlot(symbol, c);
            else if (info?.Target is string builtin)
            {
                if (!_builtinHistory.TryGetValue(builtin, out slot))
                    _builtinHistory[builtin] = slot = _global.Add(new StateSlot { Kind = StateSlotKind.BuiltinHistory, Node = c, Name = builtin });
            }
            if (slot is not null)
                slot.Lookback = (int)Math.Min(Math.Max(slot.Lookback, size), int.MaxValue);
        }

        // ---------------------------------------------------------------------------------------------------------
        // Sorting and searching objects by a field

        /// <summary>
        /// The field array.sort(), array.sort_indices(), matrix.sort() and the binary searches compare on a collection of a
        /// user-defined type. User Manual v6, "Sorting arrays of user-defined types": `sort_field` is a const int field
        /// index (0 = the first field, the default) or a const string field name; the field is an int, a float or a string,
        /// another type is a compilation error. Run after the walk, when every reassigned variable is known.
        /// </summary>
        private Dictionary<(CallExpression, BindingTable), UserField> ResolveSortFields(out List<(SyntaxNode, DiagnosticSeverity, string)> findings)
        {
            var fields = new Dictionary<(CallExpression, BindingTable), UserField>();
            findings = new List<(SyntaxNode, DiagnosticSeverity, string)>();
            foreach (var (call, function, table) in _sortCalls)
            {
                var receiver = call.Callee is MemberAccessExpression m && table[m.Target] is not null ? m.Target : null;
                var arguments = ArgumentsOf(function, call, receiver);
                if (arguments.GetValueOrDefault("id") is not { } id || table[id]?.Type is not { Kind: TypeKind.Array or TypeKind.Matrix } collection
                    || collection.Arguments[0].Udt is not { } type)
                    continue;                             // an object of unknown type (an imported library's)
                object? which = 0L;
                if (arguments.GetValueOrDefault("sort_field") is { } written && !ConstantFolder.TryFold(written, table, _globalTable, _reassigned, out which))
                {
                    findings.Add((written, DiagnosticSeverity.Unsupported, $"the sort_field of {function.Name}() is a constant the compiler cannot evaluate"));
                    continue;
                }
                var field = which switch
                {
                    long index when index >= 0 && index < type.Fields.Count => type.Fields[(int)index],
                    string name => type.Field(name),
                    _ => null,
                };
                if (field is null)
                    findings.Add((call, DiagnosticSeverity.Error, $"{function.Name}(): '{type.Name}' has no field {(which is string s ? $"'{s}'" : which ?? "na")}"));
                else if (field.Type.Kind is not (TypeKind.Int or TypeKind.Float or TypeKind.String))
                    findings.Add((call, DiagnosticSeverity.Error, $"{function.Name}() compares int, float or string fields, and '{type.Name}.{field.Name}' is of type {field.Type}"));
                else if (arguments.GetValueOrDefault("val") is { } val && table[val]?.Type is { Kind: TypeKind.Int or TypeKind.Float or TypeKind.String } sought
                    && sought.IsNumeric != field.Type.IsNumeric)
                    findings.Add((val, DiagnosticSeverity.Error, $"{function.Name}() searches '{type.Name}.{field.Name}' of type {field.Type} for a value of type {sought}"));
                else
                    fields[(call, table)] = field;
            }
            return fields;
        }

        // ---------------------------------------------------------------------------------------------------------
        // Inputs manifest

        private IReadOnlyList<PineInput> BuildInputs()
        {
            var inputs = new List<PineInput>();
            var keys = new HashSet<string>(StringComparer.Ordinal);
            var ordered = _inputCalls.OrderBy(i => i.Call.Line).ThenBy(i => i.Call.Column).ToList();
            foreach (var (call, function, table) in ordered)
            {
                var arguments = ArgumentsOf(function, call);
                var info = table[call];
                arguments.TryGetValue("defval", out var defval);
                string? title = FoldString(arguments.GetValueOrDefault("title"), table);
                _assignedTo.TryGetValue(call, out var variable);
                int index = inputs.Count;
                string key = title ?? variable ?? $"input{index + 1}";
                if (!keys.Add(key))
                {
                    int n = 2;
                    while (!keys.Add($"{key} #{n}"))
                        n++;
                    key = $"{key} #{n}";
                }
                bool isSource = function.Name == "input.source" || function.Name == "input" && info?.Qualifier == Qualifier.Series;
                inputs.Add(new PineInput
                {
                    Index = index,
                    Key = key,
                    Function = function.Name,
                    Type = info?.Type ?? PineType.Any,
                    IsSource = isSource,
                    Title = title,
                    Variable = variable,
                    Default = defval is null ? null : InputValue(defval, table),
                    DefaultText = defval is null ? "" : ConstantFolder.Text(defval),
                    MinValue = FoldNumber(arguments.GetValueOrDefault("minval"), table),
                    MaxValue = FoldNumber(arguments.GetValueOrDefault("maxval"), table),
                    Step = FoldNumber(arguments.GetValueOrDefault("step"), table),
                    Options = arguments.GetValueOrDefault("options") is TupleExpression options
                        ? options.Elements.Select(e => InputValue(e, table) ?? ConstantFolder.Text(e)).ToList()
                        : null,
                    Group = FoldString(arguments.GetValueOrDefault("group"), table),
                    Inline = FoldString(arguments.GetValueOrDefault("inline"), table),
                    Tooltip = FoldString(arguments.GetValueOrDefault("tooltip"), table),
                    Confirm = arguments.GetValueOrDefault("confirm") is { } confirm
                        && ConstantFolder.TryFold(confirm, table, _globalTable, _reassigned, out var c) && c is true,
                    Call = call,
                });
            }
            return inputs;
        }

        /// <summary>An input's default or option as a value: a folded constant, else the name of a built-in series or
        /// color (`close`, `color.red`) or an enum member (its name); null when none of these.</summary>
        private object? InputValue(Expression e, BindingTable table, int depth = 0)
        {
            if (ConstantFolder.TryFold(e, table, _globalTable, _reassigned, out var value))
                return value is double d ? ConstantFolder.Embed(d) : value;
            var info = table[e];
            if (info?.Target is string builtin && e is NameExpression or MemberAccessExpression)
                return builtin;
            if (info?.Target is EnumType && e is MemberAccessExpression member)
                return member.Member;
            // A constant that names one of these (published: `NORMAL = size.normal`, then
            // `input.string(NORMAL, options = [AUTO, SMALL, NORMAL, LARGE])`).
            if (e is NameExpression && info?.Target is VariableSymbol { Kind: SymbolKind.Variable, Declaration: VariableDeclaration { IsTuple: false } declaration } symbol
                && info.Qualifier == Qualifier.Const && !_reassigned.Contains(symbol) && depth < 32)
                return InputValue(declaration.Initializer, symbol.IsGlobal ? _globalTable : table, depth + 1);
            return null;
        }

        private string? FoldString(Expression? e, BindingTable table) =>
            e is not null && ConstantFolder.TryFold(e, table, _globalTable, _reassigned, out var value) && value is string s ? s : null;

        private double? FoldNumber(Expression? e, BindingTable table)
        {
            if (e is null || !ConstantFolder.TryFold(e, table, _globalTable, _reassigned, out var value))
                return null;
            return value switch
            {
                long l => l,
                double d => d,
                _ => null,
            };
        }
    }
}
