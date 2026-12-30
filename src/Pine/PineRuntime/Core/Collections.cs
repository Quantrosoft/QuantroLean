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
using System.Collections;
using System.Collections.Generic;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>TradingView's limit on the size of a collection: "Pine Script collections (arrays, matrices, and maps)
    /// can have a maximum of 100,000 elements. Each key-value pair in a map contains two elements, meaning maps can
    /// contain a maximum of 50,000 key-value pairs" (user manual v6, Writing / Limitations, Collections, read
    /// 10.12.2026), and storing more stops the script with a runtime error ("Attempting to store more than 100,000
    /// elements within a collection", user manual v6, FAQ / Alerts, "Debug script errors"). TradingView's message is not
    /// recorded, so the text is this engine's.</summary>
    public static class PineLimits
    {
        public const int MaxCollectionElements = 100_000;

        /// <summary>The longest text: "strings can contain up to 40,960 encoded characters" (user manual v6, Release notes and
        /// Concepts / Strings, read 30.12.2026). A longer one stops the script; TradingView's message is not recorded, so the
        /// text is this engine's.</summary>
        public const int MaxStringLength = 40_960;

        /// <summary>Stops the script when a text would have more characters than the limit.</summary>
        internal static void Characters(double count, string what)
        {
            if (count > MaxStringLength)
                throw new PineRuntimeException($"{what} would have {count.ToString("0", System.Globalization.CultureInfo.InvariantCulture)} characters; a string can have at most {MaxStringLength}.");
        }

        /// <summary>The text, when it is within the limit.</summary>
        internal static string Text(string text, string what)
        {
            Characters(text.Length, what);
            return text;
        }

        /// <summary>Stops the script when a collection would hold more elements than the limit.</summary>
        internal static void Elements(long count, string what)
        {
            if (count > MaxCollectionElements)
                throw new PineRuntimeException($"{what} would hold {count} elements; a collection can hold at most {MaxCollectionElements}.");
        }

        /// <summary>Stops the script when a map would hold more pairs than the limit: a pair counts as two elements (measured on
        /// TradingView, Tealstreet/tealscript-oracle, v6).</summary>
        internal static void Pairs(long count)
        {
            if (count > MaxCollectionElements / 2)
                throw new PineRuntimeException($"A map cannot have more than {MaxCollectionElements / 2} key-value pairs. The current size is {count}.");
        }
    }

    /// <summary>What the history of a variable (<see cref="Series{T}"/>, [CLOSED-COLLECTIONS]) needs of an array, a matrix or
    /// a map of any type.</summary>
    internal interface IPineCollection
    {
        /// <summary>The elements it holds, a map's pair as two.</summary>
        int Size { get; }

        /// <summary>A count its changes raise; 0 where they are not counted.</summary>
        int Changes { get; }

        /// <summary>The shallow copy a closed bar keeps.</summary>
        object Closed();

        /// <summary>Whether <paramref name="copy"/>, taken of this collection when <see cref="Changes"/> was
        /// <paramref name="changes"/>, still shows it as it is.</summary>
        bool Shows(object copy, int changes);

        /// <summary>A copy that cannot be changed.</summary>
        bool Fixed { get; }

        /// <summary>Calls <paramref name="visit"/> for every element that may refer to something the script can change.</summary>
        void VisitElements(Action<object?> visit);

        /// <summary>How often a variable or field that lives from bar to bar took it since <see cref="PineOwners"/> last gave
        /// each its own (<see cref="PineContext.Own"/>).</summary>
        int Keepers { get; set; }

        /// <summary>A second array as it is, a slice also of its source, with the same count of changes; null for a matrix
        /// or a map.</summary>
        IPineCollection? Twin();

        /// <summary>The array it is a slice of, else null.</summary>
        IPineCollection? Source { get; set; }

        /// <summary>Hands the elements that can hold collections to <paramref name="owners"/>.</summary>
        void VisitOwners(PineOwners owners);
    }

    /// <summary>A Pine array: a reference to a resizable list (na = null). The result of array.slice is a view of its
    /// source over the index range [from, to), as the user manual describes and shows it (v6, Language / Arrays,
    /// "Slicing arrays", read 10.12.2026, with TradingView's table of its v6 demo; the v5 manual's "Slicing" the same for
    /// a source that still covers the range): the slice's element i is the source's element from + i, the elements the
    /// source holds in the range whatever changes the source; an element the slice changes is changed in the source, and
    /// one it inserts or removes is inserted into or removed from the source, widening or narrowing the range ("The
    /// maximum index range covered by a slice changes only if the script explicitly inserts new elements into the slice
    /// or removes existing ones"). In a v6 script a source that ends inside or before the range shows the elements it still
    /// has there, none at last, and the slice fills again as the source grows (rows 3 and 4 of the table; PyneCore
    /// t06_array test_013, measured on TradingView). Refused when the slice is used: such a source in a v1 to v5 script (the
    /// v5 manual describes the error "Slice is out of bounds of the parent array" for it, which v6 does not have; not
    /// measured for v5), and a slice that inserts or removes elements while its source holds fewer elements than its
    /// range.</summary>
    public sealed class PineArray<T> : IEnumerable<T>, IPineCollection
    {
        private static readonly bool s_references = PineStateSnapshot.MayHoldReferences(typeof(T));

        /// <summary>The state of a closed bar, which the script gets with the history operator: a change of it, also through a
        /// slice, stops the script (measured on TradingView, Tealstreet/tealscript-oracle, "Collection08 historical slice set",
        /// v6; a slice of its copy can be changed).</summary>
        private bool _historical;

        int IPineCollection.Size => Items.Count;
        int IPineCollection.Changes => Writes;
        bool IPineCollection.Fixed => _historical;
        object IPineCollection.Closed() => new PineArray<T>(Items) { _historical = true };
        bool IPineCollection.Shows(object copy, int changes) => Items is not null && Writes == changes;

        private static readonly bool s_owners = typeof(IPineOwner).IsAssignableFrom(typeof(T));
        int IPineCollection.Keepers { get; set; }

        IPineCollection? IPineCollection.Twin() => new PineArray<T>(_items)
        {
            _historical = _historical,
            _source = _source, _from = _from, _to = _to, _shown = _shown, _sourceWrites = _sourceWrites, _version = _version,
            Writes = Writes,
        };

        IPineCollection? IPineCollection.Source
        {
            get => _source;
            set => _source = (PineArray<T>?)value;
        }

        void IPineCollection.VisitOwners(PineOwners owners)
        {
            if (s_owners)
                foreach (var item in _items)
                    owners.Visit(item);
        }

        void IPineCollection.VisitElements(Action<object?> visit)
        {
            if (s_references)
                foreach (var item in _items)
                    visit(item);
        }

        private readonly List<T> _items;
        private PineArray<T>? _source;
        private int _from, _to, _shown, _sourceWrites, _version;

        /// <summary>The changes of the elements or the size so far; a slice compares it with the count it saw
        /// last.</summary>
        internal int Writes;

        /// <summary>The elements, a slice brought up to date with its source first. Whoever changes them calls
        /// <see cref="Wrote"/> afterwards.</summary>
        public List<T> Items
        {
            get
            {
                if (_source is not null)
                    Sync();
                return _items;
            }
        }

        public PineArray() => _items = new List<T>();
        public PineArray(IEnumerable<T> items) => _items = new List<T>(items);
        public PineArray(int size, T value)
        {
            PineLimits.Elements(size, "An array");
            _items = new List<T>(Math.Max(size, 0));
            for (int i = 0; i < size; i++)
                _items.Add(value);
        }

        /// <summary>The view source[from..to) of array.slice in a script of the given Pine version.</summary>
        internal static PineArray<T> Slice(PineArray<T> source, int from, int to, int version)
        {
            var slice = new PineArray<T>(source.Items.GetRange(from, to - from));
            slice._source = source;
            slice._from = from;
            slice._to = to;
            slice._shown = to - from;
            slice._sourceWrites = source.Writes;
            slice._version = version;
            return slice;
        }

        /// <summary>Brings a slice up to date with its source after the source changed: the source's elements in the
        /// range (see the class summary for a source that holds fewer). A new view counts as a change of the slice (a
        /// slice of this slice follows it).</summary>
        private void Sync()
        {
            var source = _source!.Items;
            if (_source.Writes == _sourceWrites)
                return;
            int shown = Math.Max(0, Math.Min(_to, source.Count) - _from);
            if (shown < _to - _from && _version < 6)
                throw new PineNotSupportedException($"array.slice() in a v{_version} script: the source array no longer covers the slice's range (the v5 manual describes a runtime error, in v6 the slice shrinks; not measured for v{_version})");
            _items.Clear();
            if (shown > 0)
                _items.AddRange(source.GetRange(_from, shown));
            _shown = shown;
            _sourceWrites = _source.Writes;
            Writes++;
        }

        /// <summary>After a change of the elements or the size: checks the size against <see cref="PineLimits"/>,
        /// counts the change, and writes a slice through to its source (the elements the slice showed are replaced by
        /// its elements, and the range widens or narrows by the change of its size).</summary>
        internal void Wrote()
        {
            if (_historical)
                throw new PineRuntimeException("Cannot modify the elements of a historical array or any slices of that array. Instead of modifying an array referenced by an ID retrieved with the `[]` operator, create a shallow copy of the array with `array.copy()`, then modify the copy or a slice of that copy.");
            PineLimits.Elements(_items.Count, "An array");
            Writes++;
            if (_source is null)
                return;
            var source = _source._items;
            int delta = _items.Count - _shown;
            if (delta != 0 && _shown < _to - _from)
                throw new PineNotSupportedException("array.slice(): a slice that inserts or removes elements while its source holds fewer elements than its range (where TradingView puts them then is not shown)");
            if (_shown == 0 && _items.Count == 0)
                return;
            source.RemoveRange(_from, _shown);
            source.InsertRange(_from, _items);
            _to += delta;
            _shown = _items.Count;
            _source.Wrote();
            _sourceWrites = _source.Writes;
        }

        public int Count => Items.Count;

        /// <summary>The position of index, counted from the end when negative (array.get(id, -1) is the last
        /// element); out of range stops the script as on TradingView.</summary>
        public int Index(double index)
        {
            if (double.IsNaN(index))
                throw new PineRuntimeException("Index is na");
            int i = (int)index;
            if (i < 0)
                i += Items.Count;
            if (i < 0 || i >= Items.Count)
                throw new PineRuntimeException($"Index {(int)index} is out of bounds. Array size is {Items.Count}.");
            return i;
        }

        public T this[double index]
        {
            get => Items[Index(index)];
            set
            {
                Items[Index(index)] = value;
                Wrote();
            }
        }

        public IEnumerator<T> GetEnumerator() => Items.GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => Items.GetEnumerator();
        public override string ToString() => "[" + string.Join(", ", Items.ConvertAll(x => P.FormatValue(x))) + "]";
    }

    /// <summary>A Pine map: keys in insertion order (na = null).</summary>
    public sealed class PineMap<TKey, TValue> : IPineCollection where TKey : notnull
    {
        public readonly OrderedDictionary<TKey, TValue> Items = new OrderedDictionary<TKey, TValue>();
        public int Count => Items.Count;

        int IPineCollection.Size => 2 * Items.Count;
        int IPineCollection.Changes => 0;
        bool IPineCollection.Fixed => false;
        void IPineCollection.VisitElements(Action<object?> visit) => visit(this);

        private static readonly bool s_owners = typeof(IPineOwner).IsAssignableFrom(typeof(TValue));
        int IPineCollection.Keepers { get; set; }
        IPineCollection? IPineCollection.Source { get => null; set { } }
        IPineCollection? IPineCollection.Twin() => null;

        void IPineCollection.VisitOwners(PineOwners owners)
        {
            if (s_owners)
                foreach (var (_, value) in Items)
                    owners.Visit(value);
        }

        object IPineCollection.Closed()
        {
            var copy = new PineMap<TKey, TValue>();
            foreach (var (key, value) in Items)
                copy.Items.Add(key, value);
            return copy;
        }

        bool IPineCollection.Shows(object copy, int changes)
        {
            var items = ((PineMap<TKey, TValue>)copy).Items;
            if (items.Count != Items.Count)
                return false;
            for (int i = 0; i < items.Count; i++)
            {
                var (a, b) = (items.GetAt(i), Items.GetAt(i));
                if (!EqualityComparer<TKey>.Default.Equals(a.Key, b.Key) || !EqualityComparer<TValue>.Default.Equals(a.Value, b.Value))
                    return false;
            }
            return true;
        }
    }

    /// <summary>A Pine matrix: rows x columns (na = null).</summary>
    public sealed class PineMatrix<T> : IPineCollection
    {
        int IPineCollection.Size => Rows.Count * Columns;
        int IPineCollection.Changes => 0;
        bool IPineCollection.Fixed => false;
        void IPineCollection.VisitElements(Action<object?> visit) => visit(this);
        object IPineCollection.Closed() => Copy();

        private static readonly bool s_owners = typeof(IPineOwner).IsAssignableFrom(typeof(T));
        int IPineCollection.Keepers { get; set; }
        IPineCollection? IPineCollection.Source { get => null; set { } }
        IPineCollection? IPineCollection.Twin() => null;

        void IPineCollection.VisitOwners(PineOwners owners)
        {
            if (s_owners)
                foreach (var row in Rows)
                    foreach (var element in row)
                        owners.Visit(element);
        }

        bool IPineCollection.Shows(object copy, int changes)
        {
            var other = (PineMatrix<T>)copy;
            if (other.Columns != Columns || other.Rows.Count != Rows.Count)
                return false;
            for (int r = 0; r < Rows.Count; r++)
                for (int c = 0; c < Columns; c++)
                    if (!EqualityComparer<T>.Default.Equals(Rows[r][c], other.Rows[r][c]))
                        return false;
            return true;
        }

        public readonly List<List<T>> Rows = new List<List<T>>();
        public int Columns;

        public PineMatrix() { }
        public PineMatrix(int rows, int columns, T value)
        {
            PineLimits.Elements((long)Math.Max(rows, 0) * Math.Max(columns, 0), "A matrix");
            Columns = Math.Max(columns, 0);
            for (int r = 0; r < rows; r++)
            {
                var row = new List<T>(Columns);
                for (int c = 0; c < Columns; c++)
                    row.Add(value);
                Rows.Add(row);
            }
        }

        public int RowCount => Rows.Count;

        // An na row or column index: for arrays OpenPineScript's TradingView probe records that get returns na and set
        // fails (see Arrays.cs); for matrices PyneSys measured matrix.get, set, row and col (handled there before these
        // are called); for the other matrix functions nothing is measured yet, so it is refused.
        public int RowIndex(double r)
        {
            if (double.IsNaN(r))
                throw new PineNotSupportedException("a matrix row index na (TradingView's handling is not measured yet)");
            int i = (int)r;
            if (i < 0 || i >= Rows.Count)
                throw new PineRuntimeException($"Row index {r} is out of bounds. The matrix has {Rows.Count} rows.");
            return i;
        }

        public int ColumnIndex(double c)
        {
            if (double.IsNaN(c))
                throw new PineNotSupportedException("a matrix column index na (TradingView's handling is not measured yet)");
            int i = (int)c;
            if (i < 0 || i >= Columns)
                throw new PineRuntimeException($"Column index {c} is out of bounds. The matrix has {Columns} columns.");
            return i;
        }

        public T this[double r, double c]
        {
            get => Rows[RowIndex(r)][ColumnIndex(c)];
            set => Rows[RowIndex(r)][ColumnIndex(c)] = value;
        }

        public PineMatrix<T> Copy()
        {
            var m = new PineMatrix<T> { Columns = Columns };
            foreach (var row in Rows)
                m.Rows.Add(new List<T>(row));
            return m;
        }
    }

    /// <summary>The value of a for...in loop over a map: [key, value]. A loop over an na array, matrix or map is
    /// refused: the reference manual does not say what it does, and it is not measured yet.</summary>
    public static class PineIterate
    {
        private static TCollection NotNa<TCollection>(TCollection? collection, string what) where TCollection : class =>
            collection ?? throw new PineNotSupportedException($"a for...in loop over an na {what} (TradingView's handling is not measured yet)");

        public static IEnumerable<(double, T)> Indexed<T>(PineArray<T> a)
        {
            NotNa(a, "array");
            // TradingView allows changing the array inside the loop; iterate by position over the live list.
            for (int i = 0; i < a.Items.Count; i++)
                yield return (i, a.Items[i]);
        }

        public static IEnumerable<T> Values<T>(PineArray<T> a)
        {
            NotNa(a, "array");
            for (int i = 0; i < a.Items.Count; i++)
                yield return a.Items[i];
        }

        public static IEnumerable<(TKey, TValue)> Pairs<TKey, TValue>(PineMap<TKey, TValue> m) where TKey : notnull
        {
            foreach (var p in new List<KeyValuePair<TKey, TValue>>(NotNa(m, "map").Items))
                yield return (p.Key, p.Value);
        }

        public static IEnumerable<PineArray<T>> Rows<T>(PineMatrix<T> m)
        {
            foreach (var row in NotNa(m, "matrix").Rows)
                yield return new PineArray<T>(row);
        }

        public static IEnumerable<(double, PineArray<T>)> IndexedRows<T>(PineMatrix<T> m)
        {
            NotNa(m, "matrix");
            for (int i = 0; i < m.Rows.Count; i++)
                yield return (i, new PineArray<T>(m.Rows[i]));
        }
    }
}
