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
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>Marks a generated field a `varip` declaration owns (the variable, its history, its initialization flag,
    /// or a field of a user-defined type declared `varip`): an execution of a bar that TradingView discards does not roll
    /// it back (user manual, Strategies / calc_on_order_fills, and Language / Variable declarations: varip).</summary>
    [AttributeUsage(AttributeTargets.Field)]
    public sealed class PineVaripAttribute : Attribute
    {
    }

    /// <summary>A <see cref="Series{T}"/> that can put its entries back (see <see cref="PineStateSnapshot"/>).</summary>
    internal interface IPineSeriesState
    {
        /// <summary>Returns the action that puts the entries back; visits each entry first when given a visitor.</summary>
        Action Snapshot(Action<object?>? visit);
    }

    /// <summary>
    /// The state of a script instance at the start of a bar, put back in place before each further execution of that
    /// bar. With strategy(calc_on_order_fills=true) TradingView executes the script again after every fill inside the
    /// bar and keeps only the last execution: every `var` variable and drawing goes back to its value at the bar's
    /// start, `varip` ones do not, and the broker emulator is not rolled back (PyneCore core/script_runner _coof_loop,
    /// its var, function-instance and drawing snapshots, from PyneSys' measurements on TradingView). This snapshot
    /// reaches every object of the instance: its fields, the call states of the built-ins and their states, function
    /// instances, objects of user-defined types, arrays, maps, matrices and drawings, and records each one's fields or
    /// entries. <see cref="Restore"/> writes them back into the same objects, so references stay what they were and
    /// objects made by a discarded execution are dropped. The context, the bars, the strategy and the requested
    /// contexts are not part of it. A state of a type this class does not know is refused, never skipped.
    /// </summary>
    internal sealed class PineStateSnapshot
    {
        private enum Kind { Value, Opaque, Struct, Array, Collection, Series, Object, Unsupported }

        private static readonly ConcurrentDictionary<Type, Kind> s_kinds = new ConcurrentDictionary<Type, Kind>();
        private static readonly ConcurrentDictionary<Type, FieldInfo[]> s_fields = new ConcurrentDictionary<Type, FieldInfo[]>();
        private static readonly ConcurrentDictionary<Type, Func<object, PineStateSnapshot, Action>> s_savers =
            new ConcurrentDictionary<Type, Func<object, PineStateSnapshot, Action>>();

        /// <summary>Objects the script reaches but does not own: never visited, never written back.</summary>
        private static readonly HashSet<Type> s_opaque = new HashSet<Type>
        {
            typeof(PineContext), typeof(StrategyEngine), typeof(PineBars), typeof(PineSymbol), typeof(PineFeeds),
            typeof(PineOutput), typeof(PineDeclaration), typeof(PineTimeframe), typeof(PineBarMagnifier), typeof(RequestPlan),
            typeof(SecurityRun), typeof(System.Globalization.CultureInfo),
        };

        private readonly List<Action> _restore = new List<Action>();
        private readonly HashSet<object> _seen = new HashSet<object>(ReferenceEqualityComparer.Instance);
        private readonly Assembly _script;

        private PineStateSnapshot(Assembly script) => _script = script;

        /// <summary>The state of <paramref name="script"/> and of the drawings in <paramref name="output"/>.</summary>
        public static PineStateSnapshot Save(PineScript script, PineOutput output)
        {
            var s = new PineStateSnapshot(script.GetType().Assembly);
            s._seen.Add(script);
            s.SaveObject(script, script.GetType());
            s.Visit(output.Lines);
            s.Visit(output.Labels);
            s.Visit(output.Boxes);
            s.Visit(output.Tables);
            s.Visit(output.Linefills);
            s.Visit(output.Polylines);
            int created = output.DrawingsCreated;
            long hits = output.AlertConditionHits;
            s._restore.Add(() =>
            {
                output.DrawingsCreated = created;
                output.AlertConditionHits = hits;
            });
            return s;
        }

        /// <summary>Puts every recorded object back to its state at <see cref="Save"/>.</summary>
        public void Restore()
        {
            foreach (var restore in _restore)
                restore();
        }

        private void Visit(object? o)
        {
            if (o is null)
                return;
            var type = o.GetType();
            var kind = KindOf(type);
            switch (kind)
            {
                case Kind.Value:
                case Kind.Opaque:
                    return;
                case Kind.Struct:
                    // A struct is copied with the field that holds it; what it refers to is visited here.
                    foreach (var f in FieldsOf(type))
                        Visit(f.GetValue(o));
                    return;
                case Kind.Unsupported:
                    throw new PineNotSupportedException(
                        $"strategy(calc_on_order_fills=true) with a script state of type {type.Name} (its rollback is not implemented)");
            }
            if (!_seen.Add(o))
                return;
            switch (kind)
            {
                case Kind.Array:
                    SaveArray((Array)o, type.GetElementType()!);
                    break;
                case Kind.Collection:
                    _restore.Add(SaverOf(type)(o, this));
                    break;
                case Kind.Series:
                    _restore.Add(((IPineSeriesState)o).Snapshot(MayHoldReferences(type.GetGenericArguments()[0]) ? Visit : null));
                    break;
                default:
                    SaveObject(o, type);
                    break;
            }
        }

        private void SaveArray(Array array, Type element)
        {
            var copy = (Array)array.Clone();
            if (MayHoldReferences(element))
                foreach (var x in copy)
                    Visit(x);
            _restore.Add(() => Array.Copy(copy, array, copy.Length));
        }

        private void SaveObject(object o, Type type)
        {
            var fields = FieldsOf(type);
            var kept = new List<(FieldInfo, object?)>(fields.Length);
            foreach (var f in fields)
            {
                var value = f.GetValue(o);
                Visit(value);
                // A readonly field keeps the reference it got at construction; the object it refers to is restored.
                if (!f.IsInitOnly)
                    kept.Add((f, value));
            }
            if (kept.Count > 0)
                _restore.Add(() =>
                {
                    foreach (var (f, value) in kept)
                        f.SetValue(o, value);
                });
        }

        private Kind KindOf(Type t)
        {
            if (t.Assembly == _script && !t.IsValueType && !typeof(Delegate).IsAssignableFrom(t))
                return Kind.Object;
            return s_kinds.GetOrAdd(t, Classify);
        }

        private static Kind Classify(Type t)
        {
            if (t.IsPrimitive || t.IsEnum || t == typeof(string) || t == typeof(decimal) || t == typeof(DateTime)
                || t == typeof(TimeSpan) || t == typeof(PineColor))
                return Kind.Value;
            if (typeof(Delegate).IsAssignableFrom(t) || typeof(MemberInfo).IsAssignableFrom(t) || typeof(PineScript).IsAssignableFrom(t)
                || s_opaque.Contains(t))
                return Kind.Opaque;
            if (t.IsArray)
                return t.GetArrayRank() == 1 ? Kind.Array : Kind.Unsupported;
            if (t.IsGenericType)
            {
                var d = t.GetGenericTypeDefinition();
                if (d == typeof(Series<>))
                    return Kind.Series;
                if (d == typeof(List<>) || d == typeof(Dictionary<,>) || d == typeof(HashSet<>) || d == typeof(Queue<>) || d == typeof(Stack<>))
                    return Kind.Collection;
            }
            if (t.IsValueType)
                return FieldsOf(t).Any(f => MayHoldReferences(f.FieldType)) ? Kind.Struct : Kind.Value;
            if (t.Assembly == typeof(PineStateSnapshot).Assembly)
                return Kind.Object;
            return Kind.Unsupported;
        }

        /// <summary>Whether a value of a field or element of type <paramref name="t"/> can refer to an object the
        /// script owns (object and interface types are judged by each value's own type).</summary>
        private static bool MayHoldReferences(Type t) =>
            !(t.IsValueType || t.IsSealed) || Classify(t) is not (Kind.Value or Kind.Opaque);

        private static FieldInfo[] FieldsOf(Type type) => s_fields.GetOrAdd(type, t =>
        {
            var list = new List<FieldInfo>();
            for (var x = t; x is not null && x != typeof(object) && x != typeof(ValueType); x = x.BaseType)
                list.AddRange(x.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly)
                    .Where(f => !f.IsDefined(typeof(PineVaripAttribute), false)));
            return list.ToArray();
        });

        private static Func<object, PineStateSnapshot, Action> SaverOf(Type type) => s_savers.GetOrAdd(type, t =>
        {
            var d = t.GetGenericTypeDefinition();
            string name = d == typeof(List<>) ? nameof(SaveList) : d == typeof(Dictionary<,>) ? nameof(SaveDictionary)
                : d == typeof(HashSet<>) ? nameof(SaveSet) : d == typeof(Queue<>) ? nameof(SaveQueue) : nameof(SaveStack);
            var m = typeof(PineStateSnapshot).GetMethod(name, BindingFlags.NonPublic | BindingFlags.Static)!.MakeGenericMethod(t.GetGenericArguments());
            return (Func<object, PineStateSnapshot, Action>)m.CreateDelegate(typeof(Func<object, PineStateSnapshot, Action>));
        });

        private void VisitAll<T>(IEnumerable<T> items)
        {
            if (MayHoldReferences(typeof(T)))
                foreach (var x in items)
                    Visit(x);
        }

        private static Action SaveList<T>(object o, PineStateSnapshot s)
        {
            var list = (List<T>)o;
            var copy = list.ToArray();
            s.VisitAll(copy);
            return () =>
            {
                list.Clear();
                list.AddRange(copy);
            };
        }

        // After Clear() a dictionary or a set enumerates in the order its entries are added again, so the order is kept.
        private static Action SaveDictionary<TKey, TValue>(object o, PineStateSnapshot s) where TKey : notnull
        {
            var map = (Dictionary<TKey, TValue>)o;
            var copy = map.ToArray();
            s.VisitAll(copy.Select(x => x.Key));
            s.VisitAll(copy.Select(x => x.Value));
            return () =>
            {
                map.Clear();
                foreach (var (k, v) in copy)
                    map.Add(k, v);
            };
        }

        private static Action SaveSet<T>(object o, PineStateSnapshot s)
        {
            var set = (HashSet<T>)o;
            var copy = set.ToArray();
            s.VisitAll(copy);
            return () =>
            {
                set.Clear();
                foreach (var x in copy)
                    set.Add(x);
            };
        }

        private static Action SaveQueue<T>(object o, PineStateSnapshot s)
        {
            var queue = (Queue<T>)o;
            var copy = queue.ToArray();
            s.VisitAll(copy);
            return () =>
            {
                queue.Clear();
                foreach (var x in copy)
                    queue.Enqueue(x);
            };
        }

        private static Action SaveStack<T>(object o, PineStateSnapshot s)
        {
            var stack = (Stack<T>)o;
            var copy = stack.ToArray();
            s.VisitAll(copy);
            return () =>
            {
                stack.Clear();
                for (int i = copy.Length - 1; i >= 0; i--)
                    stack.Push(copy[i]);
            };
        }
    }
}
