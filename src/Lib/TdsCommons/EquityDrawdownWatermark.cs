// MIT License
//
// Copyright (c) 2026 Quantrosoft Pte. Ltd.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
// documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
// rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
// persons to whom the Software is furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
// Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
// WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
// COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
// OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace TdsCommons
{
    /// <summary>
    /// Tick-exact equity drawdown watermark (only the EQUITY drawdown counts - the account with its
    /// open positions at the broker's current prices - measured by the bot itself; platform figures such as the cTrader
    /// report's maxEquityDrawdownPercent serve only as a cross-check).
    ///
    /// The bot calls <see cref="Sample"/> with Account.Equity and the data-stream time (Server.TimeInUtc) once per engine
    /// pass. The object keeps the high watermark and TWO maxima, each with the high it started from, the low it ended at
    /// and their data-stream times: the largest fall in % of its high (<see cref="MaxDrawdownPct"/>; the figure a broker
    /// or prop firm measures a limit against) and the largest fall in account currency (<see cref="MaxDrawdownAbs"/>).
    /// They coincide while the equity has one high only and differ once a later, higher high is followed by a smaller
    /// relative fall (measured on a real account, 21 months: largest fall 922.89 EUR = 5.333 % of 17304.71, but
    /// 7.888 % from an earlier high of 11584 - the version that kept only the currency maximum reported 5.333 % as "the"
    /// drawdown). Plus the drawdown on the START BALANCE (<see cref="MaxDrawdownOnStart"/>) and
    /// the lowest equity of the run against the first sample. <see cref="Summary"/> returns the log lines,
    /// <see cref="WriteCsv"/> writes one CSV per run. Pure bookkeeping: no platform calls, no state outside this object,
    /// nothing that could place, change or close an order. Added for the cTrader store bots; usable by every
    /// Quantrosoft bot.
    ///
    /// [EQUITY-DD-NT8] This file depends on nothing but the base class library, so a host outside the TdsCommons
    /// assembly compiles it as a linked source: a NinjaTrader CLI (net48, the tools folder) measures the Market Replay equity
    /// with it. The one member that needs the robot library, <see cref="SizesProportionalToBalance"/>, lives in the second
    /// part of this partial class, EquityDrawdownWatermark.ProfitMode.cs, which only the TdsCommons assembly compiles.
    ///
    /// [MTM-RATIOS] Every sample also feeds <see cref="Returns"/> (an <see cref="EquityReturnSeries"/>, in this
    /// file so that the hosts which link this source get it too): the period P&amp;L of the same equity for Sortino and Sharpe
    /// - daily at 17:00 New York and intraday on a fixed grid - instead of the P&amp;L of the closed trades (ratios on
    /// closed trades alone make little sense for a CFD account, which reacts to OPEN positions).
    /// [MARGIN-LEVEL] <see cref="Sample(double, double, DateTime)"/> takes the used margin as well and keeps the
    /// lowest margin level of the run (equity / used margin) next to the drawdown; [PLATFORM-MARGIN-LEVEL]
    /// <see cref="Sample(double, double, double, DateTime)"/> takes the platform's own level (Account.MarginLevel, the
    /// broker's stop-out measure) instead, and [STOP-OUT-SEEN] <see cref="StopOut"/> records a stop-out, which no sample holds.
    /// </summary>
    public sealed partial class EquityDrawdownWatermark
    {
        /// <summary>[MTM-RATIOS] The period P&amp;L of the sampled equity (daily and intraday) for Sortino and Sharpe.</summary>
        public EquityReturnSeries Returns { get; } = new EquityReturnSeries();

        /// <summary>[MARGIN-LEVEL] Samples that carried the used margin (0 = the host never passed it: "not measured").</summary>
        public long MarginSamples { get; private set; }
        /// <summary>Lowest margin level (equity / used margin x 100) while a margin was used; NaN while none was.</summary>
        public double MinMarginLevelPct { get; private set; } = double.NaN;
        /// <summary>Data-stream time of the lowest margin level.</summary>
        public DateTime MinMarginLevelUtc { get; private set; }
        /// <summary>Equity at the lowest margin level.</summary>
        public double MinMarginLevelEquity { get; private set; }
        /// <summary>Used margin at the lowest margin level.</summary>
        public double MinMarginLevelMargin { get; private set; }

        /// <summary>Equity of the first sample.</summary>
        public double StartEquity { get; private set; } = double.NaN;
        /// <summary>Data-stream time of the first sample.</summary>
        public DateTime FirstUtc { get; private set; }
        /// <summary>Data-stream time of the latest sample (a late sample - one delivered after a later one - does not move it back).</summary>
        public DateTime LastUtc { get; private set; }
        /// <summary>Number of samples taken.</summary>
        public long Samples { get; private set; }
        /// <summary>Current high watermark of the equity.</summary>
        public double Peak { get; private set; } = double.NaN;
        /// <summary>Data-stream time of the current high watermark.</summary>
        public DateTime PeakUtc { get; private set; }

        /// <summary>Largest fall from a high in % of that high (0 while no high above 0 has been followed by a lower sample).</summary>
        public double MaxDrawdownPct { get; private set; }
        /// <summary>That same fall in account currency.</summary>
        public double MaxDrawdownPctAbs { get; private set; }
        /// <summary>The high the largest relative fall started from.</summary>
        public double MaxDrawdownPctPeak { get; private set; }
        /// <summary>Data-stream time of that high.</summary>
        public DateTime MaxDrawdownPctPeakUtc { get; private set; }
        /// <summary>The low the largest relative fall ended at.</summary>
        public double MaxDrawdownPctLow { get; private set; }
        /// <summary>Data-stream time of that low.</summary>
        public DateTime MaxDrawdownPctLowUtc { get; private set; }

        /// <summary>Largest fall from a high in account currency.</summary>
        public double MaxDrawdownAbs { get; private set; }
        /// <summary>That same fall in % of the high it started from.</summary>
        public double MaxDrawdownAbsPct { get; private set; }
        /// <summary>The high the largest currency fall started from.</summary>
        public double MaxDrawdownAbsPeak { get; private set; }
        /// <summary>Data-stream time of that high.</summary>
        public DateTime MaxDrawdownAbsPeakUtc { get; private set; }
        /// <summary>The low the largest currency fall ended at.</summary>
        public double MaxDrawdownAbsLow { get; private set; }
        /// <summary>Data-stream time of that low.</summary>
        public DateTime MaxDrawdownAbsLowUtc { get; private set; }

        /// <summary>
        /// [MTM-RATIOS] The run's test period in days: first to last sample (data-stream time; a bot samples at
        /// OnStart and OnStop, so this is the backtest / window length). NaN with fewer than 2 samples. The period of the
        /// Calmar in fitness and statistics (CoFu.Calmar).
        /// </summary>
        public double SampledDays => Samples > 1 ? (LastUtc - FirstUtc).TotalDays : double.NaN;

        /// <summary>
        /// [MTM-RATIOS] The run's test period in TRADING days: the daily periods of <see cref="Returns"/> (Monday-Friday
        /// 17:00 New York cuts, first to last sample). The period of the Calmar in fitness and statistics (CoFu.Calmar:
        /// the Calmar's year is the Sharpe's, 260.89 trading days).
        /// </summary>
        public int TradingDays => Returns.DailyPeriods;

        /// <summary>Lowest equity of the whole run.</summary>
        public double MinEquity { get; private set; } = double.NaN;
        /// <summary>Data-stream time of the lowest equity.</summary>
        public DateTime MinEquityUtc { get; private set; }

        private double _lowAfterPeak = double.NaN;

        /// <summary>Lowest equity of the run below the first sample, in % of the first sample (0 when nothing sampled).</summary>
        public double MinVsStartPct =>
            (StartEquity > 0.0 && !double.IsNaN(MinEquity)) ? (StartEquity - MinEquity) / StartEquity * 100.0 : 0.0;

        /// <summary>
        /// The equity drawdown ON THE START BALANCE (always reported both against the running high and, more importantly,
        /// against the start balance): what a run that starts with the start balance right
        /// before the largest relative fall loses, for sizes proportional to the balance = <see cref="MaxDrawdownPct"/> x start
        /// equity / 100 (a real run started before the fall confirms it). The largest fall in currency of a grown account is
        /// no drawdown measure on its own (same rule); for fixed sizes it is the loss of that run.
        /// </summary>
        public double MaxDrawdownOnStart => (StartEquity > 0.0) ? MaxDrawdownPct / 100.0 * StartEquity : 0.0;

        /// <summary>
        /// The equity drawdown in account currency that a run started with the start balance right before the fall suffers -
        /// the figure Calmar, fitness targets and drawdown limits use:
        /// with sizes proportional to the balance <see cref="MaxDrawdownOnStart"/>, with sizes fixed in lots, contracts or
        /// currency the largest fall in currency <see cref="MaxDrawdownAbs"/> (the same positions lose the same amount).
        /// </summary>
        public double DrawdownOnStart(bool sizesProportionalToBalance)
        {
            return sizesProportionalToBalance ? MaxDrawdownOnStart : MaxDrawdownAbs;
        }

        /// <summary>CSV column names written by <see cref="CsvRow"/> and <see cref="WriteCsv"/>.</summary>
        public const string CsvHeader = "bot;symbol;account;mode;first_utc;last_utc;samples;start_equity;dd_on_start;"
            + "max_dd_pct;max_dd_pct_abs;dd_pct_high_equity;dd_pct_high_utc;dd_pct_low_equity;dd_pct_low_utc;"
            + "max_dd_abs;max_dd_abs_pct;dd_abs_high_equity;dd_abs_high_utc;dd_abs_low_equity;dd_abs_low_utc;"
            + "min_equity;min_utc;min_vs_start_pct;currency";

        /// <summary>
        /// One equity sample at the given data-stream time. NaN or infinite values are ignored. A new high resets the
        /// low after the high; a new low after the high is compared with both maxima - in % of the high and in currency -
        /// and replaces whichever it exceeds.
        /// </summary>
        public void Sample(double equity, DateTime utc)
        {
            if (double.IsNaN(equity) || double.IsInfinity(equity))
                return;
            Returns.Sample(equity, utc);   // [MTM-RATIOS]
            Samples++;
            // [LATE-SAMPLE] a late sample counts for the drawdown at its own time (the equity it shows is real), but
            // the span of the run ends at the latest sample
            if (Samples == 1 || utc > LastUtc)
                LastUtc = utc;
            if (double.IsNaN(StartEquity))
            {
                StartEquity = equity;
                FirstUtc = utc;
            }
            if (double.IsNaN(MinEquity) || equity < MinEquity)
            {
                MinEquity = equity;
                MinEquityUtc = utc;
            }
            if (double.IsNaN(Peak) || equity > Peak)
            {
                Peak = equity;
                PeakUtc = utc;
                _lowAfterPeak = equity;
                return;
            }
            if (equity < _lowAfterPeak)
            {
                _lowAfterPeak = equity;
                double fall = Peak - equity;
                double fallPct = (Peak > 0.0) ? fall / Peak * 100.0 : 0.0;
                if (fallPct > MaxDrawdownPct)
                {
                    MaxDrawdownPct = fallPct;
                    MaxDrawdownPctAbs = fall;
                    MaxDrawdownPctPeak = Peak;
                    MaxDrawdownPctPeakUtc = PeakUtc;
                    MaxDrawdownPctLow = equity;
                    MaxDrawdownPctLowUtc = utc;
                }
                if (fall > MaxDrawdownAbs)
                {
                    MaxDrawdownAbs = fall;
                    MaxDrawdownAbsPct = fallPct;
                    MaxDrawdownAbsPeak = Peak;
                    MaxDrawdownAbsPeakUtc = PeakUtc;
                    MaxDrawdownAbsLow = equity;
                    MaxDrawdownAbsLowUtc = utc;
                }
            }
        }

        /// <summary>
        /// [MARGIN-LEVEL] One sample with the account's used margin (Account.Margin): the equity sample above, plus
        /// the margin level equity / margin x 100 whenever a margin is used (margin &gt; 0); the lowest one is kept with its
        /// data-stream time, equity and margin. A NaN or infinite margin counts as "margin not known" for this sample.
        /// </summary>
        public void Sample(double equity, double margin, DateTime utc)
        {
            Sample(equity, utc);
            if (double.IsNaN(equity) || double.IsInfinity(equity) || double.IsNaN(margin) || double.IsInfinity(margin))
                return;
            MarginSamples++;
            if (margin <= 0.0)
                return;
            TakeMarginLevel(equity / margin * 100.0, equity, margin, utc);
        }

        /// <summary>
        /// [PLATFORM-MARGIN-LEVEL] One sample with the used margin AND the platform's own margin level
        /// (cTrader Account.MarginLevel, in %): the level is taken as the platform gives it instead of equity / margin. The
        /// platform measures (equity - the estimated closing commission) / the margin of the last deal - the measure the
        /// engine's stop-out and the live client use; equity / margin
        /// was about 1.2 points lower in the stop-outs we checked. A NaN level (Account.MarginLevel null: no margin
        /// used) keeps no level for this sample.
        /// </summary>
        public void Sample(double equity, double margin, double platformMarginLevelPct, DateTime utc)
        {
            Sample(equity, utc);
            if (double.IsNaN(equity) || double.IsInfinity(equity) || double.IsNaN(margin) || double.IsInfinity(margin))
                return;
            MarginSamples++;
            MarginLevelFromPlatform = true;
            if (margin <= 0.0 || double.IsNaN(platformMarginLevelPct) || double.IsInfinity(platformMarginLevelPct))
                return;
            TakeMarginLevel(platformMarginLevelPct, equity, margin, utc);
        }

        private void TakeMarginLevel(double level, double equity, double margin, DateTime utc)
        {
            if (double.IsNaN(MinMarginLevelPct) || level < MinMarginLevelPct)
            {
                MinMarginLevelPct = level;
                MinMarginLevelUtc = utc;
                MinMarginLevelEquity = equity;
                MinMarginLevelMargin = margin;
            }
        }

        /// <summary>[PLATFORM-MARGIN-LEVEL] True when the levels came from the platform (Account.MarginLevel), false for equity / margin.</summary>
        public bool MarginLevelFromPlatform { get; private set; }

        /// <summary>[STOP-OUT-SEEN] Data-stream time of the first position the broker / engine closed by stop-out (null: none).</summary>
        public DateTime? StopOutUtc { get; private set; }
        /// <summary>[STOP-OUT-SEEN] Positions closed by stop-out (all of the run).</summary>
        public int StopOutPositions { get; private set; }
        /// <summary>[STOP-OUT-SEEN] The account's stop-out level in % (Account.StopOutLevel) at the first stop-out; NaN unknown.</summary>
        public double StopOutLevelPct { get; private set; } = double.NaN;

        /// <summary>
        /// [STOP-OUT-SEEN] One position closed by the broker's / engine's stop-out (PositionCloseReason.StopOut).
        /// The lowest margin level of the samples cannot show it: the engine closes the positions and ends the run before the
        /// bot's tick handler sees that quote, and OnStop finds no margin any more (in one check a run that stopped out at
        /// 13:31 still showed "Lowest Margin Level 428.0 %"). So the stop-out is reported next to the level.
        /// </summary>
        public void StopOut(DateTime utc, double stopOutLevelPct)
        {
            if (!StopOutUtc.HasValue)
            {
                StopOutUtc = utc;
                StopOutLevelPct = stopOutLevelPct;
            }
            StopOutPositions++;
        }

        /// <summary>
        /// [MARGIN-LEVEL] The lowest margin level as text: "not measured" when no sample carried a margin, "none (no margin
        /// used)" when a margin was never above 0, else "&lt;level&gt; % (&lt;time&gt;Z: equity &lt;e&gt;, margin &lt;m&gt; &lt;ccy&gt;)".
        /// </summary>
        public string MarginLevelText(string currency)
        {
            // [STATS-LIB] no comma anywhere in this text: CoFu.BacktestMetrics.ToLogString prints it, and a strategy/Orderflow
            // write that into a "sep=," CSV (a comma splits the line into two Excel cells)
            string level;
            if (MarginSamples == 0)
                level = "not measured (the host passes no margin)";
            else if (double.IsNaN(MinMarginLevelPct))
                level = "none (no margin used in " + MarginSamples.ToString(CultureInfo.InvariantCulture) + " samples)";
            else
                level = string.Format(CultureInfo.InvariantCulture, "{0:F1} % ({1:yyyy-MM-dd HH:mm:ss}Z: equity {2:F2} / margin {3:F2}{4}{5})",
                    MinMarginLevelPct, MinMarginLevelUtc, MinMarginLevelEquity, MinMarginLevelMargin,
                    string.IsNullOrEmpty(currency) ? "" : " " + currency, MarginLevelFromPlatform ? "; platform level" : "");
            if (!StopOutUtc.HasValue)
                return level;
            // [STOP-OUT-SEEN] the stop-out itself, which no sample holds
            return level + string.Format(CultureInfo.InvariantCulture, "; STOP-OUT {0:yyyy-MM-dd HH:mm:ss}Z: {1} position{2} closed at the stop-out level{3}",
                StopOutUtc.Value, StopOutPositions, StopOutPositions == 1 ? "" : "s",
                double.IsNaN(StopOutLevelPct) ? "" : string.Format(CultureInfo.InvariantCulture, " {0:0.##} %", StopOutLevelPct));
        }

        /// <summary>
        /// [MARGIN-LEVEL] The log line "[EQDD] lowest margin level ..." with machine-readable key=value pairs after " | "
        /// (min_margin_level_pct "nan" = not measured or no margin used).
        /// </summary>
        public string MarginSummary(string currency)
        {
            double v = MarginSamples == 0 ? double.NaN : MinMarginLevelPct;
            return "[EQDD] lowest margin level " + MarginLevelText(currency) + string.Format(CultureInfo.InvariantCulture,
                " | min_margin_level_pct={0} margin_samples={1} margin_level_source={2} stop_out_utc={3} stop_out_positions={4}",
                double.IsNaN(v) ? "nan" : v.ToString("R", CultureInfo.InvariantCulture), MarginSamples,
                MarginLevelFromPlatform ? "platform" : "equity_over_margin",
                StopOutUtc.HasValue ? StopOutUtc.Value.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture) : "none",
                StopOutPositions);
        }

        /// <summary>
        /// [MTM-RATIOS] Appends the Sortino / Sharpe line of <see cref="Returns"/> to the summary. Implemented in
        /// EquityDrawdownWatermark.Ratios.cs: the ratios are CoFu's formula (CoFu.SharpeSortino / CoFu.AnnualizationFactor in
        /// CoFu.Ratios.cs - ). A host that links this file alone, without those two,
        /// has no CoFu - there the call is left out by the compiler; linking all three gives it the ratio line too.
        /// </summary>
        partial void AppendRatios(ref string text, string currency);

        /// <summary>
        /// Log lines "[EQDD] ...": both maxima with the data-stream times, then the drawdown on the START BALANCE (
        /// always both - in % of the running high and, more important, in % and currency of the start balance), the lowest
        /// equity of the run and the sample count (invariant culture); then [MTM-RATIOS] Sortino / Sharpe (TdsCommons assembly
        /// only, <see cref="AppendRatios"/>) and [MARGIN-LEVEL] the lowest margin level (<see cref="MarginSummary"/>).
        /// </summary>
        public string Summary(string currency)
        {
            if (Samples == 0)
                return "[EQDD] no equity sample in this run";
            string text = DrawdownSummary(currency);
            AppendRatios(ref text, currency);
            return text + "\n" + MarginSummary(currency);
        }

        private string DrawdownSummary(string currency)
        {
            return string.Format(CultureInfo.InvariantCulture,
                "[EQDD] max equity drawdown {0:F3} % = {1:F2} {2} of the high {3:F2} ({4:yyyy-MM-dd HH:mm:ss.fff}Z) to the low {5:F2} ({6:yyyy-MM-dd HH:mm:ss.fff}Z); "
                + "largest fall in {2} {7:F2} = {8:F3} % of the high {9:F2} ({10:yyyy-MM-dd HH:mm:ss.fff}Z) to the low {11:F2} ({12:yyyy-MM-dd HH:mm:ss.fff}Z); "
                + "lowest equity of the run {13:F2} ({14:yyyy-MM-dd HH:mm:ss.fff}Z) = {15:F3} % below the start equity {16:F2}; {17} samples {18:yyyy-MM-dd HH:mm:ss}Z - {19:yyyy-MM-dd HH:mm:ss}Z"
                + "\n[EQDD] on the START BALANCE {16:F2}: a start right before the largest fall loses {0:F3} % = {20:F2} {2} (sizes proportional to the balance; "
                + "with fixed sizes the largest fall in {2}, {7:F2} = {21:F3} % of the start balance); this run fell at most {22:F2} {2} = {15:F3} % below its own start",
                MaxDrawdownPct, MaxDrawdownPctAbs, currency, MaxDrawdownPctPeak, MaxDrawdownPctPeakUtc, MaxDrawdownPctLow, MaxDrawdownPctLowUtc,
                MaxDrawdownAbs, MaxDrawdownAbsPct, MaxDrawdownAbsPeak, MaxDrawdownAbsPeakUtc, MaxDrawdownAbsLow, MaxDrawdownAbsLowUtc,
                MinEquity, MinEquityUtc, MinVsStartPct, StartEquity, Samples, FirstUtc, LastUtc,
                MaxDrawdownOnStart, StartEquity > 0.0 ? MaxDrawdownAbs / StartEquity * 100.0 : 0.0, Math.Max(0.0, StartEquity - MinEquity));
        }

        /// <summary>Prefix of <see cref="CalmarLine"/> - the WFO adapters search the a cTrader CLI output for it.</summary>
        public const string CalmarLinePrefix = "[EQDD-CALMAR]";

        /// <summary>
        /// [EQUITY-CALMAR 2026-10-03] One machine-readable log line with the run's Calmar denominator, for the WFO tools
        /// that see a bot only through the a cTrader CLI output (external adapters and
        /// external adapters parse it with an external parser):
        /// "[EQDD-CALMAR] dd_on_start=&lt;DrawdownOnStart&gt; currency=&lt;ccy&gt; sizes_proportional=&lt;true|false&gt;
        /// start_equity=&lt;first sample&gt; samples=&lt;n&gt; max_equity=&lt;highest sample&gt; min_equity=&lt;lowest sample&gt;
        /// max_dd_abs=&lt;largest fall in currency&gt; max_dd_pct=&lt;largest fall in % of its high&gt;", numbers round-trip ("R"),
        /// invariant culture. Without a sample: all numbers 0. The last four tokens (WfoCore dynamic WFO, ) let a
        /// caller chain several runs into one tick-exact equity drawdown: a later run's low is compared with the high of the
        /// earlier runs; they stand at the end of the line, so the readers of the first five tokens stay valid.
        /// </summary>
        public string CalmarLine(bool sizesProportionalToBalance, string currency)
        {
            return string.Format(CultureInfo.InvariantCulture,
                "{0} dd_on_start={1:R} currency={2} sizes_proportional={3} start_equity={4:R} samples={5} "
                + "max_equity={6:R} min_equity={7:R} max_dd_abs={8:R} max_dd_pct={9:R}",
                CalmarLinePrefix, Samples == 0 ? 0.0 : DrawdownOnStart(sizesProportionalToBalance), currency ?? "",
                sizesProportionalToBalance ? "true" : "false", Samples == 0 ? 0.0 : StartEquity, Samples,
                Samples == 0 ? 0.0 : Peak, Samples == 0 ? 0.0 : MinEquity, MaxDrawdownAbs, MaxDrawdownPct);
        }

        /// <summary>One CSV row (columns of <see cref="CsvHeader"/>, semicolon separated, invariant culture).</summary>
        public string CsvRow(string bot, string symbol, long account, string mode, string currency)
        {
            return CsvRow(bot, symbol, account.ToString(CultureInfo.InvariantCulture), mode, currency);
        }

        /// <summary>
        /// One CSV row with the account as text - a host whose account is a name rather than a number (NinjaTrader's
        /// "Playback101"). The numeric overload writes the same row with the number formatted invariantly.
        /// </summary>
        public string CsvRow(string bot, string symbol, string account, string mode, string currency)
        {
            const string ts = "yyyy-MM-dd HH:mm:ss.fff";
            return string.Format(CultureInfo.InvariantCulture,
                "{0};{1};{2};{3};{4:" + ts + "};{5:" + ts + "};{6};{7:F2};{24:F2};"
                + "{8:F4};{9:F2};{10:F2};{11:" + ts + "};{12:F2};{13:" + ts + "};"
                + "{14:F2};{15:F4};{16:F2};{17:" + ts + "};{18:F2};{19:" + ts + "};"
                + "{20:F2};{21:" + ts + "};{22:F4};{23}",
                bot, symbol, account, mode, FirstUtc, LastUtc, Samples, StartEquity,
                MaxDrawdownPct, MaxDrawdownPctAbs, MaxDrawdownPctPeak, MaxDrawdownPctPeakUtc, MaxDrawdownPctLow, MaxDrawdownPctLowUtc,
                MaxDrawdownAbs, MaxDrawdownAbsPct, MaxDrawdownAbsPeak, MaxDrawdownAbsPeakUtc, MaxDrawdownAbsLow, MaxDrawdownAbsLowUtc,
                MinEquity, MinEquityUtc, MinVsStartPct, currency, MaxDrawdownOnStart);
        }

        /// <summary>
        /// Writes header and row to "&lt;directory&gt;\&lt;bot&gt;_&lt;symbol&gt;_&lt;first day&gt;-&lt;last day&gt;_&lt;account&gt;_&lt;mode&gt;.csv"
        /// (days from the data-stream times of the first and last sample; an existing file of the same run is replaced).
        /// Returns the file path, or null when nothing was sampled.
        /// </summary>
        public string WriteCsv(string directory, string bot, string symbol, long account, string mode, string currency)
        {
            if (Samples == 0)
                return null;
            Directory.CreateDirectory(directory);
            string file = Path.Combine(directory, string.Format(CultureInfo.InvariantCulture, "{0}_{1}_{2:yyyyMMdd}-{3:yyyyMMdd}_{4}_{5}.csv",
                bot, symbol, FirstUtc, LastUtc, account, mode));
            File.WriteAllText(file, CsvHeader + "\r\n" + CsvRow(bot, symbol, account, mode, currency) + "\r\n");
            return file;
        }

        /// <summary>
        /// the platform's log folder;subfolder&gt;\EquityDD - outside the platform's log folder, which the cTrader GUI watches
        /// (files written there make the GUI restart every running cBot and indicator, measured ).
        /// </summary>
        public static string DefaultDirectory(string subfolder)
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "cAlgo", "Logfiles", subfolder, "EquityDD");
        }
    }

    /// <summary>
    /// [MTM-RATIOS] The period P&amp;L of an equity that is sampled tick by tick (the account WITH its open positions),
    /// for Sortino and Sharpe - ratios on closed trades alone make little sense for a CFD account, which reacts to OPEN
    /// positions, so the ratios of the closed trades (CoFu.SharpeSortino over the net P&amp;L per trade x
    /// sqrt(trades per year)) are gone. Method of Baron, Brogaard, Hagstroemer and Kirilenko (2019, JFQA
    /// p. 1000-1001): daily P&amp;L = the equity change between two daily cuts, Sharpe = mean / standard deviation x sqrt(trading
    /// days per year), risk-free rate 0; a constant capital base cancels, so the P&amp;L in account currency gives the same ratio
    /// as returns on it (backtests run with constant volume).
    ///
    /// Two series of the same samples:
    /// - DAILY: cuts at 17:00 America/New_York (the swap time of the CFD brokers) on Monday to Friday; the period from Friday
    /// 17:00 to Monday 17:00 is Monday's (a weekend change, e.g. of a crypto CFD, stays in the series). Annualized with
    /// sqrt(<see cref="TradingDaysPerYear"/>) = sqrt(365.25 x 5 / 7); holidays count as days with their (usually 0) P&amp;L.
    /// - INTRADAY: a fixed grid of <see cref="IntradayMinutes"/> (a divisor of 60, default 60) on the data-stream time, in
    /// trading time only - grid points from Sunday 17:00 (excluded) to Friday 17:00 (included) New York; the interval over
    /// the weekend ends at the first grid point after Sunday 17:00. A flat interval counts as 0. Annualized with Lo's (2002,
    /// "The Statistics of Sharpe Ratios", FAJ 58(4)) factor eta(q) = q / sqrt(q + 2 sum_k (q - k) rho_k), q = intervals per
    /// year, rho_k the autocorrelation of the interval P&amp;L at lag k, summed over the lags of ONE trading day
    /// (<see cref="LoLags"/>; our choice - the full q - 1 lags of Lo's formula are not estimable on hourly data), instead
    /// of sqrt(q), which assumes uncorrelated intervals.
    /// The value at a cut is the equity of the last sample BEFORE it: a sample stamped exactly on a cut opens the next period
    /// (as a tick at a bar's open time belongs to that bar). The first period starts at the first sample; the open period
    /// after the last cut counts when it holds trading time. New York time from the US rule (second Sunday of March to
    /// first Sunday of November since 2007, first Sunday of April to last Sunday of October 1987-2006), no time zone data,
    /// so net48 / net6 / net9 and the Python twin cut at the same instants. Samples
    /// outside 1987-2099 (e.g. an unset time) are counted in <see cref="InvalidTimeSamples"/> and not used.
    /// This class only cuts the period P&amp;L; the ratios are CoFu's formula: CoFu.SharpeSortino x
    /// CoFu.AnnualizationFactor, gathered by EquityRatioStats
    /// (EquityDrawdownWatermark.DailyRatios / IntradayRatios in EquityDrawdownWatermark.Ratios.cs; the formula in the
    /// base-class-library part CoFu.Ratios.cs). Sortino = mean / sqrt(sum of the
    /// squared NEGATIVE period P&amp;L / n) - big gains only raise the mean, not the denominator. Order in every
    /// statistic: Calmar, Sharpe, Sortino. Reported only - fitness and ranking stay the three goals.
    /// </summary>
    public sealed class EquityReturnSeries
    {
        /// <summary>Monday to Friday of the calendar year: 365.25 x 5 / 7 = 260.89.</summary>
        public const double TradingDaysPerYear = 365.25 * 5.0 / 7.0;
        /// <summary>Default grid of the intraday series in minutes.</summary>
        public const int DefaultIntradayMinutes = 60;

        private readonly List<double> _daily = new List<double>();
        private readonly List<double> _intraday = new List<double>();
        private double _last = double.NaN;
        private double _dayBase;
        private double _gridBase;
        private DateTime _lastUtc;
        private DateTime _nextCutUtc;
        private DateTime _nextGridUtc;
        private DateTime _dayOpenFromUtc;
        private DateTime _gridOpenFromUtc;

        public EquityReturnSeries(int intradayMinutes = DefaultIntradayMinutes)
        {
            if (intradayMinutes <= 0 || 60 % intradayMinutes != 0)
                throw new ArgumentOutOfRangeException(nameof(intradayMinutes), intradayMinutes,
                    "the intraday grid must be a divisor of 60 minutes (it has to meet the 17:00 New York cut)");
            IntradayMinutes = intradayMinutes;
        }

        /// <summary>Grid of the intraday series in minutes.</summary>
        public int IntradayMinutes { get; }
        /// <summary>Intraday intervals per year in trading time: <see cref="TradingDaysPerYear"/> x 1440 / minutes.</summary>
        public double IntervalsPerYear => TradingDaysPerYear * 1440.0 / IntradayMinutes;
        /// <summary>Autocorrelation lags of Lo's factor: the intervals of one trading day.</summary>
        public int LoLags => 1440 / IntradayMinutes;
        /// <summary>Samples received with a valid time (a late one included, see <see cref="LateSamples"/>).</summary>
        public long Samples { get; private set; }
        /// <summary>Samples whose data-stream time lay outside 1987-2099 - not used.</summary>
        public long InvalidTimeSamples { get; private set; }
        /// <summary>Data-stream time of the first used sample.</summary>
        public DateTime FirstUtc { get; private set; }
        /// <summary>Data-stream time of the last used sample.</summary>
        public DateTime LastUtc => _lastUtc;
        /// <summary>[EQUITY-PERIODS] Equity of the first used sample (NaN before it).</summary>
        public double FirstEquity { get; private set; } = double.NaN;
        /// <summary>[EQUITY-PERIODS] Equity of the last used sample (NaN before it).</summary>
        public double LastEquity => _last;

        /// <summary>[LATE-SAMPLE] Samples whose time lay before the last sample's: counted in <see cref="Samples"/>, their
        /// value not taken (see <see cref="Sample"/>).</summary>
        public long LateSamples { get; private set; }

        /// <summary>One equity sample at its data-stream time (UTC). NaN / infinite equities are ignored. A sample at the last
        /// sample's time replaces it (the later delivery of the same instant: a fill after a quote); a sample whose time lies
        /// BEFORE the last sample's is counted but does not move the series (the series never goes back).</summary>
        public void Sample(double equity, DateTime utc)
        {
            if (double.IsNaN(equity) || double.IsInfinity(equity))
                return;
            if (utc.Year < 1987 || utc.Year > 2099)
            {
                InvalidTimeSamples++;
                return;
            }
            // [LATE-SAMPLE] An engine can deliver a quote after a later fill: a NinjaTrader CLI's equity probe values such a quote
            // with the position as of its own time, for the drawdown (EquityProbe [EQ-TIME-ORDER]). Its value belongs to a time
            // the series has already passed - every later cut has to take the equity of the latest sample BY TIME. Until this
            // change it was taken as the last sample's value at the last sample's time and replaced it: measured on a
            // year-long test run: periods.lastEquity 102792.50 (a quote
            // before the final exit, delivered after it) instead of the balance 102789.50 after the exit fill
            // (report.equity_curve.csv, two rows at 2026-07-17T18:43:53.240Z), the last daily P&L 3.00 USD too high. A stream in
            // time order never has a late sample, so its series is unchanged.
            if (Samples > 0 && utc < _lastUtc)
            {
                Samples++;
                LateSamples++;
                return;
            }
            if (Samples == 0)
            {
                FirstUtc = utc;
                FirstEquity = equity;
                _dayBase = equity;
                _gridBase = equity;
                _dayOpenFromUtc = utc;
                _gridOpenFromUtc = utc;
                _nextCutUtc = NextDailyCutUtc(utc);
                _nextGridUtc = NextGridUtc(utc, IntradayMinutes);
            }
            else
            {
                while (utc >= _nextCutUtc)
                {
                    _daily.Add(_last - _dayBase);
                    _dayBase = _last;
                    _dayOpenFromUtc = _nextCutUtc;
                    _nextCutUtc = NextDailyCutUtc(_nextCutUtc);
                }
                while (utc >= _nextGridUtc)
                {
                    _intraday.Add(_last - _gridBase);
                    _gridBase = _last;
                    _gridOpenFromUtc = _nextGridUtc;
                    _nextGridUtc = NextGridUtc(_nextGridUtc, IntradayMinutes);
                }
            }
            Samples++;
            _last = equity;
            _lastUtc = utc;
        }

        /// <summary>
        /// [MTM-RATIOS] The number of daily periods (= DailyPnl.Count): the Monday-Friday trading days of the sampled
        /// span, the period of the Calmar (CoFu.Calmar: the Calmar's year is the Sharpe's).
        /// </summary>
        public int DailyPeriods => _daily.Count + (Samples > 0 && TradingTimeBetween(_dayOpenFromUtc, _lastUtc) ? 1 : 0);

        /// <summary>
        /// [MTM-RATIOS] The trading days of a window [fromUtc, toUtc] counted as this series counts them for samples at
        /// both ends: the daily cuts (Monday-Friday 17:00 New York) in (fromUtc, toUtc], plus one for the open period after the last
        /// cut when it holds trading time. For a WFO window or a backtest given by its dates - the Calmar period (CoFu.Calmar).
        /// </summary>
        public static int TradingDays(DateTime fromUtc, DateTime toUtc)
        {
            if (toUtc <= fromUtc)
                return 0;
            int n = 0;
            DateTime open = fromUtc;
            for (DateTime c = NextDailyCutUtc(fromUtc); c <= toUtc; c = NextDailyCutUtc(c))
            {
                n++;
                open = c;
            }
            return n + (TradingTimeBetween(open, toUtc) ? 1 : 0);
        }

        /// <summary>
        /// [MTM-RATIOS] The trading days of a window of whole days, both inclusive (a GUI or CLI start / end date): the
        /// Monday-Friday dates in [firstDay, lastDay] (a holiday counts as a day, as in the daily series). Not
        /// <see cref="TradingDays(DateTime, DateTime)"/> of [firstDay 00:00, lastDay + 1 00:00] UTC: that end lies in the next trading
        /// day's evening session (17:00 New York = 21:00 / 22:00 UTC), whose open period would count one day too many for a window
        /// ending Monday-Thursday (measured : - = 62 weekdays, the cut count 63).
        /// Python twin: external adapters (numpy.busday_count).
        /// </summary>
        public static int TradingDaysOfDays(DateTime firstDay, DateTime lastDay)
        {
            DateTime a = firstDay.Date, b = lastDay.Date;
            if (b < a)
                return 0;
            int days = (int)(b - a).TotalDays + 1;
            int n = days / 7 * 5;
            DateTime d = a.AddDays(days / 7 * 7);
            for (; d <= b; d = d.AddDays(1))
                if (d.DayOfWeek != DayOfWeek.Saturday && d.DayOfWeek != DayOfWeek.Sunday)
                    n++;
            return n;
        }

        /// <summary>The daily P&amp;L in order: the closed days and, when it holds trading time, the open day after the last cut.</summary>
        public List<double> DailyPnl()
        {
            var r = new List<double>(_daily);
            if (Samples > 0 && TradingTimeBetween(_dayOpenFromUtc, _lastUtc))
                r.Add(_last - _dayBase);
            return r;
        }

        /// <summary>[ULCER] The equity at the daily cuts: <see cref="FirstEquity"/>, then the equity at the end of every period
        /// of <see cref="DailyPnl"/> (first equity + the summed P&amp;L; the open period ends at the last sample). The level series
        /// CoFu.UlcerIndex reads; empty before the first sample.</summary>
        public List<double> DailyEquity()
        {
            var r = new List<double>();
            if (Samples == 0)
                return r;
            double e = FirstEquity;
            r.Add(e);
            foreach (double pnl in DailyPnl())
            {
                e += pnl;
                r.Add(e);
            }
            return r;
        }

        /// <summary>The intraday P&amp;L in order: the closed intervals and, when it holds trading time, the open one.</summary>
        public List<double> IntradayPnl()
        {
            var r = new List<double>(_intraday);
            if (Samples > 0 && TradingTimeBetween(_gridOpenFromUtc, _lastUtc))
                r.Add(_last - _gridBase);
            return r;
        }

        /// <summary>
        /// [EQUITY-PERIODS] One period of <see cref="DailyPnl"/> / <see cref="IntradayPnl"/> with the cut that ends it, for
        /// a caller that joins the series of several runs and computes
        /// the ratios over the joined path itself (CoFu.SharpeSortino x CoFu.AnnualizationFactor through EquityRatioStats.Compute).
        /// </summary>
        public readonly struct Period
        {
            public Period(DateTime endUtc, double pnl, bool open)
            {
                EndUtc = endUtc;
                Pnl = pnl;
                Open = open;
            }

            /// <summary>The cut that closes the period (daily: Monday-Friday 17:00 New York; intraday: the grid point). The open
            /// period after the last cut carries the cut it would close at.</summary>
            public DateTime EndUtc { get; }
            /// <summary>The equity at the period's end minus the equity at its start (the value of DailyPnl / IntradayPnl).</summary>
            public double Pnl { get; }
            /// <summary>True for the open period after the last cut: its P&amp;L runs to <see cref="LastUtc"/>, not to EndUtc.</summary>
            public bool Open { get; }
        }

        /// <summary>
        /// [EQUITY-PERIODS] <see cref="DailyPnl"/> element for element (same count, same values) with each period's end cut.
        /// A period starts at the end of the one before it, the first at <see cref="FirstUtc"/> (so the first is partial unless the
        /// first sample lies on a cut). Joining two runs: the last period of the earlier and the first of the later with the same
        /// <see cref="Period.EndUtc"/> are one period, their P&amp;L adds up. The cuts are computed again from <see cref="FirstUtc"/>
        /// (the series stores none); a sequence that does not end where the series stands throws.
        /// </summary>
        public List<Period> DailyPeriodList() => PeriodList(_daily, _dayBase, _dayOpenFromUtc, NextDailyCutUtc);

        /// <summary>[EQUITY-PERIODS] <see cref="IntradayPnl"/> element for element with each interval's end grid point
        /// (as <see cref="DailyPeriodList"/>).</summary>
        public List<Period> IntradayPeriodList() => PeriodList(_intraday, _gridBase, _gridOpenFromUtc, t => NextGridUtc(t, IntradayMinutes));

        private List<Period> PeriodList(List<double> closed, double openBase, DateTime openFromUtc, Func<DateTime, DateTime> nextCut)
        {
            var r = new List<Period>(closed.Count + 1);
            if (Samples == 0)
                return r;
            DateTime from = FirstUtc;
            foreach (double pnl in closed)
            {
                DateTime end = nextCut(from);
                r.Add(new Period(end, pnl, false));
                from = end;
            }
            if (from != openFromUtc)
                throw new InvalidOperationException("the period cuts computed from the first sample (" + FirstUtc.ToString("o", CultureInfo.InvariantCulture)
                    + ") end at " + from.ToString("o", CultureInfo.InvariantCulture) + ", the series stands at "
                    + openFromUtc.ToString("o", CultureInfo.InvariantCulture));
            if (TradingTimeBetween(openFromUtc, _lastUtc))
                r.Add(new Period(nextCut(openFromUtc), _last - openBase, true));
            return r;
        }

        // ---- New York time from the US daylight-saving rule (no time zone data) ----

        private static DateTime NthSunday(int year, int month, int n)
        {
            var d = new DateTime(year, month, 1);
            int add = ((int)DayOfWeek.Sunday - (int)d.DayOfWeek + 7) % 7;
            return d.AddDays(add + 7 * (n - 1));
        }

        private static DateTime LastSunday(int year, int month)
        {
            var d = new DateTime(year, month, DateTime.DaysInMonth(year, month));
            return d.AddDays(-(((int)d.DayOfWeek - (int)DayOfWeek.Sunday + 7) % 7));
        }

        /// <summary>The Sundays (dates) on which New York daylight saving time starts and ends in <paramref name="year"/>.</summary>
        public static void DstSundays(int year, out DateTime startSunday, out DateTime endSunday)
        {
            if (year >= 2007)
            {
                startSunday = NthSunday(year, 3, 2);
                endSunday = NthSunday(year, 11, 1);
            }
            else
            {
                startSunday = NthSunday(year, 4, 1);
                endSunday = LastSunday(year, 10);
            }
        }

        /// <summary>New York's offset to UTC in hours (-4 or -5) at the UTC instant <paramref name="utc"/> (the switch at 02:00 local).</summary>
        public static int NewYorkOffsetHours(DateTime utc)
        {
            DstSundays(utc.Year, out DateTime s, out DateTime e);
            DateTime startUtc = s.AddHours(7);   // 02:00 EST
            DateTime endUtc = e.AddHours(6);     // 02:00 EDT
            return utc >= startUtc && utc < endUtc ? -4 : -5;
        }

        /// <summary>17:00 New York of the local date <paramref name="localDate"/> as a UTC instant.</summary>
        public static DateTime NewYork1700Utc(DateTime localDate)
        {
            DstSundays(localDate.Year, out DateTime s, out DateTime e);
            bool dst = localDate.Date >= s && localDate.Date < e;
            return localDate.Date.AddHours(17 + (dst ? 4 : 5));
        }

        private static DateTime ToNewYork(DateTime utc) => utc.AddHours(NewYorkOffsetHours(utc));

        /// <summary>The first daily cut (Monday-Friday 17:00 New York) strictly after <paramref name="utc"/>.</summary>
        public static DateTime NextDailyCutUtc(DateTime utc)
        {
            DateTime d = ToNewYork(utc).Date;
            for (int k = 0; k < 10; k++, d = d.AddDays(1))
            {
                if (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday)
                    continue;
                DateTime cut = NewYork1700Utc(d);
                if (cut > utc)
                    return cut;
            }
            throw new InvalidOperationException("no daily cut found after " + utc.ToString("o", CultureInfo.InvariantCulture));
        }

        /// <summary>[DAILY-BAR-END] The first 17:00 New York strictly after <paramref name="utc"/>, on ANY day of the week:
        /// the end of the CFD brokers' daily bar that holds <paramref name="utc"/> (their daily bars open at 17:00 New York;
        /// a market that trades on the weekend has a Saturday and a Sunday bar, so no weekend is skipped as in
        /// <see cref="NextDailyCutUtc"/>). An instant is a daily bar's open when
        /// <c>NextNewYork1700Utc(utc.AddTicks(-1)) == utc</c>.</summary>
        public static DateTime NextNewYork1700Utc(DateTime utc)
        {
            DateTime d = ToNewYork(utc).Date;
            DateTime cut = NewYork1700Utc(d);
            return cut > utc ? cut : NewYork1700Utc(d.AddDays(1));
        }

        /// <summary>True when the market is in trading time right after <paramref name="utc"/>: New York local time in
        /// [Sunday 17:00, Friday 17:00).</summary>
        public static bool TradingRightAfter(DateTime utc)
        {
            DateTime l = ToNewYork(utc);
            double h = l.TimeOfDay.TotalHours;
            switch (l.DayOfWeek)
            {
                case DayOfWeek.Saturday: return false;
                case DayOfWeek.Friday: return h < 17.0;
                case DayOfWeek.Sunday: return h >= 17.0;
                default: return true;
            }
        }

        /// <summary>The next Sunday 17:00 New York at or after the New York local date of <paramref name="utc"/>, as UTC.</summary>
        private static DateTime NextSundayOpenUtc(DateTime utc)
        {
            DateTime d = ToNewYork(utc).Date;
            d = d.AddDays(((int)DayOfWeek.Sunday - (int)d.DayOfWeek + 7) % 7);
            DateTime open = NewYork1700Utc(d);
            return open > utc ? open : NewYork1700Utc(d.AddDays(7));
        }

        /// <summary>True when trading time lies in (a, b].</summary>
        public static bool TradingTimeBetween(DateTime a, DateTime b)
        {
            if (b <= a)
                return false;
            return TradingRightAfter(a) || NextSundayOpenUtc(a) < b;
        }

        /// <summary>The first grid point strictly after <paramref name="utc"/>: a multiple of <paramref name="minutes"/>
        /// since 0001-01-01 UTC (a divisor of 60 -&gt; on whole New York hours too) in (Sunday 17:00, Friday 17:00] New York.</summary>
        public static DateTime NextGridUtc(DateTime utc, int minutes)
        {
            long step = minutes * TimeSpan.TicksPerMinute;
            var t = new DateTime((utc.Ticks / step + 1) * step);
            for (int k = 0; k < 3; k++)
            {
                DateTime l = ToNewYork(t);
                double h = l.TimeOfDay.TotalHours;
                bool closed = l.DayOfWeek == DayOfWeek.Saturday || (l.DayOfWeek == DayOfWeek.Friday && h > 17.0)
                    || (l.DayOfWeek == DayOfWeek.Sunday && h <= 17.0);
                if (!closed)
                    return t;
                // first grid point after Sunday 17:00 New York (17:00 New York is a whole UTC hour, so on the grid)
                DateTime d = l.Date.AddDays(((int)DayOfWeek.Sunday - (int)l.DayOfWeek + 7) % 7);
                t = NewYork1700Utc(d).AddTicks(step);
            }
            throw new InvalidOperationException("no grid point found after " + utc.ToString("o", CultureInfo.InvariantCulture));
        }
    }
}
