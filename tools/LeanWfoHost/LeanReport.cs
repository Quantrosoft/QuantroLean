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
using System.Linq;
using System.Text.Json;
#if TDSCOMMONS_COFU
using TdsCommons;
#endif

namespace QuantroLean.Lean.WfoHost
{
    /// <summary>Calmar, Sharpe, Sortino and the goal fitness of a run (TdsCommons' formulas), with the daily equity P&amp;L
    /// periods a walk-forward joins; <see cref="None"/> when the tool was built without TdsCommons.</summary>
    internal sealed record RunRatios(bool Available, bool SizesProportional, double DrawdownOnStart, double Calmar,
        double Sharpe, double Sortino, double Evenness, double WinnersPerMonth, double GoalFitness, int TradingDays,
        double MaxDrawdownAbsolute, double MaxDrawdownPercent, long EquitySamples, IReadOnlyList<RunPeriod> DailyPeriods)
    {
        public static readonly RunRatios None = new(false, false, double.NaN, double.NaN, double.NaN, double.NaN,
            double.NaN, double.NaN, double.NaN, 0, double.NaN, double.NaN, 0, Array.Empty<RunPeriod>());
    }

    /// <summary>One period of the daily equity P&amp;L (TdsCommons EquityReturnSeries.DailyPeriodList): the cut that ends it
    /// (Monday to Friday 17:00 New York, in ms UTC), the equity's change over it and whether it is the open period after the
    /// last cut.</summary>
    internal sealed record RunPeriod(long ToUtcMs, double Pnl, bool Open);

    /// <summary>The one-line summary a `backtest` prints and <see cref="BacktestCommand"/> returns.</summary>
    internal sealed record ReportSummary(int Trades, double NetProfit, double DrawdownOnStart, double Calmar,
        double Sharpe, double Sortino, double GoalFitness, string Currency);

