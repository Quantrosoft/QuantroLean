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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    // The declaration statements (indicator, strategy, library), the plotting calls and the strategy.* functions.
    // Plots are recorded per call site (one value per bar) so a run can be compared with TradingView's chart export;
    // styling is not interpreted. Every strategy.* call goes to the broker emulator (Core/Strategy.cs).
    public static partial class P
    {
        // The deprecated v5 parameter `when` of the strategy order functions: per the v5 reference the call is placed
        // only when it is true, and if it is false nothing happens (an order placed earlier with the same id is not
        // cancelled). v6 removed it.

        // ---- declarations ----

        public static void indicator(PineContext C, string title, string shorttitle = null!, bool overlay = false, string format = "inherit",
            double precision = double.NaN, string scale = "right", double max_bars_back = 0, string timeframe = "", bool timeframe_gaps = true,
            bool explicit_plot_zorder = false, double max_lines_count = 50, double max_labels_count = 50, double max_boxes_count = 50,
            double max_polylines_count = 50, bool linktoseries = false, double calc_bars_count = 0, bool dynamic_requests = false,
            bool behind_chart = false)
        {
            // indicator(timeframe=...) runs the whole script on the bars of that timeframe (the runner does it after
            // the declaration, PineRuntime/Library/ScriptTimeframe.cs). Only the chart's context switches: the
            // script's own run there declares it again.
            if (!string.IsNullOrEmpty(timeframe) && ReferenceEquals(C.Chart, C))
            {
                var tf = PineTimeframe.Parse(timeframe);
                if (!PineFeeds.Same(tf, C.Timeframe))
                {
                    C.ScriptTimeframe = tf;
                    C.ScriptTimeframeGaps = timeframe_gaps;
                }
            }
            C.Declaration.CalcBarsCount = double.IsNaN(calc_bars_count) ? 0 : (int)calc_bars_count;
            if (C.Declaration.CalcBarsCount > 0 && C.ScriptTimeframe is not null)
                throw new PineNotSupportedException("indicator(calc_bars_count=...) with a timeframe (whether it counts bars of the chart or of the timeframe is not measured yet)");
            Declare(C, "indicator", title, overlay, max_bars_back, max_lines_count, max_labels_count, max_boxes_count, max_polylines_count);
        }

        // Pine v1-v4 name of indicator().
        public static void study(PineContext C, string title, string shorttitle = null!, bool overlay = false, string format = "inherit",
            double precision = double.NaN, string scale = "right", double max_bars_back = 0, string resolution = "", bool resolution_gaps = true,
            double max_lines_count = 50, double max_labels_count = 50, double max_boxes_count = 50) =>
            indicator(C, title, shorttitle, overlay, format, precision, scale, max_bars_back, resolution, resolution_gaps, false,
                max_lines_count, max_labels_count, max_boxes_count);

        public static void library(PineContext C, string title, bool overlay = false, bool dynamic_requests = false) =>
            Declare(C, "library", title, overlay, 0, 50, 50, 50, 50);

        // calc_bars_count limits the calculation to the last N bars (reference manual: 0, the default, means all bars). For an
        // indicator it is measured (PineRunner.Execute); for a strategy it is not (the orders and the account): refused.
        // dynamic_requests (v5; always on in v6) only widens which request.*() calls compile (series arguments, calls
        // in local scopes and loops, reference manual); the requests made here are the same either way. behind_chart
        // and force_overlay place the output on the chart and change no value.
        static void CheckCalcBarsCount(double calc_bars_count)
        {
            if (!double.IsNaN(calc_bars_count) && calc_bars_count > 0 && !PineAssumptions.Take("calc_bars_count: every bar is calculated"))
                throw new PineNotSupportedException("strategy(calc_bars_count=...) (what the strategy tester makes of the bars before is not measured yet)");
        }

        static void Declare(PineContext C, string kind, string title, bool overlay, double maxBarsBack, double lines, double labels, double boxes, double polylines)
        {
            var d = C.Declaration;
            d.Kind = kind;
            d.Title = title ?? "";
            d.Overlay = overlay;
            d.MaxBarsBack = double.IsNaN(maxBarsBack) ? 0 : (int)maxBarsBack;
            d.MaxLinesCount = double.IsNaN(lines) ? 50 : (int)lines;
            d.MaxLabelsCount = double.IsNaN(labels) ? 50 : (int)labels;
            d.MaxBoxesCount = double.IsNaN(boxes) ? 50 : (int)boxes;
            d.MaxPolylinesCount = double.IsNaN(polylines) ? 50 : (int)polylines;
        }

        // Defaults as documented for strategy(); margin_long / margin_short default to 100 in v6 and 0 in v5 (the v5
        // and v6 reference manuals). calc_on_order_fills (the script run again at every fill) is refused;
        // calc_on_every_tick changes nothing on historical bars.
        public static void strategy(PineContext C, string title, string shorttitle = null!, bool overlay = false, string format = "inherit",
            double precision = double.NaN, string scale = "right", double pyramiding = 0, bool calc_on_order_fills = false,
            bool calc_on_every_tick = false, double max_bars_back = 0, double backtest_fill_limits_assumption = 0, string default_qty_type = "fixed",
            double default_qty_value = 1, double initial_capital = 1000000, string currency = "NONE", double slippage = 0,
            string commission_type = "percent", double commission_value = 0, bool process_orders_on_close = false, string close_entries_rule = "FIFO",
            double margin_long = double.NaN, double margin_short = double.NaN, bool explicit_plot_zorder = false, double max_lines_count = 50,
            double max_labels_count = 50, double max_boxes_count = 50, double max_polylines_count = 50, double risk_free_rate = 2,
            bool use_bar_magnifier = false, bool fill_orders_on_standard_ohlc = false, double calc_bars_count = 0, bool dynamic_requests = false,
            bool behind_chart = false)
        {
            // calc_on_order_fills: the script runs again after the fills inside a bar (PineRunner.Execute,
            // StrategyEngine.ProcessPass). With the bar magnifier TradingView marks such an execution at the last fill of
            // a lower-timeframe bar (PyneCore lib/strategy _mark_to_last_fill): not implemented.
            if (calc_on_order_fills && use_bar_magnifier && PineAssumptions.Take("calc_on_order_fills with the bar magnifier runs once per bar"))
                calc_on_order_fills = false;
            if (calc_on_order_fills && use_bar_magnifier)
                throw new PineNotSupportedException("strategy(calc_on_order_fills=true) with the bar magnifier");
            CheckCalcBarsCount(calc_bars_count);
            // A number setting given as na: TradingView's handling is not measured (pineforge's probe
            // control_na_declarations carries only that engine's own expectation), so it is refused, neither read as the
            // default nor run as NaN. margin_long / margin_short take na as "not given" (their default depends on the
            // version).
            foreach (var (name, value) in new[] { ("pyramiding", pyramiding), ("backtest_fill_limits_assumption", backtest_fill_limits_assumption),
                         ("default_qty_value", default_qty_value), ("initial_capital", initial_capital), ("slippage", slippage), ("commission_value", commission_value) })
                if (double.IsNaN(value))
                    throw new PineNotSupportedException($"strategy({name}=na) (TradingView's handling of an na setting is not measured)");
            Declare(C, "strategy", title, overlay, max_bars_back, max_lines_count, max_labels_count, max_boxes_count, max_polylines_count);
            var e = new StrategyEngine();
            // The broker emulator walks the chart bars' lower-timeframe bars (PineBarMagnifier); without bars of that
            // timeframe in the run the strategy is refused. A requested context runs its strategy without it, and a read
            // of its values there is refused (PineContext.StrategyRead).
            if (use_bar_magnifier && C.IsSecurity)
                e.MagnifierInRequest = true;
            else if (use_bar_magnifier)
                e.Magnifier = OwnMagnifier(C);
            var s = e.Settings;
            s.Pyramiding = Math.Max(1, (int)pyramiding);
            s.BacktestFillLimitsAssumption = backtest_fill_limits_assumption;
            s.DefaultQtyType = default_qty_type ?? "fixed";
            s.DefaultQtyValue = default_qty_value;
            s.InitialCapital = initial_capital;
            s.Currency = string.IsNullOrEmpty(currency) ? "NONE" : currency;
            s.SlippageTicks = slippage;
            s.CommissionType = commission_type ?? "percent";
            s.CommissionValue = commission_value;
            s.ProcessOrdersOnClose = process_orders_on_close;
            s.CalcOnOrderFills = calc_on_order_fills;
            s.CloseEntriesRule = close_entries_rule ?? "FIFO";
            double defaultMargin = C.Version >= 6 ? 100 : 0;
            s.MarginLong = double.IsNaN(margin_long) ? defaultMargin : margin_long;
            s.MarginShort = double.IsNaN(margin_short) ? defaultMargin : margin_short;
            if (s.CloseEntriesRule != "FIFO" && s.CloseEntriesRule != "ANY")
                throw new PineRuntimeException($"strategy(close_entries_rule=\"{s.CloseEntriesRule}\") is not FIFO or ANY.");
            C.Strategy = e;
            e.Attach(C);
        }

        // ---- plots ----

        public static PinePlot plot(PineContext C, double series, string title = null!, PineColor color = default, double linewidth = 1,
            string style = "line", bool trackprice = false, double histbase = 0, double offset = 0, bool join = false, bool editable = true,
            double show_last = double.NaN, double display = 31, string format = null!, double precision = double.NaN, bool force_overlay = false, double transp = double.NaN,
            string linestyle = "linestyle_solid") =>
            C.Out.Plot("plot", title, series, C.Bar, offset);

        public static PinePlot plot(PineContext C, bool series, string title = null!, PineColor color = default, double linewidth = 1,
            string style = "line", bool trackprice = false, double histbase = 0, double offset = 0, bool join = false, bool editable = true,
            double show_last = double.NaN, double display = 31, string format = null!, double precision = double.NaN, bool force_overlay = false, double transp = double.NaN,
            string linestyle = "linestyle_solid") =>
            C.Out.Plot("plot", title, series ? 1 : 0, C.Bar, offset);

        // A shape or character is drawn where its series is true or a number other than 0; the recorded value is the
        // series itself, 1 or 0 for a bool, as TradingView exports it (measured, tealscript-oracle, plotshape-zero-offset).
        public static void plotshape(PineContext C, bool series, string title = null!, string style = "xcross", string location = "abovebar",
            PineColor color = default, double offset = 0, string text = "", PineColor textcolor = default, bool editable = true, string size = "auto",
            double show_last = double.NaN, double display = 31, string format = null!, double precision = double.NaN, bool force_overlay = false, double transp = double.NaN) =>
            C.Out.Plot("plotshape", title, series ? 1 : 0, C.Bar, offset);

        public static void plotshape(PineContext C, double series, string title = null!, string style = "xcross", string location = "abovebar",
            PineColor color = default, double offset = 0, string text = "", PineColor textcolor = default, bool editable = true, string size = "auto",
            double show_last = double.NaN, double display = 31, string format = null!, double precision = double.NaN, bool force_overlay = false, double transp = double.NaN) =>
            C.Out.Plot("plotshape", title, series, C.Bar, offset);

        public static void plotchar(PineContext C, bool series, string title = null!, string @char = "★", string location = "abovebar",
            PineColor color = default, double offset = 0, string text = "", PineColor textcolor = default, bool editable = true, string size = "auto",
            double show_last = double.NaN, double display = 31, string format = null!, double precision = double.NaN, bool force_overlay = false, double transp = double.NaN) =>
            C.Out.Plot("plotchar", title, series ? 1 : 0, C.Bar, offset);

        public static void plotchar(PineContext C, double series, string title = null!, string @char = "★", string location = "abovebar",
            PineColor color = default, double offset = 0, string text = "", PineColor textcolor = default, bool editable = true, string size = "auto",
            double show_last = double.NaN, double display = 31, string format = null!, double precision = double.NaN, bool force_overlay = false, double transp = double.NaN) =>
            C.Out.Plot("plotchar", title, series, C.Bar, offset);

        public static void plotarrow(PineContext C, double series, string title = null!, PineColor colorup = default, PineColor colordown = default,
            double offset = 0, double minheight = 5, double maxheight = 100, bool editable = true, double show_last = double.NaN, double display = 31,
            string format = null!, double precision = double.NaN, bool force_overlay = false, double transp = double.NaN) =>
            C.Out.Plot("plotarrow", title, series, C.Bar, offset);

        public static void plotcandle(PineContext C, double open, double high, double low, double close, string title = null!,
            PineColor color = default, PineColor wickcolor = default, bool editable = true, double show_last = double.NaN, PineColor bordercolor = default,
            double display = 31, string format = null!, double precision = double.NaN, bool force_overlay = false) =>
            Bars(C, "plotcandle", title, open, high, low, close);

        // plotcandle and plotbar are four plots, their arguments as given (high is not raised to the open); the titles
        // are TradingView's column headings of the export, the second one without its closing parenthesis (measured,
        // tealscript-oracle, coverage-plot-1).
        static void Bars(PineContext C, string kind, string title, double open, double high, double low, double close)
        {
            C.Out.Plot(kind, title + " (Open)", open, C.Bar);
            C.Out.Plot(kind, title + " (High", high, C.Bar);
            C.Out.Plot(kind, title + " (Low)", low, C.Bar);
            C.Out.Plot(kind, title + " (Close)", close, C.Bar);
        }

        public static void plotbar(PineContext C, double open, double high, double low, double close, string title = null!,
            PineColor color = default, bool editable = true, double show_last = double.NaN, double display = 31, string format = null!,
            double precision = double.NaN, bool force_overlay = false) =>
            Bars(C, "plotbar", title, open, high, low, close);

        // hline is constant; its handle only serves fill(). It is its own type because the reference has separate
        // fill overloads for two plots (plot1, plot2) and two levels (hline1, hline2).
        public static PineHline hline(PineContext C, double price, string title = null!, PineColor color = default, string linestyle = "solid",
            double linewidth = 1, bool editable = true, double display = 31) =>
            new PineHline { Title = title ?? "hline", Price = price };

        public static void fill(PineContext C, PinePlot plot1, PinePlot plot2, PineColor color = default, string title = null!, bool editable = true,
            bool fillgaps = false, double display = 31, double transp = double.NaN, double show_last = double.NaN) { }

        // bottom_color is optional (builtins.manual.txt `optional fill.bottom_color`: published scripts give only
        // top_color); omitted, it is na.
        public static void fill(PineContext C, PinePlot plot1, PinePlot plot2, double top_value, double bottom_value, PineColor top_color,
            PineColor bottom_color = default, string title = null!, double display = 31, bool fillgaps = false, bool editable = true,
            double transp = double.NaN, double show_last = double.NaN) { }

        public static void fill(PineContext C, PineHline hline1, PineHline hline2, PineColor color = default, string title = null!,
            bool editable = true, bool fillgaps = false, double display = 31, double transp = double.NaN, double show_last = double.NaN) { }

        public static void fill(PineContext C, PineHline hline1, PineHline hline2, double top_value, double bottom_value, PineColor top_color,
            PineColor bottom_color = default, string title = null!, double display = 31, bool fillgaps = false, bool editable = true,
            double transp = double.NaN, double show_last = double.NaN) { }

        public static void bgcolor(PineContext C, PineColor color, double offset = 0, bool editable = true, double show_last = double.NaN,
            string title = null!, double display = 31, bool force_overlay = false, double transp = double.NaN) { }

        public static void barcolor(PineContext C, PineColor color, double offset = 0, bool editable = true, double show_last = double.NaN,
            string title = null!, double display = 31, double transp = double.NaN) { }

        // ---- strategy orders ----

        static StrategyEngine S(PineContext C, string fn) =>
            C.Strategy ?? throw C.NoStrategy(fn);

        public static void strategy_entry(PineContext C, string id, string direction, double qty = double.NaN, double limit = double.NaN,
            double stop = double.NaN, string oca_name = null!, string oca_type = "none", string comment = null!, string alert_message = null!,
            bool disable_alert = false, bool when = true)
        {
            if (when)
                S(C, "strategy.entry").Entry(id, direction, qty, limit, stop, oca_name, oca_type, comment);
        }

        public static void strategy_order(PineContext C, string id, string direction, double qty = double.NaN, double limit = double.NaN,
            double stop = double.NaN, string oca_name = null!, string oca_type = "none", string comment = null!, string alert_message = null!,
            bool disable_alert = false, bool when = true)
        {
            if (when)
                S(C, "strategy.order").Order(id, direction, qty, limit, stop, oca_name, oca_type, comment);
        }

        public static void strategy_close(PineContext C, CallState site, string id, string comment = null!, double qty = double.NaN, double qty_percent = double.NaN,
            string alert_message = null!, bool immediately = false, bool disable_alert = false, bool when = true)
        {
            if (when)
                S(C, "strategy.close").Close(id, comment, qty, qty_percent, immediately, site: site);
        }

        public static void strategy_close_all(PineContext C, CallState site, string comment = null!, string alert_message = null!, bool immediately = false,
            bool disable_alert = false, bool when = true)
        {
            if (when)
                S(C, "strategy.close_all").Close("", comment, double.NaN, 100, immediately, closeAll: true, site: site);
        }

        public static void strategy_exit(PineContext C, string id, string from_entry = "", double qty = double.NaN, double qty_percent = double.NaN,
            double profit = double.NaN, double limit = double.NaN, double loss = double.NaN, double stop = double.NaN, double trail_price = double.NaN,
            double trail_points = double.NaN, double trail_offset = double.NaN, string oca_name = null!, string comment = null!,
            string comment_profit = null!, string comment_loss = null!, string comment_trailing = null!, string alert_message = null!,
            string alert_profit = null!, string alert_loss = null!, string alert_trailing = null!, bool disable_alert = false,
            bool when = true)
        {
            if (when)
                S(C, "strategy.exit").Exit(id, from_entry, qty, qty_percent, profit, limit, loss, stop, trail_price, trail_points, trail_offset,
                    comment, comment_profit, comment_loss, comment_trailing, oca_name);
        }

        public static void strategy_cancel(PineContext C, string id, bool when = true)
        {
            if (when)
                S(C, "strategy.cancel").Cancel(id);
        }

        public static void strategy_cancel_all(PineContext C, bool when = true)
        {
            if (when)
                S(C, "strategy.cancel_all").CancelAll();
        }

        public static void strategy_risk_allow_entry_in(PineContext C, string value) =>
            S(C, "strategy.risk.allow_entry_in").AllowEntryIn = value == "all" ? null : value;

        public static void strategy_risk_max_position_size(PineContext C, double contracts) =>
            S(C, "strategy.risk.max_position_size").MaxPositionSize = contracts;

        // strategy.risk.max_drawdown, max_intraday_loss and max_cons_loss_days: their halts are not implemented; a run
        // that can reach one is refused when it can, so a run that never can is exact (StrategyEngine.CheckRiskLimits
        // and RollDay). A value or count of zero or below, a type other than percent_of_equity and cash, and for the two
        // daily rules a session over midnight (its trading day is not measured) are refused.
        public static void strategy_risk_max_drawdown(PineContext C, double value, string type, string alert_message = null!)
        {
            var s = S(C, "strategy.risk.max_drawdown");
            RiskAmount("strategy.risk.max_drawdown", value, type);
            s.MaxDrawdownValue = value;
            s.MaxDrawdownInPercent = type == "percent_of_equity";
        }

        public static void strategy_risk_max_intraday_loss(PineContext C, double value, string type, string alert_message = null!)
        {
            var s = S(C, "strategy.risk.max_intraday_loss");
            RiskAmount("strategy.risk.max_intraday_loss", value, type);
            RiskDay(C, "strategy.risk.max_intraday_loss");
            s.MaxIntradayLossValue = value;
            s.MaxIntradayLossInPercent = type == "percent_of_equity";
        }

        public static void strategy_risk_max_cons_loss_days(PineContext C, double count, string alert_message = null!)
        {
            var s = S(C, "strategy.risk.max_cons_loss_days");
            if (double.IsNaN(count) || count < 1)
                throw new PineNotSupportedException(string.Create(System.Globalization.CultureInfo.InvariantCulture, $"strategy.risk.max_cons_loss_days({count}) (a count below one is not measured)"));
            RiskDay(C, "strategy.risk.max_cons_loss_days");
            s.MaxConsLossDays = (int)count;
        }

        static void RiskAmount(string fn, double value, string type)
        {
            if (double.IsNaN(value) || value <= 0 || type is not ("percent_of_equity" or "cash"))
                throw new PineNotSupportedException(string.Create(System.Globalization.CultureInfo.InvariantCulture, $"{fn}({value}, {type}) (not measured)"));
        }

        static void RiskDay(PineContext C, string fn)
        {
            if (!C.Timeframe.IsDwm && C.SessionMinutes.End > 1440)
                throw new PineNotSupportedException($"{fn} on a session over midnight ({C.Symbol.SessionHours}; its trading day is not measured)");
        }

        /// <summary>The magnifier a script asks for; under <see cref="PineAssumptions"/> a coarse one, or none on a chart no
        /// feed is finer than.</summary>
        private static PineBarMagnifier? OwnMagnifier(PineContext C)
        {
            if (!PineAssumptions.Active)
                return PineBarMagnifier.Build(C);
            try
            {
                var m = PineBarMagnifier.Build(C, coarse: true);
                PineAssumptions.Take($"the bar magnifier walks {m.Timeframe.Period(C.Version)} bars, and a chart bar without one along its own path");
                return m;
            }
            catch (PineNotSupportedException) when (PineAssumptions.Take("no feed for the bar magnifier: every bar along its own path"))
            {
                return null;
            }
        }

        /// <summary>strategy.risk.max_intraday_filled_orders (StrategyEngine.Filled): the day is the exchange's
        /// calendar day, so a session over midnight is refused (its day is not measured), and so are a count below one
        /// and the bar magnifier with it (not measured).</summary>
        public static void strategy_risk_max_intraday_filled_orders(PineContext C, double count, string alert_message = null!)
        {
            var s = S(C, "strategy.risk.max_intraday_filled_orders");
            if (double.IsNaN(count) || count < 1)
                throw new PineNotSupportedException(string.Create(System.Globalization.CultureInfo.InvariantCulture, $"strategy.risk.max_intraday_filled_orders({count}) (a count below one is not measured)"));
            RiskDay(C, "strategy.risk.max_intraday_filled_orders");
            if (s.Magnifier is not null)
                throw new PineNotSupportedException("strategy.risk.max_intraday_filled_orders with the bar magnifier (not measured)");
            s.MaxIntradayFilledOrders = (int)count;
        }

        // Account and symbol currency are the same unless strategy(currency=...) names another one; conversion rates
        // are not available offline, so a different currency is refused.
        public static double strategy_convert_to_account(PineContext C, double value) => SameCurrency(C, "strategy.convert_to_account") ? value : double.NaN;
        public static double strategy_convert_to_symbol(PineContext C, double value) => SameCurrency(C, "strategy.convert_to_symbol") ? value : double.NaN;

        static bool SameCurrency(PineContext C, string fn)
        {
            var e = C.StrategyRead(fn);
            if (e.AccountCurrency != C.Symbol.Currency)
                throw new PineNotSupportedException($"{fn} between {C.Symbol.Currency} and {e.AccountCurrency}");
            return true;
        }

        public static double strategy_default_entry_qty(PineContext C, double fill_price) => C.StrategyRead("strategy.default_entry_qty").DefaultQty(fill_price);

        // ---- trade accessors ----

        /// <summary>The trade limit (user manual, Concepts / Strategies, "Trade limit", read 09.12.2026): "By default,
        /// strategies preserve information for up to the latest 9000 trades. If a strategy simulates more than 9000
        /// trades, it trims the information for the oldest closed trades", and "the strategy.closedtrades.*() functions
        /// return na for all trimmed trades". Whether open trades count toward the 9000 is not measured, so a closed
        /// trade that either reading trims is refused rather than answered.</summary>
        public const int TradeLimit = 9000;

        static StrategyTrade? Trade(PineContext C, double trade_num, bool open, string fn)
        {
            var s = C.StrategyRead(fn);
            var list = open ? s.OpenTrades : s.ClosedTrades;
            int i = double.IsNaN(trade_num) ? -1 : (int)trade_num;
            if (!open && i >= 0 && i < list.Count && i < s.ClosedTrades.Count + s.OpenTrades.Count - (TradeLimit - 1))
                throw new PineNotSupportedException($"{fn}({i}) with {s.ClosedTrades.Count} closed and {s.OpenTrades.Count} open trades (TradingView trims the oldest beyond {TradeLimit}; whether open trades count is not measured)");
            return i >= 0 && i < list.Count ? list[i] : null;
        }

        public static double strategy_opentrades_entry_price(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.entry_price")?.EntryPrice ?? double.NaN;
        public static double strategy_opentrades_entry_time(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.entry_time")?.EntryTime ?? double.NaN;
        public static double strategy_opentrades_entry_bar_index(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.entry_bar_index")?.EntryBar ?? double.NaN;
        public static string strategy_opentrades_entry_id(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.entry_id")?.EntryId!;
        public static string strategy_opentrades_entry_comment(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.entry_comment")?.EntryComment!;
        public static double strategy_opentrades_size(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.size")?.Size ?? double.NaN;
        public static double strategy_opentrades_commission(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.commission")?.Commission ?? double.NaN;
        public static double strategy_opentrades_max_runup(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.max_runup")?.MaxRunup ?? double.NaN;
        public static double strategy_opentrades_max_drawdown(PineContext C, double trade_num) => Trade(C, trade_num, true, "strategy.opentrades.max_drawdown")?.MaxDrawdown ?? double.NaN;

        public static double strategy_opentrades_profit(PineContext C, double trade_num)
        {
            var t = Trade(C, trade_num, true, "strategy.opentrades.profit");
            return t is null ? double.NaN : C.Strategy!.OpenTradeProfit(t);
        }

        public static double strategy_opentrades_profit_percent(PineContext C, double trade_num)
        {
            var t = Trade(C, trade_num, true, "strategy.opentrades.profit_percent");
            return t is null ? double.NaN : strategy_opentrades_profit(C, trade_num) / C.Strategy!.EntryCost(t) * 100;
        }

        public static double strategy_opentrades_max_runup_percent(PineContext C, double trade_num)
        {
            var t = Trade(C, trade_num, true, "strategy.opentrades.max_runup_percent");
            return t is null ? double.NaN : t.MaxRunup / C.Strategy!.EntryCost(t) * 100;
        }

        public static double strategy_opentrades_max_drawdown_percent(PineContext C, double trade_num)
        {
            var t = Trade(C, trade_num, true, "strategy.opentrades.max_drawdown_percent");
            return t is null ? double.NaN : t.MaxDrawdown / C.Strategy!.EntryCost(t) * 100;
        }

        public static double strategy_closedtrades_entry_price(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.entry_price")?.EntryPrice ?? double.NaN;
        public static double strategy_closedtrades_entry_time(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.entry_time")?.EntryTime ?? double.NaN;
        public static double strategy_closedtrades_entry_bar_index(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.entry_bar_index")?.EntryBar ?? double.NaN;
        public static string strategy_closedtrades_entry_id(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.entry_id")?.EntryId!;
        public static string strategy_closedtrades_entry_comment(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.entry_comment")?.EntryComment!;
        public static double strategy_closedtrades_exit_price(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.exit_price")?.ExitPrice ?? double.NaN;
        public static double strategy_closedtrades_exit_time(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.exit_time")?.ExitTime ?? double.NaN;
        public static double strategy_closedtrades_exit_bar_index(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.exit_bar_index")?.ExitBar ?? double.NaN;
        public static string strategy_closedtrades_exit_id(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.exit_id")?.ExitId!;
        public static string strategy_closedtrades_exit_comment(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.exit_comment")?.ExitComment!;
        public static double strategy_closedtrades_size(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.size")?.Size ?? double.NaN;
        public static double strategy_closedtrades_profit(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.profit")?.Profit ?? double.NaN;
        public static double strategy_closedtrades_commission(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.commission")?.Commission ?? double.NaN;
        public static double strategy_closedtrades_max_runup(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.max_runup")?.MaxRunup ?? double.NaN;
        public static double strategy_closedtrades_max_drawdown(PineContext C, double trade_num) => Trade(C, trade_num, false, "strategy.closedtrades.max_drawdown")?.MaxDrawdown ?? double.NaN;

        public static double strategy_closedtrades_profit_percent(PineContext C, double trade_num)
        {
            var t = Trade(C, trade_num, false, "strategy.closedtrades.profit_percent");
            return t is null ? double.NaN : C.Strategy!.ProfitPercent(t);
        }

        public static double strategy_closedtrades_max_runup_percent(PineContext C, double trade_num)
        {
            var t = Trade(C, trade_num, false, "strategy.closedtrades.max_runup_percent");
            return t is null ? double.NaN : t.MaxRunup / C.Strategy!.EntryCost(t) * 100;
        }

        public static double strategy_closedtrades_max_drawdown_percent(PineContext C, double trade_num)
        {
            var t = Trade(C, trade_num, false, "strategy.closedtrades.max_drawdown_percent");
            return t is null ? double.NaN : t.MaxDrawdown / C.Strategy!.EntryCost(t) * 100;
        }
    }
}
