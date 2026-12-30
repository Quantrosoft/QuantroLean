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

namespace QuantroLean.Pine.Runtime
{
    // How Pine values are represented in the generated C#:
    //   int, float      -> double (na = NaN). Pine's int is a whole number; the generated code truncates where Pine
    //                      produces an int (int(), math.floor, integer division), so one numeric type carries both and
    //                      int + float needs no conversion.
    //   bool            -> bool (na bool is false, as in Pine v6)
    //   string          -> string (na = null)
    //   color           -> PineColor (default = na)
    //   line, label, box, table, linefill, polyline, chart.point -> the drawing classes (na = null)
    //   other built-in named types (plot_style, shape, location, size, xloc, ...) -> string: the constant's name
    //   a label, box or table text size (v6: a size constant or an int, the size in typographic points) -> PineSize
    //   array<T>, matrix<T>, map<K,V> -> PineArray<T>, PineMatrix<T>, PineMap<K,V> (na = null)
    //   tuples          -> ValueTuple
    //   user types      -> generated classes (na = null); enums -> generated classes, one instance per member

    /// <summary>
    /// The size of a label's text, or the text size of a box or a table cell. Up to v5 a size constant (its name as a
    /// string); in v6 also an int, the size in typographic points (reference v6: label.new size, box.new text_size,
    /// table.cell text_size: "series int/string"). The default value is "not given": the function's own default applies.
    /// </summary>
    public readonly struct PineSize
    {
        private readonly object? _value;
        private readonly bool _given;

        private PineSize(object? value)
        {
            _value = value;
            _given = true;
        }

        public static implicit operator PineSize(string? size) => new PineSize(size);
        public static implicit operator PineSize(double points) => new PineSize(points);

        /// <summary>The size as recorded on the drawing: the constant's name, the points, or na (null); the default when
        /// the argument was not given.</summary>
        public object? Or(string defaultSize) => _given ? _value : defaultSize;
    }