    /// <summary>
    /// Writes a C# or Python Lean backtest's result as the backtest report every engine of Quantrosoft writes (main,
    /// tradeStatistics, equity, parameters, history, positions), the same schema as the Pine host's PineReport, so
    /// Quantrosoft's walk-forward engine WfoCore reads it from a `backtest` child (BacktestReportReader:
    /// main.startingCapital / endingBalance, tradeStatistics.*.all and equityRatios with the daily equity P&amp;L periods a
    /// walk-forward joins over its test windows, equity.equityDrawdownOnStart and the drawdown figures, parameters[] and
    /// history.items[]). The figures come from Lean's own result JSON (<see cref="LeanResult"/>): the closed trades and
    /// the portfolio equity curve; with TdsCommons the equity drawdown on the start balance, Calmar, Sharpe, Sortino and
    /// the goal fitness, measured on that equity curve. Numbers that are not defined are written as null.
    /// </summary>
    internal static class LeanReport
    {
        public static ReportSummary Write(string path, string algoTypeName, string algoLocation, string algoLanguage,
            string period, LeanResult result, bool sizesProportional)
        {
            var ic = CultureInfo.InvariantCulture;
            List<LeanResult.ClosedTrade> closed = result.Trades;
            double initial = !double.IsNaN(result.StartEquity) ? result.StartEquity
                : (result.Equity.Count > 0 ? result.Equity[0].Open : 10000.0);
            // Net of fees: Lean's per-trade profitLoss is gross (fees apart), so the realized net is the sum of each
            // trade's NetProfit (gross minus its fees). Lean writes each profitLoss rounded to 2 decimals, so that sum
            // drifts over many trades; when the account is flat at the end, endEquity - startEquity is the exact net
            // (no drift), so use it there. A real open position moves endEquity far more than the rounding, so then
            // keep the realized sum.
            double realizedNet = closed.Sum(t => t.NetProfit);
            double net = realizedNet;
            if (!double.IsNaN(result.StartEquity) && !double.IsNaN(result.EndEquity))
            {
                double equityNet = result.EndEquity - result.StartEquity;
                if (Math.Abs(equityNet - realizedNet) <= Math.Max(1.0, closed.Count * 0.01))
                    net = equityNet;
            }
            double endingBalance = initial + net;
            double endingEquity = result.Equity.Count > 0 ? result.Equity[^1].Close : endingBalance;

            DateTime first = result.Equity.Count > 0 ? result.Equity[0].Utc
                : (result.ConfigStartUtc ?? (closed.Count > 0 ? closed[0].EntryUtc : DateTime.UnixEpoch));
            DateTime last = result.Equity.Count > 0 ? result.Equity[^1].Utc
                : (result.ConfigEndUtc ?? (closed.Count > 0 ? closed[^1].ExitUtc : first));

            RunRatios ratios = ComputeRatios(result, initial, net, sizesProportional);

            // the balance's largest fall from its high, in exit order (a balance figure, reported as one)
            double balance = initial, high = initial, balanceFall = 0, balanceFallPercent = 0;
            foreach (var t in closed.OrderBy(t => t.ExitUtc))
            {
                balance += t.NetProfit;
                high = Math.Max(high, balance);
                double fall = high - balance;
                balanceFall = Math.Max(balanceFall, fall);
                if (high > 0)
                    balanceFallPercent = Math.Max(balanceFallPercent, fall / high * 100.0);
            }

            var options = new JsonWriterOptions { Indented = true };
            string tmp = path + ".tmp";
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
            using (FileStream stream = File.Create(tmp))
            using (var w = new Utf8JsonWriter(stream, options))
            {
                w.WriteStartObject();

                w.WriteStartObject("main");
                w.WriteString("engine", "lean");
                w.WriteString("bot", algoTypeName);
                w.WriteString("algorithmLocation", algoLocation);
                w.WriteString("algorithmLanguage", algoLanguage);
                w.WriteString("symbol", PrimarySymbol(closed));
                w.WriteString("period", period);
                w.WriteString("startDate", first.ToString("yyyy-MM-dd", ic));
                w.WriteString("endDate", last.ToString("yyyy-MM-dd", ic));
                w.WriteString("testingPeriod", first.ToString("dd/MM/yyyy", ic) + " - " + last.ToString("dd/MM/yyyy", ic));
                w.WriteString("currency", result.Currency);
                Number(w, "initialBalance", initial);
                Number(w, "startingCapital", initial);
                Number(w, "endingBalance", endingBalance);
                Number(w, "endingEquity", endingEquity);
                Number(w, "netProfit", net);
                w.WriteNumber("totalTrades", closed.Count);
                w.WriteNumber("winningTrades", closed.Count(t => t.NetProfit > 0));
                w.WriteNumber("losingTrades", closed.Count(t => t.NetProfit < 0));
                Number(w, "profitFactor", ProfitFactor(closed));
                w.WriteNumber("openTrades", 0);
                w.WriteNumber("barsCount", result.Equity.Count);
                w.WriteEndObject();

                w.WriteStartObject("tradeStatistics");
                var longs = closed.Where(t => t.DirectionLong).ToList();
                var shorts = closed.Where(t => !t.DirectionLong).ToList();
                AllLongShort(w, "totalTrades", closed.Count, longs.Count, shorts.Count);
                AllLongShort(w, "winningTrades", closed.Count(t => t.NetProfit > 0), longs.Count(t => t.NetProfit > 0), shorts.Count(t => t.NetProfit > 0));
                AllLongShort(w, "losingTrades", closed.Count(t => t.NetProfit < 0), longs.Count(t => t.NetProfit < 0), shorts.Count(t => t.NetProfit < 0));
                AllLongShort(w, "profitFactor", ProfitFactor(closed), ProfitFactor(longs), ProfitFactor(shorts));
                AllLongShort(w, "averageTrade", Average(closed), Average(longs), Average(shorts));
                AllLongShort(w, "netProfit", net, longs.Sum(t => t.NetProfit), shorts.Sum(t => t.NetProfit));
                AllLongShort(w, "commission", closed.Sum(t => t.TotalFees), longs.Sum(t => t.TotalFees), shorts.Sum(t => t.TotalFees));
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
                    w.WriteString("source", "TdsCommons CoFu and QuantroFitness on Lean's portfolio equity curve and closed trades");
                    w.WriteStartObject("periods");
                    w.WriteStartArray("daily");
                    foreach (RunPeriod p in ratios.DailyPeriods)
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
                var exits = closed.OrderBy(t => t.ExitUtc).ToList();
                int exitIdx = 0;
                double runningBalance = initial;
                foreach (LeanResult.EquityPoint pt in result.Equity)
                {
                    while (exitIdx < exits.Count && exits[exitIdx].ExitUtc <= pt.Utc)
                        runningBalance += exits[exitIdx++].NetProfit;
                    w.WriteStartObject();
                    w.WriteNumber("timestamp", ToMs(pt.Utc));
                    Number(w, "balance", runningBalance);
                    Number(w, "equity", pt.Close);
                    Number(w, "minEquity", pt.Low);
                    Number(w, "maxEquity", pt.High);
                    w.WriteEndObject();
                }
                w.WriteEndArray();
                Number(w, "maxEquityDrawdownAbsolute", ratios.MaxDrawdownAbsolute);
                Number(w, "maxEquityDrawdownPercent", ratios.MaxDrawdownPercent);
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
                    ? "Lean's portfolio equity candles (open, the nearer extreme, the other extreme, close)"
                    : "Lean's portfolio equity candles; the drawdown on the start balance not measured: the tool was built without TdsCommons");
                w.WriteNumber("equitySamples", ratios.EquitySamples);
                w.WriteEndObject();

                w.WriteStartArray("parameters");
                foreach (KeyValuePair<string, string> kv in result.Parameters)
                {
                    w.WriteStartObject();
                    w.WriteString("propertyName", kv.Key);
                    WriteParamValue(w, kv.Value, ic);
                    w.WriteString("key", kv.Key);
                    w.WriteBoolean("default", false);
                    w.WriteEndObject();
                }
                w.WriteEndArray();

                w.WriteStartObject("history");
                w.WriteStartArray("items");
                int n = 0;
                foreach (LeanResult.ClosedTrade t in closed)
                {
                    n++;
                    w.WriteStartObject();
                    w.WriteNumber("id", n);
                    w.WriteNumber("entryTime", ToMs(t.EntryUtc));
                    w.WriteNumber("closeTime", ToMs(t.ExitUtc));
                    w.WriteString("symbol", t.Symbol);
                    w.WriteString("direction", t.DirectionLong ? "buy" : "sell");
                    Number(w, "volume", t.Quantity);
                    Number(w, "entryPrice", t.EntryPrice);
                    Number(w, "closePrice", t.ExitPrice);
                    Number(w, "net", t.NetProfit);
                    Number(w, "gross", t.ProfitLoss);
                    Number(w, "commissions", t.TotalFees);
                    w.WriteString("label", n.ToString(ic));
                    w.WriteEndObject();
                }
                w.WriteEndArray();
                w.WriteNumber("count", closed.Count);
                w.WriteEndObject();

                w.WriteStartObject("positions");
                w.WriteStartArray("items");
                w.WriteEndArray();
                w.WriteEndObject();

                w.WriteEndObject();
            }
            File.Move(tmp, path, overwrite: true);
            return new ReportSummary(closed.Count, net, ratios.DrawdownOnStart, ratios.Calmar, ratios.Sharpe,
                ratios.Sortino, ratios.GoalFitness, result.Currency);
        }

