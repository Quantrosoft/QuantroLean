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
using System.Linq.Expressions;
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

    /// <summary>A <see cref="Series{T}"/> of collections, which keeps a copy of each bar's (see there, [CLOSED-COLLECTIONS]).</summary>
    internal interface IPineHistory
    {
        /// <summary>A bar on which the series was set is over.</summary>
        void Close();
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
    /// instances, objects of user-defined types, arrays, maps and matrices, and records each one's fields or entries.
    /// Drawings are not visited: every change of a drawing goes through the runtime, which tells the snapshot first
    /// (<see cref="PineDrawing.Changing"/>), and the snapshot records a drawing made before it on its first change
    /// (<see cref="Record"/>); a strategy whose line variables keep a new line every bar reached tens of thousands of
    /// old lines on every bar with a fill. <see cref="Restore"/> writes everything back into the same objects, so
    /// references stay what they were and objects made by a discarded execution are dropped. The context, the bars, the
    /// strategy and the requested contexts are not part of it. A state of a type this class does not know is refused,
    /// never skipped.
    /// </summary>
    internal sealed class PineStateSnapshot
    {
        private enum Kind { Value, Opaque, Journaled, Struct, Array, Collection, Series, Object, Unsupported }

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
        private readonly long _made = PineDrawing.Made;

        private PineStateSnapshot(Assembly script) => _script = script;

        /// <summary>The state of <paramref name="script"/> and of the drawing lists of <paramref name="output"/>; the
        /// drawings themselves are recorded by <see cref="Record"/> while the snapshot is
        /// <see cref="PineDrawing.Journal"/>.</summary>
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

        /// <summary>Records a drawing about to change, the first time it changes after <see cref="Save"/> (a drawing made
        /// since is dropped by the restore, or kept unchanged by a `varip` variable). Its properties and table cells are
        /// copied again on every restore, since the next execution changes the restored ones.</summary>
        internal void Record(PineDrawing d)
        {
            if (d.Serial > _made || !_seen.Add(d))
                return;
            var copy = s_shallowCopy(d);
            var props = d.Props is null ? null : new Dictionary<string, object?>(d.Props, StringComparer.Ordinal);
            var cells = d is PineTable table
                ? table.Cells.Select(kv => (kv.Key, new Dictionary<string, object?>(kv.Value, StringComparer.Ordinal))).ToArray()
                : null;
            var copyBack = s_plans.GetOrAdd(d.GetType(), BuildPlan).CopyBack!;
            _restore.Add(() =>
            {
                copyBack(d, copy);
                d.Props = props is null ? null : new Dictionary<string, object?>(props, StringComparer.Ordinal);
                if (cells is not null)
                {
                    var live = ((PineTable)d).Cells;
                    live.Clear();
                    foreach (var (key, cell) in cells)
                        live.Add(key, new Dictionary<string, object?>(cell, StringComparer.Ordinal));
                }
            });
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
                case Kind.Journaled:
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
            // An object of the runtime (an array, a matrix, a call state) goes through its compiled plan: a shallow copy
            // and direct field access instead of reflection per field, which allocated for every field of every object
            // on every bar with a fill. The script's own types live in a collectible assembly and keep the reflection
            // below.
            if (type.Assembly == typeof(PineStateSnapshot).Assembly)
            {
                var plan = s_plans.GetOrAdd(type, BuildPlan);
                plan.Visit?.Invoke(o, this);
                if (plan.CopyBack is { } copyBack)
                {
                    var copy = s_shallowCopy(o);
                    _restore.Add(() => copyBack(o, copy));
                }
                return;
            }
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

        /// <summary>How an object of a runtime type is saved: <see cref="Visit"/> visits the fields that can refer to
        /// an object the script owns, <see cref="CopyBack"/> writes the fields a restore puts back (those of
        /// <see cref="FieldsOf"/> that are not readonly) from a shallow copy taken at the save into the object.</summary>
        private sealed class ObjectPlan
        {
            public Action<object, PineStateSnapshot>? Visit;
            public Action<object, object>? CopyBack;
        }

        private static readonly ConcurrentDictionary<Type, ObjectPlan> s_plans = new ConcurrentDictionary<Type, ObjectPlan>();

        private static readonly Func<object, object> s_shallowCopy = (Func<object, object>)Delegate.CreateDelegate(
            typeof(Func<object, object>), typeof(object).GetMethod("MemberwiseClone", BindingFlags.Instance | BindingFlags.NonPublic)!);

        private static ObjectPlan BuildPlan(Type type)
        {
            var fields = FieldsOf(type);
            var plan = new ObjectPlan();
            var o = Expression.Parameter(typeof(object), "o");
            var s = Expression.Parameter(typeof(PineStateSnapshot), "s");
            var typed = Expression.Variable(type, "t");
            var visit = typeof(PineStateSnapshot).GetMethod(nameof(Visit), BindingFlags.Instance | BindingFlags.NonPublic)!;
            var visits = new List<Expression>();
            foreach (var f in fields)
                if (MayHoldReferences(f.FieldType))
                    visits.Add(Expression.Call(s, visit, Expression.Convert(Expression.Field(typed, f), typeof(object))));
            if (visits.Count > 0)
            {
                visits.Insert(0, Expression.Assign(typed, Expression.Convert(o, type)));
                plan.Visit = Expression.Lambda<Action<object, PineStateSnapshot>>(Expression.Block(new[] { typed }, visits), o, s).Compile();
            }
            var writable = fields.Where(f => !f.IsInitOnly).ToArray();
            if (writable.Length > 0)
            {
                var dst = Expression.Parameter(typeof(object), "dst");
                var src = Expression.Parameter(typeof(object), "src");
                var d = Expression.Variable(type, "d");
                var c = Expression.Variable(type, "c");
                var body = new List<Expression> { Expression.Assign(d, Expression.Convert(dst, type)), Expression.Assign(c, Expression.Convert(src, type)) };
                foreach (var f in writable)
                    body.Add(Expression.Assign(Expression.Field(d, f), Expression.Field(c, f)));
                plan.CopyBack = Expression.Lambda<Action<object, object>>(Expression.Block(new[] { d, c }, body), dst, src).Compile();
            }
            return plan;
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
                || t == typeof(TimeSpan) || t == typeof(PineColor) || t == typeof(PineBool))
                return Kind.Value;
            if (typeof(Delegate).IsAssignableFrom(t) || typeof(MemberInfo).IsAssignableFrom(t) || typeof(PineScript).IsAssignableFrom(t)
                || s_opaque.Contains(t))
                return Kind.Opaque;
            if (typeof(PineDrawing).IsAssignableFrom(t))
                return Kind.Journaled;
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
        internal static bool MayHoldReferences(Type t) =>
            !(t.IsValueType || t.IsSealed) || Classify(t) is not (Kind.Value or Kind.Opaque or Kind.Journaled);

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
