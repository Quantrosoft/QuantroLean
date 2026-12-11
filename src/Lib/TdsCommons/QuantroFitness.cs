using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace TdsCommons
{
    // Shared optimizer fitness for ALL strategies. A Python reimplementation and a NinjaScript copy restate the same
    // keys and semantics and must stay in sync with this file.
    // The drawdown
    // target and Calmar use the strategy's OWN measured equity drawdown (a required
    // argument), never the trade-level balance drawdown; the balance-drawdown
    // target is gone (only the equity drawdown counts in Calmar and fitness).
    //
    // Target spec string (a strategy parameter, e.g. "FitnessTargets"):
    // "profit_constanceness=90+;calmar=3+" (';' or ',' separated)
    // Target value strings: "" inactive (contributes 0)
    // "X+" at least X (more is not rewarded further)
    // "X-" at most X (less is not rewarded further)
    // "X" hit X exactly
    // Per-target deviation = |X - value| / X * 100; fitness = 100 - sum.
    // NaN metric with an active target -> heavy penalty 3e3.
    //
    // Besides the target system the class holds THE objective of every strategy evaluation and optimization:
    // 1) evenness of the balance curve - Pearson r against time, an evenly EXPONENTIAL curve counts as even too
    // (EvennessPearson), 2) Calmar (Calmar), 3) winning trades per month (WinnersPerMonth) - evenness first (profit
    // can be scaled through the volume, evenness cannot). GoalFitness folds the three into the one number an optimizer
    // ranks by; the metrics also appear as the targets "evenness" and "winners_per_month". Other-language ports (a
    // Python reimplementation, a NinjaScript strategy copy, and WfoCore.GoalFitnessMath which cannot reference this
    // assembly) restate these formulas and must stay in sync.
    public static class QuantroFitness
    {
        public static readonly string[] TargetKeys =
        {
            "net_profit", "max_equity_drawdown",
            "winning_trades", "losing_trades", "total_trades", "average_trade",
            "profit_factor", "calmar", "trades_per_month", "chance_risk_ratio",
            "average_duration_sec", "profit_constanceness",
            // [ANNUAL-NET 2026-07-11] extra metric, mirrored from
            // the optimizer targets: net/(days/365) — window-length-independent
            // profit floor for WFO selection (e.g. "10000+"). No own GUI
            // parameter field (fixed backtest period -> net_profit covers it).
            "annual_net_profit",
            // [THREE-GOALS 2026-10-06] evenness = EvennessPearson (-1..1, e.g.
            // "0.9+"), winners_per_month = WinnersPerMonth (e.g. "4+").
            "evenness", "winners_per_month",
        };

        // Parses + validates the spec. Fail-loud (ArgumentException) on an
        // unknown key or malformed pair — call ONCE in OnStart and Stop on
        // error; never let the optimizer swallow a silent typo.
        public static List<KeyValuePair<string, string>> ParseTargets(string spec)
        {
            var result = new List<KeyValuePair<string, string>>();
            if (string.IsNullOrWhiteSpace(spec) || spec.Trim() == "_")
                return result;
            foreach (var raw in spec.Split(';', ','))
            {
                if (string.IsNullOrWhiteSpace(raw))
                    continue;
                var eq = raw.IndexOf('=');
                if (eq <= 0)
                    throw new ArgumentException(
                        $"fitness target '{raw.Trim()}' is not 'name=value'");
                var key = raw.Substring(0, eq).Trim();
                var val = raw.Substring(eq + 1).Trim();
                if (!TargetKeys.Contains(key))
                    throw new ArgumentException(
                        $"unknown fitness target '{key}'; valid: "
                        + string.Join(", ", TargetKeys));
                result.Add(new KeyValuePair<string, string>(key, val));
            }
            return result;
        }

        // [EQUITY-CALMAR] The target list from a strategy's per-target
        // parameter fields (key, value) - the one builder every caller shares.
        // "" or "_" = inactive ("_" is the cbotset sentinel: the CLI
        // rejects empty values); an active value without a digit or an unknown
        // key throws ArgumentException (build ONCE in OnStart, print
        // and Stop on error).
        public static List<KeyValuePair<string, string>> TargetsFromFields(
            IEnumerable<(string Key, string Value)> fields)
        {
            var parts = new List<string>();
            foreach (var (key, value) in fields)
            {
                if (string.IsNullOrWhiteSpace(value) || value.Trim() == "_")
                    continue;
                if (!value.Any(char.IsDigit))
                    throw new ArgumentException("optimization target " + key + " = '" + value
                        + "' has no numeric value (syntax: X, X+ or X-)");
                parts.Add(key + "=" + value.Trim());
            }
            return ParseTargets(string.Join(";", parts));
        }

        // The metrics from per-trade data plus the bot's own equity drawdown,
        // exactly like the optimizer targets.compute_metrics. maxEquityDrawdown is the
        // equity drawdown the bot measured itself, in account currency as it
        // applies to the start balance (EquityDrawdownWatermark.DrawdownOnStart;
        // python: the simulation's mark-to-market measurement) - required, so
        // no caller can fall back to a trade-level or platform figure. NaN
        // (not measured) leaves max_equity_drawdown and calmar NaN: an active
        // target on them then scores the 3e3 penalty instead of a wrong value.
        // [THREE-GOALS] startBalance feeds the log variant of the evenness (an
        // evenly compounding curve); NaN = the linear Pearson r only.
        // [MTM-RATIOS] tradingDays = the TEST PERIOD in Monday-Friday trading days (EquityDrawdownWatermark.
        // TradingDays of the run, EquityReturnSeries.TradingDays(from, to) of a window) - the period of the Calmar,
        // CoFu.Calmar (the fitness Calmar is CoFu's, over the test period; its year like the
        // Sharpe's, 260.89 trading days; until then the span first entry .. last exit and 365). The FIRST parameter, so
        // that a call of an old signature does not compile. annual_net_profit, trades_per_month and winners_per_month keep
        // the trade span.
        // [MIN-TRADES] The result also holds TradingDaysKey ("trading_days", no target key), which Fitness needs.
        public static Dictionary<string, double> ComputeMetrics(
            int tradingDays,
            DateTime[] entryTimesUtc, DateTime[] exitTimesUtc, double[] pnls,
            double maxEquityDrawdown,
            double chanceRiskRatio = double.NaN,
            double startBalance = double.NaN)
        {
            var m = TargetKeys.ToDictionary(k => k, _ => double.NaN);
            m["chance_risk_ratio"] = chanceRiskRatio;
            int n = pnls.Length;
            m["total_trades"] = n;
            m[TradingDaysKey] = tradingDays;   // [MIN-TRADES] Fitness applies the minimum trades of the window
            if (n == 0)
            {
                m["net_profit"] = 0; m["winning_trades"] = 0;
                m["losing_trades"] = 0;
                m["max_equity_drawdown"] = maxEquityDrawdown;
                m["winners_per_month"] = 0;
                return m;
            }

            double net = pnls.Sum();
            m["net_profit"] = net;
            m["winning_trades"] = pnls.Count(p => p > 0);
            m["losing_trades"] = pnls.Count(p => p < 0);
            m["average_trade"] = net / n;
            double losses = -pnls.Where(p => p < 0).Sum();
            double wins = pnls.Where(p => p > 0).Sum();
            // NT8-verbatim (the reference strategy): no losers -> 0 (not NaN/inf)
            m["profit_factor"] = losses > 0 ? wins / losses : 0.0;

            m["max_equity_drawdown"] = maxEquityDrawdown;

            if (entryTimesUtc.Length == n && exitTimesUtc.Length == n)
            {
                double days = (exitTimesUtc.Max() - entryTimesUtc.Min()).TotalDays;
                if (days <= 0) days = 1.0;
                double annual = net / (days / 365.0);
                m["annual_net_profit"] = annual;
                m["calmar"] = Calmar(net, tradingDays, maxEquityDrawdown);   // [MTM-RATIOS] CoFu.Calmar over the test period
                m["trades_per_month"] = (n / (days / 365.0)) / 12.0; // NT8 verbatim
                m["average_duration_sec"] = Enumerable.Range(0, n)
                    .Average(i => (exitTimesUtc[i] - entryTimesUtc[i]).TotalSeconds);
                m["profit_constanceness"] =
                    ProfitConstanceness(exitTimesUtc, pnls);
                m["evenness"] = EvennessPearson(entryTimesUtc, exitTimesUtc, pnls, startBalance);
                m["winners_per_month"] = WinnersPerMonth(entryTimesUtc, exitTimesUtc, pnls);
            }
            return m;
        }

        // [THREE-GOALS 2026-10-06] Pearson correlation coefficient of two equally
        // long series; NaN with fewer than 3 points or a flat series (never 0:
        // "could not measure" must stay distinguishable from "measured zero").
        public static double PearsonR(double[] x, double[] y)
        {
            int n = x.Length;
            if (n < 3 || y.Length != n)
                return double.NaN;
            double xm = x.Average(), ym = y.Average();
            double sxx = 0, syy = 0, sxy = 0;
            for (int k = 0; k < n; k++)
            {
                sxx += (x[k] - xm) * (x[k] - xm);
                syy += (y[k] - ym) * (y[k] - ym);
                sxy += (x[k] - xm) * (y[k] - ym);
            }
            if (sxx <= 0 || syy <= 0)
                return double.NaN;
            return sxy / Math.Sqrt(sxx * syy);
        }

        // [THREE-GOALS 2026-10-06] Goal 1, evenness of the balance curve: the
        // closed-trade balance (cumulative pnl at the exit times, in exit order,
        // anchored at balance 0 at the first entry so the run-up to the first
        // close counts as elapsed time - as external adapters
        // equity_linearity does with start_time) against time, as the larger
        // of the linear Pearson r and the Pearson r of ln(startBalance +
        // balance): an evenly COMPOUNDING curve is a straight line in the log
        // and must not be punished by the linear r. The log variant needs a
        // start balance > 0 and every point above -startBalance; a NaN start
        // balance means the linear r only. NaN with fewer than 3 points (the
        // anchor counts), no elapsed time or a flat curve.
        // [EVEN-TIES] ONE point per distinct exit time: the balance
        // after every close at that time. Before, trades closing at the same
        // time entered as several points at one t in the order of the input
        // (OrderBy is stable), so the same trades in another report order gave
        // another r (Turtle GER40, 375 identical trades, 192 closing at shared
        // times: -0.640610 vs -0.639532;). Within one exit time the
        // pnls are summed in (entry time, pnl) order, so the sum does not depend
        // on the input order either. Without shared exit times nothing changes.
        public static double EvennessPearson(DateTime[] entryTimesUtc, DateTime[] exitTimesUtc, double[] pnls,
                                             double startBalance)
        {
            double[] c = EvennessComponents(entryTimesUtc, exitTimesUtc, pnls, startBalance);
            if (double.IsNaN(c[0]))
                return c[1];
            return double.IsNaN(c[1]) ? c[0] : Math.Max(c[0], c[1]);
        }

        // [EVEN-TIES] The two candidates of EvennessPearson as
        // { linear r, log r } (NaN where one cannot be measured); the WFO
        // comparison standard (a Python reimplementation calls this through pythonnet).
        public static double[] EvennessComponents(DateTime[] entryTimesUtc, DateTime[] exitTimesUtc, double[] pnls,
                                                  double startBalance)
        {
            int n = pnls.Length;
            if (n == 0 || entryTimesUtc.Length != n || exitTimesUtc.Length != n)
                return new[] { double.NaN, double.NaN };
            return EvennessComponentsTicks(entryTimesUtc.Select(d => d.Ticks).ToArray(),
                                           exitTimesUtc.Select(d => d.Ticks).ToArray(), pnls, startBalance);
        }

        // [EVEN-TIES] EvennessComponents with the times as
        // DateTime.Ticks (UTC) - the form Python passes (numpy datetime64[ns] //
        // 100 + the ticks of 1970-01-01), so that Python and C# compute the same
        // numbers from the same code.
        public static double[] EvennessComponentsTicks(long[] entryTicksUtc, long[] exitTicksUtc, double[] pnls,
                                                       double startBalance)
        {
            var nan = new[] { double.NaN, double.NaN };
            int n = pnls.Length;
            if (n == 0 || entryTicksUtc.Length != n || exitTicksUtc.Length != n)
                return nan;
            var order = Enumerable.Range(0, n).OrderBy(i => exitTicksUtc[i]).ThenBy(i => entryTicksUtc[i])
                                  .ThenBy(i => pnls[i]).ToArray();
            var epoch = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc);
            Func<long, double> days = ticks => (new DateTime(ticks, DateTimeKind.Utc) - epoch).TotalSeconds / 86400.0;
            var t = new List<double>(n + 1) { days(entryTicksUtc.Min()) };
            var bal = new List<double>(n + 1) { 0.0 };
            double cum = 0;
            for (int k = 0; k < n; k++)
            {
                cum += pnls[order[k]];
                if (k == n - 1 || exitTicksUtc[order[k + 1]] != exitTicksUtc[order[k]])
                {
                    t.Add(days(exitTicksUtc[order[k]]));
                    bal.Add(cum);
                }
            }
            if (t[t.Count - 1] - t[0] <= 0)
                return nan;
            double[] ta = t.ToArray(), ba = bal.ToArray();
            double linear = PearsonR(ta, ba);
            double log = double.NaN;
            if (!double.IsNaN(startBalance) && startBalance > 0 && ba.All(b => startBalance + b > 0))
                log = PearsonR(ta, ba.Select(b => Math.Log(startBalance + b)).ToArray());
            return new[] { linear, log };
        }

        // [THREE-GOALS 2026-10-06] Goal 3: trades with pnl > 0 per calendar
        // month, months = days / (365.25 / 12) with days = first entry to last
        // exit (days <= 0 count as 1, as the other time metrics do).
        public static double WinnersPerMonth(DateTime[] entryTimesUtc, DateTime[] exitTimesUtc, double[] pnls)
        {
            int n = pnls.Length;
            if (n == 0)
                return 0.0;
            if (entryTimesUtc.Length != n || exitTimesUtc.Length != n)
                return double.NaN;
            double days = (exitTimesUtc.Max() - entryTimesUtc.Min()).TotalDays;
            if (days <= 0) days = 1.0;
            return pnls.Count(p => p > 0) / (days / (365.25 / 12.0));
        }

        // [THREE-GOALS 2026-10-06] Weights and scales of GoalFitness (one place;
        // WfoCore GoalFitnessMath restates them, the optimizer targets keeps a copy of
        // the constants for documentation - its goal_fitness calls this class).
        public const double GoalCalmarWeight = 0.05;
        public const double GoalCalmarScale = 3.0;
        public const double GoalWinnersWeight = 0.02;
        public const double GoalWinnersScale = 5.0;

        // [MIN-TRADES] (minimum trades, rule 1): in every optimization and walk-forward a
        // parameter set with fewer than 1 trade per month of the evaluated window gets NO fitness - it stays unranked, like
        // NaN. Month = the window's Monday-Friday trading days / (260.89 / 12), the year of Calmar, Sharpe and Sortino
        // (CoFu.TradingDaysPerYear); trades = the closed trades of the window. Why, measured: selected sets with 3-11
        // trades in 24 months had no test fitness in 70 % of the cases, sets with >= 24 trades in 2 %; a set WITHOUT an
        // edge reaches an evenness r >= 0.95 with 3 trades in 17.5 % of the cases, from 10 trades on in about 2 %.
        // The one implementation: every C# caller uses these, a Python reimplementation calls them through pythonnet, a
        // NinjaScript strategy copy calls them, and WfoCore.GoalFitnessMath restates them unchanged.
        public const double MinTradesPerMonth = 1.0;

        /// <summary>[MIN-TRADES] The months of a window of tradingDays Monday-Friday trading days: tradingDays / (260.89 / 12);
        /// 0 for no trading day.</summary>
        public static double WindowMonths(int tradingDays)
        {
            return tradingDays <= 0 ? 0.0 : tradingDays / (CoFu.TradingDaysPerYear / 12.0);
        }

        /// <summary>[MIN-TRADES] The fewest closed trades a set needs in a window of tradingDays trading days to get a fitness:
        /// MinTradesPerMonth per whole month of the window - WindowMonths rounded half up -, at least 1 (a set without a
        /// trade never has one). Rounded, not rounded up: a calendar year holds 261 Monday-Friday dates in most years, so a
        /// 24-month window of 522 trading days is 24.01 months of 21.74 trading days and needs 24 trades, not 25
        /// (measured with proof_min_trades.py, Work\TMP_AUDIT_mtm_ratios_20261109).</summary>
        public static int MinTrades(int tradingDays)
        {
            return Math.Max(1, (int)Math.Floor(MinTradesPerMonth * WindowMonths(tradingDays) + 0.5));
        }

        /// <summary>[MIN-TRADES] true when trades closed trades in a window of tradingDays trading days may get a fitness.</summary>
        public static bool HasMinTrades(int trades, int tradingDays)
        {
            return trades >= MinTrades(tradingDays);
        }

        /// <summary>[MIN-TRADES] What a cTrader GetFitness returns for "no fitness": NaN is not safe in cTrader's optimizer (its
        /// best-pass update compares with "&gt;", so a NaN first pass would stay the best), so the lowest finite double -
        /// below every fitness a set can score (a deep loss drives
        /// GoalFitness to -1e42 and below, which an earlier -1e9 sentinel did not cover).</summary>
        public const double UnrankedFitness = double.MinValue;

        /// <summary>[MIN-TRADES] The value a cTrader GetFitness hands to the optimizer: UnrankedFitness for a NaN fitness or a
        /// set below the minimum trades of the window, else the fitness unchanged.</summary>
        public static double RankableFitness(double fitness, int trades, int tradingDays)
        {
            return double.IsNaN(fitness) || !HasMinTrades(trades, tradingDays) ? UnrankedFitness : fitness;
        }

        /// <summary>[FITNESS-SCALE] A GUI optimizer grid shows a custom fitness with only two decimals, so a fitness that
        /// lives below 1 reads as 0.98 / 0.99 and cannot be told apart. When the fitness is that small it is scaled so that
        /// a sensible integer stands before the decimal point. cTrader's optimizer grid shows the custom fitness with two
        /// decimals, and GoalFitness lives in 0.8-0.99 (at most 1.07), so the value a cTrader GetFitness hands to the optimizer
        /// is GoalFitness x this scale: 0.9153 is shown as 91.53. A positive scale keeps the order; GoalFitness itself, the
        /// WFO (WfoCore scores --criteria=goal itself, unscaled), the optimizer targets and every print line stay unscaled. The
        /// target-based Fitness (100 - deviations) is already on an integer scale and is handed over as it is.</summary>
        public const double OptimizerGoalScale = 100.0;

        /// <summary>[FITNESS-SCALE] What a cTrader GetFitness hands to the optimizer for a GoalFitness: UnrankedFitness for a
        /// NaN or a set below the minimum trades of the window (RankableFitness), else goal x OptimizerGoalScale.</summary>
        public static double RankableGoalFitness(double goal, int trades, int tradingDays)
        {
            double rankable = RankableFitness(goal, trades, tradingDays);
            return rankable == UnrankedFitness ? rankable : rankable * OptimizerGoalScale;
        }

        /// <summary>[MIN-TRADES] The metric ComputeMetrics adds for Fitness: the window's trading days (not a target key).</summary>
        public const string TradingDaysKey = "trading_days";

        /// <summary>[MIN-TRADES] Rule 2 of the project conventions (minimum trades): every VERDICT on a single parameter
        /// set (ranking, rating, release) needs at least this many trades (entry decisions) in the evaluated period. Measured
        /// reason: a set without an edge reaches an evenness r of 0.95 with 3 trades in 17.5 % of the cases (a simulated
        /// Monte-Carlo check); a simulated set with a realistic mean edge per trade has a median r of 0.96
        /// at 100 trades.</summary>
        public const int MinVerdictTrades = 100;

        /// <summary>[MIN-TRADES] true when trades (entry decisions of the evaluated period) are enough for a verdict (rule 2).</summary>
        public static bool HasVerdictTrades(int trades)
        {
            return trades >= MinVerdictTrades;
        }

        /// <summary>[MIN-TRADES] The one print line of a set below the minimum trades of its window (every GetFitness prints it).</summary>
        public static string MinTradesLine(int trades, int tradingDays)
        {
            return string.Format(CultureInfo.InvariantCulture,
                "[MIN-TRADES] no fitness: {0} closed trade(s) in {1} trading days, at least {2} needed (1 per month)",
                trades, tradingDays, MinTrades(tradingDays));
        }

        /// <summary>[TRADE-SLOTS] The closed positions of a run joined into its trades: the positions with the same
        /// symbol, direction, label, entry time and close time are ONE trade (one slot). A broker caps the volume per order, so
        /// one decision of a strategy can open several positions that live and close together (a broker's maximum volume
        /// per order, up to dozens of positions per slot); counted one by one they would pass the verdict minimum
        /// (MinVerdictTrades) and count every winning position as a winner. Joining them into slots fixes that - on real
        /// examples a few hundred positions collapse to a few dozen trades. Every count of trades (MinTrades,
        /// MinVerdictTrades, WinnersPerMonth) takes the
        /// slots; the positions stay the basis of balance and equity. The times are DateTime.Ticks (UTC) as in
        /// EvennessComponentsTicks; a label of null counts as empty. The slots are numbered in the order their first position
        /// comes in the input; a slot's entry / exit time is that of its positions (equal by the key), its pnl the sum of its
        /// positions' pnls in input order. Arrays of different lengths throw.</summary>
        public static TradeSlotSet TradeSlots(string[] symbols, string[] directions, string[] labels, long[] entryTicksUtc,
                                              long[] exitTicksUtc, double[] pnls)
        {
            int n = pnls.Length;
            if (symbols.Length != n || directions.Length != n || labels.Length != n || entryTicksUtc.Length != n
                || exitTicksUtc.Length != n)
                throw new ArgumentException(string.Format(CultureInfo.InvariantCulture,
                    "[TRADE-SLOTS] arrays of different lengths: symbols {0}, directions {1}, labels {2}, entries {3}, exits {4}, "
                    + "pnls {5}", symbols.Length, directions.Length, labels.Length, entryTicksUtc.Length, exitTicksUtc.Length, n));
            var slotOf = new int[n];
            var index = new Dictionary<(string, string, string, long, long), int>();
            var entries = new List<long>();
            var exits = new List<long>();
            var sums = new List<double>();
            for (int k = 0; k < n; k++)
            {
                if (symbols[k] == null || directions[k] == null)
                    throw new ArgumentException(string.Format(CultureInfo.InvariantCulture,
                        "[TRADE-SLOTS] position {0} has no symbol or no direction", k));
                var key = (symbols[k], directions[k], labels[k] ?? "", entryTicksUtc[k], exitTicksUtc[k]);
                if (!index.TryGetValue(key, out int s))
                {
                    s = sums.Count;
                    index.Add(key, s);
                    entries.Add(entryTicksUtc[k]);
                    exits.Add(exitTicksUtc[k]);
                    sums.Add(0.0);
                }
                sums[s] += pnls[k];
                slotOf[k] = s;
            }
            return new TradeSlotSet(slotOf, entries.ToArray(), exits.ToArray(), sums.ToArray());
        }

        /// <summary>[TRADE-SLOTS] TradeSlotSet.EntryTicksUtc / ExitTicksUtc as DateTime (UTC), the form WinnersPerMonth and
        /// EvennessPearson take.</summary>
        public static DateTime[] SlotTimesUtc(long[] ticksUtc)
        {
            return ticksUtc.Select(t => new DateTime(t, DateTimeKind.Utc)).ToArray();
        }

        /// <summary>[MIN-TRADES] For a cTrader GetFitness that keeps its own fitness formula: the run's window is
        /// fromUtc .. toUtc (the bot's OnStart and GetFitness data-stream times, EquityReturnSeries.TradingDays); below its
        /// minimum trades print gets MinTradesLine and the result is UnrankedFitness, else RankableFitness(fitness, ...).</summary>
        public static double RankableFitness(double fitness, int trades, DateTime fromUtc, DateTime toUtc, Action<string> print)
        {
            int tradingDays = EquityReturnSeries.TradingDays(fromUtc, toUtc);
            if (!HasMinTrades(trades, tradingDays))
            {
                print?.Invoke(MinTradesLine(trades, tradingDays));
                return UnrankedFitness;
            }
            return RankableFitness(fitness, trades, tradingDays);
        }

        // [THREE-GOALS 2026-10-06] The one number an optimizer ranks by:
        // evenness r (-1..1)
        // + 0.05 x (1 - e^(-calmar / 3)) Calmar term: bounded above by +0.05 for a gain; for a net
        // loss (negative Calmar) it is an UNBOUNDED penalty that grows
        // as e^(|calmar| / 3)
        // + 0.02 x (1 - e^(-winners per month / 5)) bounded winners bonus (winners per month >= 0)
        // For Calmar >= 0 the bonuses together never exceed 0.07, so the evenness
        // decides whenever two candidates differ by more than 0.07 in r, and the
        // Calmar decides between candidates of (nearly) equal evenness - e.g.
        // (winners term left out) r 0.90 / Calmar 3 = 0.9316 beats r 0.88 /
        // Calmar 8 = 0.9265, while r 0.89 / Calmar 8 = 0.9365 beats r 0.90 / Calmar 3.
        // 🔴 [corrected ] This comment said the bonuses never exceed 0.07 and the evenness ALWAYS decides
        // beyond 0.07 in r. That holds only for Calmar >= 0. Below Calmar -2.63 the Calmar term alone is below -0.07,
        // and the Calmar decides instead: r 0.90 / Calmar -10 = -0.4516 loses to r 0.50 / Calmar -1 = 0.4802.
        // Measured with a NinjaTrader CLI 1.2.7 optimize --criteria=goal (MR one day , MaPeriod 18): Calmar -299.4431
        // gave goalFitness -1.116e42 (OptimizeDriver.cs calls this function); at such a Calmar the evenness term
        // (-1..1) no longer changes the order.
        // NaN when the evenness or the Calmar is NaN (not measurable: fewer
        // than 2 trades, no measured equity drawdown) - the caller decides what
        // a NaN scores (a cTrader GetFitness: RankableFitness).
        // [corrected : this comment said 'fewer than 3 trades'; 2 trades give 3 points with the anchor and are scored]
        // [MIN-TRADES] NaN also for a set below the minimum trades of its window (HasMinTrades: fewer than 1
        // closed trade per month of tradingDays Monday-Friday trading days). trades and tradingDays are required, so a
        // caller of the old three-argument form does not compile.
        public static double GoalFitness(double evenness, double calmar, double winnersPerMonth, int trades, int tradingDays)
        {
            if (!HasMinTrades(trades, tradingDays))
                return double.NaN;
            if (double.IsNaN(evenness) || double.IsNaN(calmar) || double.IsNaN(winnersPerMonth))
                return double.NaN;
            return evenness
                + GoalCalmarWeight * (1.0 - Math.Exp(-calmar / GoalCalmarScale))
                + GoalWinnersWeight * (1.0 - Math.Exp(-winnersPerMonth / GoalWinnersScale));
        }

        // [EQUITY-CALMAR] THE Calmar ratio of the fitness system - ComputeMetrics and every other caller use this one
        // function, over the measured equity drawdown in account currency on
        // the start balance (EquityDrawdownWatermark.DrawdownOnStart); NaN (not measured) -> NaN, so an active Calmar
        // target scores the 3e3 penalty instead of a wrong value; drawdown 0 -> 0.
        // [MTM-RATIOS] It CALLS CoFu.Calmar (CoFu.Ratios.cs): net / (tradingDays / 260.89) over the
        // drawdown, tradingDays = the Monday-Friday trading days of the test period. Until then
        // calendar days / 365 and days <= 0 counted as 1.
        // Python twin: a matching Calmar function.
        public static double Calmar(double netProfit, int tradingDays, double maxEquityDrawdown)
        {
            return CoFu.Calmar(netProfit, tradingDays, maxEquityDrawdown);
        }

        // R^2 of the linear fit of cumulative pnl over exit time (days), *100
        // — 1:1 CalculateGoodnessOfFit (the reference strategy-888) / the optimizer targets.
        public static double ProfitConstanceness(DateTime[] exitTimesUtc,
                                                 double[] pnls)
        {
            int n = pnls.Length;
            if (n < 2)
                return double.NaN;
            var order = Enumerable.Range(0, n)
                .OrderBy(i => exitTimesUtc[i]).ToArray();
            var x = new double[n];
            var y = new double[n];
            double cum = 0;
            var epoch = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc);
            for (int k = 0; k < n; k++)
            {
                x[k] = (exitTimesUtc[order[k]] - epoch).TotalSeconds / 86400.0;
                cum += pnls[order[k]];
                y[k] = cum;
            }
            if (x.Max() == x.Min())
                return double.NaN;
            double xm = x.Average(), ym = y.Average();
            double sxx = 0, sxy = 0;
            for (int k = 0; k < n; k++)
            {
                sxx += (x[k] - xm) * (x[k] - xm);
                sxy += (x[k] - xm) * (y[k] - ym);
            }
            double slope = sxy / sxx, intercept = ym - slope * xm;
            double ssRes = 0, ssTot = 0;
            for (int k = 0; k < n; k++)
            {
                double pred = slope * x[k] + intercept;
                ssRes += (y[k] - pred) * (y[k] - pred);
                ssTot += (y[k] - ym) * (y[k] - ym);
            }
            if (ssTot == 0)
                return double.NaN;
            return (1.0 - ssRes / ssTot) * 100.0;
        }

        // 1:1 the reference strategy-855 — %-deviation from one target; 0 = best.
        public static double GetFitnessValue(string target, double value)
        {
            if (string.IsNullOrWhiteSpace(target))
                return 0.0;
            if (double.IsNaN(value))
                return 3e3;
            var numeric = new string(target
                .Where(c => char.IsDigit(c) || c == '.').ToArray());
            double dTarget = double.Parse(numeric, CultureInfo.InvariantCulture);
            if (target.Contains('+') && value > dTarget)
                value = dTarget;
            if (target.Contains('-') && value < dTarget)
                value = dTarget;
            if (dTarget == 0)
                return value == 0 ? 0.0 : 3e3;
            return Math.Abs(dTarget - value) / dTarget * 100.0;
        }

        // fitness = 100 - sum of per-target deviations (the reference strategy-536).
        // [MIN-TRADES] NaN (no fitness) for a set below the minimum trades of its window - total_trades and
        // trading_days of ComputeMetrics; metrics without them throw ArgumentException (build them with ComputeMetrics).
        public static double Fitness(
            List<KeyValuePair<string, string>> targets,
            Dictionary<string, double> metrics)
        {
            if (!metrics.TryGetValue("total_trades", out double trades) || !metrics.TryGetValue(TradingDaysKey, out double tradingDays))
                throw new ArgumentException("QuantroFitness.Fitness needs total_trades and " + TradingDaysKey
                    + " in the metrics (QuantroFitness.ComputeMetrics) - the minimum trades of the window decide whether a set gets a fitness");
            if (!HasMinTrades((int)trades, (int)tradingDays))
                return double.NaN;
            double total = 100.0;
            foreach (var t in targets)
                total -= GetFitnessValue(t.Value,
                    metrics.TryGetValue(t.Key, out var v) ? v : double.NaN);
            return total;
        }
    }

    /// <summary>[TRADE-SLOTS] The result of QuantroFitness.TradeSlots: per input position its slot, per slot its
    /// entry and exit time (DateTime.Ticks, UTC) and its summed pnl. Count = the trades.</summary>
    public sealed class TradeSlotSet
    {
        public TradeSlotSet(int[] slotOfPosition, long[] entryTicksUtc, long[] exitTicksUtc, double[] pnls)
        {
            SlotOfPosition = slotOfPosition;
            EntryTicksUtc = entryTicksUtc;
            ExitTicksUtc = exitTicksUtc;
            Pnls = pnls;
        }

        public int[] SlotOfPosition { get; }
        public long[] EntryTicksUtc { get; }
        public long[] ExitTicksUtc { get; }
        public double[] Pnls { get; }
        public int Count => Pnls.Length;
    }
}
