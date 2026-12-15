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
using System.Globalization;
using System.IO;
using System.Text.Json;

namespace QuantroLean.Lean.WfoHost
{
    /// <summary>
    /// Reads what Quantrosoft's backtest report needs out of Lean's own result JSON (the file Lean's launcher writes to
    /// the results folder, named after the algorithm): the portfolio equity curve
    /// (<c>charts["Strategy Equity"].series["Equity"].values</c>, a candlestick series <c>[unixSeconds, O, H, L, C]</c>),
    /// the closed trades (<c>totalPerformance.closedTrades</c>) and the run's account currency, period and parameters
    /// (<c>algorithmConfiguration</c>). Nothing of Lean is copied; this only parses the public result schema.
    /// </summary>
    public sealed class LeanResult
    {
        /// <summary>Account currency (algorithmConfiguration.accountCurrency), "USD" when absent.</summary>
        public string Currency { get; private set; } = "USD";
        /// <summary>The configured backtest start (algorithmConfiguration.startDate), null when absent.</summary>
        public DateTime? ConfigStartUtc { get; private set; }
        /// <summary>The configured backtest end (algorithmConfiguration.endDate), null when absent.</summary>
        public DateTime? ConfigEndUtc { get; private set; }
        /// <summary>Lean's trading days per year (algorithmConfiguration.tradingDaysPerYear), for cross-check only - the
        /// report's Calmar year is CoFu's 260.89 Monday-Friday days (the Sharpe's), not this.</summary>
        public int TradingDaysPerYear { get; private set; } = 252;
        /// <summary>The run's parameters (algorithmConfiguration.parameters) as the algorithm saw them.</summary>
        public Dictionary<string, string> Parameters { get; } = new(StringComparer.Ordinal);
        /// <summary>Lean's summary statistics (the string "statistics" map), for cross-check and the report's main block.</summary>
        public Dictionary<string, string> Statistics { get; } = new(StringComparer.Ordinal);
        /// <summary>The portfolio equity curve, each a candlestick [time, open, high, low, close] of the account value.</summary>
        public List<EquityPoint> Equity { get; } = new();
        /// <summary>The closed trades of the run (totalPerformance.closedTrades).</summary>
        public List<ClosedTrade> Trades { get; } = new();
        /// <summary>Lean's own starting portfolio value (totalPerformance.portfolioStatistics.startEquity), NaN when absent.</summary>
        public double StartEquity { get; private set; } = double.NaN;
        /// <summary>Lean's own ending portfolio value (totalPerformance.portfolioStatistics.endEquity), NaN when absent.</summary>
        public double EndEquity { get; private set; } = double.NaN;

        /// <summary>One equity candlestick: the account value at <see cref="Utc"/>, with the open/high/low/close Lean recorded.</summary>
        public readonly struct EquityPoint
        {
            public EquityPoint(DateTime utc, double open, double high, double low, double close)
            {
                Utc = utc; Open = open; High = high; Low = low; Close = close;
            }
            public DateTime Utc { get; }
            public double Open { get; }
            public double High { get; }
            public double Low { get; }
            public double Close { get; }
        }

        /// <summary>One closed trade of Lean's result: the fields Quantrosoft's report and fitness need.</summary>
        public readonly struct ClosedTrade
        {
            public ClosedTrade(string symbol, DateTime entryUtc, DateTime exitUtc, double entryPrice, double exitPrice,
                double quantity, bool directionLong, double profitLoss, double totalFees)
            {
                Symbol = symbol; EntryUtc = entryUtc; ExitUtc = exitUtc; EntryPrice = entryPrice; ExitPrice = exitPrice;
                Quantity = quantity; DirectionLong = directionLong; ProfitLoss = profitLoss; TotalFees = totalFees;
            }
            public string Symbol { get; }
            public DateTime EntryUtc { get; }
            public DateTime ExitUtc { get; }
            public double EntryPrice { get; }
            public double ExitPrice { get; }
            public double Quantity { get; }
            public bool DirectionLong { get; }
            /// <summary>Lean's gross profit/loss of the trade: the price result only, fees NOT taken out (Lean keeps the
            /// fees apart, in <see cref="TotalFees"/>, and documents Trade.ProfitLoss as the gross figure). The net
            /// result is <see cref="NetProfit"/>.</summary>
            public double ProfitLoss { get; }
            /// <summary>The trade's total fees (commission and the rest), as Lean's totalFees, a cost.</summary>
            public double TotalFees { get; }
            /// <summary>The net profit of the trade: the gross <see cref="ProfitLoss"/> with its <see cref="TotalFees"/>
            /// taken out. This is the figure the report, the ratios (Calmar) and the fitness use.</summary>
            public double NetProfit => ProfitLoss - TotalFees;
        }

