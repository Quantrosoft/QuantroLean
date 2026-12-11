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

namespace TdsCommons
{
    /// <summary>
    /// [MTM-RATIOS] The Sortino / Sharpe part of the watermark: the ratios are CoFu's formula (CoFu.SharpeSortino x
    /// CoFu.AnnualizationFactor).
    /// Base class library only, like CoFu.Ratios.cs: a host that cannot reference the TdsCommons assembly links
    /// EquityDrawdownWatermark.cs + this file + CoFu.Ratios.cs. A host that links EquityDrawdownWatermark.cs alone gets no
    /// ratio line (the partial method AppendRatios has no body there).
    /// </summary>
    public sealed partial class EquityDrawdownWatermark
    {
        /// <summary>Sortino / Sharpe of the daily equity P&amp;L (17:00 New York cuts), x sqrt(EquityReturnSeries.TradingDaysPerYear).</summary>
        public EquityRatioStats DailyRatios() => EquityRatioStats.Compute(Returns.DailyPnl(), EquityReturnSeries.TradingDaysPerYear, 0);

        /// <summary>Sortino / Sharpe of the intraday equity P&amp;L (Returns.IntradayMinutes grid), x Lo's factor over Returns.LoLags lags.</summary>
        public EquityRatioStats IntradayRatios() => EquityRatioStats.Compute(Returns.IntradayPnl(), Returns.IntervalsPerYear, Returns.LoLags);

        /// <summary>
        /// The log line "[EQDD] ratios ...": Sharpe, then Sortino ( "Calmar, Sharpe, Sortino", the order of every
        /// trade statistic - replaces the morning's "Sortino first"), each daily and intraday, on the equity incl. open positions;
        /// machine-readable key=value pairs after " | " ("nan" = not defined: no negative period for Sortino, no change for
        /// Sharpe, too few periods; never a number that sorts above the rest).
        /// </summary>
        public string RatiosLine()
        {
            EquityRatioStats d = DailyRatios();
            EquityRatioStats i = IntradayRatios();
            var ic = CultureInfo.InvariantCulture;
            return string.Format(ic,
                "[EQDD] ratios on the equity incl. open positions (P&L per period, rf 0): Sharpe daily {2}, intraday {3}; Sortino daily {0}, intraday {1} "
                + "(daily = Mon-Fri cuts at 17:00 New York, x sqrt({4:F2}); intraday = {5} min grid in trading time Sun 17:00-Fri 17:00 New York, "
                + "flat intervals 0, Lo 2002 factor {6} for {7} lags instead of sqrt({8:F1}) = {9:F2}; CoFu.SharpeSortino x CoFu.AnnualizationFactor){10}"
                + " | sharpe_daily={12} sortino_daily={11} days={13} negative_days={14} sharpe_intraday={16} sortino_intraday={15} intervals={17} "
                + "negative_intervals={18} interval_min={19} lo_lags={20} lo_factor={21}",
                d.SortinoText("day"), i.SortinoText("interval"), d.SharpeText("day"), i.SharpeText("interval"),
                EquityReturnSeries.TradingDaysPerYear, Returns.IntradayMinutes,
                double.IsNaN(i.AnnualFactor) ? "undefined" : i.AnnualFactor.ToString("F2", ic), Returns.LoLags,
                Returns.IntervalsPerYear, Math.Sqrt(Returns.IntervalsPerYear),
                Returns.InvalidTimeSamples > 0 ? "; " + Returns.InvalidTimeSamples.ToString(ic) + " samples without a valid data-stream time NOT used" : "",
                EquityRatioStats.Num(d.Sortino), EquityRatioStats.Num(d.Sharpe), d.Periods, d.NegativePeriods,
                EquityRatioStats.Num(i.Sortino), EquityRatioStats.Num(i.Sharpe), i.Periods, i.NegativePeriods,
                Returns.IntradayMinutes, Returns.LoLags, EquityRatioStats.Num(i.AnnualFactor));
        }

        partial void AppendRatios(ref string text, string currency)
        {
            text += "\n" + RatiosLine();
        }

