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

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// [ASSUME] The engine refuses a script where TradingView's behaviour is not measured or a series is missing. For
    /// sorting a large collection that is too strict: most of those places are the text of a label, an end date beyond
    /// the year 9999 or a filter the script leaves switched off. Between <see cref="Begin"/> and <see cref="End"/> the
    /// run of this thread goes on there with one named assumption, and the list of the assumptions it used belongs to
    /// its result: such a run says whether a script is worth a closer look, not what TradingView shows. Outside (every
    /// other host, and PineMatrix without --assume) nothing changes.
    /// </summary>
    public static class PineAssumptions
    {
        private sealed class State
        {
            public readonly SortedSet<string> Used = new SortedSet<string>(StringComparer.Ordinal);
            public readonly Dictionary<string, bool> Bars = new Dictionary<string, bool>(StringComparer.Ordinal);
            public HashSet<string> OwnSymbols = new HashSet<string>(StringComparer.Ordinal);
        }

        [ThreadStatic] private static State? _state;

        public static bool Active => _state is not null;

        /// <summary>Starts the assumptions of the calling thread. <paramref name="ownSymbols"/>: ticker ids an author
        /// wrote for the very symbol the strategy trades ("FTX:GSTPERP"); a request of one is answered by the chart's.</summary>
        public static void Begin(IEnumerable<string>? ownSymbols = null)
        {
            _state = new State();
            if (ownSymbols is not null)
                _state.OwnSymbols.UnionWith(ownSymbols);
        }

        /// <summary>Ends them and returns those the run used.</summary>
        public static IReadOnlyCollection<string> End()
        {
            var used = _state?.Used;
            _state = null;
            return used is null ? Array.Empty<string>() : used;
        }

        /// <summary>True when the run may go on with the assumption, which is noted; false without the switch.</summary>
        public static bool Take(string assumption)
        {
            if (_state is not { } s)
                return false;
            s.Used.Add(assumption);
            return true;
        }

        /// <summary>True when the assumption was taken before in this run (saves throwing an exception on every bar).</summary>
        internal static bool Taken(string assumption) => _state is { } s && s.Used.Contains(assumption);

        internal static bool IsOwn(string symbol) => _state is { } s && s.OwnSymbols.Contains(symbol) && Take($"'{symbol}' is the chart's symbol");

        /// <summary>Whether the run has bars for a target, looked up once per target.</summary>
        internal static bool HasBars(string target, Func<bool> look)
        {
            if (_state is not { } s)
                return true;
            if (!s.Bars.TryGetValue(target, out bool has))
                s.Bars[target] = has = look();
            return has;
        }
    }
}