    /// <summary>A Pine color: four bytes, red, green, blue and the opacity (255 = opaque); the default value is na.
    /// TradingView keeps the transparency as that byte: color.t() gives it back as a whole number, and
    /// `color.rgb(33, 66, 99, 12.5) == #214263DF` (measured, Tealstreet/tealscript-oracle, v6). The channels of an na
    /// color read 0, 0, 0 and the transparency 100 (measured there).</summary>
    public readonly struct PineColor : IEquatable<PineColor>
    {
        private enum Kind : byte
        {
            Na,
            /// <summary>`color(na)` in v6: na like the others, but equal to another `color(na)`.</summary>
            NaCast,
            Color,
            /// <summary>What color.new() returns up to v5 (see <see cref="Made"/>).</summary>
            Made,
            /// <summary>What color.rgb() returns up to v5.</summary>
            MadeRgb,
        }

        private readonly Kind _kind;
        private readonly byte _r, _g, _b, _a;

        public double R => _r;
        public double G => _g;
        public double B => _b;
        /// <summary>The opacity, 0 to 255.</summary>
        public int A => _a;
        /// <summary>The transparency in percent, a whole number.</summary>
        public double T => Math.Floor((255 - _a) / 255.0 * 100 + 0.5);

        /// <summary>A color from channels and a transparency in percent, each cut to its range; an na transparency is
        /// fully transparent and an na channel is 0 (both measured).</summary>
        public PineColor(double r, double g, double b, double t)
            : this(Channel(r), Channel(g), Channel(b), Opacity(t), Kind.Color)
        {
        }

        private PineColor(byte r, byte g, byte b, byte a, Kind kind)
        {
            _r = r;
            _g = g;
            _b = b;
            _a = a;
            _kind = kind;
        }

        public static PineColor FromBytes(byte r, byte g, byte b, byte a) => new PineColor(r, g, b, a, Kind.Color);

        // Measured on TradingView (Tealstreet/tealscript-oracle, 30.12.2026, "color na identity v6", "color na-cast v5 / v6",
        // "immediate color discriminator v5"):
        // * v6: `color(na) == color(na)` is true, also for a variable that holds it, but false once the value came out of
        //   an array or the history; every other na color equals nothing.
        // * v5: `color(na)` is the color #00000000 and not na.
        // * v5, a comparison of two constants (ConstEqual): a color that color.new() or color.rgb() returned equals another
        //   such color with the same four bytes, but a literal only when its opacity is below 128; one of color.rgb() with
        //   a red of 128 or more equals neither a literal nor one of color.new(). Calculated on the bar, also when a
        //   variable holds the color, the four bytes decide ("color constructors v5", "materialized NEW v5").
        // Up to v4 none of this is measured; the rules of v5 apply. Two comparisons of constants in v5 come out otherwise on
        // TradingView: `color.rgb(0, 0, 0, 50) == #00000080` is true there and
        // `color.rgb(33, 66, 99, 50.19607843137255) == #2142637F` is false.
        public static readonly PineColor NaCast = new PineColor(0, 0, 0, 0, Kind.NaCast);
        public PineColor Made => IsNa ? this : new PineColor(_r, _g, _b, _a, Kind.Made);
        public PineColor MadeRgb => IsNa ? this : new PineColor(_r, _g, _b, _a, Kind.MadeRgb);
        /// <summary>The value as it comes out of an array, a matrix, a map or the history.</summary>
        public PineColor Stored => _kind == Kind.NaCast ? default : this;

        private static byte Channel(double v) => (byte)(v > 0 ? Math.Min(v, 255) : 0);

        // The order of the operations decides the half ways: 90 % is 25 (1 - 0.9 is just below 0.1), 70 % is 77, 50 % 128
        // (measured, "materialized NEW v6").
        private static byte Opacity(double t) =>
            (byte)(double.IsNaN(t) ? 0 : Math.Floor((1 - Math.Clamp(t, 0, 100) / 100) * 255 + 0.5));

        public bool IsNa => _kind <= Kind.NaCast;
        public static readonly PineColor Na = default;

        /// <summary>A color literal: #RRGGBB or #RRGGBBAA, where AA is the opacity (FF = opaque).</summary>
        public static PineColor FromHex(string hex)
        {
            if (hex.StartsWith("#", StringComparison.Ordinal))
                hex = hex.Substring(1);
            byte Byte(int at) => Convert.ToByte(hex.Substring(at, 2), 16);
            return FromBytes(Byte(0), Byte(2), Byte(4), hex.Length >= 8 ? Byte(6) : (byte)255);
        }

        /// <summary>The same color, or both na (for collections; Pine's `==` is the operator).</summary>
        public bool Equals(PineColor other) =>
            IsNa ? other.IsNa : !other.IsNa && _r == other._r && _g == other._g && _b == other._b && _a == other._a;
        public override bool Equals(object? obj) => obj is PineColor c && Equals(c);
        public override int GetHashCode() => IsNa ? 0 : HashCode.Combine(_r, _g, _b, _a);

        /// <summary>Pine's `==`: the four bytes; an na color equals nothing, except `color(na)` itself in v6 (see
        /// <see cref="NaCast"/>). `!=` with an na color is false as well, the rule of the numbers (<see cref="G.Ne"/>).</summary>
        public static bool operator ==(PineColor a, PineColor b) =>
            a._kind == Kind.NaCast && b._kind == Kind.NaCast || !a.IsNa && !b.IsNa && a.Equals(b);
        public static bool operator !=(PineColor a, PineColor b) => !a.IsNa && !b.IsNa && !a.Equals(b);

        /// <summary>`==` of two constant colors up to v5 (see <see cref="NaCast"/>).</summary>
        public static bool ConstEqual(PineColor a, PineColor b) => !a.IsNa && !b.IsNa && Same(a, b);
        public static bool ConstUnequal(PineColor a, PineColor b) => !a.IsNa && !b.IsNa && !Same(a, b);

        private static bool Same(PineColor a, PineColor b) =>
            a.Equals(b) && (a._kind == b._kind
                || (a._a < 128 || a._kind >= Kind.Made && b._kind >= Kind.Made) && (a._r < 128 || a._kind != Kind.MadeRgb && b._kind != Kind.MadeRgb));

        public override string ToString()
        {
            if (IsNa)
                return "NaN";
            string rgb = $"#{_r:X2}{_g:X2}{_b:X2}";
            return _a == 255 ? rgb : rgb + _a.ToString("X2", CultureInfo.InvariantCulture);
        }
    }