        private static RunRatios ComputeRatios(LeanResult result, double initial, double net, bool sizesProportional)
        {
#if TDSCOMMONS_COFU
            var w = new EquityDrawdownWatermark();
            foreach (LeanResult.EquityPoint pt in result.Equity)
            {
                // the intrabar path assumption with no tick information: open, then the extreme nearer the open, then the
                // other extreme, then close (the same assumption as the Pine host's broker emulator uses for its path)
                w.Sample(pt.Open, pt.Utc);
                if (pt.Open - pt.Low <= pt.High - pt.Open)
                {
                    w.Sample(pt.Low, pt.Utc);
                    w.Sample(pt.High, pt.Utc);
                }
                else
                {
                    w.Sample(pt.High, pt.Utc);
                    w.Sample(pt.Low, pt.Utc);
                }
                w.Sample(pt.Close, pt.Utc);
            }
            double drawdown = w.DrawdownOnStart(sizesProportional);
            int tradingDays = w.TradingDays;
            double calmar = CoFu.Calmar(net, tradingDays, drawdown);
            EquityRatioStats daily = w.DailyRatios();

            DateTime[] entries = result.Trades.Select(t => t.EntryUtc).ToArray();
            DateTime[] exits = result.Trades.Select(t => t.ExitUtc).ToArray();
            double[] pnls = result.Trades.Select(t => t.NetProfit).ToArray();
            double evenness = QuantroFitness.EvennessPearson(entries, exits, pnls, initial);
            double winners = QuantroFitness.WinnersPerMonth(entries, exits, pnls);
            double goal = QuantroFitness.GoalFitness(evenness, calmar, winners, result.Trades.Count, tradingDays);

            var periods = new List<RunPeriod>();
            foreach (EquityReturnSeries.Period p in w.Returns.DailyPeriodList())
                periods.Add(new RunPeriod(ToMs(p.EndUtc), p.Pnl, p.Open));

            return new RunRatios(true, sizesProportional, drawdown, calmar, daily.Sharpe, daily.Sortino, evenness,
                winners, goal, tradingDays, w.MaxDrawdownAbs, w.MaxDrawdownPct, w.Samples, periods);
#else
            return RunRatios.None;
#endif
        }

        private static long ToMs(DateTime utc) => (long)(utc - DateTime.UnixEpoch).TotalMilliseconds;

        private static string PrimarySymbol(IReadOnlyList<LeanResult.ClosedTrade> closed) =>
            closed.Count > 0 ? closed[0].Symbol : "";

        private static double ProfitFactor(IReadOnlyCollection<LeanResult.ClosedTrade> trades)
        {
            double won = trades.Where(t => t.NetProfit > 0).Sum(t => t.NetProfit);
            double lost = -trades.Where(t => t.NetProfit < 0).Sum(t => t.NetProfit);
            return lost > 0 ? won / lost : double.NaN;
        }

        private static double Average(IReadOnlyCollection<LeanResult.ClosedTrade> trades) =>
            trades.Count > 0 ? trades.Sum(t => t.NetProfit) / trades.Count : double.NaN;

        private static void WriteParamValue(Utf8JsonWriter w, string value, CultureInfo ic)
        {
            if (value is null) { w.WriteNull("value"); return; }
            if (long.TryParse(value, NumberStyles.Integer, ic, out long l)) { w.WriteNumber("value", l); return; }
            if (double.TryParse(value, NumberStyles.Float, ic, out double d) && double.IsFinite(d)) { w.WriteNumber("value", d); return; }
            if (bool.TryParse(value, out bool b)) { w.WriteBoolean("value", b); return; }
            w.WriteString("value", value);
        }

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