        /// <summary>Reads the result JSON at <paramref name="path"/>. Throws when the file is missing or not JSON.</summary>
        public static LeanResult Read(string path)
        {
            if (!File.Exists(path))
                throw new FileNotFoundException("Lean wrote no result JSON at " + path, path);
            using FileStream fs = File.OpenRead(path);
            using JsonDocument doc = JsonDocument.Parse(fs, new JsonDocumentOptions { AllowTrailingCommas = true });
            var r = new LeanResult();
            JsonElement root = doc.RootElement;

            if (TryGet(root, "algorithmConfiguration", out JsonElement cfg) && cfg.ValueKind == JsonValueKind.Object)
            {
                if (TryGet(cfg, "accountCurrency", out JsonElement cur) && cur.ValueKind == JsonValueKind.String)
                    r.Currency = cur.GetString() ?? "USD";
                r.ConfigStartUtc = Iso(cfg, "startDate");
                r.ConfigEndUtc = Iso(cfg, "endDate");
                if (TryGet(cfg, "tradingDaysPerYear", out JsonElement tdy) && tdy.ValueKind == JsonValueKind.Number && tdy.TryGetInt32(out int tdyi) && tdyi > 0)
                    r.TradingDaysPerYear = tdyi;
                if (TryGet(cfg, "parameters", out JsonElement par) && par.ValueKind == JsonValueKind.Object)
                    foreach (JsonProperty p in par.EnumerateObject())
                        r.Parameters[p.Name] = p.Value.ValueKind == JsonValueKind.String ? (p.Value.GetString() ?? "") : p.Value.GetRawText();
            }

            if (TryGet(root, "statistics", out JsonElement stats) && stats.ValueKind == JsonValueKind.Object)
                foreach (JsonProperty p in stats.EnumerateObject())
                    if (p.Value.ValueKind == JsonValueKind.String)
                        r.Statistics[p.Name] = p.Value.GetString() ?? "";

            // charts["Strategy Equity"].series["Equity"].values = [[unixSeconds, open, high, low, close], ...]
            if (TryGet(root, "charts", out JsonElement charts) && charts.ValueKind == JsonValueKind.Object
                && TryGet(charts, "Strategy Equity", out JsonElement eqChart) && eqChart.ValueKind == JsonValueKind.Object
                && TryGet(eqChart, "series", out JsonElement series) && series.ValueKind == JsonValueKind.Object
                && TryGet(series, "Equity", out JsonElement eqSeries) && eqSeries.ValueKind == JsonValueKind.Object
                && TryGet(eqSeries, "values", out JsonElement values) && values.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement v in values.EnumerateArray())
                    ReadEquityValue(v, r.Equity);
            }

            if (TryGet(root, "totalPerformance", out JsonElement tp) && tp.ValueKind == JsonValueKind.Object)
            {
                if (TryGet(tp, "portfolioStatistics", out JsonElement ps) && ps.ValueKind == JsonValueKind.Object)
                {
                    r.StartEquity = Num(ps, "startEquity");
                    r.EndEquity = Num(ps, "endEquity");
                }
                if (TryGet(tp, "closedTrades", out JsonElement ct) && ct.ValueKind == JsonValueKind.Array)
                    foreach (JsonElement t in ct.EnumerateArray())
                        ReadTrade(t, r.Trades);
            }
            return r;
        }

