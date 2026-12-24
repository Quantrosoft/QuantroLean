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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// The bars a run has besides the chart's: other timeframes of the chart's symbol and other symbols. A requested
    /// context (request.security(), request.security_lower_tf()) runs on the bars of its symbol and timeframe: those
    /// of a feed with that timeframe, else built from the feed of that symbol with the highest lower timeframe they
    /// can be built from (intraday bars into any longer period whose length they divide, daily bars into weeks and
    /// months, weekly or monthly bars into multiples of themselves). The chart's own bars count as a feed of the
    /// chart's symbol and timeframe. What no feed can serve is refused.
    /// </summary>
    public sealed class PineFeeds
    {
        /// <summary>One series of bars: its symbol, its timeframe and the names a request may use for it besides the
        /// symbol's ticker id.</summary>
        public sealed class Feed
        {
            public required PineSymbol Symbol { get; init; }
            public required PineTimeframe Timeframe { get; init; }
            public required PineBars Bars { get; init; }
            public IReadOnlyList<string> Aliases { get; init; } = Array.Empty<string>();
            /// <summary>Where the bars come from ("TradingView" for a chart's own bars taken out of TradingView).</summary>
            public string Source { get; init; } = "";
        }

        private readonly List<Feed> _feeds = new List<Feed>();

        public IReadOnlyList<Feed> All => _feeds;

        /// <summary>Adds a series; its bars without a close time get one from the symbol's session
        /// (<see cref="PineCalendar.FillTimeClose"/>). Two feeds of one symbol and timeframe are refused.</summary>
        public Feed Add(PineSymbol symbol, PineBars bars, PineTimeframe? timeframe = null, string source = "", params string[] aliases)
        {
            var tf = timeframe ?? PineTimeframe.Infer(bars);
            if (_feeds.Any(f => f.Symbol.TickerId == symbol.TickerId && Same(f.Timeframe, tf)))
                throw new ArgumentException($"two feeds of {symbol.TickerId} on {tf.Period(6)}");
            var context = new PineContext(PineContext.FindZone(symbol.Timezone)) { Bars = bars, Timeframe = tf, Symbol = symbol };
            PineCalendar.FillTimeClose(context);
            var feed = new Feed { Symbol = symbol, Timeframe = tf, Bars = bars, Aliases = aliases, Source = source };
            _feeds.Add(feed);
            return feed;
        }

        /// <summary>The feeds a request names: by ticker id or alias, the bare ticker of a feed that has no exchange
        /// prefix included.</summary>
        internal List<Feed> Of(string name)
        {
            var found = _feeds.Where(f => name == f.Symbol.TickerId || f.Aliases.Contains(name)
                              || (f.Symbol.Prefix.Length == 0 && name == f.Symbol.Ticker)).ToList();
            if (found.Count == 0 && PineAssumptions.Active)
            {
                found = _feeds.Where(f => name.Equals(f.Symbol.TickerId, StringComparison.OrdinalIgnoreCase) || f.Aliases.Contains(name, StringComparer.OrdinalIgnoreCase)).ToList();
                if (found.Count > 0)
                    PineAssumptions.Take($"'{name}' is {found[0].Symbol.TickerId}");
            }
            return found;
        }

        internal static bool Same(PineTimeframe a, PineTimeframe b) => a.Unit == b.Unit && a.Seconds == b.Seconds;

        /// <summary>True when bars of <paramref name="from"/> build bars of <paramref name="to"/>.</summary>
        internal static bool Builds(PineTimeframe from, PineTimeframe to)
        {
            if (Same(from, to) || from.Seconds >= to.Seconds || from.Unit == "T" || to.Unit == "T")
                return false;
            if (from.IsIntraday)
                return !to.IsIntraday || to.Seconds % from.Seconds == 0;
            if (from.IsDaily)
                return from.Multiplier == 1 && (to.IsWeekly || to.IsMonthly);
            return from.Unit == to.Unit && to.Multiplier % Math.Max(from.Multiplier, 1) == 0;
        }
    }
}
