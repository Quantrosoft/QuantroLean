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
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>
    /// Which request call sites TradingView knows before the first bar. Measured on TradingView by PyneSys (PyneCore's test
    /// scripts tests/t01_lib/t40_security, December 2026; facts only): what decides is where a call stands, not whether it
    /// runs. A guard is what stands between a call and its unconditional execution: an `if` / `else`, a ternary, a `switch`,
    /// the later operand of `and` / `or`, a loop. It is a series guard when its condition is a series value, and every loop is
    /// one; it is a simple guard when its condition is an input or simple value (`if show`, `if timeframe.isintraday`). A
    /// call is
    /// - static when a way from the script to it has no guard or at least one series guard: TradingView registers its
    ///   request before the first bar, also when the call never runs;
    /// - dynamic when every way to it has simple guards only: it registers nothing and reads its feed as it is;
    /// - unreached in a function nothing calls and under a constant condition that never holds (measured for `if false`,
    ///   helenananaa/pine-compat-runtime, MIT, docs/evidence, "request windows" 44).
    /// What this is needed for: the bars a feed has with calc_bars_count (PineRequestWindows in the runtime), which also takes
    /// what becomes of the result (<see cref="RequestUse"/>) and whether the symbol or the timeframe is a series value:
    /// - late when it would be static but names a series: its request is not known before the call runs (measured, 44).
    /// <para>
    /// A constant condition that holds is no guard (measured for `if true`). `and` and `or` skip their second operand from v6
    /// on.
    /// </para>
    /// </summary>
    internal sealed class RequestReach
    {
        internal const int Unreached = 0, Dynamic = 1, Static = 2, Late = 3, Unclear = 4;

        private enum Guard { None, Simple, Series }

        private readonly Dictionary<(CallExpression, BindingTable), int> _reach = new Dictionary<(CallExpression, BindingTable), int>();
        private readonly HashSet<(FunctionInstance, Guard)> _walked = new HashSet<(FunctionInstance, Guard)>();
        private readonly ScriptNode _script;
        private readonly BindingTable _global;
        private readonly IReadOnlySet<VariableSymbol> _reassigned;

        private RequestReach(ScriptNode script, BindingTable global, IReadOnlySet<VariableSymbol> reassigned) =>
            (_script, _global, _reassigned) = (script, global, reassigned);

        /// <summary>How the script reaches each of its calls: <see cref="Dynamic"/> or <see cref="Static"/>; a call without an
        /// entry is not reached.</summary>
        internal static IReadOnlyDictionary<(CallExpression, BindingTable), int> Of(ScriptNode script, BindingTable global, IReadOnlySet<VariableSymbol> reassigned)
        {
            var walk = new RequestReach(script, global, reassigned);
            walk.Statements(script.Statements, global, Guard.None, script.Version ?? 1);
            return walk._reach;
        }

        /// <summary>How a request call the script reaches gets its bars, see above; <paramref name="reach"/> is what
        /// <see cref="Of"/> found for it.</summary>
        internal static int Kind(CallExpression call, BindingTable table, int reach, RequestUse uses)
        {
            var use = reach == Unreached ? RequestUse.Use.None : uses.Of(call, table);
            if (use == RequestUse.Use.None)
                return Unreached;
            if (reach != Static)
                return reach;
            return use == RequestUse.Use.Unclear ? Unclear : Named(call).Any(a => table[a]?.Qualifier == Qualifier.Series) ? Late : Static;
        }

        /// <summary>True when a request names the symbol and the timeframe of the context it runs in.</summary>
        internal static bool NamesItsContext(CallExpression call, BindingTable table)
        {
            var named = Named(call).ToList();
            return named.Count == 2 && Is(named[0], "syminfo.tickerid") && Is(named[1], "timeframe.period");
            bool Is(Expression e, string variable) => e is LiteralExpression { Kind: LiteralKind.String, Text: "" }
                || table[e]?.Target is string name && name == variable;
        }

        /// <summary>The symbol and the timeframe of a request.</summary>
        private static IEnumerable<Expression> Named(CallExpression call) =>
            call.Arguments.TakeWhile((a, i) => a.Name is null && i < 2).Concat(call.Arguments.Where(a => a.Name is "symbol" or "timeframe"))
                .Select(a => a.Value);

        /// <summary>True for a constant condition with this value.</summary>
        private bool Always(Expression? condition, BindingTable table, bool value) => condition is not null
            && table[condition]?.Qualifier == Qualifier.Const
            && ConstantFolder.TryFold(condition, table, _global, _reassigned, out object? constant) && constant is bool b && b == value;

        private void Statements(IEnumerable<Statement> statements, BindingTable table, Guard guard, int version)
        {
            foreach (var statement in statements)
                switch (statement)
                {
                    case VariableDeclaration d:
                        Walk(d.Initializer, table, guard, version);
                        break;
                    case Reassignment r:
                        Walk(r.Target, table, guard, version);
                        Walk(r.Value, table, guard, version);
                        break;
                    case CompoundAssignment c:
                        Walk(c.Target, table, guard, version);
                        Walk(c.Value, table, guard, version);
                        break;
                    case ExpressionStatement e:
                        Walk(e.Expression, table, guard, version);
                        break;
                }
        }

        private void Body(Block? block, BindingTable table, Guard guard, int version)
        {
            if (block is not null)
                Statements(block.Statements, table, guard, version);
        }

        private static Guard Under(Guard guard, BindingTable table, params Expression?[] conditions)
        {
            foreach (var condition in conditions)
                if (condition is not null)
                    guard = (Guard)Math.Max((int)guard, (int)((table[condition]?.Qualifier ?? Qualifier.Series) switch
                    {
                        Qualifier.Const => Guard.None,
                        Qualifier.Series => Guard.Series,
                        _ => Guard.Simple,
                    }));
            return guard;
        }

        private void Walk(Expression? expression, BindingTable table, Guard guard, int version)
        {
            switch (expression)
            {
                case MemberAccessExpression m:
                    Walk(m.Target, table, guard, version);
                    break;
                case HistoryExpression h:
                    Walk(h.Target, table, guard, version);
                    Walk(h.Offset, table, guard, version);
                    break;
                case UnaryExpression u:
                    Walk(u.Operand, table, guard, version);
                    break;
                case BinaryExpression b:
                    Walk(b.Left, table, guard, version);
                    if (version >= 6 && (b.Operator == BinaryOperator.And && Always(b.Left, table, false) || b.Operator == BinaryOperator.Or && Always(b.Left, table, true)))
                        break;
                    Walk(b.Right, table, version >= 6 && b.Operator is BinaryOperator.And or BinaryOperator.Or ? Under(guard, table, b.Left) : guard, version);
                    break;
                case ConditionalExpression c:
                {
                    Walk(c.Condition, table, guard, version);
                    var inside = Under(guard, table, c.Condition);
                    if (!Always(c.Condition, table, false))
                        Walk(c.WhenTrue, table, inside, version);
                    if (!Always(c.Condition, table, true))
                        Walk(c.WhenFalse, table, inside, version);
                    break;
                }
                case CallExpression c:
                {
                    int reach = guard == Guard.Simple ? Dynamic : Static;
                    if (!_reach.TryGetValue((c, table), out int before) || before < reach)
                        _reach[(c, table)] = reach;
                    Walk(c.Callee, table, guard, version);
                    foreach (var argument in c.Arguments)
                        Walk(argument.Value, table, guard, version);
                    if (table[c]?.Target is FunctionInstance instance && _walked.Add((instance, guard)))
                        Statements(instance.Function.Definition.Body.Statements, instance.Table, guard, _script.VersionOf(instance.Function.Definition));
                    break;
                }
                case TupleExpression t:
                    foreach (var element in t.Elements)
                        Walk(element, table, guard, version);
                    break;
                case IfExpression i:
                {
                    Walk(i.Condition, table, guard, version);
                    var inside = Under(guard, table, i.Condition);
                    if (!Always(i.Condition, table, false))
                        Body(i.Then, table, inside, version);
                    if (!Always(i.Condition, table, true))
                        Body(i.Else, table, inside, version);
                    break;
                }
                case ForToExpression f:
                    Walk(f.From, table, guard, version);
                    Walk(f.To, table, guard, version);
                    Walk(f.Step, table, guard, version);
                    Body(f.Body, table, Guard.Series, version);
                    break;
                case ForInExpression f:
                    Walk(f.Iterable, table, guard, version);
                    Body(f.Body, table, Guard.Series, version);
                    break;
                case WhileExpression w:
                    Walk(w.Condition, table, guard, version);
                    Body(w.Body, table, Guard.Series, version);
                    break;
                case SwitchExpression s:
                {
                    Walk(s.Subject, table, guard, version);
                    foreach (var switchCase in s.Cases)
                        Walk(switchCase.Pattern, table, guard, version);
                    var inside = Under(guard, table, s.Cases.Select(c => c.Pattern).Append(s.Subject).ToArray());
                    foreach (var switchCase in s.Cases)
                        Body(switchCase.Body, table, inside, version);
                    break;
                }
                case OnceExpression o:
                    Walk(o.Condition, table, guard, version);
                    Body(o.Body, table, Guard.Series, version);
                    break;
            }
        }
    }
}