        private static void ReadEquityValue(JsonElement v, List<EquityPoint> into)
        {
            // Candlestick form [unixSeconds, open, high, low, close]; a plain [unixSeconds, value] (a line series) counts
            // as open=high=low=close. Lean's "Strategy Equity"/"Equity" is a candlestick (type 2).
            if (v.ValueKind != JsonValueKind.Array)
                return;
            int n = v.GetArrayLength();
            if (n < 2)
                return;
            double[] a = new double[n];
            int i = 0;
            foreach (JsonElement e in v.EnumerateArray())
            {
                a[i++] = e.ValueKind == JsonValueKind.Number ? e.GetDouble()
                    : (e.ValueKind == JsonValueKind.String && double.TryParse(e.GetString(), NumberStyles.Any, CultureInfo.InvariantCulture, out double d) ? d : double.NaN);
            }
            DateTime utc = DateTime.UnixEpoch.AddSeconds(a[0]);
            double open, high, low, close;
            if (n >= 5) { open = a[1]; high = a[2]; low = a[3]; close = a[4]; }
            else { open = high = low = close = a[1]; }
            if (double.IsNaN(close))
                return;
            if (double.IsNaN(open)) open = close;
            if (double.IsNaN(high)) high = Math.Max(open, close);
            if (double.IsNaN(low)) low = Math.Min(open, close);
            into.Add(new EquityPoint(utc, open, high, low, close));
        }

        private static void ReadTrade(JsonElement t, List<ClosedTrade> into)
        {
            if (t.ValueKind != JsonValueKind.Object)
                return;
            string symbol = "";
            if (TryGet(t, "symbols", out JsonElement syms) && syms.ValueKind == JsonValueKind.Array && syms.GetArrayLength() > 0)
            {
                JsonElement s0 = syms[0];
                if (s0.ValueKind == JsonValueKind.Object && TryGet(s0, "value", out JsonElement sv) && sv.ValueKind == JsonValueKind.String)
                    symbol = sv.GetString() ?? "";
                else if (s0.ValueKind == JsonValueKind.String)
                    symbol = s0.GetString() ?? "";
            }
            else if (TryGet(t, "symbol", out JsonElement s1) && s1.ValueKind == JsonValueKind.String)
                symbol = s1.GetString() ?? "";

            DateTime entry = Iso(t, "entryTime") ?? default;
            DateTime exit = Iso(t, "exitTime") ?? default;
            double entryPrice = Num(t, "entryPrice");
            double exitPrice = Num(t, "exitPrice");
            double quantity = Num(t, "quantity");
            double pnl = Num(t, "profitLoss");
            double fees = Num(t, "totalFees");
            // Lean's TradeDirection: Long = 0, Short = 1 (also written as the string "Long"/"Short").
            bool longDir = true;
            if (TryGet(t, "direction", out JsonElement dir))
            {
                if (dir.ValueKind == JsonValueKind.Number && dir.TryGetInt32(out int di)) longDir = di == 0;
                else if (dir.ValueKind == JsonValueKind.String) longDir = !string.Equals(dir.GetString(), "Short", StringComparison.OrdinalIgnoreCase);
            }
            else if (quantity < 0)
                longDir = false;
            if (double.IsNaN(pnl))
                return;
            into.Add(new ClosedTrade(symbol, entry, exit, entryPrice, exitPrice, Math.Abs(quantity), longDir, pnl, double.IsNaN(fees) ? 0.0 : fees));
        }

        // ---- JSON helpers: case-insensitive lookup (Lean writes camelCase; a different serializer casing still resolves) ----

        private static bool TryGet(JsonElement obj, string name, out JsonElement value)
        {
            if (obj.ValueKind == JsonValueKind.Object)
            {
                if (obj.TryGetProperty(name, out value))
                    return true;
                foreach (JsonProperty p in obj.EnumerateObject())
                    if (string.Equals(p.Name, name, StringComparison.OrdinalIgnoreCase))
                    {
                        value = p.Value;
                        return true;
                    }
            }
            value = default;
            return false;
        }

        private static double Num(JsonElement obj, string name)
        {
            if (TryGet(obj, name, out JsonElement e))
            {
                if (e.ValueKind == JsonValueKind.Number && e.TryGetDouble(out double d))
                    return d;
                if (e.ValueKind == JsonValueKind.String && double.TryParse(e.GetString(), NumberStyles.Any, CultureInfo.InvariantCulture, out double ds))
                    return ds;
            }
            return double.NaN;
        }

        private static DateTime? Iso(JsonElement obj, string name)
        {
            if (TryGet(obj, name, out JsonElement e) && e.ValueKind == JsonValueKind.String
                && DateTimeOffset.TryParse(e.GetString(), CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out DateTimeOffset dto))
                return dto.UtcDateTime;
            return null;
        }
    }
}