    /// <summary>
    /// A bool of Pine v1 to v5, which can also be na ("In v5, bool variables have three possible values: they can be true,
    /// false, or na", migration guide to v6). The generated code uses it only for a script that can tell na from false
    /// (CSharpEmitter.TellsNaBools); every other script calculates with the bool of C#, where na is false.
    /// Rules: a condition, `not`, `and` and `or` take na for false and never return it (migration guide; for `and`, `or` and
    /// `not` measured on TradingView by PyneSys in v4). A comparison with an na operand is na, for `==` and `!=` of two bools
    /// as well (PyneSys, v5), and so is one with an na color (measured, Tealstreet/tealscript-oracle, CAST_EQ_TYPED_NA).
    /// </summary>
    public readonly struct PineBool : IEquatable<PineBool>
    {
        // 0 = na, so that the default value of the struct is na.
        private readonly byte _state;
        private PineBool(byte state) => _state = state;

        public static readonly PineBool Na = default;
        public static readonly PineBool True = new PineBool(2);
        public static readonly PineBool False = new PineBool(1);

        public bool IsNa => _state == 0;
        /// <summary>The value with na as false: what a v6 body, where no bool is na, reads.</summary>
        public PineBool Known => _state == 2 ? True : False;

        public static implicit operator bool(PineBool x) => x._state == 2;
        public static implicit operator PineBool(bool x) => x ? True : False;

        public static PineBool Of(bool x) => x ? True : False;
        public static PineBool Of(PineBool x) => x;
        /// <summary>A number as a bool: na stays na (measured, tealscript-oracle, "typed na v5", BOOL_ENCODE).</summary>
        public static PineBool From(double x) => double.IsNaN(x) ? Na : Of(Op.Bool(x));

        public static PineBool Eq(PineBool a, PineBool b) => a.IsNa || b.IsNa ? Na : Of(a._state == b._state);
        public static PineBool Ne(PineBool a, PineBool b) => a.IsNa || b.IsNa ? Na : Of(a._state != b._state);

        public static PineBool Eq(double a, double b) => double.IsNaN(a) || double.IsNaN(b) ? Na : Of(G.Eq(a, b));
        public static PineBool Ne(double a, double b) => double.IsNaN(a) || double.IsNaN(b) ? Na : Of(G.Ne(a, b));
        public static PineBool Lt(double a, double b) => double.IsNaN(a) || double.IsNaN(b) ? Na : Of(G.Lt(a, b));
        public static PineBool Le(double a, double b) => double.IsNaN(a) || double.IsNaN(b) ? Na : Of(G.Le(a, b));
        public static PineBool Gt(double a, double b) => double.IsNaN(a) || double.IsNaN(b) ? Na : Of(G.Gt(a, b));
        public static PineBool Ge(double a, double b) => double.IsNaN(a) || double.IsNaN(b) ? Na : Of(G.Ge(a, b));

        /// <summary>The answer of a comparison of two colors: na when one of them is.</summary>
        public static PineBool Colors(PineColor a, PineColor b, bool answer) => a.IsNa || b.IsNa ? Na : Of(answer);

        public bool Equals(PineBool other) => _state == other._state;
        public override bool Equals(object? obj) => obj is PineBool b && Equals(b);
        public override int GetHashCode() => _state;
        /// <summary>The text of str.tostring(): "NaN" for na (PyneSys, measured on TradingView).</summary>
        public override string ToString() => _state switch { 2 => "true", 1 => "false", _ => "NaN" };
    }

    /// <summary>The na value of each represented type.</summary>
    public static class Na<T>
    {
        public static readonly T Value = Make();

        private static T Make()
        {
            if (typeof(T) == typeof(double))
                return (T)(object)double.NaN;
            if (typeof(T) == typeof(object))
                return (T)(object)double.NaN;
            if (!typeof(T).IsValueType || !typeof(System.Runtime.CompilerServices.ITuple).IsAssignableFrom(typeof(T)))
                return default!;
            // A tuple is na in every part; one of more than seven parts holds the rest as another tuple.
            object tuple = default(T)!;
            foreach (var part in typeof(T).GetFields())
                part.SetValue(tuple, typeof(Na<>).MakeGenericType(part.FieldType).GetField(nameof(Value))!.GetValue(null));
            return (T)tuple;
        }
    }

