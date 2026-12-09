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
    /// The request.*() call sites a requested context has to evaluate. TradingView's user manual (Concepts / Other
    /// timeframes and data, "Nested requests") describes nested requests as "request.*() calls that dynamically
    /// evaluate other request.*() calls that their expression arguments depend on": a requested context evaluates the
    /// requested expression and what it depends on, not the rest of the script. The runtime runs the whole script in
    /// a requested context except the global statements no request depends on (PineRuntime, Request.cs), so a call
    /// site whose value cannot reach an argument of any
    /// request.*() call is not evaluated there and reads na; this class finds the others, the call sites that feed a
    /// request.
    /// <para>
    /// It is a backward slice over the whole script that keeps everything that may matter:
    /// - the expression argument of every request.*() call is relevant (what a requested context evaluates); a
    ///   request.*() call in the relevant closure feeds a request, and then its other arguments and the conditions it
    ///   runs under are relevant too, since the requested context evaluates the call itself (the dashboard loop of
    ///   pynecore-strategies atr_fibonacci_trend_envelopes_bigbeluga_16toJPAD.pine requests four timeframes under
    ///   `barstate.islast`; the expression `[trend, inPocket]` depends on no request, so a requested context does not
    ///   request again);
    /// - a variable a relevant expression reads is relevant; every value assigned to it (declaration, `:=`, compound
    ///   assignment, tuple declaration, loop counter) is relevant, and so is every condition the assignment runs
    ///   under: the conditions of the enclosing `if` blocks, the subject and every pattern of an enclosing `switch`,
    ///   the whole of an enclosing loop (its `break` and `continue` decide which iterations assign), the condition of
    ///   an enclosing `once`;
    /// - a user function called in a relevant expression is relevant with the whole body of every instance; a
    ///   relevant parameter makes the arguments and conditions of every call of the function relevant;
    /// - objects (arrays, matrices, maps, objects of user types, drawings, chart points) are one store: once a
    ///   relevant expression reads a value of an object type (uses it: a variable read, an argument, the target of a
    ///   member access; the value of a declaration or `:=` only stores it, and storing an object is not reading the
    ///   store - whoever reads that variable reads it), every argument and condition of every call that takes
    ///   or returns an object, and every field assignment, is relevant - except a call of a built-in that only reads
    ///   an object and returns no object (array.sum, matrix.get, map.contains, line.get_price, ...: see
    ///   <see cref="PureReaders"/>), which changes nothing another expression reads (its value still reaches a closure
    ///   the usual way, through the variable it is assigned to);
    /// - the strategy's state is one store too: once a relevant expression reads a `strategy.*` variable or the
    ///   result of a `strategy.*` function, every argument and condition of every `strategy.*` call is relevant;
    /// - a user function runs with its whole body wherever it is called, so a call of a function that touches a store
    ///   the relevant code reads (directly or through the functions it calls) is relevant wherever it is.
    /// A request.*() call that appears in a relevant expression feeds a request.
    /// </para>
    /// <para>
    /// A requested context runs the statements of the global scope that hold an expression of the running closure;
    /// the others do not run there (TradingView does not evaluate them, so a runtime error in them must not stop the
    /// run). The running closure is built by the same rules from the relevant one and from every request.*() call site
    /// and every call of a user function that contains one, with their arguments and the conditions they run under, so
    /// that a call site runs in a requested context and records its expression's value there: a statement of the global scope
    /// that holds one of its expressions runs as a whole (all its expressions and blocks), a user function with its
    /// whole body, so everything that code reads belongs to it too, and so on until nothing changes. Code that runs
    /// there therefore computes what the whole script computes, except that a request.*() call reached only through
    /// the running closure does not feed a request and reads na. The run test's --evaluate-all-requests runs every
    /// statement and request there, and its outputs must be the same.
    /// </para>
    /// </summary>
    internal sealed class RequestFlow
    {
        private readonly record struct Control(Expression Node, BindingTable Table);

        private sealed record Assignment(IReadOnlyList<VariableSymbol> Targets, Expression? Value, BindingTable Table, Control[] Controls);

        private sealed record Call(CallExpression Node, BindingTable Table, Control[] Controls, FunctionInstance? Instance);

        private sealed record FieldWrite(Expression Target, Expression Value, BindingTable Table, Control[] Controls);

        private readonly List<Assignment> _assignments = new List<Assignment>();
        private readonly List<Call> _calls = new List<Call>();
        private readonly List<FieldWrite> _fieldWrites = new List<FieldWrite>();
        private readonly IReadOnlyList<FunctionInstance> _instances;
        private readonly List<Control> _controls = new List<Control>();
        private BindingTable _table;

        /// <summary>One closure: the expressions, variables and functions it holds and whether it reads the object store
        /// or the strategy's state.</summary>
        private sealed class Marks
        {
            public readonly HashSet<(Expression, BindingTable)> Expressions = new HashSet<(Expression, BindingTable)>();
            public readonly HashSet<VariableSymbol> Variables = new HashSet<VariableSymbol>(ReferenceEqualityComparer.Instance);
            public readonly HashSet<UserFunction> Functions = new HashSet<UserFunction>(ReferenceEqualityComparer.Instance);
            public bool Objects, Strategy;

            /// <summary>True for the relevant closure: a request.*() call in it feeds a request.</summary>
            public bool Feeds { get; init; }

            public int Stamp => Expressions.Count + Variables.Count + Functions.Count + (Objects ? 1 : 0) + (Strategy ? 2 : 0);
        }

        /// <summary>What may reach an argument of a request.*() call.</summary>
        private readonly Marks _relevant = new Marks { Feeds = true };

        /// <summary>What a requested context runs: the relevant closure and whatever the code it runs reads.</summary>
        private readonly Marks _running = new Marks();

        private readonly HashSet<CallExpression> _feeding = new HashSet<CallExpression>(ReferenceEqualityComparer.Instance);
        private readonly HashSet<UserFunction> _requesting = new HashSet<UserFunction>(ReferenceEqualityComparer.Instance);

        private RequestFlow(BindingTable global, IReadOnlyList<FunctionInstance> instances)
        {
            _table = global;
            _instances = instances;
        }

        /// <summary>What a requested context evaluates: the request.*() call sites whose value may reach an argument
        /// of a request.*() call, and the statements of the global scope it runs.</summary>
        internal sealed record Result(IReadOnlySet<CallExpression> Feeding, IReadOnlySet<Statement> Statements);

        internal static Result Analyze(ScriptNode script, BindingTable global, IReadOnlyList<FunctionInstance> instances)
        {
            var flow = new RequestFlow(global, instances);
            flow.CollectStatements(script.Statements);
            foreach (var instance in instances)
            {
                flow._table = instance.Table;
                flow.CollectStatements(instance.Function.Definition.Body.Statements);
            }
            flow.Solve(script.Statements, global);
            var statements = new HashSet<Statement>(ReferenceEqualityComparer.Instance);
            foreach (var statement in script.Statements)
                if (flow.Holds(statement, global))
                    statements.Add(statement);
            return new Result(flow._feeding, statements);
        }

        /// <summary>True when the statement holds an expression a requested context evaluates.</summary>
        private bool Holds(Statement statement, BindingTable table) => statement switch
        {
            VariableDeclaration d => Holds(d.Initializer, table),
            Reassignment r => Holds(r.Target, table) || Holds(r.Value, table),
            CompoundAssignment c => Holds(c.Target, table) || Holds(c.Value, table),
            ExpressionStatement e => Holds(e.Expression, table),
            _ => false,
        };

        private bool Holds(Block? block, BindingTable table) => block is not null && block.Statements.Any(s => Holds(s, table));

        private bool Holds(Expression? expression, BindingTable table)
        {
            if (expression is null)
                return false;
            if (_relevant.Expressions.Contains((expression, table)) || _running.Expressions.Contains((expression, table)))
                return true;
            return expression switch
            {
                MemberAccessExpression m => Holds(m.Target, table),
                HistoryExpression h => Holds(h.Target, table) || Holds(h.Offset, table),
                UnaryExpression u => Holds(u.Operand, table),
                BinaryExpression b => Holds(b.Left, table) || Holds(b.Right, table),
                ConditionalExpression c => Holds(c.Condition, table) || Holds(c.WhenTrue, table) || Holds(c.WhenFalse, table),
                CallExpression c => Holds(c.Callee, table) || c.Arguments.Any(a => Holds(a.Value, table)),
                TupleExpression t => t.Elements.Any(e => Holds(e, table)),
                IfExpression i => Holds(i.Condition, table) || Holds(i.Then, table) || Holds(i.Else, table),
                ForToExpression f => Holds(f.From, table) || Holds(f.To, table) || Holds(f.Step, table) || Holds(f.Body, table),
                ForInExpression f => Holds(f.Iterable, table) || Holds(f.Body, table),
                WhileExpression w => Holds(w.Condition, table) || Holds(w.Body, table),
                SwitchExpression s => Holds(s.Subject, table) || s.Cases.Any(c => Holds(c.Pattern, table) || Holds(c.Body, table)),
                OnceExpression o => Holds(o.Condition, table) || Holds(o.Body, table),
                _ => false,
            };
        }

        // ---------------------------------------------------------------------------------------------------------
        // Collect: the assignments, calls and field assignments of every body with the conditions they run under

        private void CollectStatements(IEnumerable<Statement> statements)
        {
            foreach (var statement in statements)
                CollectStatement(statement);
        }

        private void CollectBlock(Block? block)
        {
            if (block is not null)
                CollectStatements(block.Statements);
        }

        private void CollectStatement(Statement statement)
        {
            switch (statement)
            {
                case VariableDeclaration d:
                    _assignments.Add(new Assignment(_table.Declared(d), d.Initializer, _table, _controls.ToArray()));
                    Collect(d.Initializer);
                    break;
                case Reassignment r:
                    Assign(r.Target, r.Value);
                    break;
                case CompoundAssignment c:
                    Assign(c.Target, c.Value);
                    break;
                case ExpressionStatement e:
                    Collect(e.Expression);
                    break;
            }
        }

        private void Assign(Expression target, Expression value)
        {
            if (_table[target]?.Target is VariableSymbol symbol && target is NameExpression)
                _assignments.Add(new Assignment(new[] { symbol }, value, _table, _controls.ToArray()));
            else
                _fieldWrites.Add(new FieldWrite(target, value, _table, _controls.ToArray()));
            Collect(target);
            Collect(value);
        }

        private void Collect(Expression? expression)
        {
            switch (expression)
            {
                case null:
                case LiteralExpression:
                case NameExpression:
                    break;
                case MemberAccessExpression m:
                    Collect(m.Target);
                    break;
                case HistoryExpression h:
                    Collect(h.Target);
                    Collect(h.Offset);
                    break;
                case UnaryExpression u:
                    Collect(u.Operand);
                    break;
                case BinaryExpression b:
                    Collect(b.Left);
                    Collect(b.Right);
                    break;
                case ConditionalExpression c:
                    Collect(c.Condition);
                    Collect(c.WhenTrue);
                    Collect(c.WhenFalse);
                    break;
                case CallExpression c:
                {
                    var instance = _table[c]?.Target as FunctionInstance;
                    _calls.Add(new Call(c, _table, _controls.ToArray(), instance));
                    Collect(c.Callee);
                    foreach (var argument in c.Arguments)
                        Collect(argument.Value);
                    break;
                }
                case TupleExpression t:
                    foreach (var element in t.Elements)
                        Collect(element);
                    break;
                case IfExpression i:
                    Collect(i.Condition);
                    Under(i.Condition, () =>
                    {
                        CollectBlock(i.Then);
                        CollectBlock(i.Else);
                    });
                    break;
                case ForToExpression f:
                    Collect(f.From);
                    Collect(f.To);
                    Collect(f.Step);
                    _assignments.Add(new Assignment(_table.Declared(f), f, _table, _controls.ToArray()));
                    Under(f, () => CollectBlock(f.Body));
                    break;
                case ForInExpression f:
                    Collect(f.Iterable);
                    _assignments.Add(new Assignment(_table.Declared(f), f, _table, _controls.ToArray()));
                    Under(f, () => CollectBlock(f.Body));
                    break;
                case WhileExpression w:
                    Collect(w.Condition);
                    Under(w, () => CollectBlock(w.Body));
                    break;
                case SwitchExpression s:
                    Collect(s.Subject);
                    foreach (var switchCase in s.Cases)
                        Collect(switchCase.Pattern);
                    Under(s, () =>
                    {
                        foreach (var switchCase in s.Cases)
                            CollectBlock(switchCase.Body);
                    });
                    break;
                case OnceExpression o:
                    Collect(o.Condition);
                    Under(o.Condition, () => CollectBlock(o.Body));
                    break;
            }
        }

        /// <summary>Collects with <paramref name="control"/> as a condition of what runs inside: an if or once condition,
        /// a switch (its subject and patterns), or a whole loop (its header and body).</summary>
        private void Under(Expression? control, Action body)
        {
            if (control is null)
            {
                body();
                return;
            }
            _controls.Add(new Control(control, _table));
            try
            {
                body();
            }
            finally
            {
                _controls.RemoveAt(_controls.Count - 1);
            }
        }

        // ---------------------------------------------------------------------------------------------------------
        // Solve: mark until nothing changes

        private void Solve(IReadOnlyList<Statement> globalStatements, BindingTable global)
        {
            // Functions that contain a request.*() call, directly or through the functions they call.
            foreach (var call in _calls)
                if (IsRequest(call))
                    foreach (var instance in Callers(call))
                        _requesting.Add(instance.Function);
            Spread(_requesting);

            // Functions that touch the object store or the strategy's state, directly or through the functions they
            // call: a call of one changes what other code reads, whatever its arguments and result.
            var touchesObjects = new HashSet<UserFunction>(ReferenceEqualityComparer.Instance);
            var touchesStrategy = new HashSet<UserFunction>(ReferenceEqualityComparer.Instance);
            foreach (var call in _calls)
                foreach (var instance in Callers(call))
                {
                    if (TouchesObjects(call))
                        touchesObjects.Add(instance.Function);
                    if (IsStrategy(call))
                        touchesStrategy.Add(instance.Function);
                }
            foreach (var w in _fieldWrites)
                foreach (var instance in _instances)
                    if (ReferenceEquals(instance.Table, w.Table))
                        touchesObjects.Add(instance.Function);
            Spread(touchesObjects);
            Spread(touchesStrategy);

            // The relevant closure: what the requested expressions depend on; a feeding call adds its other
            // arguments and conditions (Close).
            foreach (var call in _calls)
                foreach (var expression in ExpressionArguments(call))
                    Mark(expression, call.Table, _relevant);
            Close(_relevant, touchesObjects, touchesStrategy, null, null);

            // The running closure: a global statement that holds an expression of either closure runs as a whole in
            // a requested context, and a user function runs with its whole body, so everything they read must have the
            // values the whole script gives it; every request.*() call site runs there too, to record its expression's
            // value. A request.*() call it reaches only this way does not feed a request.
            foreach (var function in _relevant.Functions)
                MarkFunction(function, _running);
            foreach (var call in _calls)
                if (IsRequest(call) || call.Instance is { } instance && _requesting.Contains(instance.Function))
                    MarkCall(call, _running);
            Close(_running, touchesObjects, touchesStrategy, globalStatements, global);
        }

        /// <summary>The instances whose body holds the call.</summary>
        private IEnumerable<FunctionInstance> Callers(Call call) => _instances.Where(i => ReferenceEquals(i.Table, call.Table));

        /// <summary>Adds the functions that call one of the set's functions, until nothing changes.</summary>
        private void Spread(HashSet<UserFunction> functions)
        {
            for (bool more = true; more;)
            {
                more = false;
                foreach (var call in _calls)
                    if (call.Instance is { } callee && functions.Contains(callee.Function))
                        foreach (var instance in Callers(call))
                            if (functions.Add(instance.Function))
                                more = true;
            }
        }

        private void Close(Marks m, HashSet<UserFunction> touchesObjects, HashSet<UserFunction> touchesStrategy,
            IReadOnlyList<Statement>? globalStatements, BindingTable? global)
        {
            int stamp = -1;
            while (stamp != m.Stamp)
            {
                stamp = m.Stamp;
                if (globalStatements is not null)
                    foreach (var statement in globalStatements)
                        if (Holds(statement, global!))
                            MarkStatements(new[] { statement }, global!, m);
                foreach (var a in _assignments)
                    if (a.Targets.Any(m.Variables.Contains))
                    {
                        Mark(a.Value, a.Table, m, consumed: false);
                        MarkControls(a.Controls, m);
                    }
                foreach (var call in _calls)
                {
                    // A feeding request.*() call is evaluated in the requested context: its symbol, timeframe and the
                    // rest, and the conditions it runs under, must have their values there.
                    if (m.Feeds && IsRequest(call) && _feeding.Contains(call.Node))
                        MarkCall(call, m);
                    if (call.Instance is { } instance && ParameterRelevant(instance.Function, m)
                        || m.Objects && TouchesObjects(call)
                        || m.Strategy && IsStrategy(call))
                        MarkCall(call, m);
                    // A function runs as a whole wherever it is called, so a call of one that changes a store the
                    // closure reads belongs to it.
                    if (call.Instance is { } callee
                        && (m.Objects && touchesObjects.Contains(callee.Function) || m.Strategy && touchesStrategy.Contains(callee.Function)))
                    {
                        Mark(call.Node, call.Table, m);
                        MarkControls(call.Controls, m);
                    }
                }
                if (m.Objects)
                    foreach (var w in _fieldWrites)
                    {
                        Mark(w.Target, w.Table, m);
                        Mark(w.Value, w.Table, m);
                        MarkControls(w.Controls, m);
                    }
            }
        }

        private static bool IsStrategy(Call call) =>
            call.Table[call.Node]?.Target is CatalogFunction f && f.Name.StartsWith("strategy.", StringComparison.Ordinal);

        private static bool IsRequest(Call call) =>
            call.Table[call.Node]?.Target is CatalogFunction f && f.Name.StartsWith("request.", StringComparison.Ordinal);

        /// <summary>The arguments a requested context evaluates: `expression` of request.security(),
        /// request.security_lower_tf() and request.seed() (the third parameter of each in the reference); the other
        /// request.*() functions request no expression of the script.</summary>
        private static IEnumerable<Expression> ExpressionArguments(Call call)
        {
            if (call.Table[call.Node]?.Target is not CatalogFunction { Name: "request.security" or "request.security_lower_tf" or "request.seed" })
                yield break;
            int position = 0;
            foreach (var argument in call.Node.Arguments)
                if (argument.Name is null ? position++ == 2 : argument.Name == "expression")
                    yield return argument.Value;
        }

        private static bool ParameterRelevant(UserFunction function, Marks m)
        {
            foreach (var instance in function.Instances)
                foreach (var parameter in function.Definition.Parameters)
                    foreach (var symbol in instance.Table.Declared(parameter))
                        if (m.Variables.Contains(symbol))
                            return true;
            return false;
        }

        /// <summary>
        /// Built-ins that take an object only to read it, return a value of it that is not an object, and change no
        /// object (the reference manual's descriptions of each: "Returns ..." with no modification of the array, matrix
        /// or map passed; the drawing getters below by their prefix). A call of one does not touch the store; with an
        /// object result (array.get of an array of lines, say) it counts as one that does.
        /// </summary>
        private static readonly HashSet<string> PureReaders = new HashSet<string>(StringComparer.Ordinal)
        {
            "na",
            "array.avg", "array.binary_search", "array.binary_search_leftmost", "array.binary_search_rightmost",
            "array.covariance", "array.every", "array.first", "array.get", "array.includes", "array.indexof", "array.join",
            "array.last", "array.lastindexof", "array.max", "array.median", "array.min", "array.mode",
            "array.percentile_linear_interpolation", "array.percentile_nearest_rank", "array.percentrank", "array.range",
            "array.size", "array.some", "array.stdev", "array.sum", "array.variance",
            "matrix.avg", "matrix.columns", "matrix.det", "matrix.elements_count", "matrix.get", "matrix.is_antidiagonal",
            "matrix.is_antisymmetric", "matrix.is_binary", "matrix.is_diagonal", "matrix.is_identity", "matrix.is_square",
            "matrix.is_stochastic", "matrix.is_symmetric", "matrix.is_triangular", "matrix.is_zero", "matrix.max",
            "matrix.median", "matrix.min", "matrix.mode", "matrix.rank", "matrix.rows", "matrix.trace",
            "map.contains", "map.get", "map.size",
        };

        private static readonly string[] PureReaderPrefixes = { "line.get_", "label.get_", "box.get_", "linefill.get_" };

        private static bool IsPureReader(Call call) =>
            call.Table[call.Node] is { Target: CatalogFunction f } info && !IsObject(info.Type)
            && (PureReaders.Contains(f.Name) || PureReaderPrefixes.Any(prefix => f.Name.StartsWith(prefix, StringComparison.Ordinal)));

        private bool TouchesObjects(Call call)
        {
            var table = call.Table;
            if (IsPureReader(call))
                return false;
            if (IsObject(table[call.Node]?.Type))
                return true;
            if (call.Node.Callee is MemberAccessExpression m && IsObject(table[m.Target]?.Type))
                return true;
            return call.Node.Arguments.Any(a => IsObject(table[a.Value]?.Type));
        }

        /// <summary>A type whose values are references into the store: collections, objects of user types,
        /// drawings and chart points; a type the binder could not resolve counts as one.</summary>
        private static bool IsObject(PineType? type) => type is not null && type.Kind switch
        {
            TypeKind.Array or TypeKind.Matrix or TypeKind.Map or TypeKind.Udt or TypeKind.Any => true,
            TypeKind.Named => type.Name is "line" or "label" or "box" or "table" or "linefill" or "polyline" or "chart.point",
            TypeKind.Tuple => type.Elements.Any(e => IsObject(e.Type)),
            _ => false,
        };

        private void MarkCall(Call call, Marks m)
        {
            Mark(call.Node.Callee, call.Table, m);
            foreach (var argument in call.Node.Arguments)
                Mark(argument.Value, call.Table, m);
            MarkControls(call.Controls, m);
        }

        private void MarkControls(Control[] controls, Marks m)
        {
            foreach (var control in controls)
            {
                if (control.Node is not SwitchExpression s)
                {
                    Mark(control.Node, control.Table, m);
                    continue;
                }
                Mark(s.Subject, control.Table, m);
                foreach (var switchCase in s.Cases)
                    Mark(switchCase.Pattern, control.Table, m);
            }
        }

        private void MarkFunction(UserFunction function, Marks m)
        {
            if (!m.Functions.Add(function))
                return;
            foreach (var instance in function.Instances)
                MarkStatements(instance.Function.Definition.Body.Statements, instance.Table, m);
        }

        private void MarkStatements(IEnumerable<Statement> statements, BindingTable table, Marks m)
        {
            foreach (var statement in statements)
                switch (statement)
                {
                    case VariableDeclaration d:
                        Mark(d.Initializer, table, m, consumed: false);
                        break;
                    case Reassignment r:
                        Mark(r.Target, table, m, consumed: false);
                        Mark(r.Value, table, m, consumed: false);
                        break;
                    case CompoundAssignment c:
                        Mark(c.Target, table, m);
                        Mark(c.Value, table, m);
                        break;
                    case ExpressionStatement e:
                        Mark(e.Expression, table, m);
                        break;
                }
        }

        private void MarkBlock(Block? block, BindingTable table, Marks m)
        {
            if (block is not null)
                MarkStatements(block.Statements, table, m);
        }

        /// <summary>Adds an expression to a closure: the variables it reads, the functions it calls, the request.*()
        /// calls in it (feeding a request when the closure is the relevant one), and whether it reads the object store
        /// or the strategy's state. <paramref name="consumed"/> is false for the value of a declaration or `:=` and the
        /// target of a `:=`: an object there is stored, not read (its parts are still read).</summary>
        private void Mark(Expression? expression, BindingTable table, Marks m, bool consumed = true)
        {
            if (expression is null || !m.Expressions.Add((expression, table)))
                return;
            var info = table[expression];
            if (consumed && IsObject(info?.Type))
                m.Objects = true;
            switch (info?.Target)
            {
                case VariableSymbol symbol when expression is NameExpression:
                    m.Variables.Add(symbol);
                    break;
                case string builtin when builtin.StartsWith("strategy.", StringComparison.Ordinal):
                    m.Strategy = true;
                    break;
            }
            switch (expression)
            {
                case MemberAccessExpression ma:
                    Mark(ma.Target, table, m);
                    break;
                case HistoryExpression h:
                    Mark(h.Target, table, m);
                    Mark(h.Offset, table, m);
                    break;
                case UnaryExpression u:
                    Mark(u.Operand, table, m);
                    break;
                case BinaryExpression b:
                    Mark(b.Left, table, m);
                    Mark(b.Right, table, m);
                    break;
                case ConditionalExpression c:
                    Mark(c.Condition, table, m);
                    Mark(c.WhenTrue, table, m);
                    Mark(c.WhenFalse, table, m);
                    break;
                case CallExpression c:
                    switch (info?.Target)
                    {
                        case CatalogFunction f when f.Name.StartsWith("request.", StringComparison.Ordinal):
                            if (m.Feeds)
                                _feeding.Add(c);
                            break;
                        case CatalogFunction f when f.Name.StartsWith("strategy.", StringComparison.Ordinal):
                            m.Strategy = true;
                            break;
                        case FunctionInstance instance:
                            MarkFunction(instance.Function, m);
                            break;
                    }
                    Mark(c.Callee, table, m);
                    foreach (var argument in c.Arguments)
                        Mark(argument.Value, table, m);
                    break;
                case TupleExpression t:
                    foreach (var element in t.Elements)
                        Mark(element, table, m);
                    break;
                case IfExpression i:
                    Mark(i.Condition, table, m);
                    MarkBlock(i.Then, table, m);
                    MarkBlock(i.Else, table, m);
                    break;
                case ForToExpression f:
                    Mark(f.From, table, m);
                    Mark(f.To, table, m);
                    Mark(f.Step, table, m);
                    MarkBlock(f.Body, table, m);
                    break;
                case ForInExpression f:
                    Mark(f.Iterable, table, m);
                    MarkBlock(f.Body, table, m);
                    break;
                case WhileExpression w:
                    Mark(w.Condition, table, m);
                    MarkBlock(w.Body, table, m);
                    break;
                case SwitchExpression s:
                    Mark(s.Subject, table, m);
                    foreach (var switchCase in s.Cases)
                    {
                        Mark(switchCase.Pattern, table, m);
                        MarkBlock(switchCase.Body, table, m);
                    }
                    break;
                case OnceExpression o:
                    Mark(o.Condition, table, m);
                    MarkBlock(o.Body, table, m);
                    break;
            }
        }
    }
}
