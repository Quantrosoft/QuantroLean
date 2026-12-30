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
    /// What becomes of the result of a request. One that nothing reads limits nothing with calc_bars_count (measured on
    /// TradingView, October 2026: `a = request.security(..., calc_bars_count = 2)` and a script that never reads `a` runs on
    /// every bar, v5 and v6; helenananaa/pine-compat-runtime, MIT, docs/evidence, "request windows" 44). One that only
    /// variables read which nothing reads in turn (`b = a`) is not measured.
    /// </summary>
    internal sealed class RequestUse
    {
        internal enum Use { Used, Unclear, None }

        /// <summary>Where a value goes: null when the script shows it or does something with it, nothing when it is dropped,
        /// else the variables and the function results (<see cref="FunctionInstance"/>) it becomes a part of.</summary>
        private static readonly object[] s_dropped = Array.Empty<object>();

        private readonly Dictionary<object, List<object[]?>> _reads = new Dictionary<object, List<object[]?>>(ReferenceEqualityComparer.Instance);
        private readonly Dictionary<(CallExpression, BindingTable), object[]?> _goes = new Dictionary<(CallExpression, BindingTable), object[]?>();
        private readonly HashSet<FunctionInstance> _walked = new HashSet<FunctionInstance>(ReferenceEqualityComparer.Instance);
        private readonly Dictionary<FunctionInstance, bool> _effects = new Dictionary<FunctionInstance, bool>(ReferenceEqualityComparer.Instance);
        private readonly HashSet<object> _live = new HashSet<object>(ReferenceEqualityComparer.Instance);

        internal RequestUse(ScriptNode script, BindingTable global)
        {
            Statements(script.Statements, global, s_dropped);
            for (bool more = true; more;)
            {
                more = false;
                foreach (var (node, reads) in _reads)
                    if (!_live.Contains(node) && reads.Any(to => to is null || to.Any(_live.Contains)))
                        more = _live.Add(node);
            }
        }

        internal Use Of(CallExpression call, BindingTable table)
        {
            if (!_goes.TryGetValue((call, table), out var to) || to is null || to.Any(_live.Contains))
                return Use.Used;
            return to.All(node => node is VariableSymbol && !_reads.ContainsKey(node)) ? Use.None : Use.Unclear;
        }

        private static object[]? Join(object[]? a, IEnumerable<object> b) => a?.Concat(b).ToArray();

        /// <param name="result">Where the value of the last statement goes.</param>
        private void Statements(IReadOnlyList<Statement> statements, BindingTable table, object[]? result)
        {
            for (int i = 0; i < statements.Count; i++)
            {
                var to = i == statements.Count - 1 ? result : s_dropped;
                switch (statements[i])
                {
                    case VariableDeclaration d:
                        Walk(d.Initializer, table, Join(to, table.Declared(d)));
                        break;
                    case Reassignment r:
                        Assign(r.Target, r.Value, table, to);
                        break;
                    case CompoundAssignment c:
                        Assign(c.Target, c.Value, table, to);
                        break;
                    case ExpressionStatement e:
                        Walk(e.Expression, table, to);
                        break;
                }
            }
        }

        private void Assign(Expression target, Expression value, BindingTable table, object[]? to)
        {
            if (target is NameExpression && table[target]?.Target is VariableSymbol symbol)
            {
                Walk(value, table, Join(to, new[] { symbol }));
                return;
            }
            Walk(target, table, null);
            Walk(value, table, null);
        }

        private void Walk(Expression? expression, BindingTable table, object[]? to)
        {
            switch (expression)
            {
                case NameExpression n:
                    if (table[n]?.Target is VariableSymbol symbol)
                        Read(symbol, to);
                    break;
                case MemberAccessExpression m:
                    Walk(m.Target, table, to);
                    break;
                case HistoryExpression h:
                    Walk(h.Target, table, to);
                    Walk(h.Offset, table, to);
                    break;
                case UnaryExpression u:
                    Walk(u.Operand, table, to);
                    break;
                case BinaryExpression b:
                    Walk(b.Left, table, to);
                    Walk(b.Right, table, to);
                    break;
                case ConditionalExpression c:
                    Walk(c.Condition, table, to);
                    Walk(c.WhenTrue, table, to);
                    Walk(c.WhenFalse, table, to);
                    break;
                case TupleExpression t:
                    foreach (var element in t.Elements)
                        Walk(element, table, to);
                    break;
                case CallExpression c:
                {
                    _goes[(c, table)] = to;
                    var arguments = Acts(c, table) ? null : to;
                    if (c.Callee is MemberAccessExpression member && table[member.Target] is not null)
                        Walk(member.Target, table, arguments);
                    foreach (var argument in c.Arguments)
                        Walk(argument.Value, table, arguments);
                    if (table[c]?.Target is FunctionInstance instance)
                    {
                        Read(instance, to);
                        if (_walked.Add(instance))
                            Statements(instance.Function.Definition.Body.Statements, instance.Table, new object[] { instance });
                    }
                    break;
                }
                case IfExpression i:
                    Walk(i.Condition, table, Decides(to, table, i.Then, i.Else));
                    Statements(i.Then.Statements, table, to);
                    if (i.Else is not null)
                        Statements(i.Else.Statements, table, to);
                    break;
                case ForToExpression f:
                {
                    var header = Join(Decides(to, table, f.Body), table.Declared(f));
                    Walk(f.From, table, header);
                    Walk(f.To, table, header);
                    Walk(f.Step, table, header);
                    Statements(f.Body.Statements, table, to);
                    break;
                }
                case ForInExpression f:
                    Walk(f.Iterable, table, Join(Decides(to, table, f.Body), table.Declared(f)));
                    Statements(f.Body.Statements, table, to);
                    break;
                case WhileExpression w:
                    Walk(w.Condition, table, Decides(to, table, w.Body));
                    Statements(w.Body.Statements, table, to);
                    break;
                case SwitchExpression s:
                {
                    var decides = Decides(to, table, s.Cases.Select(c => c.Body).ToArray());
                    Walk(s.Subject, table, decides);
                    foreach (var switchCase in s.Cases)
                    {
                        Walk(switchCase.Pattern, table, decides);
                        Statements(switchCase.Body.Statements, table, to);
                    }
                    break;
                }
                case OnceExpression o:
                    Walk(o.Condition, table, Decides(to, table, o.Body));
                    Statements(o.Body.Statements, table, to);
                    break;
            }
        }

        private void Read(object node, object[]? to)
        {
            if (!_reads.TryGetValue(node, out var list))
                _reads[node] = list = new List<object[]?>();
            list.Add(to);
        }

        /// <summary>Where a condition goes: into the value of its structure and into what its blocks assign or do.</summary>
        private object[]? Decides(object[]? to, BindingTable table, params Block?[] blocks)
        {
            var assigned = new List<object>();
            return blocks.Any(b => b is not null && Acts(b.Statements, table, assigned)) ? null : Join(to, assigned);
        }

        /// <summary>True when the statements do more than compute values; the variables they assign are added.</summary>
        private bool Acts(IEnumerable<Statement> statements, BindingTable table, List<object>? assigned)
        {
            bool acts = false;
            foreach (var statement in statements)
                acts |= statement switch
                {
                    VariableDeclaration d => Acts(d.Initializer, table, assigned),
                    Reassignment r => Assigns(r.Target, table, assigned) | Acts(r.Value, table, assigned),
                    CompoundAssignment c => Assigns(c.Target, table, assigned) | Acts(c.Value, table, assigned),
                    ExpressionStatement e => Acts(e.Expression, table, assigned),
                    BreakStatement or ContinueStatement => true,
                    _ => false,
                };
            return acts;
        }

        private static bool Assigns(Expression target, BindingTable table, List<object>? assigned)
        {
            if (target is not NameExpression || table[target]?.Target is not VariableSymbol symbol)
                return true;    // a field of an object
            assigned?.Add(symbol);
            return false;
        }

        private bool Acts(Expression? expression, BindingTable table, List<object>? assigned) => expression switch
        {
            MemberAccessExpression m => Acts(m.Target, table, assigned),
            HistoryExpression h => Acts(h.Target, table, assigned) | Acts(h.Offset, table, assigned),
            UnaryExpression u => Acts(u.Operand, table, assigned),
            BinaryExpression b => Acts(b.Left, table, assigned) | Acts(b.Right, table, assigned),
            ConditionalExpression c => Acts(c.Condition, table, assigned) | Acts(c.WhenTrue, table, assigned) | Acts(c.WhenFalse, table, assigned),
            TupleExpression t => t.Elements.Count(e => Acts(e, table, assigned)) > 0,
            CallExpression c => Acts(c, table) | c.Arguments.Count(a => Acts(a.Value, table, assigned)) > 0,
            IfExpression i => Acts(i.Condition, table, assigned) | Acts(i.Then.Statements, table, assigned)
                | (i.Else is not null && Acts(i.Else.Statements, table, assigned)),
            ForToExpression f => Acts(f.Body.Statements, table, assigned),
            ForInExpression f => Acts(f.Body.Statements, table, assigned),
            WhileExpression w => Acts(w.Body.Statements, table, assigned),
            SwitchExpression s => s.Cases.Count(c => Acts(c.Body.Statements, table, assigned)) > 0,
            OnceExpression o => Acts(o.Body.Statements, table, assigned),
            _ => false,
        };

        /// <summary>Built-ins that change a collection and return a value.</summary>
        private static readonly HashSet<string> s_changes = new HashSet<string>(StringComparer.Ordinal)
        {
            "array.concat", "array.pop", "array.remove", "array.shift", "map.put", "map.remove", "matrix.remove_col", "matrix.remove_row",
        };

        /// <summary>True for a call that shows, draws, orders, changes or reports something.</summary>
        private bool Acts(CallExpression call, BindingTable table)
        {
            switch (table[call]?.Target)
            {
                case CatalogFunction f:
                    return table[call]!.Type.Kind == TypeKind.Void || s_changes.Contains(f.Name)
                        || f.Name is "plot" or "hline" or "line.new" or "label.new" or "box.new" or "table.new" or "polyline.new" or "linefill.new";
                case FunctionInstance instance:
                    if (_effects.TryGetValue(instance, out bool acts))
                        return acts;
                    _effects[instance] = false;
                    return _effects[instance] = Acts(instance.Function.Definition.Body.Statements, instance.Table, null);
                default:
                    return false;
            }
        }
    }
}