        // EquityReturnSeries.TradingDaysPerYear and CoFu.TradingDaysPerYear are one year for all three ratios :
        // an integer division by the constant 0 does not compile, so the build stops when the two literals ever differ.
        private const int TradingDaysPerYearIsOne = 1 / (EquityReturnSeries.TradingDaysPerYear == CoFu.TradingDaysPerYear ? 1 : 0);
    }

    /// <summary>
    /// [MTM-RATIOS] Sortino and Sharpe of one period-P&amp;L series (EquityReturnSeries), annualized: CoFu.SharpeSortino x
    /// CoFu.AnnualizationFactor - no formula of its own . NaN where a ratio is not defined, with the reason in
    /// <see cref="SortinoText"/> / <see cref="SharpeText"/>: fewer than 2 periods, no negative period (Sortino - until
    /// +Infinity, which sorted above everything), no change at all (Sharpe), or a Lo factor whose radicand is not positive.
    /// </summary>
    public struct EquityRatioStats
    {
        public int Periods;
        public double PeriodsPerYear;
        /// <summary>Periods with a P&amp;L below 0.</summary>
        public int NegativePeriods;
        /// <summary>True when every period has the same P&amp;L (no change: Sharpe not defined).</summary>
        public bool Flat;
        /// <summary>Lags of Lo's factor (0 = sqrt(PeriodsPerYear)).</summary>
        public int LoLags;
        /// <summary>CoFu.AnnualizationFactor (NaN below 2 periods or when Lo's radicand is not positive).</summary>
        public double AnnualFactor;
        public double Sortino;
        public double Sharpe;

        public bool Measured => Periods >= 2;

        /// <summary>Statistics of <paramref name="pnl"/> (in order) with <paramref name="periodsPerYear"/> periods per year.</summary>
        public static EquityRatioStats Compute(IList<double> pnl, double periodsPerYear, int loLags)
        {
            var s = new EquityRatioStats
            {
                Periods = pnl.Count, PeriodsPerYear = periodsPerYear, LoLags = loLags,
                AnnualFactor = double.NaN, Sortino = double.NaN, Sharpe = double.NaN,
            };
            if (pnl.Count < 2)
                return s;
            s.Flat = true;
            for (int t = 0; t < pnl.Count; t++)
            {
                if (pnl[t] < 0)
                    s.NegativePeriods++;
                if (pnl[t] != pnl[0])
                    s.Flat = false;
            }
            s.AnnualFactor = CoFu.AnnualizationFactor(pnl, periodsPerYear, loLags);
            s.Sharpe = CoFu.SharpeSortino(false, pnl) * s.AnnualFactor;
            s.Sortino = CoFu.SharpeSortino(true, pnl) * s.AnnualFactor;
            return s;
        }

        /// <summary>The Sortino ratio as text, or why it is not a number ("not a number: no negative day in 812").</summary>
        public string SortinoText(string unit)
        {
            if (!Measured)
                return "not measured (" + Periods.ToString(CultureInfo.InvariantCulture) + " " + unit + "s)";
            if (NegativePeriods == 0)
                return "not a number: no negative " + unit + " in " + Periods.ToString(CultureInfo.InvariantCulture);
            return double.IsNaN(Sortino) ? "not a number (Lo factor undefined)" : Sortino.ToString("F2", CultureInfo.InvariantCulture);
        }

        /// <summary>The Sharpe ratio as text, or why it is not a number.</summary>
        public string SharpeText(string unit)
        {
            if (!Measured)
                return "not measured (" + Periods.ToString(CultureInfo.InvariantCulture) + " " + unit + "s)";
            if (Flat)
                return "not a number: no change in " + Periods.ToString(CultureInfo.InvariantCulture) + " " + unit + "s";
            return double.IsNaN(Sharpe) ? "not a number (Lo factor undefined)" : Sharpe.ToString("F2", CultureInfo.InvariantCulture);
        }

        /// <summary>A number for key=value output: round-trip, invariant; NaN as "nan".</summary>
        public static string Num(double v) => double.IsNaN(v) ? "nan" : v.ToString("R", CultureInfo.InvariantCulture);
    }
}