    /// <summary>na tests and replacements for every represented type.</summary>
    public static class Na
    {
        public static bool Is(double x) => double.IsNaN(x);
        public static bool Is(bool x) => false;
        public static bool Is(string? x) => string.IsNullOrEmpty(x);
        public static bool Is(PineColor x) => x.IsNa;
        public static bool Is(object? x) => x switch
        {
            null => true,
            double d => double.IsNaN(d),
            PineColor c => c.IsNa,
            string { Length: 0 } => true,
            _ => false,
        };

        public static double Nz(double x) => double.IsNaN(x) ? 0 : x;
        public static double Nz(double x, double replacement) => double.IsNaN(x) ? replacement : x;
        public static bool Nz(bool x) => x;
        public static bool Nz(bool x, bool replacement) => x;
        public static string Nz(string? x) => x ?? "";
        public static string? Nz(string? x, string? replacement) => x ?? replacement;
        public static PineColor Nz(PineColor x) => x.IsNa ? PineColor.FromBytes(0, 0, 0, 0) : x;
        public static PineColor Nz(PineColor x, PineColor replacement) => x.IsNa ? replacement : x;
        public static T? Nz<T>(T? x, T? replacement) where T : class => x ?? replacement;
        public static T? Nz<T>(T? x) where T : class => x;
    }

    /// <summary>
    /// The history of one value: an entry per bar on which the code that sets it ran. A second set on the same bar
    /// overwrites (a loop, a reassignment after the declaration); the first set on a new bar appends. Offset 0 is the
    /// newest entry, an offset past the oldest gives na. A series of the script's own values is made with
    /// <c>held: true</c>: a bar on which the code did not run gets the last value before it, so an offset counts bars
    /// of the chart (user manual v6, "Time series in scopes": "the variable's last committed value as of the bar at the
    /// specified offset"; export 9d068c73947a of Tealstreet/tealscript-oracle, 24626 bars). The built-ins of `ta` keep
    /// one entry per call.
    /// </summary>
    public sealed class Series<T> : IPineSeriesState, IPineHistory
    {
        private static readonly bool s_valueType = typeof(T).IsValueType;
        private readonly bool _held;
        private T[] _values = new T[64];
        private int _count;
        private int _bar = int.MinValue;

        public Series(bool held = false) => _held = held;

        public int Count => _count;
        public int LastBar => _bar;

        public void Set(int bar, T value)
        {
            if (bar == _bar && _count > 0)
            {
                _values[_count - 1] = value;
                return;
            }
            if (s_collection)
                Reopen(bar);
            if (_held && _count > 0)
                for (int skipped = bar - _bar - 1; skipped > 0; skipped--)
                    Append(_values[_count - 1]);
            Append(value);
            _bar = bar;
        }

        private void Append(T value)
        {
            if (_count == _values.Length)
                Array.Resize(ref _values, _values.Length * 2);
            _values[_count++] = value;
        }

        /// <summary>Sets and returns the value (for an assignment used as an expression).</summary>
        public T Put(int bar, T value)
        {
            Set(bar, value);
            return value;
        }

        public T this[int offset] => (uint)offset < (uint)_count ? _values[_count - 1 - offset] : Outside(offset);

        private static T Outside(int offset)
        {
            PineHistory.Offset(offset);
            return Na<T>.Value;
        }

        /// <summary>The stored entries, oldest first: offset k is <c>Values[Count - 1 - k]</c>. For the window
        /// built-ins that walk many offsets per call.</summary>
        internal ReadOnlySpan<T> Values => new ReadOnlySpan<T>(_values, 0, _count);

        /// <summary>The value <paramref name="offset"/> entries back; an na offset is 0, the current value (measured on
        /// TradingView, Tealstreet/tealscript-oracle: `close[int(na)]`, v5 and v6), a fractional one is truncated (see
        /// TaMath.Len).</summary>
        public T Get(double offset)
        {
            int back = PineHistory.Offset(offset);
            return s_collection ? Closed(back) : this[back];
        }

