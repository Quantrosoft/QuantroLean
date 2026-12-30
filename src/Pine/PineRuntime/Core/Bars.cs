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
using System.IO;
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>The bars a script runs on: open time and close time in milliseconds since 1970 UTC, OHLC and
    /// volume.</summary>
    public sealed class PineBars
    {
        public long[] Time = Array.Empty<long>();
        public long[] TimeClose = Array.Empty<long>();
        public double[] Open = Array.Empty<double>();
        public double[] High = Array.Empty<double>();
        public double[] Low = Array.Empty<double>();
        public double[] Close = Array.Empty<double>();
        public double[] Volume = Array.Empty<double>();
        public int Count;

        /// <summary>The last bar had not closed when the bars were taken (a chart export of an open market): the script runs on
        /// it as on a realtime bar, and the bar before it is the last confirmed one of the history.</summary>
        public bool LastIsOpen;

        /// <summary>The last <paramref name="count"/> bars, as bars of their own.</summary>
        public PineBars Last(int count)
        {
            var last = Create(count);
            last.LastIsOpen = LastIsOpen;
            for (int k = Count - count; k < Count; k++)
                last.Add(Time[k], TimeClose[k], Open[k], High[k], Low[k], Close[k], Volume[k]);
            return last;
        }

        public static PineBars Create(int capacity)
        {
            return new PineBars
            {
                Time = new long[capacity],
                TimeClose = new long[capacity],
                Open = new double[capacity],
                High = new double[capacity],
                Low = new double[capacity],
                Close = new double[capacity],
                Volume = new double[capacity],
            };
        }

        public void Add(long time, long timeClose, double open, double high, double low, double close, double volume)
        {
            if (Count == Time.Length)
            {
                int n = Math.Max(16, Count * 2);
                Array.Resize(ref Time, n);
                Array.Resize(ref TimeClose, n);
                Array.Resize(ref Open, n);
                Array.Resize(ref High, n);
                Array.Resize(ref Low, n);
                Array.Resize(ref Close, n);
                Array.Resize(ref Volume, n);
            }
            Time[Count] = time;
            TimeClose[Count] = timeClose;
            Open[Count] = open;
            High[Count] = high;
            Low[Count] = low;
            Close[Count] = close;
            Volume[Count] = volume;
            Count++;
        }

        /// <summary>
        /// Reads TradingView's chart export (and the CSV of tools/TradingViewBarDump): a header line
        /// <c>time,open,high,low,close[,Volume]</c>, then one bar per line with the open time in seconds (or
        /// milliseconds) since 1970 UTC. The close time is the next bar's open time, the last bar's is its open time
        /// plus the timeframe; <see cref="PineTimeframe"/> sets it from the session for daily and longer bars.
        /// </summary>
        public static PineBars LoadCsv(string path)
        {
            var bars = new PineBars();
            using var reader = new StreamReader(path);
            string? header = reader.ReadLine() ?? throw new InvalidDataException($"{path}: empty file");
            var columns = header.Split(',').Select(c => c.Trim().Trim('"').ToLowerInvariant()).ToList();
            int iTime = columns.IndexOf("time"), iOpen = columns.IndexOf("open"), iHigh = columns.IndexOf("high");
            int iLow = columns.IndexOf("low"), iClose = columns.IndexOf("close"), iVolume = columns.IndexOf("volume");
            if (iTime < 0 || iOpen < 0 || iHigh < 0 || iLow < 0 || iClose < 0)
                throw new InvalidDataException($"{path}: header must name time, open, high, low, close: {header}");
            string? line;
            int lineNumber = 1;
            while ((line = reader.ReadLine()) != null)
            {
                lineNumber++;
                if (line.Length == 0)
                    continue;
                var f = line.Split(',');
                long t = ParseTime(f[iTime]);
                double V(int i) => i < 0 || i >= f.Length || f[i].Length == 0 ? double.NaN : double.Parse(f[i], NumberStyles.Float, CultureInfo.InvariantCulture);
                if (bars.Count > 0 && t <= bars.Time[bars.Count - 1])
                    throw new InvalidDataException($"{path}({lineNumber}): bar time {t} is not after the previous bar's");
                bars.Add(t, 0, V(iOpen), V(iHigh), V(iLow), V(iClose), iVolume < 0 ? double.NaN : V(iVolume));
            }
            return bars;
        }

        /// <summary>
        /// The time field of a bars CSV in UNIX milliseconds UTC: UNIX seconds (TradingView's chart export and the
        /// Pine-logs dump) or milliseconds, or an ISO-8601 time that names its offset (`Z` or `+hh:mm`/`-hh:mm`, the
        /// export's ISO form). An ISO time without an offset is refused: its time zone would be a guess.
        /// </summary>
        public static long ParseTime(string field)
        {
            string s = field.Trim().Trim('"');
            if (long.TryParse(s, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long t))
                return Math.Abs(t) < 100_000_000_000L ? t * 1000 : t;
            int tee = s.IndexOf('T');
            bool hasOffset = tee > 0 && (s.EndsWith("Z", StringComparison.Ordinal) || s.IndexOf('+', tee) > 0 || s.IndexOf('-', tee) > 0);
            if (hasOffset && DateTimeOffset.TryParse(s, CultureInfo.InvariantCulture, DateTimeStyles.None, out var iso))
                return iso.ToUnixTimeMilliseconds();
            throw new FormatException($"bar time '{s}' is neither UNIX time nor an ISO-8601 time with its offset");
        }
    }

    /// <summary>A chart timeframe as Pine names it: "1S", "5", "60", "D", "1D", "W", "3M", ...</summary>
    public sealed class PineTimeframe
    {
        public int Multiplier { get; init; } = 1;
        /// <summary>"S" seconds, "" minutes, "D", "W", "M", "T" ticks.</summary>
        public string Unit { get; init; } = "";

        public bool IsSeconds => Unit == "S";
        public bool IsMinutes => Unit == "";
        public bool IsIntraday => Unit is "S" or "" or "T";
        public bool IsDaily => Unit == "D";
        public bool IsWeekly => Unit == "W";
        public bool IsMonthly => Unit == "M";
        public bool IsDwm => Unit is "D" or "W" or "M";
        public bool IsTicks => Unit == "T";

        /// <summary>The timeframe string: v6 always names the multiplier ("1D"), v5 leaves out a multiplier of 1 for
        /// D, W and M ("D").</summary>
        public string Period(int version) =>
            Unit == "" ? Multiplier.ToString(CultureInfo.InvariantCulture)
            : (Multiplier == 1 && version < 6 && Unit is "D" or "W" or "M" ? "" : Multiplier.ToString(CultureInfo.InvariantCulture)) + Unit;

        /// <summary>Length in seconds; a month counts <see cref="MonthSeconds"/>.</summary>
        public double Seconds => Unit switch
        {
            "S" => Multiplier,
            "" => Multiplier * 60.0,
            "D" => Multiplier * 86400.0,
            "W" => Multiplier * 7 * 86400.0,
            "M" => Multiplier * MonthSeconds,
            _ => double.NaN,
        };

        /// <summary>The seconds of a month in timeframe.in_seconds() (reference manual: "calculations use 2628003 as the
        /// number of seconds in one month").</summary>
        public const double MonthSeconds = 2628003;

        private static readonly (string Unit, double Seconds, int[] Multipliers)[] s_valid =
        {
            ("S", 1, new[] { 1, 5, 10, 15, 30, 45 }),
            ("", 60, Enumerable.Range(1, 1440).ToArray()),
            ("D", 86400, Enumerable.Range(1, 365).ToArray()),
            ("W", 7 * 86400, Enumerable.Range(1, 52).ToArray()),
            ("M", MonthSeconds, Enumerable.Range(1, 12).ToArray()),
        };

        /// <summary>timeframe.from_seconds(): the shortest valid timeframe that is not shorter than the seconds, of two
        /// equal ones that of the larger unit ("1W", not "7D"), "12M" above all of them (reference manual; the valid
        /// multipliers from the user manual, Concepts / Timeframes).</summary>
        public static string FromSeconds(double seconds)
        {
            (string Text, double Seconds) best = ("12M", double.PositiveInfinity);
            foreach (var (unit, length, multipliers) in s_valid)
            {
                int m = Array.Find(multipliers, x => x * length >= seconds);
                if (m > 0 && m * length <= best.Seconds)
                    best = (m.ToString(CultureInfo.InvariantCulture) + unit, m * length);
            }
            return best.Text;
        }

        public static PineTimeframe Parse(string? text)
        {
            if (string.IsNullOrEmpty(text))
                throw new FormatException("empty timeframe");
            text = text.Trim();
            int i = 0;
            while (i < text.Length && char.IsDigit(text[i]))
                i++;
            int multiplier = i == 0 ? 1 : int.Parse(text.Substring(0, i), CultureInfo.InvariantCulture);
            string unit = text.Substring(i).ToUpperInvariant();
            // The user manual's timeframe string specification: a multiplier and one of the units S, D, W, M, T, none
            // for minutes. What TradingView does with another unit ("4H", built by some published scripts) is not
            // measured: refused, not guessed.
            if (unit is "H" && PineAssumptions.Take($"the timeframe string '{text}' means hours"))
                return new PineTimeframe { Multiplier = multiplier * 60, Unit = "" };
            if (unit is not ("" or "S" or "D" or "W" or "M" or "T"))
                throw new PineNotSupportedException($"the timeframe string '{text}' (the documented units are S, D, W, M, T and none for minutes; TradingView's handling of others is not measured yet)");
            return new PineTimeframe { Multiplier = multiplier, Unit = unit };
        }

        /// <summary>The timeframe of bars from the most common spacing of their open times.</summary>
        public static PineTimeframe Infer(PineBars bars)
        {
            if (bars.Count < 2)
                return new PineTimeframe { Multiplier = 1, Unit = "D" };
            var gaps = new Dictionary<long, int>();
            for (int i = 1; i < Math.Min(bars.Count, 2000); i++)
            {
                long g = (bars.Time[i] - bars.Time[i - 1]) / 1000;
                gaps[g] = gaps.GetValueOrDefault(g) + 1;
            }
            long s = gaps.OrderByDescending(p => p.Value).First().Key;
            if (s % 86400 == 0)
            {
                long d = s / 86400;
                if (d == 1)
                    return new PineTimeframe { Multiplier = 1, Unit = "D" };
                if (d == 7)
                    return new PineTimeframe { Multiplier = 1, Unit = "W" };
                if (d >= 28 && d <= 31)
                    return new PineTimeframe { Multiplier = 1, Unit = "M" };
                return new PineTimeframe { Multiplier = (int)d, Unit = "D" };
            }
            if (s % 60 == 0)
                return new PineTimeframe { Multiplier = (int)(s / 60), Unit = "" };
            return new PineTimeframe { Multiplier = (int)s, Unit = "S" };
        }

        public override string ToString() => Period(6);
    }

    /// <summary>What syminfo.* tells about the chart's symbol.</summary>
    public sealed class PineSymbol
    {
        public string Prefix { get; init; } = "";
        public string Ticker { get; init; } = "";
        public string TickerId => Prefix.Length > 0 ? Prefix + ":" + Ticker : Ticker;
        public string Type { get; init; } = "stock";
        public string Currency { get; init; } = "USD";
        public string BaseCurrency { get; init; } = "";
        public string Description { get; init; } = "";
        public string Timezone { get; init; } = "America/New_York";
        public string Session { get; init; } = "regular";
        /// <summary>The regular session, HHmm-HHmm in the exchange time zone.</summary>
        public string SessionHours { get; init; } = "0930-1600";
        /// <summary>The trading days whose session ends early, with the minute of the day it ends at.</summary>
        public IReadOnlyDictionary<DateTime, int> EarlyCloses { get; init; } = new Dictionary<DateTime, int>();
        /// <summary>Whether days, weeks and months leave out the holidays of an exchange; null when the bars file does not
        /// name it: the rule of the feeds measured on TradingView (PineCalendar.HasHolidays).</summary>
        public bool? Holidays { get; init; }
        public double MinTick { get; init; } = 0.01;
        public double PointValue { get; init; } = 1;
        /// <summary>syminfo.mincontract, the symbol's lot: TradingView floors every order quantity to a whole number of
        /// lots. na when the bars file does not name it.</summary>
        public double MinContract { get; init; } = double.NaN;
        public string Root { get; init; } = "";
        public string Country { get; init; } = "US";
        public string VolumeType { get; init; } = "base";
        public double MinMove => 1;
        public double PriceScale => Math.Round(1 / MinTick);
    }
}
