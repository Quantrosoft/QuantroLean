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
    /// <summary>A Pine array: a reference to a resizable list (na = null).</summary>
    public sealed class PineArray<T> : IEnumerable<T>
    {
        public readonly List<T> Items;

        public PineArray() => Items = new List<T>();
        public PineArray(IEnumerable<T> items) => Items = new List<T>(items);
        public PineArray(int size, T value)
        {
            Items = new List<T>(Math.Max(size, 0));
            for (int i = 0; i < size; i++)
                Items.Add(value);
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
            set => Items[Index(index)] = value;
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
        // fails (see Arrays.cs); for matrices nothing is measured yet, so it is refused.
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