        // --- [CLOSED-COLLECTIONS] -------------------------------------------------------------------------------------
        // The history of an array, a matrix or a map is the collection as it was when that bar closed: a shallow copy, whose
        // elements (objects, drawings) stay shared, also when the variable took it before the bar's last change of it. The
        // history of an object of a user-defined type and of a drawing is the object itself, with the fields it has now
        // (PyneSys on TradingView, CAPITALCOM:EURUSD 1D, 2026: PyneCore test_182_collection_series_history; user manual, FAQ,
        // data structures: "the previous committed states of any array"). So a series of collections puts a copy in the place
        // of the collection when a bar it was set on closes; a collection that did not change keeps the copy it had.

        /// <summary>The value is an array, a matrix or a map.</summary>
        private static readonly bool s_collection = typeof(IPineCollection).IsAssignableFrom(typeof(T));

        /// <summary>The elements the copies of one series may hold; beyond it the oldest go, and reading one is refused.</summary>
        private const long MaxKept = 20_000_000;

        private sealed class Copies
        {
            /// <summary>The collection of the newest entry, while the entry itself holds its copy.</summary>
            public T Live = default!;
            public bool Closed;
            /// <summary>The newest copy, what it was taken of, and the count of its changes then.</summary>
            public object? Last;
            public IPineCollection? Source;
            public int Changes;
            public long Kept;
            /// <summary>Entries before this one are not known.</summary>
            public int First;
        }

        private readonly Copies? _copies = s_collection ? new Copies() : null;

        /// <summary>Before the first set on a new bar: the series asks for the bar's end. A collection that changed on bars the
        /// code did not run on has no measured history there.</summary>
        private void Reopen(int bar)
        {
            var copies = _copies!;
            if (_held && _count > 0 && bar - _bar > 1 && copies is { Closed: true, Live: IPineCollection live } && !live.Shows(copies.Last!, copies.Changes))
                copies.First = _count + (bar - _bar - 1);
            copies.Closed = false;
            PineContext.Current?.OpenHistories.Add(this);
        }

        void IPineHistory.Close()
        {
            var copies = _copies!;
            if (_count == 0 || copies.Closed)
                return;   // its first set, or the set on this bar, belonged to an execution that was taken back
            int newest = _count - 1;
            copies.Live = _values[newest];
            copies.Closed = true;
            if (copies.Live is not IPineCollection live)
                return;
            if (copies.Last is null || !ReferenceEquals(live, copies.Source) || !live.Shows(copies.Last, copies.Changes))
            {
                copies.Last = live.Closed();
                (copies.Source, copies.Changes) = (live, live.Changes);
                for (copies.Kept += live.Size; copies.Kept > MaxKept && copies.First < newest; copies.First++)
                    if (_values[copies.First] is IPineCollection oldest && !ReferenceEquals(oldest, _values[copies.First + 1]))
                        copies.Kept -= oldest.Size;
            }
            _values[newest] = (T)copies.Last;
        }

        /// <summary>An entry of a series of collections, by its offset.</summary>
        private T Closed(int back)
        {
            if (back == 0)
                return Current;
            int at = _count - 1 - back;
            if (at < 0)
                return Na<T>.Value;
            if (at < _copies!.First)
                throw new PineNotSupportedException($"the array, matrix or map a variable held {back} bars ago (its copies since then hold more than {MaxKept} elements, or it changed on a bar on which the code that sets the variable did not run, which is not measured)");
            return _values[at];
        }

        public T Current => _count == 0 ? Na<T>.Value : _copies is { Closed: true } copies ? copies.Live : _values[_count - 1];

        /// <summary>Another collection in the place of the current one (<see cref="PineOwners"/>).</summary>
        internal void Replace(T value)
        {
            if (_copies is { Closed: true } copies)
                copies.Live = value;
            else
                _values[_count - 1] = value;
        }

