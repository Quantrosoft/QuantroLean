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
using QuantroLean.NinjaHost;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Pine.Host
{
    /// <summary>Calmar, Sharpe, Sortino and the goal fitness of a run (TdsCommons' formulas); <see cref="None"/> when the
    /// host was built without TdsCommons.</summary>
    internal sealed record RunRatios(bool Available, bool SizesProportional, double DrawdownOnStart, double Calmar, double Sharpe,
        double Sortino, double Evenness, double WinnersPerMonth, double GoalFitness, int TradingDays, IReadOnlyList<RunPeriod> DailyPeriods)
    {
        public static readonly RunRatios None = new RunRatios(false, false, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN,
            double.NaN, double.NaN, 0, Array.Empty<RunPeriod>());
    }

    /// <summary>One period of the daily equity P&amp;L (TdsCommons EquityReturnSeries.DailyPeriodList): the cut that ends it
    /// (Monday to Friday 17:00 New York, in ms UTC), the equity's change over it and whether it is the open period after the last
    /// cut (its P&amp;L runs to the last sample).</summary>
    internal sealed record RunPeriod(long ToUtcMs, double Pnl, bool Open);

    /// <summary>One input of the script as the run used it: its optimizer name (input-&lt;N&gt;), its key and its value (a
    /// long, double, bool or string; null for na).</summary>
    internal sealed record RunInput(string Name, string Key, object? Value, bool FromDefault);

    /// <summary>
    /// The run's result as the backtest report every engine of Quantrosoft writes (main, tradeStatistics, equity,
    /// parameters, history, positions): the fields Quantrosoft's walk-forward engine WfoCore reads from a backtest child
    /// (BacktestReportReader: main.startingCapital / endingBalance, tradeStatistics.*.all and equityRatios with the daily
    /// equity P&amp;L periods a walk-forward joins over its test windows,
    /// equity.equityDrawdownOnStart and the drawdown figures, parameters[] and history.items[]) plus the run's equity per
    /// bar. Every figure is the broker emulator's: its closed trades, its intrabar equity path (the host's watermark) and,
    /// with TdsCommons, the drawdown on the start balance, Calmar, Sharpe, Sortino and the goal fitness the host also sets
    /// as Lean summary statistics. A history item's label is TradingView's trade number, so a reader that groups trades
    /// by label, side and times counts TradingView's closed trades. Numbers that are not defined are written as null.
    /// </summary>
    internal static class PineReport
    {
        public static void Write(string path, string scriptPath, string barsPath, string bot, string symbol, string period,
            string currency, PineBars bars, StrategyEngine strategy, EquityWatermark watermark, RunRatios ratios,
            IReadOnlyList<RunInput> inputs, double[] closeEquity, double[] barMinEquity, double[] barMaxEquity)
        {
            var ic = CultureInfo.InvariantCulture;
            var closed = strategy.ClosedTrades;
            double initial = strategy.Settings.InitialCapital;
            double net = closed.Sum(t => t.Profit);
            double endingBalance = initial + net;
            DateTime first = DateTime.UnixEpoch.AddMilliseconds(bars.Time[0]);
            DateTime last = DateTime.UnixEpoch.AddMilliseconds(bars.TimeClose[bars.Count - 1]);

            // the balance after each bar: the initial capital plus the closed trades that ended on it or before
            var profitAtBar = new double[bars.Count];
            foreach (var t in closed)
                profitAtBar[t.ExitBar] += t.Profit;
            // the balance's largest fall from its high, in exit order (a balance figure, reported as one)
            double balance = initial, high = initial, balanceFall = 0, balanceFallPercent = 0;
            foreach (var t in closed)
            {
                balance += t.Profit;
                high = Math.Max(high, balance);
                double fall = high - balance;
                balanceFall = Math.Max(balanceFall, fall);
                if (high > 0)
                    balanceFallPercent = Math.Max(balanceFallPercent, fall / high * 100.0);
            }

            var options = new JsonWriterOptions { Indented = true };
            var tmp = path + ".tmp";
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
            using (var stream = File.Create(tmp))
            using (var w = new Utf8JsonWriter(stream, options))
            {
                w.WriteStartObject();

                w.WriteStartObject("main");
                w.WriteString("engine", "lean");
                w.WriteString("bot", bot);
                w.WriteString("script", scriptPath);
                w.WriteString("bars", barsPath);
                w.WriteString("symbol", symbol);
                w.WriteString("period", period);
                w.WriteString("startDate", first.ToString("yyyy-MM-dd", ic));
                w.WriteString("endDate", last.ToString("yyyy-MM-dd", ic));
                w.WriteString("testingPeriod", first.ToString("dd/MM/yyyy", ic) + " - " + last.ToString("dd/MM/yyyy", ic));
                w.WriteString("currency", currency);
                Number(w, "initialBalance", initial);
                Number(w, "startingCapital", initial);
                Number(w, "endingBalance", endingBalance);
                Number(w, "endingEquity", strategy.Equity);
                Number(w, "netProfit", net);
                w.WriteNumber("totalTrades", closed.Count);
                w.WriteNumber("winningTrades", closed.Count(t => t.Profit > 0));
                w.WriteNumber("losingTrades", closed.Count(t => t.Profit < 0));
                Number(w, "profitFactor", ProfitFactor(closed));
                w.WriteNumber("openTrades", strategy.OpenTrades.Count);
                w.WriteNumber("barsCount", bars.Count);
                w.WriteEndObject();

                w.WriteStartObject("tradeStatistics");
                var longs = closed.Where(t => t.Size > 0).ToList();
                var shorts = closed.Where(t => t.Size < 0).ToList();
                AllLongShort(w, "totalTrades", closed.Count, longs.Count, shorts.Count);
                AllLongShort(w, "winningTrades", closed.Count(t => t.Profit > 0), longs.Count(t => t.Profit > 0), shorts.Count(t => t.Profit > 0));
                AllLongShort(w, "losingTrades", closed.Count(t => t.Profit < 0), longs.Count(t => t.Profit < 0), shorts.Count(t => t.Profit < 0));
                AllLongShort(w, "profitFactor", ProfitFactor(closed), ProfitFactor(longs), ProfitFactor(shorts));
                AllLongShort(w, "averageTrade", Average(closed), Average(longs), Average(shorts));
                AllLongShort(w, "netProfit", net, longs.Sum(t => t.Profit), shorts.Sum(t => t.Profit));
                AllLongShort(w, "commission", closed.Sum(t => t.Commission), longs.Sum(t => t.Commission), shorts.Sum(t => t.Commission));
                if (ratios.Available)
                {
                    w.WriteStartObject("equityRatios");
                    Number(w, "drawdownOnStart", ratios.DrawdownOnStart);
                    w.WriteBoolean("sizesProportional", ratios.SizesProportional);
                    Number(w, "calmar", ratios.Calmar);
                    Number(w, "sharpeDaily", ratios.Sharpe);
                    Number(w, "sortinoDaily", ratios.Sortino);
                    Number(w, "evenness", ratios.Evenness);
                    Number(w, "winnersPerMonth", ratios.WinnersPerMonth);
                    Number(w, "goalFitness", ratios.GoalFitness);
                    w.WriteNumber("tradingDays", ratios.TradingDays);
                    w.WriteString("source", "TdsCommons CoFu and QuantroFitness on the broker emulator's intrabar equity path and closed trades");
                    w.WriteStartObject("periods");
                    w.WriteStartArray("daily");
                    foreach (var p in ratios.DailyPeriods)
                    {
                        w.WriteStartObject();
                        w.WriteNumber("toUtcMs", p.ToUtcMs);
                        Number(w, "pnl", p.Pnl);
                        if (p.Open)
                            w.WriteBoolean("open", true);
                        w.WriteEndObject();
                    }
                    w.WriteEndArray();
                    w.WriteEndObject();
                    w.WriteEndObject();
                }
                w.WriteEndObject();

                w.WriteStartObject("equity");
                w.WriteStartArray("points");
                double running = initial;
                for (int i = 0; i < bars.Count; i++)
                {
                    running += profitAtBar[i];
                    w.WriteStartObject();
                    w.WriteNumber("timestamp", bars.TimeClose[i]);
                    Number(w, "balance", running);
                    Number(w, "equity", closeEquity[i]);
                    Number(w, "minEquity", barMinEquity[i]);
                    Number(w, "maxEquity", barMaxEquity[i]);
                    w.WriteEndObject();
                }
                w.WriteEndArray();
                Number(w, "maxEquityDrawdownAbsolute", watermark.MaxDrawdown);
                Number(w, "maxEquityDrawdownPercent", watermark.MaxDrawdownPctOfHigh);
                if (ratios.Available)
                {
                    Number(w, "equityDrawdownOnStart", ratios.DrawdownOnStart);
                    Number(w, "equityDrawdownOnStartPercent", initial > 0 ? ratios.DrawdownOnStart / initial * 100.0 : double.NaN);
                    w.WriteBoolean("sizesProportionalToBalance", ratios.SizesProportional);
                }
                else
                {
                    w.WriteNull("equityDrawdownOnStart");
                    w.WriteNull("equityDrawdownOnStartPercent");
                }
                Number(w, "maxBalanceDrawdownAbsolute", balanceFall);
                Number(w, "maxBalanceDrawdownPercent", balanceFallPercent);
                w.WriteString("drawdownSource", ratios.Available
                    ? "the broker emulator's intrabar equity path (open, the nearer extreme, the other extreme, close)"
                    : "the broker emulator's intrabar equity path; the drawdown on the start balance not measured: the host was built without TdsCommons");
                w.WriteNumber("equitySamples", watermark.Samples);
                w.WriteEndObject();

                w.WriteStartArray("parameters");
                foreach (var input in inputs)
                {
                    w.WriteStartObject();
                    w.WriteString("propertyName", input.Name);
                    switch (input.Value)
                    {
                        case null: w.WriteNull("value"); break;
                        case long l: w.WriteNumber("value", l); break;
                        case double d when double.IsFinite(d) && d == Math.Floor(d) && Math.Abs(d) < 9e15: w.WriteNumber("value", (long)d); break;
                        case double d: Number(w, "value", d); break;
                        case bool b: w.WriteBoolean("value", b); break;
                        default: w.WriteString("value", Convert.ToString(input.Value, ic)); break;
                    }
                    w.WriteString("key", input.Key);
                    w.WriteBoolean("default", input.FromDefault);
                    w.WriteEndObject();
                }
                w.WriteEndArray();

                w.WriteStartObject("history");
                w.WriteStartArray("items");
                int n = 0;
                foreach (var t in closed)
                {
                    n++;
                    w.WriteStartObject();
                    w.WriteNumber("id", n);
                    w.WriteNumber("entryTime", t.EntryTime);
                    w.WriteNumber("closeTime", t.ExitTime);
                    w.WriteString("symbol", symbol);
                    w.WriteString("direction", t.Size > 0 ? "buy" : "sell");
                    Number(w, "volume", Math.Abs(t.Size));
                    Number(w, "entryPrice", t.EntryPrice);
                    Number(w, "closePrice", t.ExitPrice);
                    Number(w, "net", t.Profit);
                    Number(w, "gross", t.Profit + t.Commission);
                    Number(w, "commissions", t.Commission);
                    w.WriteString("label", n.ToString(ic));
                    w.WriteString("entryId", t.EntryId);
                    w.WriteString("exitId", t.ExitId ?? "");
                    Number(w, "maxRunup", t.MaxRunup);
                    Number(w, "maxDrawdown", t.MaxDrawdown);
                    w.WriteEndObject();
                }
                w.WriteEndArray();
                w.WriteNumber("count", closed.Count);
                w.WriteEndObject();

                w.WriteStartObject("positions");
                w.WriteStartArray("items");
                foreach (var t in strategy.OpenTrades)
                {
                    w.WriteStartObject();
                    w.WriteNumber("entryTime", t.EntryTime);
                    w.WriteString("symbol", symbol);
                    w.WriteString("direction", t.Size > 0 ? "buy" : "sell");
                    Number(w, "volume", Math.Abs(t.Size));
                    Number(w, "entryPrice", t.EntryPrice);
                    Number(w, "openProfit", t.Profit);
                    w.WriteString("entryId", t.EntryId);
                    w.WriteEndObject();
                }
                w.WriteEndArray();
                w.WriteEndObject();

                w.WriteEndObject();
            }
            File.Move(tmp, path, overwrite: true);
        }

        /// <summary>TradingView's profit factor: the closed trades' gross profit over their gross loss; NaN without a loss.</summary>
        private static double ProfitFactor(IReadOnlyCollection<StrategyTrade> trades)
        {
            double won = trades.Where(t => t.Profit > 0).Sum(t => t.Profit);
            double lost = -trades.Where(t => t.Profit < 0).Sum(t => t.Profit);
            return lost > 0 ? won / lost : double.NaN;
        }

        private static double Average(IReadOnlyCollection<StrategyTrade> trades) =>
            trades.Count > 0 ? trades.Sum(t => t.Profit) / trades.Count : double.NaN;

        private static void Number(Utf8JsonWriter w, string name, double value)
        {
            if (double.IsFinite(value))
                w.WriteNumber(name, value);
            else
                w.WriteNull(name);
        }

        private static void AllLongShort(Utf8JsonWriter w, string name, double all, double longs, double shorts)
        {
            w.WriteStartObject(name);
            Number(w, "all", all);
            Number(w, "long", longs);
            Number(w, "short", shorts);
            w.WriteEndObject();
        }
    }
}
