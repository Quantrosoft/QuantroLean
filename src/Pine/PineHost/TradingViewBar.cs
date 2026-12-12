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
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using QuantConnect;
using QuantConnect.Data;
using QuantConnect.Data.Market;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Pine.Host
{
    /// <summary>
    /// A chart bar of the Pine run as Lean custom data. Lean reads the chart's CSV file line by line, but a line only
    /// names its bar by its time: open, high, low, close and volume come from the <see cref="PineBars"/> the script ran
    /// on, so Lean's prices are the script's to the bit (converted to decimal through the shortest round-trip text of
    /// the double). Volume na becomes 0 (Lean's volume is a decimal). Bars outside the run (a window the host cut) are
    /// skipped. The bar's value, the price Lean marks the holdings at, is the close on the symbol's tick grid, the price
    /// the broker emulator marks the open position at (<see cref="StrategyEngine.TickSnap(double, double)"/>): on bars
    /// off the grid (dividend-adjusted prices) Lean's equity differed from the emulator's by the fraction of a tick
    /// (measured 12.12.2026, TurnOfTheMonth on adjusted SPY 1D: 0.49 USD on 417 shares at bar 15).
    ///
    /// The bar is a point in time at its close (<see cref="BaseData.Time"/> = <see cref="BaseData.EndTime"/> = the
    /// run's <c>time_close</c>, when Lean emits it) with its open time in <see cref="OpenTime"/>, and plain custom data
    /// (<see cref="BaseData"/>, the value being the close on the tick grid), not a <see cref="TradeBar"/>. Lean rounds the time of data
    /// with a span down to a multiple of that span in the exchange time zone (Lean Engine/DataFeeds/SubscriptionData.cs,
    /// <c>ExchangeRoundDownInTimeZone(barSpan, ...)</c>): a session bar of 14:30-21:00 UTC arrived as 14:00-20:30,
    /// 13:30-20:00 and 09:00-15:30 (measured 09.12.2026, Lean 2.5.18257); and a TradeBar subclass was left out of
    /// <c>slice.Get&lt;TradingViewBar&gt;()</c>.
    /// </summary>
    public sealed class TradingViewBar : BaseData
    {
        /// <summary>The bar's open time (UTC); <see cref="BaseData.Time"/> is its close.</summary>
        public DateTime OpenTime { get; set; }
        public decimal Open { get; set; }
        public decimal High { get; set; }
        public decimal Low { get; set; }
        public decimal Close { get; set; }
        public decimal Volume { get; set; }

        private sealed record Chart(string Path, int TimeColumn, string Header, PineBars Bars, double MinTick, Dictionary<long, int> Index);

        private static readonly ConcurrentDictionary<string, Chart> Charts = new ConcurrentDictionary<string, Chart>(StringComparer.Ordinal);

        /// <summary>The index of the bar in the Pine run.</summary>
        public int BarIndex { get; set; } = -1;

        /// <summary>Makes the bars of <paramref name="csv"/> that the run uses Lean data of <paramref name="ticker"/>, a
        /// symbol with minimum tick <paramref name="minTick"/>.</summary>
        internal static void Register(string ticker, string csv, PineBars bars, double minTick)
        {
            string header;
            using (var reader = new StreamReader(csv))
                header = reader.ReadLine() ?? throw new InvalidDataException($"{csv}: empty file");
            int timeColumn = header.Split(',').Select(c => c.Trim().Trim('"').ToLowerInvariant()).ToList().IndexOf("time");
            if (timeColumn < 0)
                throw new InvalidDataException($"{csv}: the header names no time column: {header}");
            var index = new Dictionary<long, int>(bars.Count);
            for (int i = 0; i < bars.Count; i++)
                index[bars.Time[i]] = i;
            Charts[ticker] = new Chart(Path.GetFullPath(csv), timeColumn, header, bars, minTick, index);
        }

        private static Chart Of(SubscriptionDataConfig config) =>
            Charts.TryGetValue(config.Symbol.Value, out var chart) ? chart
                : throw new InvalidOperationException($"[PINEHOST] no chart registered for {config.Symbol.Value}");

        public override SubscriptionDataSource GetSource(SubscriptionDataConfig config, DateTime date, bool isLiveMode)
        {
            if (isLiveMode)
                throw new NotSupportedException("[PINEHOST] TradingView chart bars are a backtest source, not a live one.");
            return new SubscriptionDataSource(Of(config).Path, SubscriptionTransportMedium.LocalFile, FileFormat.Csv);
        }

        public override BaseData? Reader(SubscriptionDataConfig config, string line, DateTime date, bool isLiveMode)
        {
            var chart = Of(config);
            var fields = line.Split(',');
            if (line.Length == 0 || line == chart.Header || fields[chart.TimeColumn].Trim().Trim('"').Equals("time", StringComparison.OrdinalIgnoreCase))
                return null;
            long time = PineBars.ParseTime(fields[chart.TimeColumn]);
            if (!chart.Index.TryGetValue(time, out int i))
                return null;
            var bars = chart.Bars;
            return new TradingViewBar
            {
                Symbol = config.Symbol,
                Time = Utc(bars.TimeClose[i]),
                OpenTime = Utc(bars.Time[i]),
                Open = Exact(bars.Open[i]),
                High = Exact(bars.High[i]),
                Low = Exact(bars.Low[i]),
                Close = Exact(bars.Close[i]),
                Value = Exact(StrategyEngine.TickSnap(bars.Close[i], chart.MinTick)),
                Volume = double.IsNaN(bars.Volume[i]) ? 0m : Exact(bars.Volume[i]),
                BarIndex = i,
            };
        }

        public override BaseData Clone() => new TradingViewBar
        {
            Symbol = Symbol, Time = Time, OpenTime = OpenTime, Open = Open, High = High, Low = Low, Close = Close, Value = Value, Volume = Volume,
            BarIndex = BarIndex, DataType = DataType,
        };

        public override bool RequiresMapping() => false;

        public override bool IsSparseData() => false;

        public override Resolution DefaultResolution() => Resolution.Minute;

        internal static DateTime Utc(long ms) => DateTime.SpecifyKind(DateTime.UnixEpoch.AddMilliseconds(ms), DateTimeKind.Utc);

        /// <summary>The decimal of the double's shortest round-trip text: the same number, not 15 digits of it.</summary>
        internal static decimal Exact(double value) =>
            decimal.Parse(value.ToString("R", CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
    }
}
