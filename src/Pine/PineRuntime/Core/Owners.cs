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

namespace QuantroLean.Pine.Runtime
{
    /// <summary>An object of a user-defined type that can reach an array, a matrix or a map through its fields; the code
    /// generator writes <see cref="Keep"/>.</summary>
    public interface IPineOwner
    {
        /// <summary>Hands every such field to <paramref name="owners"/>, in the order they are declared.</summary>
        void Keep(PineOwners owners);
    }

    /// <summary>
    /// From one bar to the next every `var` or `varip` variable and every field of an object keeps an array of its own. Two of
    /// them that take the same array on a bar share it on that bar; when the bar closes each gets the array as it is then, and
    /// from the next bar on a change through one no longer shows in the other. Objects of user-defined types stay shared, and so
    /// do the elements of the arrays. A slice stays with the array that the last variable or field before it keeps, of those
    /// that shared its source. Measured on TradingView in October 2026 (BINANCE:BTCUSDT 1D, v5 and v6, one value per variable
    /// after 3350 bars; helenananaa/pine-compat-runtime, MIT, docs/evidence, "array persistence" 42 and "collection library
    /// ownership" 45): `var b = a` for every pair of var and varip, two fields of an object, a variable in a loop, one assigned
    /// from a parameter, slices of the first, the second and a passing name of the array. For a matrix or a map nothing is
    /// measured: one that is kept twice and changes on a later bar is refused.
    /// </summary>
    public sealed class PineOwners
    {
        private readonly HashSet<object> _objects = new HashSet<object>(ReferenceEqualityComparer.Instance);
        private readonly Stack<IPineOwner> _pending = new Stack<IPineOwner>();
        /// <summary>By every array found so far: the one its last keeper has now.</summary>
        private readonly Dictionary<object, IPineCollection> _latest = new Dictionary<object, IPineCollection>(ReferenceEqualityComparer.Instance);

        /// <summary>The matrices and maps that are kept twice, each with its state when the last bar closed.</summary>
        private readonly Dictionary<IPineCollection, object> _unmeasured = new Dictionary<IPineCollection, object>(ReferenceEqualityComparer.Instance);

        /// <summary>Gives every variable and field that <paramref name="keep"/> hands over its own array; true when a matrix or
        /// a map stays with two of them, so that the next bar's end has to look again.</summary>
        internal bool Separate(Action<PineOwners> keep)
        {
            foreach (var (collection, closed) in _unmeasured)
                if (!collection.Shows(closed, collection.Changes))
                    throw new PineNotSupportedException("a matrix or a map that two `var` variables or object fields took on an earlier bar and that changed since (of an array each has its own from the next bar on; for a matrix or a map it is not measured)");
            _unmeasured.Clear();
            keep(this);
            _objects.Clear();
            _latest.Clear();
            return _unmeasured.Count > 0;
        }

        /// <summary>A variable or a field.</summary>
        public void Slot<T>(ref T slot) where T : class
        {
            slot = (T)Own(slot)!;
            while (_pending.TryPop(out var next))
                next.Keep(this);
        }

        /// <summary>A variable whose history the script reads.</summary>
        public void Slot<T>(Series<T> slot) where T : class
        {
            T held = slot.Current, own = held;
            Slot(ref own);
            if (!ReferenceEquals(held, own))
                slot.Replace(own);
        }

        /// <summary>An element of a collection, or a field, that may be an object.</summary>
        internal void Visit(object? element)
        {
            if (element is IPineOwner owner && _objects.Add(owner))
                _pending.Push(owner);
        }

        private object? Own(object? held)
        {
            if (held is not IPineCollection collection)
            {
                Visit(held);
                return held;
            }
            bool shared = _latest.ContainsKey(collection);
            var own = shared ? collection.Twin() : collection;
            if (own is null)
            {
                _unmeasured[collection] = collection.Closed();
                return held;
            }
            if (own.Source is { } source && _latest.TryGetValue(source, out var kept))
                own.Source = kept;
            _latest[collection] = own;
            own.Keepers = 1;
            if (!shared)
                own.VisitOwners(this);
            return own;
        }
    }
}
