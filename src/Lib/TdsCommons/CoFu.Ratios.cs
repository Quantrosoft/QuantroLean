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

namespace TdsCommons
{
    /// <summary>
    /// [MTM-RATIOS] The ratio formulas of CoFu - Sharpe / Sortino, their annualization and Calmar - in a part of the
    /// class that needs nothing but the base class library, so that a host which cannot reference the TdsCommons assembly links
    /// THIS file instead of copying the formulas (together with EquityDrawdownWatermark.cs and
    /// EquityDrawdownWatermark.Ratios.cs). These are the single ratio implementation the whole codebase uses; no host
    /// defines its own formulas.
    /// </summary>
    public partial class CoFu
    {
        /// <summary>
        /// [MTM-RATIOS] THE Sharpe / Sortino formula of the codebase - per period of a series of period P&amp;L (or returns), NOT annualized:
        /// multiply by <see cref="AnnualizationFactor"/>. Sharpe = mean / sample standard deviation (n - 1). Sortino = mean /
        /// downside deviation, downside deviation = sqrt(sum of the squared NEGATIVE values / n) (target 0) - big gains only raise
        /// the mean, not the denominator. NaN when not
        /// defined: fewer than 2 values, no change (Sharpe), no negative value (Sortino; until +/-Infinity, which sorted
        /// above everything). Used for the equity of a run (EquityRatioStats: daily and intraday period P&amp;L of
        /// EquityReturnSeries).
        /// </summary>
        public static double SharpeSortino(bool isSortino, IList<double> vals)
        {
            int n = vals.Count;
            if (n < 2)
                return double.NaN;
            double sum = 0;
            for (int t = 0; t < n; t++)
                sum += vals[t];
            double mean = sum / n;
            if (!isSortino)
            {
                double ss = 0;
                for (int t = 0; t < n; t++)
                {
                    double dv = vals[t] - mean;
                    ss += dv * dv;
                }
                double sd = Math.Sqrt(ss / (n - 1));
                return sd > 0 ? mean / sd : double.NaN;
            }
            double down = 0;
            for (int t = 0; t < n; t++)
                if (vals[t] < 0)
                    down += vals[t] * vals[t];
            double dd = Math.Sqrt(down / n);
            return dd > 0 ? mean / dd : double.NaN;
        }

        /// <summary>
        /// [MTM-RATIOS] THE annualization of <see cref="SharpeSortino"/>: sqrt(<paramref name="periodsPerYear"/>) for
        /// <paramref name="loLags"/> &lt;= 0 (uncorrelated periods; the daily equity series), else Lo's (2002, "The Statistics of
        /// Sharpe Ratios", FAJ 58(4)) eta(q) = q / sqrt(q + 2 sum_{k=1..loLags} (q - k) rho_k), q = periods per year, rho_k = the
        /// autocorrelation of the series at lag k (sum over the available pairs of the deviations from the mean / their sum of
        /// squares) - the intraday equity series, summed over one trading day of lags (the full q - 1 lags of Lo's formula are not
        /// estimable on hourly data). A series without any change gets sqrt(q); NaN when Lo's radicand is not positive.
        /// Python twin: external adapters
        /// </summary>
        public static double AnnualizationFactor(IList<double> vals, double periodsPerYear, int loLags)
        {
            double q = periodsPerYear;
            int n = vals.Count;
            if (loLags <= 0 || n < 2)
                return Math.Sqrt(q);
            double sum = 0;
            for (int t = 0; t < n; t++)
                sum += vals[t];
            double mean = sum / n;
            double ss = 0;
            for (int t = 0; t < n; t++)
            {
                double dv = vals[t] - mean;
                ss += dv * dv;
            }
            if (ss <= 0)
                return Math.Sqrt(q);
            double acc = 0;
            int maxLag = Math.Min(loLags, n - 1);
            for (int k = 1; k <= maxLag; k++)
            {
                double c = 0;
                for (int t = k; t < n; t++)
                    c += (vals[t] - mean) * (vals[t - k] - mean);
                acc += (q - k) * (c / ss);
            }
            double radicand = q + 2.0 * acc;
            return radicand > 0 ? q / Math.Sqrt(radicand) : double.NaN;
        }

        /// <summary>
        /// [MTM-RATIOS] Trading days per year: Monday to Friday of the calendar year, 365.25 x 5 / 7 = 260.89 - the one year
        /// of all three ratios (by convention, the Calmar's year is the Sharpe's).
        /// EquityReturnSeries.TradingDaysPerYear (EquityDrawdownWatermark.cs, which hosts link without this file) carries the same
        /// literal; EquityDrawdownWatermark.Ratios.cs refuses to compile when the two differ.
        /// </summary>
        public const double TradingDaysPerYear = 365.25 * 5.0 / 7.0;

        /// <summary>
        /// [MTM-RATIOS] THE Calmar ratio of the codebase (fitness and every WFO score use it too): the annualized net
        /// profit net / (tradingDays / <see cref="TradingDaysPerYear"/>) over the EQUITY drawdown on the start balance
        /// (EquityDrawdownWatermark.DrawdownOnStart - never the balance drawdown, [CALMAR-EQUITY-DD 2026-09-23]). tradingDays = the
        /// Monday-Friday trading days of the TEST PERIOD - the daily periods of EquityReturnSeries (17:00 New York cuts; a holiday
        /// counts as a day), EquityDrawdownWatermark.TradingDays for a run, EquityReturnSeries.TradingDays(from, to) for a window
        /// (linear, no root - the root belongs to the volatility). NaN when the drawdown was not measured (NaN),
        /// 0 when the drawdown is 0 or below or there is no trading day.
        /// tradingDays is an int: a count of days, and a caller that still passes calendar days (a double) does not compile.
        /// </summary>
        public static double Calmar(double netProfit, int tradingDays, double maxEquityDrawdown)
        {
            if (double.IsNaN(maxEquityDrawdown))
                return double.NaN;
            if (tradingDays <= 0 || !(maxEquityDrawdown > 0))
                return 0;
            return netProfit / (tradingDays / TradingDaysPerYear) / maxEquityDrawdown;
        }

        /// <summary>
        /// [ULCER] Ulcer index (Martin and McCann 1989, "The Investor's Guide to Fidelity Funds"; Martin 1987) of an
        /// equity path, in PERCENT: sqrt(mean of D_i^2) over all points i, D_i = 100 x (E_i - H_i) / H_i the percentage drawdown of
        /// point i from the running high H_i = max(E_0 .. E_i) (D_0 = 0, the start counts). The depth AND the length of the
        /// drawdowns enter; a path that only rises has 0. For a run: the equity incl. open positions at the daily cuts
        /// (EquityReturnSeries.DailyEquity, the same days as Sharpe / Sortino). NaN for fewer than 2 points, a NaN / infinite point, or a running high
        /// at or below 0 (a percentage of it is not defined).
        /// </summary>
        public static double UlcerIndex(IList<double> equity)
        {
            int n = equity.Count;
            if (n < 2)
                return double.NaN;
            double high = double.NegativeInfinity, ss = 0;
            for (int i = 0; i < n; i++)
            {
                double e = equity[i];
                if (double.IsNaN(e) || double.IsInfinity(e))
                    return double.NaN;
                if (e > high)
                    high = e;
                if (!(high > 0))
                    return double.NaN;
                double d = 100.0 * (e - high) / high;
                ss += d * d;
            }
            return Math.Sqrt(ss / n);
        }
    }
}
