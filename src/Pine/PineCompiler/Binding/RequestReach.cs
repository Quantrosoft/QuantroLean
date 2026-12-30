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
    /// - unreached in a function nothing calls.
    /// What this is needed for: the bars a feed has with calc_bars_count (PineRequestWindows in the runtime).
    /// <para>
    /// A constant condition is no guard (measured for `if true`). `and` and `or` skip their second operand from v6 on.
    /// </para>
    /// </summary>
    internal sealed class RequestReach
    {
        internal const int Unreached = 0, Dynamic = 1, Static = 2;

        private enum Guard { None, Simple, Series }

        private readonly Dictionary<(CallExpression, BindingTable), int> _reach = new Dictionary<(CallExpression, BindingTable), int>();
        private readonly HashSet<(FunctionInstance, Guard)> _walked = new HashSet<(FunctionInstance, Guard)>();
        private readonly ScriptNode _script;

        private RequestReach(ScriptNode script) => _script = script;

        /// <summary>How the script reaches each of its calls: <see cref="Dynamic"/> or <see cref="Static"/>; a call without an
        /// entry is not reached.</summary>
        internal static IReadOnlyDictionary<(CallExpression, BindingTable), int> Of(ScriptNode script, BindingTable global)
        {
            var walk = new RequestReach(script);
            walk.Statements(script.Statements, global, Guard.None, script.Version ?? 1);
            return walk._reach;
        }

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
                    Walk(b.Right, table, version >= 6 && b.Operator is BinaryOperator.And or BinaryOperator.Or ? Under(guard, table, b.Left) : guard, version);
                    break;
                case ConditionalExpression c:
                {
                    Walk(c.Condition, table, guard, version);
                    var inside = Under(guard, table, c.Condition);
                    Walk(c.WhenTrue, table, inside, version);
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
                    Body(i.Then, table, inside, version);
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