        // The entries below the count do not change once a later bar has begun (a set on a new bar appends), so the
        // count, the bar and the buffer are what an execution of the bar can change (PineStateSnapshot).
        Action IPineSeriesState.Snapshot(Action<object?>? visit)
        {
            var values = _values;
            int count = _count, bar = _bar;
            // An object a variable keeps over many bars fills a run of entries; the visitor records it once, so the run
            // is visited by its first entry (a `var` array or object would be visited once per bar of history on every
            // bar with a fill). The copy of an array does not change, only the objects it holds can.
            if (visit is not null)
                for (int i = 0; i < count; i++)
                    if (s_valueType || i == 0 || !ReferenceEquals(values[i], values[i - 1]))
                    {
                        if (values[i] is IPineCollection { Fixed: true } copy)
                            copy.VisitElements(visit);
                        else
                            visit(values[i]);
                    }
            var (live, closed) = _copies is null ? (default!, false) : (_copies.Live, _copies.Closed);
            if (closed)
                visit?.Invoke(live);
            return () =>
            {
                _values = values;
                _count = count;
                _bar = bar;
                if (_copies is not null)
                    (_copies.Live, _copies.Closed) = (live, closed);
            };
        }

        /// <summary>For a value recorded at the end of every bar (a built-in variable's history): during bar n the
        /// entries are those of bars 0 .. n-1, so offset k (k >= 1) is the entry k-1 back.</summary>
        public T Before(double offset)
        {
            int back = PineHistory.Offset(offset);
            return back < 1 ? Na<T>.Value : this[back - 1];
        }
    }

    /// <summary>The offset of the history operator: `x[offset]`.</summary>
    public static class PineHistory
    {
        /// <summary>An na offset is 0 (measured on TradingView, Tealstreet/tealscript-oracle: `close[int(na)]`, v5 and v6), a
        /// fraction is cut, and one below 0 or above 10000 stops the script on the bar it is read (measured there in v5 and
        /// v6: -1, -1.1, an offset past the int range, `close[close]`).</summary>
        public static int Offset(double offset)
        {
            if (double.IsNaN(offset))
                return 0;
            double back = Math.Truncate(offset);
            if (back < 0 || back > 10000)
                throw new PineRuntimeException("The script attempts to reference historical data that is too far from the current bar ("
                    + Math.Clamp(back, int.MinValue, int.MaxValue).ToString("0", CultureInfo.InvariantCulture)
                    + " bars back). The history-referencing length for the expression must be a value between 0 and 10000.");
            return (int)back;
        }
    }

    /// <summary>The state one call site of a stateful built-in (ta.*, request.*, math.sum, ...) owns.</summary>
    public sealed class CallState
    {
        [ThreadStatic] private static int s_next;

        /// <summary>The call site's number in its script instance. The generated code creates every call state with
        /// the instance (field initializers, in the order of the generated fields, nested states included), so a call
        /// site has the same number in every instance of the script: request.security() finds the value of its call
        /// site in the instance that runs in the requested context by it.</summary>
        public readonly int Id;

        public object? State;

        public CallState() => Id = s_next++;

        private CallState(int id) => Id = id;

        /// <summary>A call state inside another one's state (a v4 helper that keeps a built-in's state for its call
        /// site); it takes no number, so the numbering of the instance's call sites stays the same.</summary>
        internal static CallState Inner() => new CallState(-1);

        /// <summary>Starts the numbering for the next script instance (call before constructing it, on its thread).</summary>
        public static void Restart() => s_next = 0;

        public TState Get<TState>() where TState : class, new() => State as TState ?? (TState)(State = new TState());
    }

    /// <summary>A Pine runtime error (runtime.error(), an index out of range, ...): it stops the script, as on
    /// TradingView.</summary>
    public sealed class PineRuntimeException : Exception
    {
        public PineRuntimeException(string message) : base(message) { }
    }

    /// <summary>A run stopped at the time limit its host set (<see cref="PineContext.Deadline"/>, CPU time of the run's
    /// thread); not a Pine error.</summary>
    public sealed class PineTimeLimitException : Exception
    {
        public PineTimeLimitException(string message) : base(message) { }
    }

    /// <summary>A built-in the runtime cannot execute as TradingView does: it stops the run loudly instead of
    /// approximating.</summary>
    public sealed class PineNotSupportedException : Exception
    {
        public PineNotSupportedException(string message) : base(message) { }
    }
}
