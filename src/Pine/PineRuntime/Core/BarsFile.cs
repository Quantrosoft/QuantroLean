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
using System.Text.Json;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// A bars file of a run: the CSV that <see cref="PineBars.LoadCsv"/> reads and the JSON next to it,
    /// <c>&lt;csv&gt;.json</c>, that names the symbol of the bars (<c>prefix</c>, <c>ticker</c>, <c>root</c>, <c>aliases</c>,
    /// <c>type</c>, <c>currency</c>, <c>basecurrency</c>, <c>description</c>, <c>timezone</c>, <c>session</c>,
    /// <c>session_hours</c>, <c>early_closes</c>, <c>holidays</c>, <c>mintick</c>, <c>pointvalue</c>, <c>mincontract</c>), their
    /// <c>timeframe</c> and their <c>source</c> ("TradingView" for bars taken out of TradingView). <c>early_closes</c>
    /// names the days that end early, as <c>{"2024-12-24": "1300"}</c>; <c>holidays</c> false says that the feed's days, weeks
    /// and months count an exchange's holidays like any other weekday, as a CFD broker's do. A key that is missing takes the default of
    /// <see cref="PineSymbol"/>'s field; <c>ticker</c> is required.
    /// </summary>
    public static class PineBarsFile
    {
        /// <summary>What a bars file's JSON says.</summary>
        public sealed record Sidecar(PineSymbol Symbol, string Timeframe, string Source, IReadOnlyList<string> Aliases);

        /// <summary>The JSON of <paramref name="csv"/>, or null when there is none.</summary>
        public static Sidecar? TryLoadSidecar(string csv) => File.Exists(csv + ".json") ? LoadSidecar(csv + ".json") : null;

        public static Sidecar LoadSidecar(string json)
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(json));
            var r = doc.RootElement;
            string S(string name, string fallback) => r.TryGetProperty(name, out var v) ? v.GetString() ?? fallback : fallback;
            double D(string name, double fallback) => r.TryGetProperty(name, out var v) ? v.GetDouble() : fallback;
            string ticker = S("ticker", "");
            if (ticker.Length == 0)
                throw new InvalidDataException($"{json}: 'ticker' is missing");
            var defaults = new PineSymbol { Ticker = ticker };
            var symbol = new PineSymbol
            {
                Prefix = S("prefix", defaults.Prefix),
                Ticker = ticker,
                Root = S("root", defaults.Root),
                Type = S("type", defaults.Type),
                Currency = S("currency", defaults.Currency),
                BaseCurrency = S("basecurrency", defaults.BaseCurrency),
                Description = S("description", ticker),
                Timezone = S("timezone", defaults.Timezone),
                Session = S("session", defaults.Session),
                SessionHours = S("session_hours", defaults.SessionHours),
                EarlyCloses = r.TryGetProperty("early_closes", out var early)
                    ? early.EnumerateObject().ToDictionary(
                        d => DateTime.ParseExact(d.Name, "yyyy-MM-dd", CultureInfo.InvariantCulture),
                        d => (int)DateTime.ParseExact(d.Value.GetString()!, "HHmm", CultureInfo.InvariantCulture).TimeOfDay.TotalMinutes)
                    : defaults.EarlyCloses,
                Holidays = r.TryGetProperty("holidays", out var holidays) ? holidays.GetBoolean() : defaults.Holidays,
                MinTick = D("mintick", defaults.MinTick),
                PointValue = D("pointvalue", defaults.PointValue),
                MinContract = D("mincontract", defaults.MinContract),
            };
            var aliases = r.TryGetProperty("aliases", out var a) ? a.EnumerateArray().Select(x => x.GetString()!).ToArray() : Array.Empty<string>();
            return new Sidecar(symbol, S("timeframe", ""), S("source", ""), aliases);
        }

        /// <summary>Adds the bars of <paramref name="csv"/> as a feed, with the symbol from its JSON (required).</summary>
        public static PineFeeds.Feed AddFeed(PineFeeds feeds, string csv)
        {
            var meta = TryLoadSidecar(csv) ?? throw new FileNotFoundException($"{csv}: a feed needs its symbol in {csv}.json");
            return feeds.Add(meta.Symbol, PineBars.LoadCsv(csv), meta.Timeframe.Length > 0 ? PineTimeframe.Parse(meta.Timeframe) : null,
                meta.Source, meta.Aliases.ToArray());
        }
    }
}
