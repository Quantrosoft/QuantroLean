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
    /// <summary>A Pine array: a reference to a resizable list (na = null). The result of array.slice is a view of its
    /// source: "If an object from the slice changes, the changes are applied to both the new and the original arrays"
    /// (reference v6, array.slice, read 09.12.2026), and PyneSys measured that a push to a slice inserts at the slice
    /// end inside the source (PyneCore lib/array.py slice()). A change of the slice is written through to its source;
    /// a change of the source's elements shows in the slice. A source whose size changes after the slice was taken
    /// (other than through the slice itself) is refused when the slice is used next: how TradingView's view follows
    /// that is not measured.</summary>
    public sealed class PineArray<T> : IEnumerable<T>
    {
        private readonly List<T> _items;
        private PineArray<T>? _source;
        private int _from, _count, _sourceWrites, _sourceCount;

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
            _items = new List<T>(Math.Max(size, 0));
            for (int i = 0; i < size; i++)
                _items.Add(value);
        }

        /// <summary>The view source[from..to) of array.slice.</summary>
        internal static PineArray<T> Slice(PineArray<T> source, int from, int to)
        {
            var slice = new PineArray<T>(source.Items.GetRange(from, to - from));
            slice._source = source;
            slice._from = from;
            slice._count = to - from;
            slice._sourceWrites = source.Writes;
            slice._sourceCount = source._items.Count;
            return slice;
        }

        private void Sync()
        {
            var source = _source!.Items;
            if (_source.Writes == _sourceWrites)
                return;
            if (source.Count != _sourceCount)
                throw new PineNotSupportedException("array.slice(): the source array changed its size after the slice was taken (how TradingView's view follows that is not measured)");
            _items.Clear();
            _items.AddRange(source.GetRange(_from, _count));
            _sourceWrites = _source.Writes;
        }

        /// <summary>After a change of the elements or the size: counts it, and writes a slice through to its source
        /// (the slice's range in the source is replaced by the slice's elements).</summary>
        internal void Wrote()
        {
            Writes++;
            if (_source is null)
                return;
            var source = _source._items;
            source.RemoveRange(_from, _count);
            source.InsertRange(_from, _items);
            _count = _items.Count;
            _source.Wrote();
            _sourceWrites = _source.Writes;
            _sourceCount = source.Count;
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
    public sealed class PineMap<TKey, TValue> where TKey : notnull
    {
        public readonly OrderedDictionary<TKey, TValue> Items = new OrderedDictionary<TKey, TValue>();
        public int Count => Items.Count;
    }

    /// <summary>A Pine matrix: rows x columns (na = null).</summary>
    public sealed class PineMatrix<T>
    {
        public readonly List<List<T>> Rows = new List<List<T>>();
        public int Columns;

        public PineMatrix() { }
        public PineMatrix(int rows, int columns, T value)
        {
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
