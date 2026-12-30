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
    /// What a requested context evaluates for each request.security() and request.security_lower_tf() call site.
    /// TradingView's user manual (Concepts / Other timeframes and data) describes the evaluation. Section "Declared
    /// variables": "When using a declared variable as the expression argument, the function call duplicates all
    /// preceding code that determines the assigned value or reference", and "the function only duplicates code that
    /// affects the variable before the call. It cannot copy any subsequent code following the call" (its example
    /// requests `var int counter` on the chart's own context before `counter += 1`; the requested value "has a
    /// consistent value of 0"). Section "Dynamic requests": scripts "can call request.*() functions directly within the
    /// scopes of conditional structures and loops, meaning that each request.*() instance in the code can activate zero,
    /// one, or several times on each script execution", while "a request.*() call's evaluated expression cannot depend
    /// on" the variables of a loop. So each call site's expression is a computation of its own: it is evaluated on every
    /// bar of the requested context, with the code before the call that it depends on, whether or not the call itself
    /// runs on that bar, and also when the requested context is the requesting one.
    /// <para>
    /// For each call site this class finds that code, a backward slice over the script that keeps everything that may
    /// matter:
    /// - the requested expression is relevant; a request.*() call in the relevant code is evaluated in the requested
    ///   context too (a nested request, section "Nested requests"), so its other arguments and the conditions it runs
    ///   under are relevant as well;
    /// - a variable a relevant expression reads is relevant; every value assigned to it (declaration, `:=`, compound
    ///   assignment, tuple declaration, loop counter) is relevant, and so is every condition the assignment runs
    ///   under: the conditions of the enclosing `if` blocks, the subject and every pattern of an enclosing `switch`,
    ///   the whole of an enclosing loop (its `break` and `continue` decide which iterations assign), the condition of
    ///   an enclosing `once`;
    /// - a user function called in a relevant expression is relevant with the whole body of every instance (that call's
    ///   arguments are part of the expression); for the functions that hold the call site, a relevant parameter of an
    ///   instance makes its argument (or default) and the conditions of every call of that instance relevant
    ///   (<see cref="MarkRelevantArguments"/>);
    /// - objects (arrays, matrices, maps, objects of user types, drawings, chart points) are one store: once a
    ///   relevant expression reads a value of an object type (uses it: a variable read, an argument, the target of a
    ///   member access; the value of a declaration or `:=` only stores it, and storing an object is not reading the
    ///   store - whoever reads that variable reads it), every argument and condition of every call that takes
    ///   or returns an object, and every field assignment, is relevant - except a call of a built-in that only reads
    ///   an object and returns no object (array.sum, matrix.get, map.contains, line.get_price, ...: see
    ///   <see cref="PureReaders"/>), which changes nothing another expression reads;
    /// - the strategy's state is one store too: once a relevant expression reads a `strategy.*` variable or the
    ///   result of a `strategy.*` function, every argument and condition of every `strategy.*` call is relevant;
    /// - a user function runs with its whole body wherever it is called, so a call of a function that touches a store
    ///   the relevant code reads (directly or through the functions it calls) is relevant wherever it is;
    /// - only code before the call counts: the global statements before the one that holds the call (and that one
    ///   where the call is evaluated in it, below); code in the bodies of user functions counts whole.
    /// A requested context runs the global statements that hold code of the slice, each as a whole (all its expressions
    /// and blocks), and the user functions with their whole bodies, so everything that code reads belongs to the
    /// slice too, and so on until nothing changes.
    /// </para>
    /// <para>
    /// A call site in the global scope whose expression reads only global variables and holds no block is evaluated
    /// apart: the generated code evaluates the expression before the global statement that holds the call, on every
    /// bar of a requested context for it, and the call reads that value. Any other call site (in the body of a user
    /// function, or reading variables of a block) evaluates its expression where the call runs, in its statement; the
    /// runtime refuses a value of a bar on which it did not run (TradingView would have one), and the plan refuses the
    /// call site when code after the call in that statement writes what its slice reads (TradingView's copy would not
    /// have it); for a call site in a function, each global call of the function is checked with its own slice (its
    /// own arguments) against the code after it up to the last call (<see cref="CallerDisturbed"/>).
    /// </para>
    /// <para>
    /// Call sites whose slices do not disturb each other share a requested context per target (a group): no statement
    /// the group runs after a member's call site writes what that member's slice reads, and no member's expression
    /// changes a store; no two members name different fixed targets (<see cref="SameFixedTarget"/>); and when the slices
    /// evaluate request call sites, those and the members name one fixed target (<see cref="OneTarget"/>). The run test's --evaluate-all-requests gives every call site a context of its own that runs
    /// every global statement before its call, and every request in it; its outputs must be the same.
    /// </para>
    /// </summary>
    internal sealed class RequestFlow
    {
        private readonly record struct Control(Expression Node, BindingTable Table);

        /// <summary>An assignment; <paramref name="Position"/> is the index of the global statement that holds it, -1 in
        /// the body of a user function; <paramref name="At"/> is where it is in the source.</summary>
        private sealed record Assignment(IReadOnlyList<VariableSymbol> Targets, Expression? Value, BindingTable Table, Control[] Controls, int Position, SyntaxNode At);

        private sealed record Call(CallExpression Node, BindingTable Table, Control[] Controls, FunctionInstance? Instance, int Position);

        private sealed record FieldWrite(Expression Target, Expression Value, BindingTable Table, Control[] Controls, int Position);

        private readonly List<Assignment> _assignments = new List<Assignment>();
        private readonly List<Call> _calls = new List<Call>();
        private readonly List<FieldWrite> _fieldWrites = new List<FieldWrite>();
        private readonly IReadOnlyList<FunctionInstance> _instances;
        private readonly List<Control> _controls = new List<Control>();
        private readonly BindingTable _global;
        private BindingTable _table;
        private int _position = -1;
        private bool _asTheyRun;

        /// <summary>The calls inside the expression of a request, and how many such expressions are being collected.</summary>
        private readonly HashSet<(CallExpression, BindingTable)> _nested = new HashSet<(CallExpression, BindingTable)>();
        private int _requesting;

        /// <summary>Functions that touch the object store or the strategy's state, directly or through the functions
        /// they call: a call of one changes what other code reads, whatever its arguments and result.</summary>
        private readonly HashSet<UserFunction> _touchesObjects = new HashSet<UserFunction>(ReferenceEqualityComparer.Instance);
        private readonly HashSet<UserFunction> _touchesStrategy = new HashSet<UserFunction>(ReferenceEqualityComparer.Instance);

        private readonly Dictionary<FunctionInstance, (int Min, int Max)> _instancePositions =
            new Dictionary<FunctionInstance, (int Min, int Max)>(ReferenceEqualityComparer.Instance);

        /// <summary>One closure: the expressions, variables and functions it holds and whether it reads the object store
        /// or the strategy's state.</summary>
        private sealed class Marks
        {
            public readonly HashSet<(Expression, BindingTable)> Expressions = new HashSet<(Expression, BindingTable)>();
            public readonly HashSet<VariableSymbol> Variables = new HashSet<VariableSymbol>(ReferenceEqualityComparer.Instance);
            public readonly HashSet<UserFunction> Functions = new HashSet<UserFunction>(ReferenceEqualityComparer.Instance);
            /// <summary>The request.*() calls in the closure (recorded when <see cref="Feeds"/>).</summary>
            public readonly HashSet<(CallExpression, BindingTable)> Requests = new HashSet<(CallExpression, BindingTable)>();
            public bool Objects, Strategy;

            /// <summary>True for a relevant closure: a request.*() call in it is evaluated in the requested context.</summary>
            public bool Feeds { get; init; }

            /// <summary>The last global statement whose code the closure may hold; code in function bodies always.</summary>
            public int Limit { get; init; } = int.MaxValue;

            /// <summary>Which calls a relevant parameter makes relevant: null for every call of the function (the code a
            /// context runs). A relevant closure follows parameters only into the calls of the functions that hold the
            /// call site (directly or through other functions): any other function is relevant only where relevant code
            /// calls it, and that call's arguments are marked with it. One caller's slice
            /// (<see cref="CallerDisturbed"/>) follows only the calls on that caller's way to the call site.</summary>
            public Func<Call, bool>? Through { get; init; }

            public bool Allows(int position) => position <= Limit;

            public int Stamp => Expressions.Count + Variables.Count + Functions.Count + (Objects ? 1 : 0) + (Strategy ? 2 : 0);
        }

        /// <summary>The slice of one call site.</summary>
        private sealed class SiteFlow
        {
            public required Call Call { get; init; }
            /// <summary>The global statement that holds the call (for a call in a function: the last one that calls it);
            /// -1 when nothing calls it.</summary>
            public int Position = -1;
            /// <summary>The last global statement the slice may run.</summary>
            public int Limit = -1;
            public bool Evaluated, Exclusive;
            public string? Refusal;
            public HashSet<VariableSymbol> Variables = new HashSet<VariableSymbol>(ReferenceEqualityComparer.Instance);
            public bool Objects, Strategy;
            public SortedSet<int> Statements = new SortedSet<int>();
            public HashSet<(CallExpression, BindingTable)> Requests = new HashSet<(CallExpression, BindingTable)>();
        }

        /// <summary>What the global statement at one index writes: variables, the object store, the strategy's state.</summary>
        private sealed class StatementWrites
        {
            public readonly HashSet<VariableSymbol> Variables = new HashSet<VariableSymbol>(ReferenceEqualityComparer.Instance);
            public bool Objects, Strategy;
        }

        private RequestFlow(BindingTable global, IReadOnlyList<FunctionInstance> instances)
        {
            _global = global;
            _table = global;
            _instances = instances;
        }

        /// <summary>A call site of request.security() or request.security_lower_tf(): its number in the plan, whether
        /// its expression is evaluated apart (before its statement, on every bar of a requested context) and whether the
        /// generated code registers its request there too (<see cref="RegistersApart"/>).</summary>
        internal sealed record Site(int Number, bool Evaluated, bool Registers);

        /// <summary>The plan of the requested contexts: per call site its group (the call sites that share a requested
        /// context per target), the last global statement its own context runs (for --evaluate-all-requests) and a
        /// reason when it is refused; per group the global statements it runs, its members and the request call sites
        /// its members' slices evaluate.</summary>
        internal sealed class Result
        {
            public required int StatementCount { get; init; }
            public required IReadOnlyDictionary<(CallExpression, BindingTable), Site> Sites { get; init; }
            public required IReadOnlyList<int[]> GroupStatements { get; init; }
            public required IReadOnlyList<int[]> GroupSites { get; init; }
            public required IReadOnlyList<int[]> GroupFeeding { get; init; }
            public required int[] SiteGroup { get; init; }
            public required int[] SiteLimit { get; init; }
            public required string?[] SiteRefusal { get; init; }
            /// <summary>Per call site: how its request gets known (<see cref="RequestReach"/>), whether it passes
            /// calc_bars_count and whether it names the symbol and the timeframe of the context it runs in.</summary>
            public required int[] SiteReach { get; init; }
            public required bool[] SiteCounted { get; init; }
            public required bool[] SiteOwn { get; init; }
            /// <summary>True in a v5 script with dynamic requests: nothing is known before a request runs.</summary>
            public required bool AsTheyRun { get; init; }
        }

        internal static Result Analyze(ScriptNode script, BindingTable global, IReadOnlyList<FunctionInstance> instances,
            IReadOnlySet<VariableSymbol> reassigned, bool asTheyRun)
        {
            var flow = new RequestFlow(global, instances) { _asTheyRun = asTheyRun };
            for (int k = 0; k < script.Statements.Count; k++)
            {
                flow._position = k;
                flow.CollectStatement(script.Statements[k]);
            }
            flow._position = -1;
            foreach (var instance in instances)
            {
                flow._table = instance.Table;
                flow.CollectStatements(instance.Function.Definition.Body.Statements);
            }
            flow._table = global;
            return flow.Solve(script.Statements, RequestReach.Of(script, global, reassigned), new RequestUse(script, global));
        }

        /// <summary>True when the statement holds an expression of one of the closures.</summary>
        private bool Holds(Statement statement, BindingTable table, Marks a, Marks? b) => statement switch
        {
            VariableDeclaration d => Holds(d.Initializer, table, a, b),
            Reassignment r => Holds(r.Target, table, a, b) || Holds(r.Value, table, a, b),
            CompoundAssignment c => Holds(c.Target, table, a, b) || Holds(c.Value, table, a, b),
            ExpressionStatement e => Holds(e.Expression, table, a, b),
            _ => false,
        };

        private bool Holds(Block? block, BindingTable table, Marks a, Marks? b) => block is not null && block.Statements.Any(s => Holds(s, table, a, b));

        private bool Holds(Expression? expression, BindingTable table, Marks a, Marks? b)
        {
            if (expression is null)
                return false;
            if (a.Expressions.Contains((expression, table)) || b is not null && b.Expressions.Contains((expression, table)))
                return true;
            return expression switch
            {
                MemberAccessExpression m => Holds(m.Target, table, a, b),
                HistoryExpression h => Holds(h.Target, table, a, b) || Holds(h.Offset, table, a, b),
                UnaryExpression u => Holds(u.Operand, table, a, b),
                BinaryExpression x => Holds(x.Left, table, a, b) || Holds(x.Right, table, a, b),
                ConditionalExpression c => Holds(c.Condition, table, a, b) || Holds(c.WhenTrue, table, a, b) || Holds(c.WhenFalse, table, a, b),
                CallExpression c => Holds(c.Callee, table, a, b) || c.Arguments.Any(x => Holds(x.Value, table, a, b)),
                TupleExpression t => t.Elements.Any(e => Holds(e, table, a, b)),
                IfExpression i => Holds(i.Condition, table, a, b) || Holds(i.Then, table, a, b) || Holds(i.Else, table, a, b),
                ForToExpression f => Holds(f.From, table, a, b) || Holds(f.To, table, a, b) || Holds(f.Step, table, a, b) || Holds(f.Body, table, a, b),
                ForInExpression f => Holds(f.Iterable, table, a, b) || Holds(f.Body, table, a, b),
                WhileExpression w => Holds(w.Condition, table, a, b) || Holds(w.Body, table, a, b),
                SwitchExpression s => Holds(s.Subject, table, a, b) || s.Cases.Any(c => Holds(c.Pattern, table, a, b) || Holds(c.Body, table, a, b)),
                OnceExpression o => Holds(o.Condition, table, a, b) || Holds(o.Body, table, a, b),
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
                    _assignments.Add(new Assignment(_table.Declared(d), d.Initializer, _table, _controls.ToArray(), _position, d));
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
                _assignments.Add(new Assignment(new[] { symbol }, value, _table, _controls.ToArray(), _position, target));
            else
                _fieldWrites.Add(new FieldWrite(target, value, _table, _controls.ToArray(), _position));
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
                    var call = new Call(c, _table, _controls.ToArray(), instance, _position);
                    _calls.Add(call);
                    if (_requesting > 0)
                        _nested.Add((c, _table));
                    Collect(c.Callee);
                    var requested = ExpressionArguments(call).ToList();
                    foreach (var argument in c.Arguments)
                    {
                        int inside = requested.Contains(argument.Value) ? 1 : 0;
                        _requesting += inside;
                        Collect(argument.Value);
                        _requesting -= inside;
                    }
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
                    _assignments.Add(new Assignment(_table.Declared(f), f, _table, _controls.ToArray(), _position, f));
                    Under(f, () => CollectBlock(f.Body));
                    break;
                case ForInExpression f:
                    Collect(f.Iterable);
                    _assignments.Add(new Assignment(_table.Declared(f), f, _table, _controls.ToArray(), _position, f));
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
        // Solve: the slice of every call site, then the groups

        private Result Solve(IReadOnlyList<Statement> globalStatements, IReadOnlyDictionary<(CallExpression, BindingTable), int> reach, RequestUse uses)
        {
            foreach (var call in _calls)
                foreach (var instance in Callers(call))
                {
                    if (TouchesObjects(call))
                        _touchesObjects.Add(instance.Function);
                    if (IsStrategy(call))
                        _touchesStrategy.Add(instance.Function);
                }
            foreach (var w in _fieldWrites)
                foreach (var instance in _instances)
                    if (ReferenceEquals(instance.Table, w.Table))
                        _touchesObjects.Add(instance.Function);
            Spread(_touchesObjects);
            Spread(_touchesStrategy);

            var writes = new StatementWrites[globalStatements.Count];
            for (int k = 0; k < writes.Length; k++)
                writes[k] = new StatementWrites();
            foreach (var a in _assignments)
                if (a.Position >= 0)
                    writes[a.Position].Variables.UnionWith(a.Targets);
            foreach (var w in _fieldWrites)
                if (w.Position >= 0)
                    writes[w.Position].Objects = true;
            foreach (var call in _calls)
                if (call.Position >= 0)
                {
                    if (WritesObjects(call))
                        writes[call.Position].Objects = true;
                    if (WritesStrategy(call))
                        writes[call.Position].Strategy = true;
                }

            var sites = _calls.Where(IsSecurityRequest).ToList();
            var flows = sites.Select(call => AnalyzeSite(call, globalStatements)).ToList();

            // Groups: in the order of the call sites, each joins the first group it does not disturb, whose target it
            // keeps (OneTarget) and none of whose members names another fixed target (SameFixedTarget).
            var index = new Dictionary<(CallExpression, BindingTable), int>();
            for (int i = 0; i < sites.Count; i++)
                index[(sites[i].Node, sites[i].Table)] = i;
            var targets = sites.Select(FixedTarget).ToArray();
            var groups = new List<(List<int> Members, SortedSet<int> Statements)>();
            foreach (int i in Enumerable.Range(0, flows.Count).OrderBy(i => flows[i].Position).ThenBy(i => i))
            {
                var flow = flows[i];
                int chosen = -1;
                if (!flow.Exclusive && flow.Position >= 0 && flow.Refusal is null)
                    for (int g = 0; g < groups.Count && chosen < 0; g++)
                        if (SameFixedTarget(groups[g].Members, i, targets)
                            && Compatible(groups[g].Members.Select(m => flows[m]).Append(flow), groups[g].Statements, flow.Statements, writes)
                            && OneTarget(groups[g].Members.Append(i).ToList(), flows, index, targets))
                            chosen = g;
                if (chosen < 0)
                {
                    groups.Add((new List<int>(), new SortedSet<int>()));
                    chosen = groups.Count - 1;
                }
                groups[chosen].Members.Add(i);
                groups[chosen].Statements.UnionWith(flow.Statements);
            }

            var numbers = new Dictionary<(CallExpression, BindingTable), Site>();
            var siteReach = sites.Select(s => RequestReach.Kind(s.Node, s.Table, reach.TryGetValue((s.Node, s.Table), out int r) ? r : RequestReach.Unreached, uses)).ToArray();
            for (int i = 0; i < sites.Count; i++)
                numbers[(sites[i].Node, sites[i].Table)] = new Site(i, flows[i].Evaluated, !_asTheyRun && siteReach[i] == RequestReach.Static && RegistersApart(sites[i]));
            var siteGroup = new int[sites.Count];
            var groupFeeding = new List<int[]>();
            for (int g = 0; g < groups.Count; g++)
            {
                var feeding = new SortedSet<int>();
                foreach (int m in groups[g].Members)
                {
                    siteGroup[m] = g;
                    foreach (var request in flows[m].Requests)
                        if (numbers.TryGetValue(request, out var site))
                            feeding.Add(site.Number);
                }
                groupFeeding.Add(feeding.ToArray());
            }
            return new Result
            {
                StatementCount = globalStatements.Count,
                Sites = numbers,
                GroupStatements = groups.Select(g => g.Statements.ToArray()).ToList(),
                GroupSites = groups.Select(g => g.Members.OrderBy(m => m).ToArray()).ToList(),
                GroupFeeding = groupFeeding,
                SiteGroup = siteGroup,
                SiteLimit = flows.Select(f => f.Limit).ToArray(),
                SiteRefusal = flows.Select(f => f.Refusal).ToArray(),
                SiteReach = siteReach,
                SiteCounted = sites.Select(s => s.Node.Arguments.Any(a => a.Name == "calc_bars_count")
                    || s.Node.Arguments.Count(a => a.Name is null) > 7).ToArray(),
                SiteOwn = sites.Select(s => RequestReach.NamesItsContext(s.Node, s.Table)).ToArray(),
                AsTheyRun = _asTheyRun,
            };
        }

        /// <summary>True when the arguments that make the request (all but the expression) can be evaluated before the global
        /// statement that holds the call: they read global values only, none of them assigned by that statement, and change
        /// nothing. A call under a condition then registers its request before the first bar (PineRequestWindows in the
        /// runtime) wherever its condition holds. Not a nested request: it asks from another context.</summary>
        private bool RegistersApart(Call call)
        {
            if (call.Position < 0 || !ReferenceEquals(call.Table, _global) || _nested.Contains((call.Node, call.Table)))
                return false;
            var expressions = ExpressionArguments(call).ToList();
            var written = new HashSet<VariableSymbol>(_assignments.Where(a => a.Position == call.Position).SelectMany(a => a.Targets), ReferenceEqualityComparer.Instance);
            bool Reads(SyntaxNode? node) => node switch
            {
                null => false,
                NameExpression n => _global[n]?.Target is VariableSymbol v && written.Contains(v),
                MemberAccessExpression m => Reads(m.Target),
                HistoryExpression h => Reads(h.Target) || Reads(h.Offset),
                UnaryExpression u => Reads(u.Operand),
                BinaryExpression b => Reads(b.Left) || Reads(b.Right),
                ConditionalExpression c => Reads(c.Condition) || Reads(c.WhenTrue) || Reads(c.WhenFalse),
                CallExpression c => Reads(c.Callee) || c.Arguments.Any(a => Reads(a.Value)),
                _ => false,
            };
            return call.Node.Arguments.Select(a => a.Value).Where(a => !expressions.Contains(a))
                .All(a => GlobalOnly(a, _global) && !ExpressionWrites(a, _global) && !Reads(a));
        }

        /// <summary>
        /// False when the site and a member both name fixed targets (<see cref="FixedTarget"/>) of different texts. A
        /// group's context on a target runs the statements of all its members' slices, also of members that request
        /// other targets, so a group of different targets makes every one of its contexts run the slices of all of
        /// them: in a PyneSys indicator (intraday_pullback_sniper) `high` requested on the lower timeframe shared a group
        /// with structure requests on "15", "60" and "240" and ran their 358 statements on every 1-minute bar. Two texts
        /// that name the same target ("D" and "1D") only get two contexts; a site without a fixed target shares as before.
        /// </summary>
        private static bool SameFixedTarget(List<int> members, int site, string?[] targets) =>
            targets[site] is not { } t || members.TrueForAll(m => targets[m] is not { } u || u == t);

        /// <summary>True when no statement of the union that runs after a member's call site writes what that
        /// member's slice reads.</summary>
        private static bool Compatible(IEnumerable<SiteFlow> members, SortedSet<int> statements, SortedSet<int> added, StatementWrites[] writes)
        {
            var union = new SortedSet<int>(statements);
            union.UnionWith(added);
            foreach (var member in members)
                foreach (int k in union.GetViewBetween(member.Limit + 1, int.MaxValue))
                    if (Writes(writes[k], member))
                        return false;
            return true;
        }

        private static bool Writes(StatementWrites w, SiteFlow flow) =>
            w.Variables.Overlaps(flow.Variables) || flow.Objects && w.Objects || flow.Strategy && w.Strategy;

        /// <summary>
        /// True when the members' slices evaluate no request.*() call site, or when the members and every call site
        /// their slices evaluate all name the same fixed target (<see cref="FixedTarget"/>). A group's context runs the
        /// statements of all its members' slices, so a request a slice evaluates is evaluated in every context of the
        /// group; with one target the group's contexts are only of that target, where such a request that is a member
        /// returns its own value. Two such requests of different targets in one group nest without end: in
        /// 2bc3d3b9dfae `day_adr` (on "D") and `week_adr` (on "W") feed other members, so the group's "W" context
        /// requested "D" for `day_adr`, whose context requested "W" for `week_adr`, and so on. A group is a way to
        /// share contexts only (--evaluate-all-requests must give the same values), so a stricter rule changes no value.
        /// </summary>
        private static bool OneTarget(List<int> members, List<SiteFlow> flows, Dictionary<(CallExpression, BindingTable), int> index,
            string?[] targets)
        {
            var feeding = members.SelectMany(m => flows[m].Requests).Where(index.ContainsKey).Select(r => index[r]).ToList();
            if (feeding.Count == 0)
                return true;
            string? target = null;
            foreach (int s in members.Concat(feeding))
            {
                if (targets[s] is not { } t || target is not null && target != t)
                    return false;
                target = t;
            }
            return true;
        }

        /// <summary>The target of a request call site when its symbol and timeframe arguments are fixed in the source (a
        /// string literal, `syminfo.tickerid`, `syminfo.ticker`, `timeframe.period`, or a global variable declared with
        /// an input.*() call and never assigned again, whose value a requested context takes from the chart's), as their
        /// text; null otherwise. Two different texts may name the same target ("D" and "1D"); that only keeps two groups
        /// apart. 7499495900c1 requests `syminfo.tickerid, _timeframe` (`_timeframe = input.timeframe("")`) twice in one
        /// function, and each slice evaluates the other call (both return a user type, so the object store links them):
        /// apart, the two contexts request each other without end.</summary>
        private string? FixedTarget(Call call)
        {
            Expression? symbol = null, timeframe = null;
            int position = 0;
            foreach (var argument in call.Node.Arguments)
                if (argument.Name is null)
                {
                    if (position == 0)
                        symbol = argument.Value;
                    else if (position == 1)
                        timeframe = argument.Value;
                    position++;
                }
                else if (argument.Name == "symbol")
                    symbol = argument.Value;
                else if (argument.Name == "timeframe")
                    timeframe = argument.Value;
            return Fixed(symbol, call.Table) is { } s && Fixed(timeframe, call.Table) is { } t ? s + "|" + t : null;
        }

        private string? Fixed(Expression? e, BindingTable table) => e switch
        {
            LiteralExpression { Kind: LiteralKind.String } literal => "\"" + literal.Text + "\"",
            MemberAccessExpression { Target: NameExpression { Name: "syminfo" }, Member: "tickerid" or "ticker" } m => "syminfo." + m.Member,
            MemberAccessExpression { Target: NameExpression { Name: "timeframe" }, Member: "period" } => "timeframe.period",
            NameExpression n when table[n]?.Target is VariableSymbol { IsGlobal: true } v && IsInput(v) => "input " + v.Name,
            _ => null,
        };

        /// <summary>True when the global variable has one assignment, its declaration in the global scope with an
        /// input() or input.*() call.</summary>
        private bool IsInput(VariableSymbol v)
        {
            Assignment? only = null;
            foreach (var a in _assignments)
                if (a.Targets.Any(t => ReferenceEquals(t, v)))
                {
                    if (only is not null)
                        return false;
                    only = a;
                }
            return only is { Position: >= 0, Controls.Length: 0, Targets.Count: 1, Value: CallExpression c }
                && only.Table[c]?.Target is CatalogFunction f
                && (f.Name == "input" || f.Name.StartsWith("input.", StringComparison.Ordinal));
        }

        /// <summary>The slice of one call site.</summary>
        private SiteFlow AnalyzeSite(Call call, IReadOnlyList<Statement> globalStatements)
        {
            var result = new SiteFlow { Call = call };
            var expression = ExpressionArguments(call).FirstOrDefault();
            var (first, last) = Positions(call);
            if (expression is null || last < 0)
                return result;
            result.Position = last;
            bool evaluated = ReferenceEquals(call.Table, _global) && GlobalOnly(expression, call.Table);
            var enclosing = Enclosing(call.Table);
            while (true)
            {
                int limit = evaluated ? last - 1 : last;
                var relevant = new Marks { Feeds = true, Limit = limit, Through = c => c.Instance is { } i && enclosing.Contains(i.Table) };
                Mark(expression, call.Table, relevant);
                Close(relevant, null, null);
                var running = new Marks { Limit = limit };
                foreach (var function in relevant.Functions)
                    MarkFunction(function, running);
                if (!evaluated)
                {
                    MarkCall(call, running);
                    MarkChain(call.Table, running, new HashSet<BindingTable>(ReferenceEqualityComparer.Instance));
                }
                Close(running, globalStatements, relevant);

                result.Evaluated = evaluated;
                result.Limit = limit;
                // What the expression's value depends on is the relevant closure; the rest of the code the context
                // runs (whole statements and function bodies) cannot change it, so only writes of the relevant
                // closure disturb it.
                result.Variables = relevant.Variables;
                result.Objects = relevant.Objects;
                result.Strategy = relevant.Strategy;
                result.Requests = relevant.Requests;
                result.Statements = new SortedSet<int>();
                for (int k = 0; k <= limit && k < globalStatements.Count; k++)
                    if (Holds(globalStatements[k], _global, relevant, running))
                        result.Statements.Add(k);
                // An expression evaluated before its statement cannot see what that statement writes before the call
                // (what it writes after the call TradingView's copy does not have either).
                if (evaluated && WritesAt(result, last, last, call.Node, Part.BeforeAnchor))
                {
                    evaluated = false;
                    continue;
                }
                break;
            }
            if (result.Evaluated)
                result.Exclusive = ExpressionWrites(expression, call.Table);
            else if (call.Position >= 0 ? WritesAt(result, first, last, call.Node, Part.AfterAnchor) : CallerDisturbed(call, expression, last))
                result.Refusal = first == last
                    ? "its statement writes what the requested expression depends on after the call (TradingView evaluates only the code before the call; not supported yet)"
                    : "its function is called from several statements, and code between them writes what the requested expression depends on (TradingView evaluates only the code before each call; not supported yet)";
            return result;
        }

        /// <summary>True when the expression reads no variable but global ones and holds no block, so it can be
        /// evaluated apart from its statement.</summary>
        private static bool GlobalOnly(Expression? expression, BindingTable table) => expression switch
        {
            null or LiteralExpression => true,
            NameExpression n => table[n]?.Target is not VariableSymbol v || v.IsGlobal,
            MemberAccessExpression m => GlobalOnly(m.Target, table),
            HistoryExpression h => GlobalOnly(h.Target, table) && GlobalOnly(h.Offset, table),
            UnaryExpression u => GlobalOnly(u.Operand, table),
            BinaryExpression b => GlobalOnly(b.Left, table) && GlobalOnly(b.Right, table),
            ConditionalExpression c => GlobalOnly(c.Condition, table) && GlobalOnly(c.WhenTrue, table) && GlobalOnly(c.WhenFalse, table),
            CallExpression c => GlobalOnly(c.Callee, table) && c.Arguments.All(a => GlobalOnly(a.Value, table)),
            TupleExpression t => t.Elements.All(e => GlobalOnly(e, table)),
            _ => false,
        };

        /// <summary>True when evaluating the expression changes the object store or the strategy's state.</summary>
        private bool ExpressionWrites(Expression expression, BindingTable table)
        {
            var inside = new HashSet<CallExpression>(ReferenceEqualityComparer.Instance);
            CallsIn(expression, inside);
            return _calls.Any(c => ReferenceEquals(c.Table, table) && inside.Contains(c.Node) && (WritesObjects(c) || WritesStrategy(c)));
        }

        /// <summary>The calls inside an expression (its blocks included).</summary>
        private static void CallsIn(SyntaxNode? node, HashSet<CallExpression> calls)
        {
            switch (node)
            {
                case null:
                    return;
                case CallExpression c:
                    calls.Add(c);
                    CallsIn(c.Callee, calls);
                    foreach (var argument in c.Arguments)
                        CallsIn(argument.Value, calls);
                    return;
                case MemberAccessExpression m:
                    CallsIn(m.Target, calls);
                    return;
                case HistoryExpression h:
                    CallsIn(h.Target, calls);
                    CallsIn(h.Offset, calls);
                    return;
                case UnaryExpression u:
                    CallsIn(u.Operand, calls);
                    return;
                case BinaryExpression b:
                    CallsIn(b.Left, calls);
                    CallsIn(b.Right, calls);
                    return;
                case ConditionalExpression c:
                    CallsIn(c.Condition, calls);
                    CallsIn(c.WhenTrue, calls);
                    CallsIn(c.WhenFalse, calls);
                    return;
                case TupleExpression t:
                    foreach (var element in t.Elements)
                        CallsIn(element, calls);
                    return;
                case IfExpression i:
                    CallsIn(i.Condition, calls);
                    CallsIn(i.Then, calls);
                    CallsIn(i.Else, calls);
                    return;
                case ForToExpression f:
                    CallsIn(f.From, calls);
                    CallsIn(f.To, calls);
                    CallsIn(f.Step, calls);
                    CallsIn(f.Body, calls);
                    return;
                case ForInExpression f:
                    CallsIn(f.Iterable, calls);
                    CallsIn(f.Body, calls);
                    return;
                case WhileExpression w:
                    CallsIn(w.Condition, calls);
                    CallsIn(w.Body, calls);
                    return;
                case SwitchExpression s:
                    CallsIn(s.Subject, calls);
                    foreach (var switchCase in s.Cases)
                    {
                        CallsIn(switchCase.Pattern, calls);
                        CallsIn(switchCase.Body, calls);
                    }
                    return;
                case OnceExpression o:
                    CallsIn(o.Condition, calls);
                    CallsIn(o.Body, calls);
                    return;
                case Block block:
                    foreach (var statement in block.Statements)
                        CallsIn(statement, calls);
                    return;
                case VariableDeclaration d:
                    CallsIn(d.Initializer, calls);
                    return;
                case Reassignment r:
                    CallsIn(r.Target, calls);
                    CallsIn(r.Value, calls);
                    return;
                case CompoundAssignment c:
                    CallsIn(c.Target, calls);
                    CallsIn(c.Value, calls);
                    return;
                case ExpressionStatement e:
                    CallsIn(e.Expression, calls);
                    return;
            }
        }

        private static bool Contains(SyntaxNode? node, CallExpression call)
        {
            var calls = new HashSet<CallExpression>(ReferenceEqualityComparer.Instance);
            CallsIn(node, calls);
            return calls.Contains(call);
        }

        /// <summary>The calls in the global scope that reach the body with this table, through any chain of calls.</summary>
        private IEnumerable<Call> Outer(BindingTable table, HashSet<BindingTable> seen)
        {
            if (!seen.Add(table))
                yield break;
            foreach (var owner in _instances.Where(i => ReferenceEquals(i.Table, table)))
                foreach (var c in _calls.Where(c => ReferenceEquals(c.Instance, owner)))
                {
                    if (c.Position >= 0)
                        yield return c;
                    else
                        foreach (var further in Outer(c.Table, seen))
                            yield return further;
                }
        }

        private static bool Before(SyntaxNode a, SyntaxNode b) => a.Line < b.Line || a.Line == b.Line && a.Column < b.Column;

        private enum Part { BeforeAnchor, AfterAnchor }

        /// <summary>True when code of the global statements <paramref name="from"/> to <paramref name="to"/> writes what
        /// the slice reads, apart from the call <paramref name="anchor"/> and the calls inside it: in statement
        /// <paramref name="from"/> only the code before the anchor (<see cref="Part.BeforeAnchor"/>, with
        /// <paramref name="to"/> = <paramref name="from"/>) or after it (<see cref="Part.AfterAnchor"/>).</summary>
        private bool WritesAt(SiteFlow flow, int from, int to, CallExpression anchor, Part part)
        {
            var inside = new HashSet<CallExpression>(ReferenceEqualityComparer.Instance);
            CallsIn(anchor, inside);
            // A write runs after the anchor when it follows it in the source or when the anchor is part of the value
            // it writes (`x := f(request.security(...))`).
            bool Counts(int position, SyntaxNode at, SyntaxNode? value)
            {
                if (position < from || position > to)
                    return false;
                if (position > from)
                    return true;
                bool after = Before(anchor, at) || Contains(value, anchor);
                return part == Part.AfterAnchor ? after : !after;
            }
            foreach (var a in _assignments)
                if (a.Targets.Any(flow.Variables.Contains) && Counts(a.Position, a.At, a.Value))
                    return true;
            if (flow.Objects)
                foreach (var w in _fieldWrites)
                    if (Counts(w.Position, w.Target, w.Value))
                        return true;
            foreach (var c in _calls)
                if (!inside.Contains(c.Node) && Counts(c.Position, c.Node, c.Node)
                    && (flow.Objects && WritesObjects(c) || flow.Strategy && WritesStrategy(c)))
                    return true;
            return false;
        }

        /// <summary>
        /// For a call site in the body of a user function: true when, for one global call that reaches it, code after
        /// that call (in its statement, and in the global statements up to <paramref name="last"/>, the last one that
        /// reaches the call site) writes what that caller's own slice reads. Each call of the function is a request
        /// instance of its own ("each request.*() instance in the code", user manual, "Dynamic requests"), which
        /// TradingView evaluates with the code before that call; the shared requested context runs the code up to the
        /// last caller, which leaves each earlier caller's value as TradingView has it as long as nothing after that
        /// caller writes what its value depends on. A caller's slice follows only its own arguments through the
        /// functions that lead to the call site (a parameter there takes this caller's argument, not another's).
        /// </summary>
        private bool CallerDisturbed(Call call, Expression expression, int last)
        {
            var enclosing = Enclosing(call.Table);
            foreach (var outer in Outer(call.Table, new HashSet<BindingTable>(ReferenceEqualityComparer.Instance)))
            {
                var below = outer.Instance is { } callee ? Below(callee.Table) : new HashSet<BindingTable>(ReferenceEqualityComparer.Instance);
                bool Through(Call c) =>
                    c.Instance is { } instance && enclosing.Contains(instance.Table) && (ReferenceEquals(c, outer) || below.Contains(c.Table));
                var own = new Marks { Feeds = true, Limit = outer.Position, Through = Through };
                Mark(expression, call.Table, own);
                Close(own, null, null);
                var flow = new SiteFlow { Call = call, Variables = own.Variables, Objects = own.Objects, Strategy = own.Strategy };
                if (WritesAt(flow, outer.Position, last, outer.Node, Part.AfterAnchor))
                    return true;
            }
            return false;
        }

        /// <summary>The bodies whose calls lead to the body with this table (the table itself included).</summary>
        private HashSet<BindingTable> Enclosing(BindingTable table)
        {
            var tables = new HashSet<BindingTable>(ReferenceEqualityComparer.Instance) { table };
            var queue = new Queue<BindingTable>(tables);
            while (queue.Count > 0)
            {
                var current = queue.Dequeue();
                foreach (var owner in _instances.Where(i => ReferenceEquals(i.Table, current)))
                    foreach (var c in _calls.Where(c => ReferenceEquals(c.Instance, owner)))
                        if (!ReferenceEquals(c.Table, _global) && tables.Add(c.Table))
                            queue.Enqueue(c.Table);
            }
            return tables;
        }

        /// <summary>The bodies the body with this table calls, directly or through other functions (itself included).</summary>
        private HashSet<BindingTable> Below(BindingTable table)
        {
            var tables = new HashSet<BindingTable>(ReferenceEqualityComparer.Instance) { table };
            var queue = new Queue<BindingTable>(tables);
            while (queue.Count > 0)
            {
                var current = queue.Dequeue();
                foreach (var c in _calls)
                    if (ReferenceEquals(c.Table, current) && c.Instance is { } instance && tables.Add(instance.Table))
                        queue.Enqueue(instance.Table);
            }
            return tables;
        }

        private bool WritesObjects(Call call) =>
            TouchesObjects(call) || call.Instance is { } instance && _touchesObjects.Contains(instance.Function);

        private bool WritesStrategy(Call call) =>
            IsStrategy(call) || call.Instance is { } instance && _touchesStrategy.Contains(instance.Function);

        /// <summary>The first and the last global statement that holds the call, directly or through calls of the
        /// function that holds it; (int.MaxValue, -1) when nothing calls that function.</summary>
        private (int First, int Last) Positions(Call call)
        {
            if (call.Position >= 0)
                return (call.Position, call.Position);
            int first = int.MaxValue, last = -1;
            foreach (var owner in _instances.Where(i => ReferenceEquals(i.Table, call.Table)))
            {
                var (a, b) = Positions(owner);
                first = Math.Min(first, a);
                last = Math.Max(last, b);
            }
            return (first, last);
        }

        private (int First, int Last) Positions(FunctionInstance instance)
        {
            if (_instancePositions.TryGetValue(instance, out var known))
                return known;
            _instancePositions[instance] = (int.MaxValue, -1);
            int first = int.MaxValue, last = -1;
            foreach (var c in _calls)
                if (ReferenceEquals(c.Instance, instance))
                {
                    var (a, b) = Positions(c);
                    first = Math.Min(first, a);
                    last = Math.Max(last, b);
                }
            return _instancePositions[instance] = (first, last);
        }

        /// <summary>Marks every call that reaches the body with this table, with the bodies on the way.</summary>
        private void MarkChain(BindingTable table, Marks m, HashSet<BindingTable> seen)
        {
            if (ReferenceEquals(table, _global) || !seen.Add(table))
                return;
            foreach (var owner in _instances.Where(i => ReferenceEquals(i.Table, table)))
            {
                MarkFunction(owner.Function, m);
                foreach (var c in _calls.Where(c => ReferenceEquals(c.Instance, owner)))
                {
                    MarkCall(c, m);
                    MarkChain(c.Table, m, seen);
                }
            }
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

        /// <summary>Marks until nothing changes; with <paramref name="globalStatements"/> a global statement that holds
        /// an expression of the closure (or of <paramref name="also"/>) is marked whole. Code after the closure's
        /// limit is left out.</summary>
        private void Close(Marks m, IReadOnlyList<Statement>? globalStatements, Marks? also)
        {
            int stamp = -1;
            while (stamp != m.Stamp)
            {
                stamp = m.Stamp;
                if (globalStatements is not null)
                    for (int k = 0; k < globalStatements.Count && m.Allows(k); k++)
                        if (Holds(globalStatements[k], _global, m, also))
                            MarkStatements(new[] { globalStatements[k] }, _global, m);
                foreach (var a in _assignments)
                    if (m.Allows(a.Position) && a.Targets.Any(m.Variables.Contains))
                    {
                        Mark(a.Value, a.Table, m, consumed: false);
                        MarkControls(a.Controls, m);
                    }
                foreach (var call in _calls)
                {
                    if (!m.Allows(call.Position))
                        continue;
                    // A request.*() call of the relevant code is evaluated in the requested context: its symbol,
                    // timeframe and the rest, and the conditions it runs under, must have their values there.
                    if (m.Feeds && IsRequest(call) && m.Requests.Contains((call.Node, call.Table)))
                        MarkCall(call, m);
                    if (m.Objects && TouchesObjects(call) || m.Strategy && IsStrategy(call))
                        MarkCall(call, m);
                    else if (call.Instance is { } instance && (m.Through is null || m.Through(call)))
                    {
                        // A relevant closure needs only the arguments its parameters take; the code a context runs
                        // takes every argument (a whole call runs, and what it reads must be computed there).
                        if (m.Feeds)
                            MarkRelevantArguments(call, instance, m);
                        else if (ParameterRelevant(instance.Function, m))
                            MarkCall(call, m);
                    }
                    // A function runs as a whole wherever it is called, so a call of one that changes a store the
                    // closure reads belongs to it.
                    if (call.Instance is { } callee
                        && (m.Objects && _touchesObjects.Contains(callee.Function) || m.Strategy && _touchesStrategy.Contains(callee.Function)))
                    {
                        Mark(call.Node, call.Table, m);
                        MarkControls(call.Controls, m);
                    }
                }
                if (m.Objects)
                    foreach (var w in _fieldWrites)
                        if (m.Allows(w.Position))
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

        private static bool IsSecurityRequest(Call call) =>
            call.Table[call.Node]?.Target is CatalogFunction { Name: "request.security" or "request.security_lower_tf" };

        /// <summary>The argument a requested context evaluates: `expression` of request.security() and
        /// request.security_lower_tf() (the third parameter of each in the reference); the other request.*()
        /// functions request no expression of the script (request.seed() is refused at run time).</summary>
        private static IEnumerable<Expression> ExpressionArguments(Call call)
        {
            if (!IsSecurityRequest(call))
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
        /// A call of a user function instance whose parameters the closure reads: the arguments of those parameters
        /// (a parameter the call does not give takes its default, evaluated in the global scope as the generator does),
        /// with the conditions the call runs under. An argument of a parameter the closure does not read cannot change
        /// what it reads: whatever in the body would carry it there (a condition, a `var`, a store) is in the closure
        /// and makes that parameter relevant too. The callee alone marks the call's statement as one the context runs.
        /// </summary>
        private void MarkRelevantArguments(Call call, FunctionInstance instance, Marks m)
        {
            var parameters = instance.Function.Definition.Parameters;
            var relevant = new bool[parameters.Count];
            bool any = false;
            for (int i = 0; i < parameters.Count; i++)
                if (instance.Table.Declared(parameters[i]).Any(m.Variables.Contains))
                    any = relevant[i] = true;
            if (!any)
                return;
            // The arguments as the generator binds them (CSharpEmitter.Call, UserCall): a method call's receiver first.
            var args = new List<(string? Name, Expression Value)>();
            if (call.Node.Callee is MemberAccessExpression member && call.Table[member.Target] is not null)
                args.Add((null, member.Target));
            args.AddRange(call.Node.Arguments.Select(a => (a.Name, a.Value)));
            var given = new bool[parameters.Count];
            int next = 0;
            foreach (var (name, value) in args)
            {
                int index = name is null ? next++ : parameters.FindIndex(p => p.Name == name);
                if (index < 0 || index >= parameters.Count)
                {
                    Mark(value, call.Table, m);
                    continue;
                }
                given[index] = true;
                if (relevant[index])
                    Mark(value, call.Table, m);
            }
            for (int i = 0; i < parameters.Count; i++)
                if (relevant[i] && !given[i] && parameters[i].Default is { } fallback)
                    Mark(fallback, _global, m);
            m.Expressions.Add((call.Node.Callee, call.Table));
            MarkControls(call.Controls, m);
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
        /// calls in it (evaluated in the requested context when the closure is a relevant one), and whether it reads the
        /// object store or the strategy's state. <paramref name="consumed"/> is false for the value of a declaration or
        /// `:=` and the target of a `:=`: an object there is stored, not read (its parts are still read).</summary>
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
                                m.Requests.Add((c, table));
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
