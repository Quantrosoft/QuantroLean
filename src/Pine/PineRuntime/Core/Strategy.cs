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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>strategy() settings.</summary>
    public sealed class StrategySettings
    {
        public double InitialCapital = 1_000_000;
        public string Currency = "NONE";
        public string DefaultQtyType = "fixed";
        public double DefaultQtyValue = 1;
        public int Pyramiding = 1;
        public string CommissionType = "percent";
        public double CommissionValue;
        public double SlippageTicks;
        public bool ProcessOrdersOnClose;
        public string CloseEntriesRule = "FIFO";
        public double MarginLong = 100;
        public double MarginShort = 100;
        public double BacktestFillLimitsAssumption;
        /// <summary>strategy(calc_on_order_fills=true): the script runs again after the fills inside a bar
        /// (<see cref="StrategyEngine.ProcessPass"/>).</summary>
        public bool CalcOnOrderFills;
        /// <summary>[CLOSED-TRAIL] A trailing stop with an offset follows the price at the end of each bar the walk
        /// passes (a chart bar, a lower-timeframe bar under the magnifier), never inside one: on an assumed path it
        /// trails the bar's best price to the tick and fills there, a price no order can count on when the offset is
        /// smaller than the bar. Off unless a run asks for it (PineMatrix <c>--trail-closed</c>).</summary>
        public bool TrailOnClosedBars;
    }

    public sealed class StrategyTrade
    {
        public string EntryId = "";
        public string? EntryComment;
        public int EntryBar;
        public double EntryTime;
        public double EntryPrice;
        /// <summary>Signed: positive long, negative short.</summary>
        public double Size;
        public double EntryCommission;
        public string? ExitId;
        public string? ExitComment;
        public int ExitBar = -1;
        public double ExitTime = double.NaN;
        public double ExitPrice = double.NaN;
        public double ExitCommission;
        public double Profit;
        public double MaxRunup;
        public double MaxDrawdown;
        public double Commission => EntryCommission + ExitCommission;
        /// <summary>The position of the entry id this trade belongs to: the number given to the first fill of the id
        /// while none of its trades was open (pyramided fills of an open id share it).</summary>
        internal int Position;
    }

    internal enum OrderKind { Entry, Order, Close, CloseAll }

    internal sealed class PendingOrder
    {
        public OrderKind Kind;
        public string Id = "";
        public int Direction;
        public double Qty = double.NaN;
        public double QtyPercent = double.NaN;
        public double Limit = double.NaN;
        public double Stop = double.NaN;
        public string? OcaName;
        public string? OcaType;
        public string? Comment;
        public int Seq;
        public bool StopTriggered;
        /// <summary>A default-sized (cash or percent of equity) stop or limit order: the money budget frozen when it was
        /// placed and the price it would have executed at then; its quantity is resolved when it fills.</summary>
        public double BudgetMoney = double.NaN, BudgetPrice = double.NaN;
        /// <summary>What oca.reduce fills took off a default-sized order before its quantity is known at its fill.</summary>
        public double OcaReduced;
        /// <summary>The bar the script placed the order on.</summary>
        public int Bar;
        /// <summary>A stop or limit entry against the position: the opposite position it reverses, frozen when it was
        /// placed; the fill adds it to the order's quantity whatever the position is then.</summary>
        public double FlipExtra;
        /// <summary>An entry placed again under its id on the bar it was placed: the order is modified with the raw
        /// quantity and reverses nothing.</summary>
        public bool SkipFlip;
        /// <summary>A default-sized market order that TradingView's big-money sizing judgment rejected when it was
        /// placed.</summary>
        public bool GateRejected;
    }

    internal sealed class ExitOrder
    {
        public string Id = "";
        public string? FromEntry;
        public double Qty = double.NaN;
        public double QtyPercent = double.NaN;
        public double ProfitTicks = double.NaN, LimitPrice = double.NaN, LossTicks = double.NaN, StopPrice = double.NaN;
        public double TrailPrice = double.NaN, TrailPoints = double.NaN, TrailOffset = double.NaN;
        public string? Comment, CommentProfit, CommentLoss, CommentTrailing;
        public int Seq;
        /// <summary>Trailing state per entry id: activated, best price.</summary>
        public readonly Dictionary<string, (bool Active, double Best)> Trail = new Dictionary<string, (bool, double)>();
        /// <summary>[CLOSED-TRAIL] What the bar on the way has reached, taken over at its end.</summary>
        public readonly Dictionary<string, (int Dir, double Activation, double Best)> TrailNext = new Dictionary<string, (int, double, double)>();
        /// <summary>The positions (<see cref="StrategyTrade.Position"/>) this exit already closed: an exit fires once
        /// per position.</summary>
        public readonly HashSet<int> Done = new HashSet<int>();
        /// <summary>The positions a strategy.exit call with this id was issued for while they were open: the first call
        /// for a position is a new order for it, also when its parameters equal the last call's.</summary>
        public readonly HashSet<int> Issued = new HashSet<int>();
        /// <summary>The slice of each position this exit holds and the position's filled quantity it was taken
        /// against.</summary>
        public readonly Dictionary<int, (double Qty, double Basis)> Reserved = new Dictionary<int, (double, double)>();
        /// <summary>The sequence number of the script's last strategy.exit call with this id.</summary>
        public int LastCall;
        /// <summary>The bar of the script's last strategy.exit call with this id.</summary>
        public int LastCallBar = -1;
    }

    /// <summary>
    /// TradingView's broker emulator for a backtest on bars. The script runs at the close of each bar; market orders
    /// it places fill at the next bar's open (with process_orders_on_close at the same bar's close); stop and limit
    /// orders and strategy.exit() brackets fill on the following bars along the assumed intrabar path: open, then the
    /// nearer of high and low, then the other, then close. Limit fills at the limit price or at a better open, stops
    /// at the stop price or at a worse open (a gap).
    /// </summary>
    public sealed class StrategyEngine
    {
        public StrategySettings Settings { get; } = new StrategySettings();
        public readonly List<StrategyTrade> OpenTrades = new List<StrategyTrade>();
        public readonly List<StrategyTrade> ClosedTrades = new List<StrategyTrade>();
        private readonly List<PendingOrder> _orders = new List<PendingOrder>();
        /// <summary>The closes with immediately=true placed on the bar, filled after the script.</summary>
        private readonly List<PendingOrder> _immediateCloses = new List<PendingOrder>();
        private readonly Dictionary<string, ExitOrder> _exits = new Dictionary<string, ExitOrder>(StringComparer.Ordinal);
        private PineContext _c = null!;
        private int _seq;
        /// <summary>Per entry id the sequence number at which its last position was closed completely.</summary>
        /// <summary>The quantity filled into each open position (its entries' fills, pyramid adds included).</summary>
        private readonly Dictionary<int, double> _positionFilled = new Dictionary<int, double>();
        /// <summary>True while the market orders fill at the open or, with process_orders_on_close, at the close: the
        /// batch in which TradingView margins each strategy.entry at its fill.</summary>
        private bool _marginBatch;
        /// <summary>A strategy.close or close_all filled earlier in the running batch.</summary>
        private bool _batchCloseFilled;
        /// <summary>The position and the equity before the bar's first fill.</summary>
        private double _barStartSize, _barStartEquity;
        /// <summary>The fills booked so far and the price of the last one (a margin checkpoint's leg fill mark).</summary>
        private int _fillCount;
        private double _lastFillPrice = double.NaN;
        /// <summary>The point of the bar's assumed path the emulator fills at (0 the open, 1 the extreme nearer to it, 2
        /// the other one, 3 the close) and the one of the last fill (calc_on_order_fills).</summary>
        private int _walkNode, _pathNode;
        /// <summary>The price an execution that calc_on_order_fills repeats inside the bar is marked at; NaN otherwise.</summary>
        private double _passMark = double.NaN;
        /// <summary>A margin call deferred from the bar's first extreme to its close: the side it judges (true: short).</summary>
        private bool? _deferredMarginCall;
        /// <summary>The second margin-call stage a liquidation armed: its bar, deficit, checkpoint price, side and the
        /// liquidated position's trades (size, entry price) in FIFO order.</summary>
        private (int Bar, double Deficit, double Price, bool Short, (double Qty, double Entry)[] Legs)? _marginStage2;
        private bool _barCloseMarginChecked;
        private readonly Dictionary<string, int> _closedAt = new Dictionary<string, int>(StringComparer.Ordinal);
        public string? AllowEntryIn;
        public double MaxPositionSize = double.NaN;
        /// <summary>strategy.risk.max_intraday_filled_orders, 0 without it.</summary>
        public int MaxIntradayFilledOrders;
        /// <summary>The filled orders of the trading day <see cref="_fillDay"/> (a reversal is one order).</summary>
        private int _dayFills;
        private long _fillDay = long.MinValue;
        /// <summary>Counts the trade legs opened and closed, to tell whether an order filled.</summary>
        private long _legs;
        /// <summary>strategy.risk.max_drawdown: the limit (NaN without it), in percent of the peak or in money.</summary>
        public double MaxDrawdownValue = double.NaN;
        public bool MaxDrawdownInPercent;
        /// <summary>The highest realized equity (initial capital plus net profit) seen so far.</summary>
        private double _ddPeak = double.NegativeInfinity;
        /// <summary>strategy.risk.max_intraday_loss: the limit (NaN without it), in percent of the day's anchor or in
        /// money; strategy.risk.max_cons_loss_days: the limit, 0 without it.</summary>
        public double MaxIntradayLossValue = double.NaN;
        public bool MaxIntradayLossInPercent;
        public int MaxConsLossDays;
        /// <summary>The equity at the last bar's close, the day's anchor, the previous day's equity and the run of
        /// loss days (see RollDay).</summary>
        private double _lastCloseEquity, _dayAnchor, _lastDayEquity;
        private int _consLossDays;
        /// <summary>True when the day's filled orders reached strategy.risk.max_intraday_filled_orders.</summary>
        private bool DayCapReached => MaxIntradayFilledOrders > 0 && _dayFills >= MaxIntradayFilledOrders;

        /// <summary>
        /// strategy.netprofit: derived from the closed trades' gross totals with the entry commissions of the open trades
        /// already taken (PyneCore lib/strategy netprofit, measured bit-exact on 23144 plotted bars of BINANCE:SHIBUSDT;
        /// TradingView's run of Turn of the Month on BATS:SPY 1D logs 21314.83528 with a trade open, its closed trades'
        /// 21319.530165 less that trade's entry commission 4.694885). The open profit is the gross mark, so the equity is
        /// the initial capital + netprofit + openprofit.
        /// </summary>
        public double NetProfit => GrossProfit - (GrossLoss + OpenCommission);
        /// <summary>The closed trades' gains.</summary>
        public double GrossProfit;
        /// <summary>The closed trades' losses (positive); strategy.grossloss adds the open commission (PublishedGrossLoss).</summary>
        public double GrossLoss;
        /// <summary>The entry commissions of the open trades, as TradingView carries them: a running sum, each entry
        /// fee added at its fill and each closed share taken off at its close (PyneCore lib/strategy open_commission); the
        /// rounding left by a share stays in it.</summary>
        public double OpenCommission { get; private set; }
        /// <summary>strategy.grossloss: the closed losses with the open trades' entry commissions (PyneCore lib/strategy
        /// grossloss, measured: an open 1 BTC long at 0.05 % commission reports its fee as a loss).</summary>
        public double PublishedGrossLoss => GrossLoss + OpenCommission;
        public int WinTrades, LossTrades, EvenTrades;
        public double MaxDrawdown, MaxRunup, MaxDrawdownPercent, MaxRunupPercent;
        public double MaxContractsHeldAll, MaxContractsHeldLong, MaxContractsHeldShort;
        // The endpoints of strategy.max_drawdown and max_runup (UpdateExtremes): the highest realized equity, and the
        // lowest equity at an entry fill (the run-up anchor).
        private double _maxRealizedEquity = double.NegativeInfinity, _minEntryEquity = double.PositiveInfinity;
        public string AccountCurrency => Settings.Currency == "NONE" ? _c.Symbol.Currency : Settings.Currency;

        /// <summary>
        /// Called with the bar, the point, the price and the equity (the initial capital, the closed trades' profit and
        /// the open trades valued at that price) at every point of the intrabar path the emulator assumes: 0 the open
        /// after the fills there, 1 and 2 the two extremes and 3 the close after the fills on the way to them, and 4
        /// the close again after the fills the script made at the close. Between two points the price moves one way and
        /// the position changes only at fills at the market price, so the lowest and highest equity of the path lie on
        /// these points: a host measures the equity drawdown on them, not on the bar's close only.
        /// </summary>
        public Action<int, int, double, double>? EquityPath;

        private void SamplePath(int point, double price)
        {
            if (EquityPath is { } sample)
                sample(_c.Bar, point, price, Settings.InitialCapital + NetProfit + OpenTrades.Sum(t => TradeProfit(t, price)));
        }

        public void Attach(PineContext c)
        {
            _c = c;
        }

        public double InitialCapital => Settings.InitialCapital;
        public double PositionSize => OpenTrades.Sum(t => t.Size);
        /// <summary>strategy.position_avg_price: the open trades' cost summed oldest first over the position's size
        /// (PyneCore lib/strategy _update_avg_price, measured on BINANCE:BTCUSDT 30m: position_avg_price on 19581 of 19581
        /// bars in a position; the summed leg sizes as the divisor match 17739).</summary>
        public double PositionAvgPrice
        {
            get
            {
                double size = Math.Abs(PositionSize);
                if (size == 0)
                    return double.NaN;
                double cost = 0;
                foreach (var t in OpenTrades)
                    cost += t.EntryPrice * Math.Abs(t.Size);
                return cost / size;
            }
        }
        public string? PositionEntryName => OpenTrades.Count == 0 ? null : OpenTrades[0].EntryId;
        /// <summary>strategy.openprofit: the position marked at the close on the tick grid against its average price
        /// (PyneCore lib/strategy openprofit), the entry fees being in NetProfit.</summary>
        public double OpenProfit => OpenTrades.Count == 0 ? 0 : PositionSize * (TickSnap(_close) - PositionAvgPrice) * _c.Symbol.PointValue;
        public double Equity => Settings.InitialCapital + NetProfit + OpenProfit;
        public double CapitalHeld => OpenTrades.Sum(t => Math.Abs(t.Size) * _close * _c.Symbol.PointValue * (t.Size > 0 ? Settings.MarginLong : Settings.MarginShort) / 100);

        // The bar's prices as the broker emulator reads them: on the tick grid (BarPrice), set by ProcessBar before the
        // script runs on the bar. The script's own open, high, low and close stay as the chart has them.
        private double _open, _high, _low, _close;

        /// <summary>
        /// A bar price on the tick grid as TradingView's broker emulator reads it: int(price / mintick + 0.5) * minmove
        /// / pricescale (PyneCore lib/strategy process_orders, "to get the same results as in TradingView"; sub-bars of
        /// the bar magnifier the same way). Measured on a chart whose prices lie off the grid, the dividend-adjusted
        /// BATS:SPY 1D: all 405 trades of TradingView's run of a strategy filled at the close reproduce to 1e-4 on the
        /// rounded closes and none on the chart's own (the chart's bars and the strategy's trade list as exported from
        /// TradingView; the comparison is described in src/Pine/README.md, runtime library).
        /// </summary>
        private double BarPrice(double price)
        {
            double tick = _c.Symbol.MinTick;
            return double.IsNaN(price) || !(tick > 0) ? price : Math.Truncate(price / tick + 0.5) * _c.syminfo_minmove / _c.syminfo_pricescale;
        }

        /// <summary>A booked price on the tick grid: floor(price / mintick + 0.5) * mintick (PyneCore lib/strategy
        /// _tick_snap, measured on BINANCE:BTCUSDT: every fill's entry and exit price and every open profit).</summary>
        private double TickSnap(double price) => TickSnap(price, _c.Symbol.MinTick);

        /// <summary><see cref="TickSnap(double)"/> for a symbol with minimum tick <paramref name="minTick"/>: the price
        /// the emulator books a fill at and marks an open position at (the Lean host values Lean's holdings with it).</summary>
        public static double TickSnap(double price, double minTick) =>
            double.IsNaN(price) || !(minTick > 0) ? price : Math.Floor(price / minTick + 0.5) * minTick;

        public double AvgTradePercent(Func<StrategyTrade, bool> filter)
        {
            var list = ClosedTrades.Where(filter).ToList();
            return list.Count == 0 ? double.NaN : list.Average(t => ProfitPercent(t));
        }

        /// <summary>A trade's total entry cost, the base of its percentages: the position value plus the fee paid to open
        /// it (PyneCore lib/strategy, measured bit-exact on BINANCE:BTCUSDT against closedtrades.profit_percent in all
        /// three commission modes, and against opentrades.profit_percent on CAPITALCOM:EURUSD 240).</summary>
        public double EntryCost(StrategyTrade t) => Math.Abs(t.Size) * t.EntryPrice * _c.Symbol.PointValue + t.EntryCommission;

        public double ProfitPercent(StrategyTrade t) => t.Profit / EntryCost(t) * 100;

        /// <summary>strategy.opentrades.profit: the trade marked at the bar's close with its entry fee and the fee of an
        /// exit at that close taken (PyneCore lib/strategy _finalize_bar_pnl, checked against TradingView's chart of
        /// CAPITALCOM:EURUSD 240 in all commission modes, tests t60_stats_risk/test_130); a flat fee per order stays whole.</summary>
        public double OpenTradeProfit(StrategyTrade t)
        {
            double pv = _c.Symbol.PointValue, value = Settings.CommissionValue;
            double exit = Settings.CommissionType switch
            {
                "cash_per_order" => value,
                "cash_per_contract" => Math.Abs(t.Size) * value,
                _ => Math.Abs(t.Size) * (_close * pv * value * 0.01),
            };
            return t.Size * (_close - t.EntryPrice) * pv - t.EntryCommission - exit;
        }

        /// <summary>An open trade's gross mark at a price: its entry fee is in NetProfit (OpenCommission).</summary>
        private double TradeProfit(StrategyTrade t, double price) =>
            (price - t.EntryPrice) * t.Size * _c.Symbol.PointValue;

        // --- order placement (the script's calls) -----------------------------------------------------------------

        public void Entry(string id, string direction, double qty, double limit, double stop, string? ocaName, string? ocaType, string? comment)
        {
            // strategy.risk.max_intraday_filled_orders: no new order for the rest of the day (reference manual; TradingView's
            // list of the pineforge probe cap-max-intraday-filled-orders-isolate-01 fills no entry at the next day's
            // open that the script placed on the capped day's last bar).
            if (DayCapReached)
                return;
            int dir = direction == "long" ? 1 : -1;
            if (AllowEntryIn is "long" && dir < 0 || AllowEntryIn is "short" && dir > 0)
            {
                // With strategy.risk.allow_entry_in an entry in the other direction only closes the position.
                if (PositionSize * dir < 0)
                    Close("", comment, double.NaN, 100, false, closeAll: true);
                return;
            }
            var o = Placed(new PendingOrder { Kind = OrderKind.Entry, Id = id, Direction = dir, Qty = qty, Limit = limit, Stop = stop, OcaName = ocaName, OcaType = ocaType, Comment = comment, Bar = _c.Bar });
            // TradingView books a new entry against the position as the market orders already placed on this bar leave
            // it (PyneSys measured, PyneCore lib/strategy entry(), _size_flippable_by_entry, _pyramid_count_for_entry):
            // an entry in the direction of that position passes the pyramiding gate now or is dropped (with the pending
            // order of its id); a stop or limit entry against it freezes the reversal now and fills it whole later,
            // also when the position was closed or reduced in between (measured: an order created against a 0.04 long
            // opened 0.03 short after a 50 % close and after the position was flattened). The same id placed again on
            // the bar its pending order was placed on modifies that order with the raw quantity, without a reversal
            // (measured: with 10 long open, strategy.entry(short, 4) issued twice on one bar sells 4 and leaves 6 long).
            var existing = _orders.FirstOrDefault(x => x.Kind == OrderKind.Entry && x.Id == id);
            o.SkipFlip = existing is not null && existing.Bar == _c.Bar;
            if (o.GateRejected || !EntryFitsAtPlacement(o))
            {
                // A refusal to open: the call changes nothing, except that a market entry against the open position
                // still closes it at the next open and opens nothing (PyneSys measured, PyneCore lib/strategy
                // _suppress_opening_leg: 498 of 498 cycles on BINANCE:BTCUSDT 30m below the big-money gate, the Hybrid
                // reversal of 2026-05-14 15:00 above it). PyneCore keeps the closing leg of a stop or limit entry the gate
                // rejects as well; that is not measured.
                bool priced = !double.IsNaN(o.Limit) || !double.IsNaN(o.Stop);
                if (priced && PositionSize * dir < 0 && Equity >= GateMoneyLow)
                    throw new PineNotSupportedException("a stop or limit entry against the position that TradingView's big-money margin gate refuses to open (whether its closing part fills is not measured)");
                if (!priced && PositionSize * dir < 0)
                {
                    o.Qty = 0;
                    o.SkipFlip = false;
                    Replace(o);
                }
                return;
            }
            if (!o.SkipFlip)
            {
                double flippable = FlippableSize();
                if (Math.Sign(flippable) == dir)
                {
                    if (PyramidCountForEntry() >= Settings.Pyramiding)
                    {
                        if (existing is not null)
                            _orders.Remove(existing);
                        return;
                    }
                }
                // The reversal is frozen against that position also while the strategy is still flat and only a market
                // entry placed before it on this bar opens one (TradingView's list of the pineforge probe
                // pyramid-deferred-flip-close-all-01: a short stop placed after a long market entry on a flat bar
                // reverses the long to 1 short when it fills on a later bar).
                else if (!double.IsNaN(o.Limit) || !double.IsNaN(o.Stop))
                    o.FlipExtra = Math.Abs(flippable);
            }
            Replace(o);
        }

        /// <summary>
        /// TradingView's margin check of a strategy.entry when the script places it (PyneSys measured, PyneCore
        /// lib/strategy entry()): the order's own quantity (a default-sized stop or limit entry at its placement
        /// estimate) at the bar's close, a market entry's close pushed the adverse way by the slippage, against the
        /// equity at the close. The entry is refused when the margin exceeds the equity, also when the fill price would
        /// fit (measured: a resting buy limit at 100 % of the equity never opens). It reproduces TradingView's list of the
        /// pineforge probe anomaly-equity-mirror-strategy-equity-01, which skips the Monday entries whose quantity rounded
        /// up past the equity at the signal close, also those whose fill open was low enough. Above the start of
        /// TradingView's big-money gate (<see cref="GateMoneyLow"/>) the check is the gate on the raw equity in ticks
        /// (PyneCore _gate_entry_lots, <see cref="GateEntryLots"/>), which passes only the entry's whole size; where that
        /// start is not measured an entry the two checks judge differently is refused.
        /// </summary>
        private bool EntryFitsAtPlacement(PendingOrder o)
        {
            double percent = o.Direction > 0 ? Settings.MarginLong : Settings.MarginShort;
            double size = !double.IsNaN(o.BudgetMoney) ? MoneyQty(o.BudgetMoney, UnitCost(o.BudgetPrice)) : o.Qty;
            if (!(percent > 0) || !(size > 0))
                return true;
            double tick = _c.Symbol.MinTick;
            bool market = double.IsNaN(o.Limit) && double.IsNaN(o.Stop);
            double price = market ? PlacementClose + o.Direction * Settings.SlippageTicks * tick : PlacementClose;
            double unitMargin = price * _c.Symbol.PointValue * percent / 100, equity = Equity;
            if (equity >= GateMoneyLow && tick > 0)
            {
                double factor = LotFactor();
                if (double.IsNaN(factor))
                    throw new PineNotSupportedException("an entry from 9e6 of equity on a symbol without its lot size (TradingView's big-money margin gate counts lots)");
                double lots = Math.Round(size * factor);
                if (lots <= 0)
                    return true;
                if (TickIsCent(tick))
                {
                    bool gate = GateEntryLots(equity / tick, lots, factor, unitMargin, tick, price) == lots;
                    if (equity >= GateMoneyHigh)
                        return gate;
                    if (gate != !(size * unitMargin > equity))
                        throw new PineNotSupportedException(string.Create(CultureInfo.InvariantCulture,
                            $"an entry at 9e6 to 1.01e7 of equity that TradingView's big-money margin gate judges otherwise than the check below it (where the gate starts in that range is not measured): equity {equity:R}, margin {size * unitMargin:R}"));
                    return gate;
                }
                RefuseNearLotBoundary(equity, lots - 1, factor, unitMargin, "an entry's margin check");
            }
            return !(size * unitMargin > equity);
        }

        /// <summary>The position as the market orders already placed on this bar leave it, in the order they were
        /// placed: a close shrinks it (an over-close lands flat), a market entry adds to it or reverses it to its own
        /// quantity, a market strategy.order nets into it (PyneCore lib/strategy _size_flippable_by_entry).</summary>
        private double FlippableSize()
        {
            double size = PositionSize;
            foreach (var o in _orders.Where(x => double.IsNaN(x.Limit) && double.IsNaN(x.Stop)).OrderBy(x => x.Seq))
            {
                switch (o.Kind)
                {
                    case OrderKind.CloseAll:
                        if (size * o.Direction < 0)
                            size = Math.Sign(size) * Math.Max(0, Math.Abs(size) - o.Qty);
                        break;
                    case OrderKind.Close:
                    {
                        double open = OpenTrades.Where(t => t.EntryId == o.Id).Sum(t => t.Size);
                        double qty = CloseQty(o, Math.Abs(open));
                        double signed = -Math.Sign(open) * qty;
                        if (size * signed < 0)
                        {
                            double remaining = size + signed;
                            size = remaining * size > 0 ? remaining : 0;
                        }
                        break;
                    }
                    case OrderKind.Entry when !double.IsNaN(o.Qty):
                        size = size * o.Direction >= 0 ? size + o.Direction * o.Qty : o.Direction * o.Qty;
                        break;
                    case OrderKind.Order when !double.IsNaN(o.Qty):
                        size += o.Direction * o.Qty;
                        break;
                }
            }
            return size;
        }

        /// <summary>The open entries the pyramiding gate counts when a new entry is placed: every open entry fill less
        /// those the market closes already placed on this bar close whole, oldest first (PyneCore lib/strategy
        /// _pyramid_count_for_entry).</summary>
        private int PyramidCountForEntry()
        {
            var remaining = OpenTrades.ToDictionary(t => t, t => Math.Abs(t.Size));
            foreach (var o in _orders.Where(x => x.Kind is OrderKind.Close or OrderKind.CloseAll && double.IsNaN(x.Limit) && double.IsNaN(x.Stop)).OrderBy(x => x.Seq))
            {
                var trades = OpenTrades.Where(t => o.Kind == OrderKind.CloseAll || t.EntryId == o.Id).ToList();
                double qty = o.Kind == OrderKind.CloseAll ? o.Qty : CloseQty(o, Math.Abs(trades.Sum(t => t.Size)));
                foreach (var t in trades)
                {
                    if (qty <= 1e-12)
                        break;
                    double part = Math.Min(remaining[t], qty);
                    remaining[t] -= part;
                    qty -= part;
                }
            }
            return OpenTrades.Where(t => remaining[t] > 1e-12).Select(t => t.EntryId + "#" + t.EntryBar).Distinct().Count();
        }

        /// <summary>The quantity a strategy.close order closes of an id with <paramref name="total"/> open.</summary>
        private static double CloseQty(PendingOrder o, double total) =>
            !double.IsNaN(o.Qty) ? Math.Min(o.Qty, total) : !double.IsNaN(o.QtyPercent) ? total * o.QtyPercent / 100 : total;

        public void Order(string id, string direction, double qty, double limit, double stop, string? ocaName, string? ocaType, string? comment)
        {
            if (DayCapReached)
                return;
            int dir = direction == "long" ? 1 : -1;
            var o = Placed(new PendingOrder { Kind = OrderKind.Order, Id = id, Direction = dir, Qty = qty, Limit = limit, Stop = stop, OcaName = ocaName, OcaType = ocaType, Comment = comment });
            // A market strategy.order the big-money sizing judgment rejects is dropped (PyneCore lib/strategy order()).
            if (!o.GateRejected)
                Replace(o);
        }

        /// <summary>
        /// An entry or order as TradingView books it when the script places it (PyneSys measured, PyneCore
        /// lib/strategy entry() and order()): the limit and stop prices on the tick grid (a buy limit down, a buy stop
        /// up, a sell limit up, a sell stop down, see <see cref="PriceRound"/>); an explicit quantity floored to the lot
        /// grid; a default-sized market order sized now, from the equity at the close and the close pushed the adverse
        /// way by the slippage; a default-sized stop or limit order with its money budget frozen now and its quantity
        /// resolved at the fill.
        /// </summary>
        private PendingOrder Placed(PendingOrder o)
        {
            o.Bar = _c.Bar;
            o.Limit = PriceRound(o.Limit, -o.Direction);
            o.Stop = PriceRound(o.Stop, o.Direction);
            if (!double.IsNaN(o.Qty))
            {
                o.Qty = ExplicitQty(o.Qty);
                return o;
            }
            if (Settings.DefaultQtyType is not ("cash" or "percent_of_equity"))
            {
                o.Qty = LotFloor(Settings.DefaultQtyValue);
                return o;
            }
            double price = PlacementClose;
            if (!double.IsNaN(o.Stop))
                price = o.Direction > 0 ? Math.Max(o.Stop, price) : Math.Min(o.Stop, price);
            if (!double.IsNaN(o.Limit))
                price = o.Direction > 0 ? Math.Min(o.Limit, price) : Math.Max(o.Limit, price);
            if (double.IsNaN(o.Limit) && double.IsNaN(o.Stop))
            {
                price += o.Direction * Settings.SlippageTicks * _c.Symbol.MinTick;
                double money = BudgetMoney(), unit = UnitCost(price);
                double floored = MoneyQty(money, unit);
                o.Qty = JudgeMoney(floored, money, unit, price, o.Kind == OrderKind.Entry);
                o.GateRejected = floored > 0 && o.Qty == 0;
            }
            else
            {
                o.BudgetMoney = BudgetMoney();
                o.BudgetPrice = price;
            }
            return o;
        }

        /// <summary>
        /// TradingView's tick rounding of an order price (PyneSys measured on BINANCE:BTCUSDT and BINANCE:ADAUSDT,
        /// PyneCore lib/strategy _price_round): up to the next tick for a positive direction, down for a negative one, a
        /// level within 1e-4 of a tick counting as on it; the grid is minmove / pricescale.
        /// </summary>
        private double PriceRound(double price, int direction)
        {
            if (double.IsNaN(price))
                return price;
            double pricescale = _c.syminfo_pricescale, minmove = _c.syminfo_minmove;
            double ticks = price * pricescale / minmove;
            double n = direction < 0 ? Math.Floor(ticks + 1e-4) : Math.Ceiling(ticks - 1e-4);
            return n * minmove / pricescale;
        }

        /// <summary>The money of a default-sized order (PyneCore lib/strategy _default_entry_budget): the cash value,
        /// or the percent of the equity, less a per-order commission.</summary>
        private double BudgetMoney()
        {
            if (Settings.DefaultQtyType == "cash")
                return Settings.DefaultQtyValue;
            double target = Equity * Settings.DefaultQtyValue * 0.01;
            return Settings.CommissionType == "cash_per_order" ? Math.Max(0, target - Settings.CommissionValue) : target;
        }

        /// <summary>The cost of one contract at the price for a default-sized order: a percent commission and a
        /// commission per contract are part of it for percent-of-equity sizing, not for cash sizing (PyneCore
        /// lib/strategy _default_entry_budget, measured on TradingView).</summary>
        private double UnitCost(double price)
        {
            double unit = price * _c.Symbol.PointValue;
            if (Settings.DefaultQtyType != "percent_of_equity")
                return unit;
            return Settings.CommissionType switch
            {
                "percent" => unit * (1.0 + Settings.CommissionValue * 0.01),
                "cash_per_contract" => unit + Settings.CommissionValue,
                _ => unit,
            };
        }

        /// <summary>The quantity a money budget buys at a unit cost: the budget on 10 significant digits (half up),
        /// divided, floored to whole lots (PyneCore lib/strategy _sig10_money and _size_floor, measured on
        /// BINANCE:SHIBUSDT and BINANCE:BTCUSDT). An order sized so is judged again by <see cref="JudgeMoney"/>.</summary>
        private double MoneyQty(double money, double unit)
        {
            double qty = Sig10(money) / unit;
            return qty > 0 && !double.IsInfinity(qty) ? LotFloor(qty) : 0;
        }

        /// <summary>
        /// TradingView's judgment of a money-sized quantity (PyneSys measured, PyneCore lib/strategy _judge_money_entry):
        /// <paramref name="qty"/> floored from <paramref name="money"/> at the unit cost <paramref name="unit"/> of the
        /// sizing price <paramref name="price"/>; 0 when the order is rejected. Below the big-money gate only a market
        /// strategy.entry is judged: on a sizing price of an odd number of ticks, at least 1e6 of them, TradingView
        /// inflates the floored size's cost by 2^-33 and drops one lot when the money no longer covers it (20 probes
        /// on BINANCE:BTCUSDT 30m around 7e6 ticks; BINANCE:SHIBUSDT keeps the size far below that magnitude). Above the
        /// gate the quantity faces <see cref="GateEntryLots"/> with the money in ticks, one lot larger when the money
        /// reaches one grid step below the next lot's grid ceiling (PyneCore test_123: the Fractal Breakout and Hybrid
        /// sizing events of BINANCE:BTCUSDT 30m). Where the start of the gate is not measured (<see cref="GateMoneyLow"/>)
        /// a quantity the two rules judge differently is refused.
        /// </summary>
        private double JudgeMoney(double qty, double money, double unit, double price, bool market)
        {
            double tick = _c.Symbol.MinTick;
            if (!(qty > 0) || !(tick > 0))
                return qty;
            double factor = LotFactor();
            if (double.IsNaN(factor))
            {
                // Without the symbol's lot the quantity is not floored and the run is unverified already; the gate's
                // outcome depends on the lot count.
                if (money >= GateMoneyLow)
                    throw new PineNotSupportedException("a default-sized order from 9e6 of money on a symbol without its lot size (TradingView's big-money sizing judgment counts lots)");
                return qty;
            }
            double lots = Math.Round(qty * factor);
            if (lots <= 0)
                return qty;
            if (money < GateMoneyLow)
                return BelowGate(qty, lots, money, unit, price, factor, market);
            if (!TickIsCent(tick))
            {
                RefuseNearLotBoundary(money, lots, factor, unit, "a default-sized order");
                return qty;
            }
            double gated = Gated(lots, money, unit, price, factor);
            if (money >= GateMoneyHigh)
                return gated;
            double below = BelowGate(qty, lots, money, unit, price, factor, market);
            if (gated != below && !PineAssumptions.Take("an order of 9e6 to 1.01e7 of money is sized by the big-money gate"))
                throw new PineNotSupportedException(string.Create(CultureInfo.InvariantCulture,
                    $"a default-sized order of 9e6 to 1.01e7 of money that TradingView's big-money gate sizes otherwise than the rule below it (where the gate starts in that range is not measured): money {money:R}, {gated:R} or {below:R} contracts"));
            return gated;
        }

        /// <summary>The quantity of <paramref name="lots"/> floored lots as TradingView's big-money gate grants it (see
        /// <see cref="JudgeMoney"/>), 0 when it rejects the order.</summary>
        private double Gated(double lots, double money, double unit, double price, double factor)
        {
            double tick = _c.Symbol.MinTick;
            double moneyTicks = MoneyTicks(money, tick);
            double nextCost = (lots + 1) / factor * unit / tick;
            double nextGrid = GateGrid(nextCost);
            var (_, nextCeiling) = CeilToGrid(nextCost, nextGrid);
            if (Math.Floor(moneyTicks) >= nextCeiling - nextGrid)
                lots += 1;
            double granted = GateEntryLots(moneyTicks, lots, factor, unit, tick, price);
            return double.IsNaN(granted) || granted <= 0 ? 0 : LotsQty(granted, factor);
        }

        /// <summary>The quantity of <paramref name="lots"/> floored lots below the big-money gate: a market strategy.entry
        /// loses its last lot on an odd tick count of the price from 1e6 ticks when the money covers the floored size by
        /// less than 2^-33 (see <see cref="JudgeMoney"/>; measured on a tick of 0.01 only, refused on others).</summary>
        private double BelowGate(double qty, double lots, double money, double unit, double price, double factor, bool market)
        {
            if (!market || lots <= 1)
                return qty;
            // The drop was measured where the floored size's cost lies at or below the raw money; a size floored from a
            // budget rounded up to 10 digits costs more than the money and keeps its lots.
            double floorCost = lots / factor * unit;
            if (!(floorCost <= money && money < floorCost * (1.0 + Math.Pow(2, -33))))
                return qty;
            double tick = _c.Symbol.MinTick;
            if (!TickIsCent(tick) && PineAssumptions.Take("a market entry whose money just covers its lots keeps them"))
                return qty;
            if (!TickIsCent(tick))
                throw new PineNotSupportedException("a default-sized market entry whose money covers its floored size by less than 2^-33 on a tick size other than 0.01 (TradingView's last-lot drop is measured on 0.01 only)");
            double ticks = price / tick;
            return Math.Round(ticks) % 2 == 1 && ticks >= 1e6 ? LotsQty(lots - 1, factor) : qty;
        }

        /// <summary>The start of TradingView's big-money gate: PyneSys bracketed it in (9.0e6, 1.01e7] of money on
        /// BINANCE:BTCUSDT 30m (tick 0.01), so it is known to act from 1.01e7 and known not to act up to 9e6, on a tick
        /// of 0.01 only (a start at a money and one at a tick count are not told apart there, nor is a grid of the money
        /// from one of ticks).</summary>
        private const double GateMoneyLow = 9e6, GateMoneyHigh = 1.01e7;

        private static bool TickIsCent(double tick) => Math.Abs(tick - 0.01) < 1e-15;

        /// <summary>
        /// On a tick other than 0.01, from 9e6 of money or equity, where neither the start of the big-money gate nor its
        /// grid is measured: refuses an outcome the gate could change. The gate only differs from the plain comparison
        /// within its grid plus its inflation (2^-31 of the cost or 5e-6 per contract) of the cost of
        /// <paramref name="lots"/> or <paramref name="lots"/> + 1 lots; twice that distance is kept clear. The grid is the
        /// larger of the grid in ticks of the symbol and the grid in ticks of 0.01.
        /// </summary>
        private void RefuseNearLotBoundary(double money, double lots, double factor, double unit, string what)
        {
            double tick = _c.Symbol.MinTick;
            double contracts = (lots + 1) / factor;
            double floorCost = lots / factor * unit, nextCost = (lots + 1) / factor * unit;
            double grid = Math.Max(GateGrid(nextCost / tick) * tick, GateGrid(nextCost / 0.01) * 0.01);
            double band = 2 * (grid + contracts * 5e-6 + nextCost * Math.Pow(2, -31));
            if ((Math.Abs(money - floorCost) < band || Math.Abs(nextCost - money) < band)
                && !PineAssumptions.Take("the big-money gate counts lots on this tick size as on 0.01"))
                throw new PineNotSupportedException(string.Create(CultureInfo.InvariantCulture,
                    $"{what} from 9e6 of money within TradingView's big-money grid of a lot boundary on a tick other than 0.01, where the gate is not measured: money {money:R}, {lots} lots cost {floorCost:R}, one more {nextCost:R}"));
        }
        /// <summary>A whole number of lots as a quantity on TradingView's 1e-8 unit grid.</summary>
        private static double LotsQty(double lots, double factor) => lots == 0 ? 0 : Units(lots * (1.0 / factor), factor);

        /// <summary>The money of a sizing budget on 10 significant digits, in ticks, divided in decimal (PyneCore
        /// _money_ticks: a tick that is not binary-exact would otherwise put the quotient a tick below its value).</summary>
        internal static double MoneyTicks(double money, double tick)
        {
            try
            {
                decimal budget = decimal.Parse(Sig10(money).ToString("R", CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
                decimal step = decimal.Parse(tick.ToString("R", CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
                return double.Parse((budget / step).ToString(CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
            }
            catch (OverflowException)
            {
                throw new PineNotSupportedException("a default-sized order whose money in ticks exceeds the decimal range");
            }
        }

        /// <summary>The tick grid of the big-money gate for a cost in ticks: 0.5, from 1e10 ticks 5, from 1e11 50.</summary>
        private static double GateGrid(double costTicks) => costTicks >= 1e11 ? 50 : costTicks >= 1e10 ? 5 : 0.5;

        /// <summary>The smallest multiple of <paramref name="grid"/> at or above <paramref name="value"/>, exact (the
        /// quotient alone can round across an integer near a grid point): its count and value. A count of 2^53 grid steps
        /// or more (or no finite count) is refused: there a double no longer holds every integer, k - 1 equals k and the
        /// count cannot be stepped, and TradingView's gate is not measured on such costs.</summary>
        private static (double K, double M) CeilToGrid(double value, double grid)
        {
            double k = Math.Ceiling(value / grid);
            if (!(Math.Abs(k) < 9007199254740992.0))
                throw new PineNotSupportedException(
                    $"the big-money gate of an order whose cost is 2^53 grid steps or more (cost {(double.IsFinite(value) ? value.ToString("R", CultureInfo.InvariantCulture) + " ticks" : "not finite")}; TradingView's gate is not measured there)");
            while ((k - 1) * grid >= value)
                k--;
            while (k * grid < value)
                k++;
            return (k, k * grid);
        }

        /// <summary>
        /// TradingView's big-money gate on an entry of <paramref name="lots"/> lots (PyneSys measured on
        /// BINANCE:BTCUSDT 30m, PyneCore lib/strategy _gate_entry_lots: 19,613 of 19,614 measurements from a close of
        /// 1e5, 378 of 378 below): the cost in ticks on its grid (<see cref="GateGrid"/>) against the equity or money in
        /// ticks. At or above the threshold the entry fills as sized; below it but at or above the cost's plain grid
        /// ceiling it is rejected; below the ceiling an even grid multiple rejects and an odd one fills one lot less.
        /// The threshold is the plain ceiling, except on a bar whose close sits an odd number (up to 7) of float32 ULP/25
        /// quanta above its float32 neighbour, small against the price: there it is the ceiling of the cost inflated by
        /// 2^-31 (closes from 1e5) or by 5e-6 of the currency per contract (below), stepped one grid unit down when it
        /// lands on an even multiple it clears by more than 3/32 tick (from 1e5) or at all (below), never below the
        /// plain ceiling and not when the cost lies on the grid. Returns the granted lots, NaN when rejected.
        /// </summary>
        internal static double GateEntryLots(double equityTicks, double lots, double factor, double unitCost, double tick, double price)
        {
            double cost = lots / factor * unitCost / tick;
            double grid = GateGrid(cost);
            var (k0, m0) = CeilToGrid(cost, grid);
            double threshold = m0;
            int quanta = PriceFloat32Quanta(price);
            if (quanta != 0 && 8.0 * quanta < 75.0 * Mantissa(price))
            {
                double inflated, delta;
                if (price >= 1e5)
                {
                    inflated = cost * (1.0 + Math.Pow(2, -31));
                    delta = 0.09375;
                }
                else
                {
                    inflated = cost + lots / factor * (5e-6 / tick);
                    delta = 0.0;
                }
                var (kInflated, mInflated) = CeilToGrid(inflated, grid);
                threshold = mInflated;
                if (kInflated % 2 == 0 && mInflated - inflated > delta)
                {
                    double down = mInflated - grid;
                    if (!(down == m0 && m0 == cost))
                        threshold = Math.Max(m0, down);
                }
            }
            if (equityTicks >= threshold)
                return lots;
            if (equityTicks >= m0)
                return double.NaN;
            return k0 % 2 == 0 ? double.NaN : lots - 1;
        }

        /// <summary>The odd number of float32 ULP/25 quanta (1 to 7) a price lies above its float32 lower neighbour,
        /// 0 when it does not (PyneCore lib/strategy _price_f32_offset_k: the bars on which TradingView's gate inflates
        /// its threshold, 38 of 38 on BINANCE:BTCUSDT 30m).</summary>
        internal static int PriceFloat32Quanta(double price)
        {
            if (!(price > 0) || double.IsInfinity(price))
                return 0;
            float f32 = (float)price;
            if (float.IsInfinity(f32))
                return 0;
            uint bits = BitConverter.SingleToUInt32Bits(f32);
            if (f32 > price)
            {
                bits--;
                f32 = BitConverter.UInt32BitsToSingle(bits);
            }
            double ulp = (double)BitConverter.UInt32BitsToSingle(bits + 1) - f32;
            if (!(ulp > 0) || double.IsInfinity(ulp))
                return 0;
            double q = (price - f32) * 25.0 / ulp;
            double k = Math.Round(q, MidpointRounding.ToEven);
            return k % 2 == 1 && k <= 7 && Math.Abs(q - k) < 0.25 ? (int)k : 0;
        }

        /// <summary>The binary mantissa of a positive finite number, in [0.5, 1) (C's frexp).</summary>
        private static double Mantissa(double x) => Math.ScaleB(x, -(Math.ILogB(x) + 1));

        /// <summary>The money rounded half up to 10 significant decimal digits of its shortest round-trip decimal
        /// (PyneCore _sig10_money: Decimal(repr(money)).quantize(...)), on the digits themselves, so every magnitude
        /// of a double works (System.Decimal overflows beyond 7.9e28).</summary>
        internal static double Sig10(double money)
        {
            if (!(money > 0) || double.IsInfinity(money))
                return money;
            string r = money.ToString("R", CultureInfo.InvariantCulture);
            int exponent = 0;
            int e = r.IndexOfAny(new[] { 'E', 'e' });
            if (e >= 0)
            {
                exponent = int.Parse(r.AsSpan(e + 1), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture);
                r = r.Substring(0, e);
            }
            int dot = r.IndexOf('.');
            string digits = dot < 0 ? r : r.Remove(dot, 1);
            int point = dot < 0 ? r.Length : dot; // the value is 0.<digits> * 10^(point + exponent)
            int zeros = 0;
            while (zeros < digits.Length - 1 && digits[zeros] == '0')
                zeros++;
            digits = digits.Substring(zeros).TrimEnd('0');
            point -= zeros;
            if (digits.Length <= 10)
                return money;
            long kept = long.Parse(digits.AsSpan(0, 10), NumberStyles.None, CultureInfo.InvariantCulture) + (digits[10] >= '5' ? 1 : 0);
            return double.Parse(kept.ToString(CultureInfo.InvariantCulture) + "E" + (point - 10 + exponent).ToString(CultureInfo.InvariantCulture),
                NumberStyles.Float, CultureInfo.InvariantCulture);
        }

        /// <summary>Lots per contract: 1 / syminfo.mincontract (NaN when the bars file does not name it).</summary>
        private double LotFactor()
        {
            double lot = _c.Symbol.MinContract;
            return double.IsNaN(lot) ? double.NaN : lot < 1 ? Math.Round(1 / lot) : 1 / lot;
        }

        /// <summary>A money-derived quantity floored to whole lots and materialized on TradingView's 1e-8 unit grid
        /// (PyneCore lib/strategy _size_floor, _size_units). Without the symbol's lot a fractional quantity is kept and
        /// the run is not verified.</summary>
        private double LotFloor(double qty)
        {
            double factor = LotFactor();
            if (double.IsNaN(factor))
            {
                if (qty != Math.Floor(qty))
                    _c.Unverified.Add("order quantities not floored to the symbol's lot (syminfo.mincontract is not named in the bars file)");
                return qty;
            }
            double lots = Math.Floor(Math.Abs(qty) * factor);
            return lots == 0 ? 0 : Units(Math.Sign(qty) * lots * (1.0 / factor), factor);
        }

        /// <summary>An explicit quantity floored to whole lots through its shortest decimal (PyneCore lib/strategy
        /// _explicit_qty_round, measured on BINANCE:BTCUSDT).</summary>
        private double ExplicitQty(double qty)
        {
            // An infinite quantity (a division by zero in the script): what TradingView does with it is not measured
            // (PyneCore drops such an order as its own robustness rule, not as a TradingView one).
            if (double.IsInfinity(qty))
                throw new PineNotSupportedException("an order with an infinite quantity (TradingView's handling is not measured)");
            double factor = LotFactor();
            if (double.IsNaN(factor))
            {
                if (qty != Math.Floor(qty))
                    _c.Unverified.Add("order quantities not floored to the symbol's lot (syminfo.mincontract is not named in the bars file)");
                return qty;
            }
            if (!(qty > 0) || double.IsInfinity(qty) || Math.Abs(qty) > 1e20)
                return LotFloor(qty);
            decimal q = decimal.Parse(Math.Abs(qty).ToString("R", CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
            decimal lot = decimal.Parse((1.0 / factor).ToString("R", CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
            double lots = (double)Math.Floor(q / lot);
            return Units(Math.Sign(qty) * lots * (1.0 / factor), factor);
        }

        /// <summary>A quantity as TradingView carries it: a whole number of 1e-8 units (division, not multiplication;
        /// PyneCore lib/strategy _size_units).</summary>
        private static double Units(double qty, double factor)
        {
            if (factor > 1e8)
                return qty;
            double units = qty / 1e-8;
            return Math.Abs(units) < 9.223372036854776e18 ? Math.Round(units, MidpointRounding.ToEven) * 1e-8 : qty;
        }

        /// <summary>A new order with the id of a pending unfilled one replaces it (TradingView modifies the order).</summary>
        private void Replace(PendingOrder o)
        {
            o.Seq = ++_seq;
            _orders.RemoveAll(x => x.Kind == o.Kind && x.Id == o.Id);
            _orders.Add(o);
        }

        public void Close(string id, string? comment, double qty, double qtyPercent, bool immediately, bool closeAll = false)
        {
            // strategy.close_all() closes the position the script saw when it called it: called while flat it places
            // no order, and an entry placed on the same bar that fills at the same open stays open (TradingView's lists
            // of the pineforge probes pyramid-cash-fractional-commission-01 and pyramid-deferred-flip-close-all-01, the
            // entry is held to the next session close; PyneCore lib/strategy close_all()).
            if (closeAll ? PositionSize == 0 : !OpenTrades.Any(t => t.EntryId == id))
                return;
            var o = new PendingOrder { Kind = closeAll ? OrderKind.CloseAll : OrderKind.Close, Id = id, Qty = closeAll ? Math.Abs(PositionSize) : qty,
                Direction = closeAll ? -Math.Sign(PositionSize) : 0, QtyPercent = qtyPercent, Comment = comment, Seq = ++_seq };
            // A later close of the same id replaces an earlier one of the bar, immediate or not.
            _orders.RemoveAll(x => x.Kind == o.Kind && x.Id == o.Id);
            _immediateCloses.RemoveAll(x => x.Kind == o.Kind && x.Id == o.Id);
            (immediately ? _immediateCloses : _orders).Add(o);
        }

        /// <summary>
        /// The closes with immediately=true of the bar, after the script (PyneCore lib/strategy settle_immediate_closes:
        /// the script reads the position before the close for the rest of the bar). Each is a market order at the bar
        /// close, slipped against the position (TradingView's list of the pineforge probe
        /// order-flashpoint-immediate-close-01: a long closed on a bar closing at 2511.86 with slippage 1 exits at
        /// 2511.85); one against a position an earlier one flattened does nothing.
        /// </summary>
        private void SettleImmediateCloses()
        {
            if (_immediateCloses.Count == 0)
                return;
            var closes = _immediateCloses.ToList();
            _immediateCloses.Clear();
            foreach (var o in closes)
                if (PositionSize != 0)
                    Execute(o, Slip(_close, -Math.Sign(PositionSize)));
        }

        public void Exit(string id, string? fromEntry, double qty, double qtyPercent, double profit, double limit, double loss, double stop,
            double trailPrice, double trailPoints, double trailOffset, string? comment, string? commentProfit, string? commentLoss, string? commentTrailing)
        {
            if (!_exits.TryGetValue(id + "\u0001" + fromEntry, out var e))
            {
                e = new ExitOrder { Id = id, FromEntry = string.IsNullOrEmpty(fromEntry) ? null : fromEntry, Seq = ++_seq };
                _exits[id + "\u0001" + fromEntry] = e;
            }
            e.LastCall = ++_seq;
            e.LastCallBar = _c.Bar;
            // A missing trail_offset beside trail_points or trail_price is an offset of 0 ticks (PyneCore lib/strategy
            // exit(), TradingView's exports of the pynecomp bracket trail probes 88-91).
            trailOffset = !double.IsNaN(trailOffset) ? Math.Truncate(trailOffset)
                : !double.IsNaN(trailPoints) || !double.IsNaN(trailPrice) ? 0 : double.NaN;
            bool changed = !Same(e.Qty, qty) || !Same(e.QtyPercent, qtyPercent) || !Same(e.ProfitTicks, profit)
                || !SamePrice(e.LimitPrice, limit) || !Same(e.LossTicks, loss) || !SamePrice(e.StopPrice, stop)
                || !SamePrice(e.TrailPrice, trailPrice) || !Same(e.TrailPoints, trailPoints) || !Same(e.TrailOffset, trailOffset);
            e.Qty = qty;
            e.QtyPercent = qtyPercent;
            e.ProfitTicks = profit;
            e.LimitPrice = limit;
            e.LossTicks = loss;
            e.StopPrice = stop;
            e.TrailPrice = trailPrice;
            e.TrailPoints = trailPoints;
            // TradingView truncates a fractional trail_offset to whole ticks (PyneCore lib/strategy exit(), measured on
            // BINANCE:BTCUSDT).
            e.TrailOffset = trailOffset;
            e.Comment = comment;
            e.CommentProfit = commentProfit;
            e.CommentLoss = commentLoss;
            e.CommentTrailing = commentTrailing;
            SeedTrail(e, changed);
            foreach (var group in OpenTrades.GroupBy(t => t.EntryId).ToList())
            {
                int position = group.First().Position;
                if ((e.FromEntry is null || e.FromEntry == group.Key) && !e.Done.Contains(position))
                    Reserve(e, group.Key, position);
            }
        }

        /// <summary>
        /// The slice of a position an exit holds (PyneSys measured on TradingView, PyneCore lib/strategy _exit_leg): the
        /// exits of an entry reserve slices of its filled quantity first come, first served, an exit that has filled
        /// keeping its slice until the position is closed; a qty exit takes at most what the others left, a
        /// qty_percent exit that share of the filled quantity (floored to the lot, at least one lot) and at most what
        /// the others left, an exit without either the rest (measured: a qty_percent=50 or qty=1 exit issued while an
        /// exit without quantity holds the position never fills, 553 of 553 cycles; against a qty_percent=75 exit it
        /// gets the remaining 25 %). A slice taken against another filled quantity (before a pyramid add) holds
        /// nothing until its exit is called again.
        /// </summary>
        private void Reserve(ExitOrder e, string entryId, int position)
        {
            double basis = _positionFilled.GetValueOrDefault(position);
            double siblings = 0;
            foreach (var x in _exits.Values)
                if (x != e && (x.FromEntry is null || x.FromEntry == entryId) && x.Reserved.TryGetValue(position, out var r) && r.Basis == basis)
                    siblings += r.Qty;
            double unreserved = Math.Max(0, basis - siblings);
            double qty = !double.IsNaN(e.Qty) ? ExplicitQty(Math.Abs(e.Qty)) : double.NaN;
            double reserved;
            if (qty > 0)
                reserved = Math.Min(qty, unreserved);
            else if (double.IsNaN(qty) && !double.IsNaN(e.QtyPercent))
            {
                double share = Math.Min(basis * e.QtyPercent / 100, unreserved);
                double floored = LotFloor(share);
                double lot = 1 / LotFactor();
                reserved = floored == 0 && share > 0 && LotFloor(unreserved) > 0 && !double.IsNaN(lot) ? lot : floored;
            }
            else
                reserved = unreserved;
            e.Reserved[position] = (reserved, basis);
        }

        private static bool Same(double x, double y) => x.Equals(y);

        /// <summary>Two order prices that land on the same ticks whichever way they are rounded.</summary>
        private bool SamePrice(double x, double y) => PriceRound(x, 1).Equals(PriceRound(y, 1)) && PriceRound(x, -1).Equals(PriceRound(y, -1));

        /// <summary>
        /// A trailing exit issued new or with other parameters for a position that is open starts from the issue bar:
        /// armed only when the bar closes past the activation level, its water mark then the close, not the bar's
        /// extreme (PyneCore lib/strategy _seed_trail_at_issue, measured on BINANCE:BTCUSDT: anchoring to the extreme
        /// puts 106 of 222 exits on the wrong price). The first call for a position is new for it whatever the last call
        /// was (the order bound to the previous position went with it, PyneCore lib/strategy _drop_binding); an
        /// identical re-issue keeps the mark the walk carried; an exit issued while its entry is pending starts at the
        /// fill.
        /// </summary>
        private void SeedTrail(ExitOrder e, bool changed)
        {
            foreach (var group in OpenTrades.GroupBy(t => t.EntryId).ToList())
            {
                if (e.FromEntry is not null && e.FromEntry != group.Key)
                    continue;
                if (!e.Issued.Add(group.First().Position) && !changed)
                    continue;
                e.Trail.Remove(group.Key);
                e.TrailNext.Remove(group.Key);
                double size = group.Sum(t => t.Size);
                if (size == 0 || !IsTrailing(e))
                    continue;
                int dir = Math.Sign(size);
                double activation = TrailActivation(e, dir, group.Sum(t => t.EntryPrice * Math.Abs(t.Size)) / Math.Abs(size));
                // A close on the activation level arms it too (TradingView's list of the pineforge probe
                // bracket-trail-points-with-offset-only-01: a long entered at 4319.49 with trail_points 80 and offset 40,
                // issue bar closing at 4320.29, exits at 4319.89 on the next bar, which opens below the level).
                if (dir > 0 ? _close >= activation : _close <= activation)
                    e.Trail[group.Key] = (true, _close);
            }
        }

        private static bool IsTrailing(ExitOrder e) => !double.IsNaN(e.TrailOffset) && (!double.IsNaN(e.TrailPrice) || !double.IsNaN(e.TrailPoints));

        /// <summary>The activation level of a trailing exit: trail_points from the entry price rounded away from it, or
        /// trail_price rounded toward the position, whichever the price reaches first (PyneCore lib/strategy exit(),
        /// _seed_trail_at_issue).</summary>
        private double TrailActivation(ExitOrder e, int dir, double entryPrice)
        {
            double fromPrice = PriceRound(e.TrailPrice, -dir);
            if (double.IsNaN(e.TrailPoints))
                return fromPrice;
            double fromPoints = PriceRound(entryPrice + dir * _c.Symbol.MinTick * e.TrailPoints, dir);
            return double.IsNaN(fromPrice) || (dir > 0 ? fromPoints < fromPrice : fromPoints > fromPrice) ? fromPoints : fromPrice;
        }

        public void Cancel(string id)
        {
            _orders.RemoveAll(o => o.Id == id && o.Kind is OrderKind.Entry or OrderKind.Order);
            foreach (var key in _exits.Keys.Where(k => _exits[k].Id == id).ToList())
                _exits.Remove(key);
        }

        public void CancelAll()
        {
            _orders.RemoveAll(o => o.Kind is OrderKind.Entry or OrderKind.Order);
            _exits.Clear();
        }

        // --- execution ----------------------------------------------------------------------------------------------

        /// <summary>Called before the script runs on a bar: fills what the previous bars' orders trigger on this bar.</summary>
        public void ProcessBar()
        {
            double o = _open = BarPrice(_c.open), h = _high = BarPrice(_c.high), l = _low = BarPrice(_c.low), cl = _close = BarPrice(_c.close);
            _barCloseMarginChecked = false;
            _passMark = double.NaN;
            _walkNode = _pathNode = 0;
            int fills = _fillCount;
            SettleTrails();
            RollDay();
            FillMarketOrders(o, onClose: false);
            // The margin checkpoints (PyneCore lib/strategy _process_at_bar_open, _process_limit_stop_orders): at the
            // open after its fills; at the first extreme the side it is adverse to (a one-lot call may be deferred to
            // the close, which stops the level walk), then the other side with the leg's fill mark, and that side at
            // the far extreme before the second leg; after the second leg both sides at the far extreme.
            if (PositionSize != 0)
                CheckMarginCall(o, PositionSize < 0, atOpen: true);
            if (Settings.CalcOnOrderFills)
            {
                // The stops and limits the open has passed fill there first; a fill at the open ends this walk, the
                // script runs again there (see ProcessPass).
                _legOpen = o;
                Walk(o, o);
                SamplePath(0, o);
                WalkLegs(o, h, l, cl, 1, _fillCount != fills ? 0 : 3, stepwise: true);
                UpdateExtremes(h, l);
                return;
            }
            SamplePath(0, o);
            _legOpen = o;
            if (Magnifier is { } magnifier && magnifier.Of(_c.Bar, _c) is { Count: > 0 } inside)
            {
                MagnifiedBar(magnifier.Bars, inside.First, inside.Count, o, cl);
                return;
            }
            WalkPath(o, h, l, cl);
            SamplePath(3, cl);
            UpdateExtremes(h, l);
        }

        /// <summary>The bar magnifier of the run (strategy(use_bar_magnifier=true)), null without it.</summary>
        public PineBarMagnifier? Magnifier { get; set; }

        /// <summary>True for the strategy of a requested context whose script declares the bar magnifier: it runs without
        /// it, and the script's reads of its values are refused (PineContext.StrategyRead).</summary>
        public bool MagnifierInRequest { get; set; }

        /// <summary>The price a walk treats as an open: a stop or limit beyond it fills there (the chart bar's open, or a
        /// lower-timeframe bar's open under the magnifier).</summary>
        private double _legOpen = double.NaN;
        /// <summary>True while the magnifier walks a chart bar's lower-timeframe bars.</summary>
        private bool _magnifying;

        /// <summary>
        /// A chart bar under the bar magnifier (PyneCore lib/strategy process_orders_magnified): the market orders, the
        /// margin check and the gaps at the chart bar's open as without it (TradingView fills a market entry at the
        /// chart bar's open, not at the first lower-timeframe bar's, which may open a minute earlier: pineforge probe
        /// barstate-isconfirmed-magnifier-on-01a, 876 of 876 entries and exits as without the magnifier), then the
        /// stop, limit and trailing orders on each lower-timeframe bar in turn along its own assumed path, a stop or
        /// limit beyond its open filling there (PyneCore _check_high/_check_low, the leg start clamp), and last the
        /// chart bar's close as a point of its own, a stop or limit beyond it filling at the close: a chart bar opening
        /// on the hour or the half hour ends a minute after its last 2-minute bar, and TradingView's lists of the
        /// pineforge probes magnifier-tick-dist-endpoints-01 and -rsi-cross-08a fill a sell stop at 3594.98 at that
        /// bar's close 3592.65 (lowest 2-minute low 3601.19) and one at 3560.205 at the close 3557.19 (lowest
        /// 3560.54), on that bar. The excursions and the equity extremes come from the lower-timeframe bars (see
        /// <see cref="PineBarMagnifier"/>). A margin call on the way is not measured with the magnifier: refused.
        /// </summary>
        private void MagnifiedBar(PineBars sub, int first, int count, double open, double close)
        {
            Walk(open, open);
            double high = double.NegativeInfinity, low = double.PositiveInfinity;
            _magnifying = true;
            try
            {
                for (int k = first; k < first + count; k++)
                {
                    double so = BarPrice(sub.Open[k]), sh = BarPrice(sub.High[k]), sl = BarPrice(sub.Low[k]), sc = BarPrice(sub.Close[k]);
                    _legOpen = so;
                    if (WalkPath(so, sh, sl, sc))
                        throw new PineNotSupportedException("a margin call deferred on a lower-timeframe bar of the bar magnifier (not measured)");
                    SamplePath(2, sc);
                    SettleTrails();
                    high = Math.Max(high, sh);
                    low = Math.Min(low, sl);
                }
                _legOpen = close;
                Walk(close, close);
            }
            finally
            {
                _magnifying = false;
                _legOpen = open;
            }
            SamplePath(3, close);
            UpdateExtremes(high, low);
        }

        /// <summary>Walks the stop, limit and exit orders along one bar's assumed path and checks the margin on the
        /// way; true when a margin call was deferred to the close, which stops the walk.</summary>
        private bool WalkPath(double o, double h, double l, double cl) => WalkLegs(o, h, l, cl, 1, 3, stepwise: false);

        /// <summary>
        /// The legs <paramref name="firstLeg"/> to <paramref name="lastLeg"/> of the bar's assumed path (1 the open to
        /// the extreme nearer to it, 2 to the other extreme, 3 to the close); the margin checkpoints between them run
        /// whichever legs are walked (PyneCore lib/strategy _process_limit_stop_orders). Stepwise
        /// (calc_on_order_fills) the walk ends with the first leg that fills something, where the script runs again.
        /// </summary>
        private bool WalkLegs(double o, double h, double l, double cl, int firstLeg, int lastLeg, bool stepwise)
        {
            // The intrabar path: open, the extreme nearer to the open, the other extreme, close.
            bool highFirst = Math.Abs(h - o) < Math.Abs(o - l);
            double near = highFirst ? h : l, far = highFirst ? l : h;
            // highFirst: the high is adverse to a short (forShort = highFirst); else the low is adverse to a long.
            bool adverseShort = highFirst;
            int legFills = _fillCount;
            if (firstLeg <= 1 && lastLeg >= 1)
            {
                _walkNode = 1;
                Walk(o, near);
                if (stepwise && _fillCount != legFills)
                    lastLeg = 1;
                SamplePath(1, near);
            }
            bool deferred = (adverseShort ? PositionSize < 0 : PositionSize > 0) && CheckMarginCall(near, adverseShort);
            if (!deferred)
            {
                if (adverseShort ? PositionSize > 0 : PositionSize < 0)
                    CheckMarginCall(near, !adverseShort, canDefer: false, fillMark: LegFillMark(legFills));
                if (adverseShort ? PositionSize < 0 : PositionSize > 0)
                    CheckMarginCall(far, adverseShort, canDefer: false);
                legFills = _fillCount;
                if (firstLeg <= 2 && lastLeg >= 2)
                {
                    _walkNode = 2;
                    Walk(near, far);
                    if (stepwise && _fillCount != legFills)
                        lastLeg = 2;
                }
                if (adverseShort ? PositionSize > 0 : PositionSize < 0)
                    CheckMarginCall(far, !adverseShort, canDefer: false);
                else if (PositionSize != 0)
                    CheckMarginCall(far, adverseShort, canDefer: false, fillMark: LegFillMark(legFills));
            }
            // A deferred call stops the level walks but TradingView still fills trailing exits on the closing leg
            // (PyneCore lib/strategy _process_limit_stop_orders, trail_close_leg): not implemented.
            if (deferred && _exits.Values.Any(IsTrailing))
                throw new PineNotSupportedException("a margin call deferred to the bar's close while a trailing exit is placed");
            if (firstLeg <= 2 && lastLeg >= 2)
                SamplePath(2, far);
            if (!deferred && firstLeg <= 3 && lastLeg >= 3)
            {
                _walkNode = 3;
                Walk(far, cl);
                if (stepwise)
                    SamplePath(3, cl);
            }
            return deferred;
        }

        // --- calc_on_order_fills ------------------------------------------------------------------------------------

        /// <summary>The fills booked so far (one per trade opened or closed in part).</summary>
        public int FillCount => _fillCount;

        /// <summary>The point of the bar's assumed path of the last fill: 0 the open, 1 the extreme nearer to it, 2 the
        /// other extreme, 3 the close (PyneCore lib/strategy _path_node).</summary>
        public int PathNode => _pathNode;

        /// <summary>The price of a point of the bar's assumed path, on the tick grid.</summary>
        private double PathPrice(int node)
        {
            if (node <= 0)
                return _open;
            if (node >= 3)
                return BarPrice(_c.close);
            bool highFirst = Math.Abs(_high - _open) < Math.Abs(_open - _low);
            return (node == 1) == highFirst ? _high : _low;
        }

        /// <summary>The close an order placed now is sized and checked at: the bar's close, or the price an execution
        /// that calc_on_order_fills repeats inside the bar is marked at.</summary>
        private double PlacementClose => double.IsNaN(_passMark) ? _c.close : _passMark;

        /// <summary>
        /// Before an execution of the script that calc_on_order_fills repeats at point <paramref name="cursor"/> of the
        /// bar's path: the open position is marked there and an order the script places is sized there (PyneCore
        /// lib/strategy _mark_to_last_fill, measured by PyneSys on TradingView: the pass a stop entry's fill triggers
        /// marks the position at the extreme that ends the leg of the fill, 1087 of 1087 entries on BINANCE:BTCUSDT 30m;
        /// a market entry the pass places is sized at the price it fills at). The script itself sees the whole bar:
        /// TradingView hands a repeated execution the bar's final open, high, low and close (PyneCore core/script_runner
        /// _set_path_bar, measured: a varip probe of the first execution against the last one, zero difference on all
        /// 296 fill bars of BINANCE:BTCUSDT 30m).
        /// </summary>
        public void MarkPass(int cursor) => _close = _passMark = PathPrice(cursor);

        /// <summary>
        /// After an execution of the script that calc_on_order_fills repeated at point <paramref name="cursor"/> of the
        /// bar's path (PyneCore lib/strategy process_orders(coof=True)): the market orders it placed fill at that point
        /// and so do its stops and limits that point has already passed (the four fill moments of Hull Moving Average
        /// Swing Trader price at open, open, near and far extreme on all 590 four-entry bars of BINANCE:BTCUSDT 30m,
        /// measured by PyneSys); without such a fill the walk goes on from that point and ends with the first leg that
        /// fills something, otherwise it walks the next leg only. Its closes with immediately=true are dropped with it,
        /// and the margin is checked at the open again as on every pass of PyneCore's emulator.
        /// </summary>
        public void ProcessPass(int cursor)
        {
            double o = _open, h = _high, l = _low, cl = _close = BarPrice(_c.close);
            _passMark = double.NaN;
            _immediateCloses.Clear();
            double node = PathPrice(cursor);
            _walkNode = cursor;
            int fills = _fillCount;
            FillMarketOrders(node, onClose: false);
            _legOpen = node;
            Walk(node, node);
            _legOpen = o;
            if (PositionSize != 0)
                CheckMarginCall(o, PositionSize < 0, atOpen: true);
            bool atNode = _fillCount != fills;
            if (atNode)
                SamplePath(cursor, node);
            WalkLegs(o, h, l, cl, cursor + 1, atNode ? cursor + 1 : 3, stepwise: true);
            UpdateExtremes(h, l);
        }

        /// <summary>A margin call of a strategy with calc_on_order_fills: its liquidation is a fill that makes the
        /// script run again, which is not measured on TradingView.</summary>
        private void RefuseOrderFillsMarginCall()
        {
            if (Settings.CalcOnOrderFills)
                throw new PineNotSupportedException("a margin call with strategy(calc_on_order_fills=true) (not measured)");
        }

        /// <summary>
        /// Called after the script ran on a bar: the immediate closes, the margin check at the close, then with
        /// process_orders_on_close the fill pass at the close (PyneCore core/script_runner after the body, then
        /// lib/strategy process_orders_at_close): the bar's market orders in the order they were placed, slipped
        /// (TradingView's list of the pineforge probe cap-gatekeeper-intraday-risk-01, slippage 1: a long closed on a bar
        /// closing at 1882.49 exits at 1882.48), then the bar's stop and limit entries the close reached. The script
        /// does not see these fills on the bar (the same list: a stop exit the script places once the position is open
        /// first acts on the bar after the entry's).
        /// </summary>
        public void EndBar()
        {
            SettleImmediateCloses();
            BarCloseMarginCheck();
            if (Settings.ProcessOrdersOnClose)
            {
                FillMarketOrders(_close, onClose: true);
                ClosePass();
            }
            CheckRiskLimits();
            _lastCloseEquity = Equity;
            SamplePath(4, _close);
            double size = Math.Abs(PositionSize);
            MaxContractsHeldAll = Math.Max(MaxContractsHeldAll, size);
            if (PositionSize > 0)
                MaxContractsHeldLong = Math.Max(MaxContractsHeldLong, size);
            if (PositionSize < 0)
                MaxContractsHeldShort = Math.Max(MaxContractsHeldShort, size);
        }

        /// <summary>
        /// The excursions of the bar's extremes (PyneCore lib/strategy _finalize_bar_pnl, measured on BINANCE:BTCUSDT 30m):
        /// each open trade from its own entry price with its entry fee counted (a long of 1 at 93761.9 with a low of 93500
        /// reports max_drawdown 308.78095 = 261.9 + 46.88095); strategy.max_drawdown from the highest realized equity (the
        /// initial capital at least; open profit never lifts it) down to the realized equity less the position's adverse
        /// mark against its average price; strategy.max_runup from the lowest equity at an entry fill up to the realized
        /// equity plus the favorable mark; each percent against the excursion's higher endpoint.
        /// </summary>
        private void UpdateExtremes(double high, double low)
        {
            double pv = _c.Symbol.PointValue, drawdownSum = 0, runupSum = 0;
            if (OpenTrades.Count > 0)
            {
                double avg = PositionAvgPrice;
                foreach (var t in OpenTrades)
                {
                    double hp = t.Size * (high - avg) * pv, lp = t.Size * (low - avg) * pv;
                    drawdownSum += -Math.Min(Math.Min(hp, lp), 0);
                    runupSum += Math.Max(Math.Max(hp, lp), 0);
                    double th = t.Size * (high - t.EntryPrice) * pv - t.EntryCommission, tl = t.Size * (low - t.EntryPrice) * pv - t.EntryCommission;
                    t.MaxDrawdown = Math.Max(t.MaxDrawdown, -Math.Min(Math.Min(th, tl), 0));
                    t.MaxRunup = Math.Max(t.MaxRunup, Math.Max(Math.Max(th, tl), 0));
                }
            }
            double realized = Settings.InitialCapital + NetProfit;
            _maxRealizedEquity = Math.Max(_maxRealizedEquity, realized);
            double peak = Math.Max(Settings.InitialCapital, _maxRealizedEquity);
            double dd = peak - realized + drawdownSum;
            MaxDrawdown = Math.Max(MaxDrawdown, dd);
            if (peak > 0)
                MaxDrawdownPercent = Math.Max(MaxDrawdownPercent, dd / peak * 100);
            double ru = realized + runupSum - _minEntryEquity;
            MaxRunup = Math.Max(MaxRunup, ru);
            double top = _minEntryEquity + ru;
            if (top > 0)
                MaxRunupPercent = Math.Max(MaxRunupPercent, ru / top * 100);
        }

        private void FillMarketOrders(double price, bool onClose)
        {
            RollDay();
            if (onClose)
                BarCloseMarginCheck();
            _barStartSize = PositionSize;
            _barStartEquity = EquityAt(price);
            _batchCloseFilled = false;
            _marginBatch = true;
            try
            {
                foreach (var o in _orders.Where(x => double.IsNaN(x.Limit) && double.IsNaN(x.Stop)).OrderBy(x => x.Seq).ToList())
                {
                    if (!_orders.Contains(o))
                        continue;
                    _orders.Remove(o);
                    Execute(o, Slip(price, o.Kind is OrderKind.Entry or OrderKind.Order ? o.Direction : -Math.Sign(PositionSize)));
                    if (o.Kind is OrderKind.Close or OrderKind.CloseAll)
                        _batchCloseFilled = true;
                }
            }
            finally
            {
                _marginBatch = false;
            }
        }

        // --- margin calls ------------------------------------------------------------------------------------------

        /// <summary>
        /// One margin checkpoint (PyneSys measured on TradingView, PyneCore lib/strategy _check_margin_call): the margin
        /// call at <paramref name="price"/>; when the leg ending here filled something (<paramref name="fillMark"/>) and
        /// nothing was liquidated at this price, the account is judged again with the position marked at that fill's
        /// price, liquidating here (a shortfall below one lot there liquidates nothing).
        /// </summary>
        /// <returns>Whether the call was deferred to the bar's close, which stops the bar's level walk.</returns>
        private bool CheckMarginCall(double price, bool forShort, bool atOpen = false, bool canDefer = true, double fillMark = double.NaN)
        {
            int fills = _fillCount;
            bool deferred = MarginCallAt(price, forShort, atOpen, canDefer, double.NaN);
            if (!double.IsNaN(fillMark) && !deferred && _fillCount == fills)
                MarginCallAt(price, forShort, true, false, fillMark);
            return deferred;
        }

        /// <summary>The price of the last fill since <paramref name="legFills"/> fills, NaN if none.</summary>
        private double LegFillMark(int legFills) => _fillCount != legFills ? _lastFillPrice : double.NaN;

        /// <summary>The lots per contract a margin call is sized in; without the symbol's lot one contract, unverified.</summary>
        private double MarginLotFactor()
        {
            double factor = LotFactor();
            if (!double.IsNaN(factor))
                return factor;
            _c.Unverified.Add("a margin call sized without the symbol's lot (syminfo.mincontract is not named in the bars file)");
            return 1;
        }

        /// <summary>
        /// TradingView's margin call at one checkpoint (PyneSys measured, PyneCore lib/strategy _margin_call_at): when
        /// the equity (initial capital, net profit and the position's open profit at the mark) does not cover the
        /// margin of the position at the mark, four times the shortfall in lots is liquidated, FIFO, at the checkpoint's
        /// price pushed by the slippage; a shortfall below one lot on a fractional-lot symbol closes one contract. From
        /// 1e7 of equity the comparison is in integer ticks (the margin rounded half up, from 1e10 ticks to a multiple
        /// of 10). A one-lot call at the bar's first extreme is deferred to the close when the account is short of
        /// margin at the close too. The liquidation arms the second stage for the bar's next checkpoint.
        /// </summary>
        private bool MarginCallAt(double price, bool forShort, bool atOpen, bool canDefer, double markPrice)
        {
            double size = PositionSize;
            if (OpenTrades.Count == 0 || (forShort ? size >= 0 : size <= 0))
                return false;
            double percent = forShort ? Settings.MarginShort : Settings.MarginLong;
            if (percent <= 0)
                return false;
            if (_marginStage2 is { } stage2)
            {
                _marginStage2 = null;
                if (stage2.Bar == _c.Bar && stage2.Short == forShort && MarginCallStage2(stage2, price, forShort))
                    return false;
            }
            double quantity = Math.Abs(size), pv = _c.Symbol.PointValue;
            double moneySpent = quantity * PositionAvgPrice * pv;
            double mark = double.IsNaN(markPrice) ? price : markPrice;
            double mvs = quantity * mark * pv;
            double openProfit = forShort ? moneySpent - mvs : mvs - moneySpent;
            double equity = Settings.InitialCapital + NetProfit + openProfit;
            double ratio = percent / 100, margin = MarginMoney(mvs * ratio, mark), available = equity - margin;
            double tick = _c.Symbol.MinTick;
            bool bigMargin = false;
            double equityTicks = 0, marginTicks = 0;
            if (equity >= 1e7 && tick > 0)
            {
                // PyneSys measured this comparison on BINANCE:BTCUSDT (a lot worth more than one unit); whether the
                // money ladder of a sub-unit lot applies here too is not measured: refused where the two disagree.
                bool fires = MarginTicks(mvs * ratio, equity, tick, out equityTicks, out marginTicks, out bigMargin);
                if (margin != mvs * ratio && fires != MarginTicks(margin, equity, tick, out _, out _, out _))
                    throw new PineNotSupportedException("a margin check of a lot worth less than one unit of the currency from 1e7 of equity");
                if (!fires)
                    return false;
            }
            else if (available >= 0)
                return false;
            double rfactor = MarginLotFactor();
            double coverLots = bigMargin
                ? Math.Max(0, Math.Truncate((marginTicks - equityTicks) * tick / ratio / (mark * pv) * rfactor))
                : Math.Truncate(Math.Abs(available / ratio) / (mark * pv) * rfactor);
            if (coverLots == 0 && !double.IsNaN(markPrice))
                return false;
            double lots, callSize;
            if (coverLots == 0 && rfactor > 1)
            {
                lots = 0;
                callSize = Math.Min(1.0, quantity);
            }
            else
            {
                lots = Math.Max(1, coverLots * 4);
                callSize = lots / rfactor;
            }
            callSize = Math.Min(callSize, quantity);
            if (!atOpen && canDefer && lots == 1 && price != _close)
            {
                double closeValue = quantity * _close * pv;
                double closeProfit = forShort ? moneySpent - closeValue : closeValue - moneySpent;
                if (Settings.InitialCapital + NetProfit + closeProfit - MarginMoney(closeValue * ratio, _close) < 0)
                {
                    RefuseOrderFillsMarginCall();
                    _deferredMarginCall = forShort;
                    return true;
                }
            }
            double deficit = bigMargin ? (marginTicks - equityTicks) * tick : -available;
            _marginStage2 = (_c.Bar, deficit, mark, forShort, OpenTrades.Select(x => (Math.Abs(x.Size), x.EntryPrice)).ToArray());
            FillMarginCall(callSize, Slip(price, forShort ? 1 : -1));
            return false;
        }

        /// <summary>
        /// A margin requirement as TradingView compares it with the equity: on its 10-significant-digit money ladder
        /// (half up) when one lot is worth less than one unit of the currency (pineforge engine source_margin_money,
        /// read for the rule). It reproduces TradingView's list of the pineforge probe
        /// anomaly-equity-mirror-strategy-equity-01: a long of all the equity at margin 100 (lot 0.0001 at about 1600)
        /// stays 0.00013 above its margin at every price, yet TradingView cuts one contract at the low 1606.17 of
        /// 2025-04-21 00:30Z, where the requirement 1000905.71571 rounds to 1000905.716 above the equity
        /// 1000905.71584, and at none of the probe's other checkpoints, where it rounds below.
        /// </summary>
        private double MarginMoney(double money, double price)
        {
            double factor = LotFactor();
            return !double.IsNaN(factor) && price * _c.Symbol.PointValue / factor < 1 ? Sig10(money) : money;
        }

        /// <summary>PyneSys' integer-tick margin comparison from 1e7 of equity (PyneCore lib/strategy _margin_call_at):
        /// the equity truncated to ticks against the margin rounded half up to a tick, from 1e10 ticks to a multiple
        /// of 10 ticks. Returns whether the margin call fires.</summary>
        private static bool MarginTicks(double margin, double equity, double tick, out double equityTicks, out double marginTicks, out bool bigMargin)
        {
            equityTicks = Math.Floor(equity / tick);
            marginTicks = margin / tick;
            bigMargin = marginTicks >= 1e10;
            marginTicks = bigMargin ? 10 * Math.Round(marginTicks / 10, MidpointRounding.ToEven) : Math.Floor(marginTicks + 0.5);
            return equityTicks < marginTicks;
        }

        /// <summary>
        /// The second stage of a margin call at the bar's next checkpoint (PyneSys measured, 848 of 848 margin-call
        /// bars, PyneCore lib/strategy _margin_call_stage2): the liquidated position's trades are walked FIFO, each
        /// trade's entry cost credited at its step and its gain at the first stage's price (net of the exit commission)
        /// one step later, up to the last step whose credit still fits in the first stage's deficit; the rest of the
        /// deficit is covered four times, sized at the first stage's price. No second stage when the first trade's cost
        /// alone exceeds the deficit.
        /// </summary>
        private bool MarginCallStage2((int Bar, double Deficit, double Price, bool Short, (double Qty, double Entry)[] Legs) stage2,
            double price, bool forShort)
        {
            if (OpenTrades.Count == 0)
                return false;
            double ratio = (forShort ? Settings.MarginShort : Settings.MarginLong) / 100, pv = _c.Symbol.PointValue;
            double c1 = stage2.Price, cum = 0, gainCur = 0, rest = stage2.Deficit;
            int k = 0;
            foreach (var (qty, entry) in stage2.Legs)
            {
                double cost = qty * entry * pv;
                if (stage2.Deficit - (cum + cost) - gainCur < 0)
                    break;
                cum += cost;
                double gainPrev = gainCur;
                double gain = qty * (forShort ? entry - c1 : c1 - entry) * pv;
                if (Settings.CommissionValue != 0)
                    gain -= Commission(qty, c1);
                gainCur += gain;
                k++;
                rest = stage2.Deficit - cum - gainPrev;
            }
            if (k == 0 || rest <= 0)
                return false;
            double rfactor = MarginLotFactor();
            double coverLots = Math.Truncate(rest / ratio / (c1 * pv) * rfactor);
            if (coverLots <= 0)
                return false;
            FillMarginCall(Math.Min(coverLots * 4 / rfactor, Math.Abs(PositionSize)), Slip(price, forShort ? 1 : -1));
            return true;
        }

        /// <summary>A margin-call liquidation: FIFO under close_entries_rule FIFO, comment "Margin call", no exit id.</summary>
        private void FillMarginCall(double size, double price)
        {
            RefuseOrderFillsMarginCall();
            // Under ANY TradingView cuts every open trade and keeps the call live for later trades (PyneCore
            // lib/strategy _fill_margin_call, _apply_mc_ghosts): not implemented.
            if (Settings.CloseEntriesRule == "ANY")
                throw new PineNotSupportedException("a margin call under close_entries_rule=\"ANY\"");
            if (_magnifying)
                throw new PineNotSupportedException("a margin call on a lower-timeframe bar of the bar magnifier (not measured)");
            if (MaxIntradayFilledOrders > 0)
                throw new PineNotSupportedException("a margin call with strategy.risk.max_intraday_filled_orders (whether it counts is not measured)");
            CloseQuantity(OpenTrades.ToList(), size, price, null, "Margin call");
        }

        /// <summary>
        /// The trading day of the strategy.risk rules: the exchange's calendar day of the bar's open (a chart bar of a
        /// day or more is a day by itself). TradingView's list of the pineforge probe
        /// cap-max-intraday-filled-orders-isolate-01 (BINANCE:ETHUSDT.P 15m, limit 5) closes the position at the fifth
        /// filled order of the UTC day 385 times of 385 and fills no sixth. A new day resets the filled-order count and
        /// takes the equity at the previous bar's close as the anchor of strategy.risk.max_intraday_loss and the day's
        /// equity of strategy.risk.max_cons_loss_days, which counts a day whose equity is below the previous day's as a
        /// loss day and resets on any other (PyneCore lib/strategy _roll_trading_day). The halt of max_cons_loss_days is
        /// not implemented: the run is refused when a wider count (a day within float noise of the previous one counts
        /// as a loss, an unchanged one does not) reaches the limit.
        /// </summary>
        private void RollDay()
        {
            long day = _c.Timeframe.IsDwm ? _c.Bar : (long)(_c.Local(_c.Bars.Time[_c.Bar]).Date - DateTime.UnixEpoch).TotalDays;
            if (day == _fillDay)
                return;
            bool first = _fillDay == long.MinValue;
            double equity = first ? Settings.InitialCapital : _lastCloseEquity;
            if (!first && MaxConsLossDays > 0)
            {
                bool loss = equity != _lastDayEquity && equity < _lastDayEquity + 1e-9 * Math.Abs(_lastDayEquity);
                _consLossDays = loss ? _consLossDays + 1 : 0;
                if (_consLossDays >= MaxConsLossDays && !PineAssumptions.Take("without the halt of strategy.risk.max_cons_loss_days"))
                    throw new PineNotSupportedException($"strategy.risk.max_cons_loss_days({MaxConsLossDays}) can be reached on bar {_c.Bar}; its halt is not implemented");
            }
            _lastDayEquity = equity;
            _dayAnchor = equity;
            _fillDay = day;
            _dayFills = 0;
        }

        /// <summary>
        /// The risk rules whose halt is not implemented; a run is refused as soon as a wider test than TradingView's can
        /// reach one of them, so a run that never reaches them is the run TradingView makes. Called before every close
        /// of trades (with the position before it), after every fill and at every bar's end, with the position marked
        /// at the bar's worse extreme.
        /// strategy.risk.max_drawdown halts trading at a closing fill whose equity, marked at the fill price, lies the
        /// limit below the realized peak (initial capital and the realized equity after closes; percent of that peak or
        /// money) and closes the rest (PyneCore lib/strategy _check_drawdown_at_fill, measured by PyneSys on
        /// CAPITALCOM:EURUSD 60m and BINANCE:BTCUSDT 30m); the wider test takes the highest realized equity ever seen
        /// as the peak. strategy.risk.max_intraday_loss halts the day when the equity on the bar's path or at its close
        /// lies the limit below the day's anchor (percent of the anchor or money; enforced while the anchor is
        /// positive; PyneCore _is_max_intraday_loss_breached, measured); the wider test ignores the sign of the anchor.
        /// </summary>
        private void CheckRiskLimits()
        {
            if (double.IsNaN(MaxDrawdownValue) && double.IsNaN(MaxIntradayLossValue))
                return;
            double worst = Math.Min(EquityAt(_high), EquityAt(_low));
            if (!double.IsNaN(MaxDrawdownValue))
            {
                _ddPeak = Math.Max(_ddPeak, Math.Max(Settings.InitialCapital, Settings.InitialCapital + NetProfit));
                double limit = MaxDrawdownInPercent ? _ddPeak * MaxDrawdownValue / 100 : MaxDrawdownValue;
                if (_ddPeak - worst >= limit * (1 - 1e-9) && !PineAssumptions.Take("without the halt of strategy.risk.max_drawdown"))
                    throw new PineNotSupportedException(string.Create(CultureInfo.InvariantCulture, $"strategy.risk.max_drawdown({MaxDrawdownValue}{(MaxDrawdownInPercent ? "%" : "")}) can be reached on bar {_c.Bar} (peak {_ddPeak}, equity down to {worst}); its halt is not implemented"));
            }
            if (!double.IsNaN(MaxIntradayLossValue))
            {
                double limit = MaxIntradayLossInPercent ? Math.Abs(_dayAnchor) * MaxIntradayLossValue / 100 : MaxIntradayLossValue;
                if (_dayAnchor - worst >= limit * (1 - 1e-9) && !PineAssumptions.Take("without the halt of strategy.risk.max_intraday_loss"))
                    throw new PineNotSupportedException(string.Create(CultureInfo.InvariantCulture, $"strategy.risk.max_intraday_loss({MaxIntradayLossValue}{(MaxIntradayLossInPercent ? "%" : "")}) can be reached on bar {_c.Bar} (day anchor {_dayAnchor}, equity down to {worst}); its halt is not implemented"));
            }
        }

        /// <summary>
        /// A script order filled (one order, also a reversal; PyneCore lib/strategy _fill_order counts_as_filled_order).
        /// The fill that brings the day's filled orders to strategy.risk.max_intraday_filled_orders cancels every
        /// pending order and closes the position at the fill's price, comment "Close Position (Max number of filled
        /// orders in one day)", a close that is no order of the count (TradingView's list of the pineforge probe
        /// cap-max-intraday-filled-orders-isolate-01: the reversal at the fifth fill opens a trade closed at its own
        /// price and time). An entry that filled beyond the bar's open in the position's favor closes at the bar's
        /// extreme in that direction (PyneCore _close_position_at_intraday_cap).
        /// </summary>
        private void Filled(double price, PendingOrder? o)
        {
            CheckRiskLimits();
            _dayFills++;
            if (!DayCapReached)
                return;
            // "Once the maximum number of filled orders is reached, all pending orders are cancelled, all open
            // positions are closed and no new orders can be placed until the end of the current trading session"
            // (reference manual, strategy.risk.max_intraday_filled_orders).
            _orders.Clear();
            _exits.Clear();
            if (PositionSize == 0)
                return;
            double close = price;
            if (o is { Kind: OrderKind.Entry or OrderKind.Order })
            {
                if (PositionSize > 0 && price > _open)
                    close = _high;
                else if (PositionSize < 0 && price < _open)
                    close = _low;
            }
            CloseQuantity(OpenTrades.ToList(), Math.Abs(PositionSize), close, null, "Close Position (Max number of filled orders in one day)");
        }

        /// <summary>
        /// The margin check at the bar's close after the script (PyneCore process_deferred_margin_call): a call deferred
        /// from the bar's first extreme, then the position at the close. It judges the position the price walk left,
        /// before the fills at the close, so with process_orders_on_close it runs before the bar's first such fill.
        /// </summary>
        private void BarCloseMarginCheck()
        {
            if (_barCloseMarginChecked)
                return;
            _barCloseMarginChecked = true;
            if (_deferredMarginCall is bool side)
            {
                _deferredMarginCall = null;
                CheckMarginCall(_close, side, atOpen: true);
            }
            if (OpenTrades.Count > 0)
                CheckMarginCall(_close, PositionSize < 0, atOpen: true);
        }

        /// <summary>
        /// With process_orders_on_close, the stop and limit entries and orders placed on this bar that the close has
        /// already reached fill at the close, after the script (PyneCore lib/strategy process_orders_at_close, measured;
        /// TradingView's list of the pineforge probe order-deferred-flip-pooc-cross-bar-01: a sell stop far above the
        /// market placed at 08:00 fills at that bar's close 1802.93, not at the next open): a stop at the close pushed by
        /// the slippage, a limit (and a stop-limit whose limit the close meets) at the close; a stop-limit whose limit the
        /// close does not meet waits as a limit. The fills are margined like those at the open.
        /// </summary>
        private void ClosePass()
        {
            double c = _close;
            _barStartSize = PositionSize;
            _barStartEquity = EquityAt(c);
            _batchCloseFilled = false;
            _marginBatch = true;
            try
            {
                foreach (var o in _orders.Where(x => x.Bar == _c.Bar && x.Kind is OrderKind.Entry or OrderKind.Order
                    && (!double.IsNaN(x.Stop) || !double.IsNaN(x.Limit))).OrderBy(x => x.Seq).ToList())
                {
                    if (!_orders.Contains(o))
                        continue;
                    if (!double.IsNaN(o.Stop) && !o.StopTriggered)
                    {
                        if (o.Direction > 0 ? c < o.Stop : c > o.Stop)
                            continue;
                        if (double.IsNaN(o.Limit))
                        {
                            _orders.Remove(o);
                            Execute(o, Slip(c, o.Direction));
                        }
                        else if (o.Direction > 0 ? o.Limit >= c : o.Limit <= c)
                        {
                            _orders.Remove(o);
                            Execute(o, c);
                        }
                        else
                            o.StopTriggered = true;
                    }
                    else if (o.Direction > 0 ? c <= o.Limit : c >= o.Limit)
                    {
                        _orders.Remove(o);
                        Execute(o, c);
                    }
                }
            }
            finally
            {
                _marginBatch = false;
            }
            CloseExits(c);
        }

        /// <summary>
        /// With process_orders_on_close, a strategy.exit the script called on this bar whose stop or limit the close has
        /// already reached closes its slice at the close (PyneCore lib/strategy process_orders_at_close, the exit
        /// candidates after the entries): a stop at the close pushed by the slippage, a limit at the close; the
        /// trailing part is not judged there. TradingView's list of the pineforge probe cap-gatekeeper-intraday-risk-01:
        /// a long's stop placed on a bar closing at 2089.31, below the stop, exits at 2089.30 on that bar, not at the
        /// next open.
        /// </summary>
        private void CloseExits(double c)
        {
            foreach (var e in _exits.Values.Where(x => x.LastCallBar == _c.Bar).OrderBy(x => x.Seq).ToList())
            {
                foreach (var group in OpenTrades.GroupBy(t => t.EntryId).ToList())
                {
                    int position = group.First().Position;
                    if (e.FromEntry is not null && e.FromEntry != group.Key || e.Done.Contains(position)
                        || e.LastCall < _closedAt.GetValueOrDefault(group.Key)
                        || e.Reserved.TryGetValue(position, out var slice) && slice.Qty <= 0)
                        continue;
                    double size = group.Sum(t => t.Size);
                    if (size == 0)
                        continue;
                    int dir = Math.Sign(size);
                    double avg = group.Sum(t => t.EntryPrice * Math.Abs(t.Size)) / Math.Abs(size);
                    double tick = _c.Symbol.MinTick;
                    double tp = !double.IsNaN(e.LimitPrice) ? PriceRound(e.LimitPrice, dir)
                        : !double.IsNaN(e.ProfitTicks) ? PriceRound(avg + dir * e.ProfitTicks * tick, dir) : double.NaN;
                    double sl = !double.IsNaN(e.StopPrice) ? PriceRound(e.StopPrice, -dir)
                        : !double.IsNaN(e.LossTicks) ? PriceRound(avg - dir * e.LossTicks * tick, -dir) : double.NaN;
                    if (!double.IsNaN(sl) && (dir > 0 ? c <= sl : c >= sl))
                        ExitFill(e, group.Key, position, Slip(c, -dir), e.CommentLoss ?? e.Comment);
                    else if (!double.IsNaN(tp) && (dir > 0 ? c >= tp : c <= tp))
                        ExitFill(e, group.Key, position, c, e.CommentProfit ?? e.Comment);
                }
            }
        }

        private double EquityAt(double price) => Settings.InitialCapital + NetProfit + OpenTrades.Sum(t => TradeProfit(t, price));

        /// <summary>
        /// Whether a position of <paramref name="qty"/> held in direction <paramref name="dir"/> cannot be margined at
        /// <paramref name="price"/> against <paramref name="equity"/> (PyneSys measured on TradingView, PyneCore
        /// lib/strategy _entry_exceeds_margin_after_fill): below 1e7 of equity the margin may not exceed the equity by
        /// more than float noise; from 1e7 up the integer tick count of the margin is compared with the equity rounded
        /// to a tick.
        /// </summary>
        private bool ExceedsMargin(int dir, double qty, double price, double equity) => ExceedsMargin(dir, qty, price, equity, false);

        /// <summary><see cref="ExceedsMargin(int, double, double, double)"/> against the equity at
        /// <paramref name="price"/>, summed over the open trades only when a margin applies (a script whose orders stack
        /// thousands of open trades summed them for every order).</summary>
        private bool ExceedsMarginAtPrice(int dir, double qty, double price) => ExceedsMargin(dir, qty, price, 0, true);

        private bool ExceedsMargin(int dir, double qty, double price, double equity, bool equityAtPrice)
        {
            double percent = dir < 0 ? Settings.MarginShort : Settings.MarginLong;
            if (percent <= 0 || qty <= 1e-12)
                return false;
            if (equityAtPrice)
                equity = EquityAt(price);
            double needed = qty * price * _c.Symbol.PointValue * percent / 100;
            double tick = _c.Symbol.MinTick;
            if (equity >= 1e7 && tick > 0)
                return Math.Floor(equity / tick + 0.5) < Math.Floor(needed / tick);
            return needed - equity > Math.Abs(equity) * 1e-11;
        }

        private double Slip(double price, int direction) =>
            Settings.SlippageTicks == 0 || direction == 0 ? price : price + direction * Settings.SlippageTicks * _c.Symbol.MinTick;

        /// <summary>Fills every stop, limit and exit order the price crosses moving from a to b, in the order it
        /// reaches them.</summary>
        private void Walk(double a, double b)
        {
            // The segment keeps its direction after a fill, also one at its end (a second stop on the bar's low).
            bool up = b >= a;
            for (int guard = 0; guard < 1000; guard++)
            {
                var next = NextTrigger(a, b, up);
                if (next is null)
                    return;
                var (price, action, level) = next.Value;
                action(price);
                // The price goes on from the level the order triggered at; the slippage only moves the fill (TradingView's
                // list of the pineforge probe bracket-compass-partial-ladder-01, slippage 1: two exits sharing a stop
                // fill on the same bar).
                a = level;
            }
            throw new PineRuntimeException("strategy: too many fills on one bar");
        }

        private (double Price, Action<double> Fill, double Level)? NextTrigger(double a, double b, bool up)
        {
            double bestDistance = double.PositiveInfinity;
            (double, Action<double>, double)? best = null;
            void Consider(double level, double fillPrice, Action<double> fill)
            {
                if (double.IsNaN(level))
                    return;
                bool inside = up ? level >= a && level <= b : level <= a && level >= b;
                if (!inside)
                    return;
                double d = Math.Abs(level - a);
                if (d < bestDistance)
                {
                    bestDistance = d;
                    best = (fillPrice, fill, level);
                }
            }
            // Under the magnifier a lower-timeframe bar's open is an open too, but a fill there is a plain fill at that
            // price: neither the gap's quantity nor its margin check (PyneCore's leg start clamp; its gaps are the
            // chart bar's open only).
            bool atOpen = a == _legOpen, gapFill = !_magnifying;
            // A sell stop exactly at the open fills after a buy stop there, whichever the script placed first and
            // whichever way the bar moves first (TradingView's list of the pineforge probe order-dual-stop-open-tie-01:
            // 392 of 392 bars opening on both stops filled the buy first).
            foreach (var o in _orders.OrderBy(x => atOpen && x.Direction < 0 && x.Stop == a && !x.StopTriggered ? 1 : 0).ThenBy(x => x.Seq))
            {
                if (!double.IsNaN(o.Stop) && !o.StopTriggered)
                {
                    // A buy stop triggers when the price rises to it, a sell stop when it falls to it; at the open a
                    // gap past the stop fills at the open.
                    bool hit = o.Direction > 0 ? (atOpen && a >= o.Stop) || up && o.Stop <= b && o.Stop >= a
                                               : (atOpen && a <= o.Stop) || !up && o.Stop >= b && o.Stop <= a;
                    if (hit)
                    {
                        bool gapped = atOpen && (o.Direction > 0 ? a >= o.Stop : a <= o.Stop);
                        double level = gapped ? a : o.Stop;
                        var order = o;
                        Consider(level, level, p =>
                        {
                            if (double.IsNaN(order.Limit))
                            {
                                _orders.Remove(order);
                                Execute(order, Slip(p, order.Direction), gapped && gapFill);
                            }
                            else if (order.Direction > 0 ? order.Limit >= p : order.Limit <= p)
                            {
                                // A stop-limit whose limit is marketable where its stop triggers fills there as a limit
                                // order, without slippage (PyneCore lib/strategy _trigger_stop_limit, measured;
                                // TradingView's list of the pineforge probe order-harbor-stop-limit-01: a buy stop at
                                // 1820.00 with its limit at 1822.78 and slippage 1 fills at 1820.00).
                                _orders.Remove(order);
                                Execute(order, p, gapped && gapFill);
                            }
                            else
                                order.StopTriggered = true;
                        });
                    }
                }
                else if (!double.IsNaN(o.Limit))
                {
                    bool hit = o.Direction > 0 ? (atOpen && a <= o.Limit) || !up && o.Limit >= b && o.Limit <= a
                                               : (atOpen && a >= o.Limit) || up && o.Limit <= b && o.Limit >= a;
                    if (hit)
                    {
                        bool gapped = atOpen && (o.Direction > 0 ? a <= o.Limit : a >= o.Limit);
                        double level = gapped ? a : o.Limit;
                        var order = o;
                        Consider(level, level, p =>
                        {
                            _orders.Remove(order);
                            Execute(order, p, gapped && gapFill);
                        });
                    }
                }
            }
            // The open trades per entry id, in the order of their first trade, built once: an exit bound to an entry id
            // (from_entry) is checked against that id's trades only, and an exit whose id has none is passed over. The
            // exits and groups are visited in the same order as by checking every exit against every group, so a tie
            // goes to the same one; a script that names every entry and exit anew keeps one exit per signal, since an
            // exit stays after its position closed (758c5b9830b1: 342 to 406 s on SPY 1D when every exit went through every
            // group, 7.3 s now).
            // Without an exit order nothing below can trigger: the grouping is skipped (a strategy that only adds
            // entries keeps thousands of open trades, and grouping them on every call of a bar's walk was most of its
            // run time).
            if (OpenTrades.Count == 0 || _exits.Count == 0)
                return best;
            var groups = OpenTrades.GroupBy(t => t.EntryId).ToList();
            var byEntry = new Dictionary<string, IGrouping<string, StrategyTrade>>(StringComparer.Ordinal);
            foreach (var g in groups)
                if (g.Key is not null)
                    byEntry[g.Key] = g;
            foreach (var e in _exits.Values.Where(x => x.FromEntry is null || byEntry.ContainsKey(x.FromEntry)).OrderBy(x => x.Seq))
            {
                foreach (var group in e.FromEntry is null ? groups : new List<IGrouping<string, StrategyTrade>> { byEntry[e.FromEntry] })
                {
                    // An exit covers a position of its entry id when the script called it after the id's previous
                    // position was closed: a position that closes takes the exits bound to it along (PyneCore
                    // lib/strategy _drop_binding, measured on TradingView), and a call made while the id is flat waits
                    // for its next fill.
                    int position = group.First().Position;
                    if (e.FromEntry is not null && e.FromEntry != group.Key || e.Done.Contains(position)
                        || e.LastCall < _closedAt.GetValueOrDefault(group.Key)
                        || e.Reserved.TryGetValue(position, out var slice) && slice.Qty <= 0)
                        continue;
                    var trades = group.ToList();
                    double size = trades.Sum(t => t.Size);
                    if (size == 0)
                        continue;
                    int dir = Math.Sign(size);
                    double avg = trades.Sum(t => t.EntryPrice * Math.Abs(t.Size)) / Math.Abs(size);
                    double tick = _c.Symbol.MinTick;
                    // On the tick grid: the target away from the position's side, the stop toward it (PyneCore
                    // lib/strategy exit() and _resolve_tick_exit).
                    double tp = !double.IsNaN(e.LimitPrice) ? PriceRound(e.LimitPrice, dir)
                        : !double.IsNaN(e.ProfitTicks) ? PriceRound(avg + dir * e.ProfitTicks * tick, dir) : double.NaN;
                    double sl = !double.IsNaN(e.StopPrice) ? PriceRound(e.StopPrice, -dir)
                        : !double.IsNaN(e.LossTicks) ? PriceRound(avg - dir * e.LossTicks * tick, -dir) : double.NaN;
                    // The trailing stop: a gap at the open is judged against the stop carried into the bar, a crossing
                    // on the way against the stop the move so far ratcheted (the price moving the position's way never
                    // reaches its own trailing stop).
                    bool armed = e.Trail.TryGetValue(group.Key, out var trailState) && trailState.Active;
                    var (carried, ratcheted) = TrailStop(e, group.Key, dir, avg, a, b);
                    double slOpen = Tighter(sl, carried, dir), slPath = Tighter(sl, ratcheted, dir);
                    string key = group.Key;
                    var exit = e;
                    if (armed && atOpen && IsTrailing(e) && e.TrailOffset == 0)
                    {
                        // Armed with an offset of 0, the stop is the water mark itself: the next price either sets a new
                        // mark, which is the stop, or lies past it, so it fills at the open (TradingView's list of the
                        // pineforge probe bracket-exit-stop-limit-trail-same-bar-01: a short armed at its issue bar's
                        // close 1908.41 fills at the next open 1908.4).
                        Consider(a, Slip(a, -dir), p => ExitFill(exit, key, position, p, exit.CommentTrailing ?? exit.Comment));
                    }
                    else if (!armed && IsTrailing(e) && e.TrailOffset == 0)
                    {
                        // With an offset of 0 the stop sits on the water mark, so the trail fills where it arms: at the
                        // activation tick, or at the open of a bar opening beyond it (PyneCore lib/strategy
                        // _process_trailing_stop).
                        double activation = TrailActivation(e, dir, avg);
                        bool beyond = atOpen && (dir > 0 ? a >= activation : a <= activation);
                        bool reach = dir > 0 ? up && activation >= a && activation <= b : !up && activation <= a && activation >= b;
                        if (beyond || reach)
                        {
                            double level = beyond ? a : activation;
                            Consider(level, Slip(level, -dir), p => ExitFill(exit, key, position, p, exit.CommentTrailing ?? exit.Comment));
                        }
                    }
                    if (!double.IsNaN(tp))
                    {
                        bool hit = dir > 0 ? (atOpen && a >= tp) || up && tp <= b && tp >= a : (atOpen && a <= tp) || !up && tp >= b && tp <= a;
                        if (hit)
                        {
                            double level = atOpen && (dir > 0 ? a >= tp : a <= tp) ? a : tp;
                            Consider(level, level, p => ExitFill(exit, key, position, p, exit.CommentProfit ?? exit.Comment));
                        }
                    }
                    bool gap = atOpen && !double.IsNaN(slOpen) && (dir > 0 ? a <= slOpen : a >= slOpen);
                    bool cross = !double.IsNaN(slPath) && (dir > 0 ? !up && slPath >= b && slPath <= a : up && slPath <= b && slPath >= a);
                    if (gap || cross)
                    {
                        double level = gap ? a : slPath;
                        bool trailing = gap ? !double.IsNaN(carried) && slOpen == carried : !double.IsNaN(ratcheted) && slPath == ratcheted;
                        string? comment = trailing ? exit.CommentTrailing ?? exit.Comment : exit.CommentLoss ?? exit.Comment;
                        Consider(level, Slip(level, -dir), p => ExitFill(exit, key, position, p, comment));
                    }
                }
            }
            return best;
        }

        private static double Tighter(double stop, double trail, int dir) =>
            double.IsNaN(trail) ? stop : double.IsNaN(stop) || (dir > 0 ? trail > stop : trail < stop) ? trail : stop;

        /// <summary>The trailing stop of an exit for one entry before and after the move from a to b (na while not
        /// active): the water mark rides the price's best for the position, the stop is the mark less the offset in
        /// ticks, on the tick grid (PyneCore lib/strategy _process_trailing_stop, round_to_mintick).</summary>
        private (double Carried, double Ratcheted) TrailStop(ExitOrder e, string entry, int dir, double avg, double a, double b)
        {
            if (!IsTrailing(e))
                return (double.NaN, double.NaN);
            e.Trail.TryGetValue(entry, out var state);
            double carried = state.Active ? TrailLevel(e, state.Best, dir) : double.NaN;
            double activation = TrailActivation(e, dir, avg);
            double extreme = dir > 0 ? Math.Max(a, b) : Math.Min(a, b);
            if (Settings.TrailOnClosedBars && e.TrailOffset > 0)
            {
                e.TrailNext[entry] = (dir, activation, !e.TrailNext.TryGetValue(entry, out var next) || (dir > 0 ? extreme > next.Best : extreme < next.Best) ? extreme : next.Best);
                return (carried, carried);
            }
            if (!state.Active)
            {
                if (dir > 0 ? extreme >= activation : extreme <= activation)
                    state = (true, extreme);
            }
            else if (dir > 0 ? extreme > state.Best : extreme < state.Best)
                state.Best = extreme;
            e.Trail[entry] = state;
            return (carried, state.Active ? TrailLevel(e, state.Best, dir) : double.NaN);
        }

        /// <summary>[CLOSED-TRAIL] A bar of the walk has ended: the trailing stops take over what it reached.</summary>
        private void SettleTrails()
        {
            if (!Settings.TrailOnClosedBars)
                return;
            foreach (var e in _exits.Values)
            {
                if (e.TrailNext.Count == 0)
                    continue;
                foreach (var (entry, next) in e.TrailNext)
                {
                    e.Trail.TryGetValue(entry, out var state);
                    if (!state.Active)
                    {
                        if (next.Dir > 0 ? next.Best >= next.Activation : next.Best <= next.Activation)
                            state = (true, next.Best);
                    }
                    else if (next.Dir > 0 ? next.Best > state.Best : next.Best < state.Best)
                        state.Best = next.Best;
                    e.Trail[entry] = state;
                }
                e.TrailNext.Clear();
            }
        }

        private double TrailLevel(ExitOrder e, double best, int dir) =>
            P.math_round_to_mintick(_c, best - dir * e.TrailOffset * _c.Symbol.MinTick);

        private void ExitFill(ExitOrder e, string entryId, int position, double price, string? comment)
        {
            long legs = _legs;
            ExitFillOrder(e, entryId, position, price, comment);
            if (_legs != legs)
                Filled(price, null);
        }

        private void ExitFillOrder(ExitOrder e, string entryId, int position, double price, string? comment)
        {
            var trades = OpenTrades.Where(t => t.EntryId == entryId).ToList();
            double total = Math.Abs(trades.Sum(t => t.Size));
            if (!e.Reserved.ContainsKey(position))
                Reserve(e, entryId, position);
            double qty = Math.Min(e.Reserved[position].Qty, total);
            e.Done.Add(position);
            e.Trail.Remove(entryId);
            e.TrailNext.Remove(entryId);
            CloseQuantity(trades, qty, price, e.Id, comment);
        }

        /// <summary>Fills an order at the price. A default-sized stop or limit order buys its frozen budget at the fill
        /// price, or at the price it would have executed at when it was placed if the open gapped through it
        /// (<paramref name="gapped"/>; PyneCore lib/strategy _resolve_deferred_qty, measured on TradingView).</summary>
        private void Execute(PendingOrder o, double price, bool gapped = false)
        {
            // strategy.risk.max_intraday_filled_orders: once the day's filled orders reach the limit an entry or
            // strategy.order does not fill (it is dropped); closes and exits still do.
            if (DayCapReached && o.Kind is OrderKind.Entry or OrderKind.Order)
                return;
            // Every booked fill sits on the tick grid (PyneCore lib/strategy _fill_order and _tick_snap); the close at the
            // intraday cap judges the order's own price, before the snap, against the bar's open (PyneCore
            // _close_position_at_intraday_cap gets the price _fill_order snaps only inside: a market entry at an open
            // of 1805.62 books 1805.6200000000001 and is no fill beyond the open, TradingView's list of the pineforge
            // probe cap-max-intraday-filled-orders-isolate-01).
            double raw = price;
            price = TickSnap(price);
            long legs = _legs;
            ExecuteOrder(o, price, gapped);
            if (_legs != legs)
                Filled(raw, o);
        }

        private void ExecuteOrder(PendingOrder o, double price, bool gapped)
        {
            switch (o.Kind)
            {
                case OrderKind.Close:
                {
                    var trades = OpenTrades.Where(t => t.EntryId == o.Id).ToList();
                    CloseQuantity(trades, CloseQty(o, Math.Abs(trades.Sum(t => t.Size))), price, o.Id, o.Comment);
                    return;
                }
                case OrderKind.CloseAll:
                    // The quantity seen when placed, at most what is still open; a position that went flat or reversed
                    // since is not touched (PyneCore lib/strategy _process_order clamps a close to flat).
                    if (PositionSize != 0 && Math.Sign(PositionSize) != o.Direction)
                        CloseQuantity(OpenTrades.ToList(), Math.Min(o.Qty, Math.Abs(PositionSize)), price, "Close position order", o.Comment);
                    return;
            }
            double qtyOrder = o.Qty, flipExtra = o.FlipExtra;
            bool reversalOnly = false;
            if (!double.IsNaN(o.BudgetMoney))
            {
                // A default-sized stop or limit order: its quantity from the money frozen when it was placed at the price
                // it fills at, judged again by TradingView's big-money sizing judgment (PyneCore lib/strategy
                // _resolve_deferred_qty). What oca.reduce fills took off comes off the whole order first: a reduction
                // larger than the money-sized part eats into the reversal the order froze (PyneSys measured on
                // BINANCE:ETHUSDT.P 15m), which then still fills.
                double sizing = gapped ? o.BudgetPrice : price, unit = UnitCost(sizing);
                qtyOrder = MoneyQty(o.BudgetMoney, unit) - o.OcaReduced;
                if (o.OcaReduced > 0 && qtyOrder <= 1e-12)
                {
                    flipExtra = Math.Max(flipExtra + Math.Min(qtyOrder, 0), 0);
                    qtyOrder = 0;
                    reversalOnly = o.Kind == OrderKind.Entry && flipExtra > 1e-12;
                }
                else if (qtyOrder > 1e-12)
                    qtyOrder = JudgeMoney(qtyOrder, o.BudgetMoney, unit, sizing, false);
                // PyneCore still fills the reversal such an order froze when its own part resolves to no quantity
                // (zero lots, or rejected by the judgment); that is not measured.
                if (!reversalOnly && qtyOrder <= 1e-12 && flipExtra > 1e-12 && o.Kind == OrderKind.Entry)
                    throw new PineNotSupportedException("a default-sized stop or limit entry against the position that resolves to no quantity at its fill (whether its reversal fills is not measured)");
            }
            // An explicit entry quantity below one lot is zero lots and still reverses: it closes the opposite position
            // and opens nothing (PyneSys measured on BINANCE:BTCUSDT 30m and CAPITALCOM:EURUSD 60m, PyneCore lib/strategy
            // entry()); every other order of no quantity does nothing.
            bool closingLeg = o.Kind == OrderKind.Entry && (double.IsNaN(o.BudgetMoney) || reversalOnly);
            if (double.IsNaN(qtyOrder) || qtyOrder <= 1e-12 && !closingLeg)
                return;
            qtyOrder = Math.Max(qtyOrder, 0);
            double position = PositionSize;
            double traded;
            if (o.Kind == OrderKind.Entry)
            {
                // The order's quantity nets into the position (PyneCore lib/strategy _process_order): a market entry
                // adds the opposite position at the fill, a stop or limit entry the reversal it froze when it was
                // placed, a modified one nothing. A market entry passes the pyramiding gate again at the fill; a stop or
                // limit entry that passed it when placed fills whenever it triggers (measured: of two long stops placed
                // while flat with pyramiding=1, the second fills with the first open, 529 of 529).
                bool priced = !double.IsNaN(o.Limit) || !double.IsNaN(o.Stop);
                if (!priced && position * o.Direction > 0
                    && OpenTrades.Select(t => t.EntryId + "#" + t.EntryBar).Distinct().Count() >= Settings.Pyramiding)
                    return;
                double flip = priced ? flipExtra : !o.SkipFlip && position * o.Direction < 0 ? Math.Abs(position) : 0;
                traded = qtyOrder + flip;
                if (traded <= 1e-12)
                    return;
                if (!MaxPositionFits(position, o.Direction, traded, flip != 0, out double allowed))
                    return;
                if (allowed < traded)
                {
                    qtyOrder = allowed;
                    traded = allowed;
                }
                // An entry filling at the open (a market order or one the open gapped through) or in the close pass is
                // rejected whole when the position it leaves cannot be margined at its fill price; TradingView fills it
                // (and its margin call trims it) when it reverses the bar-start position after a same-batch close, or
                // when it fits against the bar-start position and only a same-bar fill pushed it over (PyneCore
                // lib/strategy _process_at_bar_open, measured). Intrabar stop and limit entries are not judged at the fill.
                if ((_marginBatch || gapped) && ExceedsMarginAtPrice(o.Direction, Math.Abs(position + o.Direction * traded), price))
                {
                    bool reversalLeg = _batchCloseFilled && _barStartSize != 0 && o.Direction == -Math.Sign(_barStartSize);
                    bool stacks = position != _barStartSize
                        && !ExceedsMargin(o.Direction, Math.Abs(_barStartSize + o.Direction * traded), price, _barStartEquity);
                    if (!reversalLeg && !stacks)
                        return;
                }
                if (position * o.Direction < 0)
                {
                    // The opening part; computed so that a reversal of exactly the open position opens the order's own
                    // quantity without rounding dirt.
                    double opening = qtyOrder + (flip - Math.Abs(position));
                    double closing = opening > 0 ? Math.Abs(position) : Math.Abs(position) + opening;
                    // Both parts of a reversal are one TradingView order and book one commission over its whole quantity.
                    _pool = new CommissionPool { OrderQty = opening > 1e-12 ? (Cash.Exact(closing) + Cash.Exact(opening)).ToDouble() : 0 };
                    CloseQuantity(OpenTrades.ToList(), closing, price, o.Id, o.Comment);
                    if (opening > 1e-12)
                        Open(o.Id, o.Direction * opening, price, o.Comment);
                    _pool = null;
                }
                else
                    Open(o.Id, o.Direction * (qtyOrder + flip), price, o.Comment);
            }
            else
            {
                // strategy.order: no reversal and no pyramiding rule; it changes the position by its quantity.
                if (!MaxPositionFits(position, o.Direction, qtyOrder, false, out double allowed))
                    return;
                qtyOrder = Math.Min(qtyOrder, allowed);
                double remaining = qtyOrder;
                traded = qtyOrder;
                // It is margined at every fill that opens exposure, from flat, stacked or as a net flip: rejected whole
                // when the position it leaves cannot be margined, unless it fits against the bar-start position (PyneSys
                // measured on TradingView, 512 cycles each, PyneCore lib/strategy _process_order).
                double after = position + o.Direction * qtyOrder;
                bool opens = position * o.Direction >= 0 || Math.Abs(after) > 1e-12 && Math.Sign(after) != Math.Sign(position);
                if (opens && ExceedsMarginAtPrice(o.Direction, Math.Abs(after), price)
                    && (position == _barStartSize || ExceedsMargin(o.Direction, Math.Abs(_barStartSize + o.Direction * qtyOrder), price, _barStartEquity)))
                    return;
                // One order, one commission over its quantity, also when it turns the position over.
                _pool = new CommissionPool();
                if (position * o.Direction < 0)
                {
                    double close = Math.Min(Math.Abs(position), remaining);
                    if (remaining - close > 1e-12)
                        _pool.OrderQty = (Cash.Exact(close) + Cash.Exact(remaining - close)).ToDouble();
                    CloseQuantity(OpenTrades.ToList(), close, price, o.Id, o.Comment);
                    remaining -= close;
                }
                if (remaining > 1e-12)
                    Open(o.Id, o.Direction * remaining, price, o.Comment);
                _pool = null;
            }
            // An OCA group is the pair of name and type (PyneSys measured on TradingView, PyneCore lib/strategy
            // _cancel_oca_group): an oca.cancel fill cancels the group's other orders; an oca.reduce fill takes its
            // quantity off each of them and cancels those it takes to zero (_reduce_oca_group; TradingView's list of the
            // pineforge probe oca-raw-strategy-order-reduce-01: the stop of a filled take profit never opens a position).
            if (o.OcaName is not null && o.OcaType == "cancel")
                _orders.RemoveAll(x => x.OcaName == o.OcaName && x.OcaType == "cancel");
            else if (o.OcaName is not null && o.OcaType == "reduce")
                foreach (var x in _orders.Where(x => x != o && x.OcaName == o.OcaName && x.OcaType == "reduce").ToList())
                {
                    if (!double.IsNaN(x.BudgetMoney))
                        x.OcaReduced += traded;
                    else if (x.Qty - traded > 1e-12)
                        x.Qty -= traded;
                    else
                        _orders.Remove(x);
                }
        }

        /// <summary>
        /// strategy.risk.max_position_size at an entry's or strategy.order's fill (PyneCore lib/strategy
        /// _adjust_for_max_position_size): an order that would leave a larger position is cut to the room left and
        /// dropped when there is none (TradingView's list of the pineforge probe cap-risk-gates-allow-max-intraday-01,
        /// limit 2: the third long of one each never fills). Cutting a reversal, or an order turning the position
        /// over, is not measured: refused. False when the order is dropped; <paramref name="allowed"/> is the quantity
        /// it may trade.
        /// </summary>
        private bool MaxPositionFits(double position, int direction, double traded, bool reverses, out double allowed)
        {
            allowed = traded;
            if (double.IsNaN(MaxPositionSize) || Math.Abs(position + direction * traded) <= MaxPositionSize + 1e-12)
                return true;
            if (reverses || position * direction < 0)
                throw new PineNotSupportedException("strategy.risk.max_position_size cutting an order against the position (not measured)");
            allowed = MaxPositionSize - Math.Abs(position);
            return allowed > 1e-12;
        }

        /// <summary>The quantity of a default-sized entry filling at the price now (strategy.default_entry_qty).</summary>
        public double DefaultQty(double price)
        {
            if (Settings.DefaultQtyType is not ("cash" or "percent_of_equity"))
                return LotFloor(Settings.DefaultQtyValue);
            double money = BudgetMoney(), unit = UnitCost(price), qty = MoneyQty(money, unit), factor = LotFactor();
            // Whether TradingView's big-money sizing judgment applies to the function is not measured (PyneCore does not
            // apply it): a quantity the judgment could change is refused.
            double tick = _c.Symbol.MinTick;
            if (money >= GateMoneyLow && qty > 0 && !double.IsNaN(factor) && tick > 0)
            {
                double lots = Math.Round(qty * factor);
                if (!TickIsCent(tick))
                    RefuseNearLotBoundary(money, lots, factor, unit, "strategy.default_entry_qty()");
                else if (Gated(lots, money, unit, price, factor) != qty)
                    throw new PineNotSupportedException("strategy.default_entry_qty() from 9e6 of money whose quantity TradingView's big-money sizing judgment changes (whether the function applies the judgment is not measured)");
            }
            return qty;
        }

        /// <summary>The commission of a fill of <paramref name="qty"/> at <paramref name="price"/> by the strategy's
        /// commission_type and commission_value (a host estimating the cost of closing uses it too).</summary>
        public double Commission(double qty, double price)
        {
            return Settings.CommissionType switch
            {
                "cash_per_contract" => Math.Abs(qty) * Settings.CommissionValue,
                "cash_per_order" => Settings.CommissionValue,
                _ => Math.Abs(qty) * price * _c.Symbol.PointValue * Settings.CommissionValue / 100,
            };
        }

        /// <summary>The commission booking of one TradingView order (PyneCore lib/strategy comm_booking): the quantities of
        /// its fills, the amount booked so far and, for a reversal, the order's whole quantity.</summary>
        private sealed class CommissionPool
        {
            public Cash.Dec QtySum = new Cash.Dec(0, 0);
            public readonly List<double> Legs = new List<double>();
            public double Booked;
            public double OrderQty;
        }

        // The pool of the order being filled; null between orders (a fill outside a pooled order books on its own).
        private CommissionPool? _pool;

        /// <summary>
        /// The commission a fill of <paramref name="qty"/> books (PyneCore lib/strategy _book_commission,
        /// _book_flat_commission and _apply_booking, measured on TradingView): ONE commission per order over the order's
        /// quantity, rounded on the cash grid (<see cref="Cash.Round10"/>); a percent rate is the exact decimal price ×
        /// percent / 100 (times the point value), a fee per contract the value × quantity, a flat fee the value. An
        /// order of several fills (a reversal, an exit of several trades) splits its rounded total over its fills by their
        /// exact lot counts, each share rounded on the grid, and each fill books the difference to what its earlier fills
        /// booked. A single fill books the rounded total.
        /// </summary>
        private double BookCommission(double qty, double price)
        {
            var pool = _pool ?? new CommissionPool();
            pool.QtySum = pool.QtySum + Cash.Exact(qty);
            pool.Legs.Add(qty);
            double qtyTotal = pool.OrderQty != 0 ? pool.OrderQty : pool.QtySum.ToDouble();
            double value = Settings.CommissionValue, total;
            switch (Settings.CommissionType)
            {
                case "cash_per_order":
                    total = Cash.Round10(value);
                    break;
                case "cash_per_contract":
                    total = Cash.Round10(value * qtyTotal);
                    break;
                default:
                    double rate = Cash.PercentRate(price, value);
                    if (_c.Symbol.PointValue != 1)
                        rate *= _c.Symbol.PointValue;
                    total = Cash.Round10(rate * qtyTotal);
                    break;
            }
            double target;
            if (pool.Legs.Count == 1 && pool.Legs[0] == qtyTotal)
                target = total;
            else
            {
                bool units = InUnits(qtyTotal) && pool.Legs.All(InUnits);
                var whole = Lots(qtyTotal, units);
                var sum = new Cash.Dec(0, 0);
                foreach (double leg in pool.Legs)
                    sum = sum + Cash.Share(total, Lots(leg, units), whole);
                target = sum.ToDouble();
            }
            double amount = Cash.Sub(target, pool.Booked);
            pool.Booked = target;
            return amount;
        }

        /// <summary>The part of an open trade's entry fee a close of <paramref name="qty"/> of its
        /// <paramref name="size"/> realizes, on the cash grid over the exact lot counts (PyneCore _commission_share).</summary>
        private double CommissionShare(double fee, double qty, double size)
        {
            if (fee == 0 || !double.IsFinite(fee))
                return fee;
            bool units = InUnits(qty) && InUnits(size);
            return Cash.Share(fee, Lots(qty, units), Lots(size, units)).ToDouble();
        }

        /// <summary>Whether a quantity splits a commission as a count of whole 1e-8 units, TradingView's quantity grid:
        /// when the symbol's lot is known and at least that fine and the count fits a long (PyneCore _split_lots).</summary>
        private bool InUnits(double qty)
        {
            double factor = LotFactor();
            return !double.IsNaN(factor) && Math.Max(1, factor) <= 1e8 && Math.Abs(qty / 1e-8) < 9.223372036854776e18;
        }

        /// <summary>A quantity as an exact count for the commission split: its whole 1e-8 units (<see cref="InUnits"/>),
        /// else its shortest decimal.</summary>
        private static Cash.Dec Lots(double qty, bool units) =>
            units ? Cash.Dec.Of(new System.Numerics.BigInteger(Math.Round(qty / 1e-8, MidpointRounding.ToEven))) : Cash.Exact(qty);

        private void Open(string id, double signedQty, double price, string? comment)
        {
            _legs++;
            price = TickSnap(price);
            var open = OpenTrades.FirstOrDefault(t => t.EntryId == id);
            int position = open?.Position ?? ++_seq;
            _positionFilled[position] = _positionFilled.GetValueOrDefault(position) + Math.Abs(signedQty);
            // The exits called for this id since its previous position closed are bound to the new one from its fill
            // (PyneCore lib/strategy _activate_trails_on_fill, _bind_entry) and take their slices in the order the
            // script called them.
            foreach (var e in _exits.Values.Where(x => (x.FromEntry is null || x.FromEntry == id)
                && x.LastCall > _closedAt.GetValueOrDefault(id) && !x.Done.Contains(position)).OrderBy(x => x.LastCall).ToList())
            {
                if (open is null)
                    e.Issued.Add(position);
                Reserve(e, id, position);
            }
            // The run-up anchor (PyneCore lib/strategy, the entry fill's low-water mark, measured on BINANCE:BTCUSDT 30m):
            // the equity at the fill with this entry's fee taken and the position already held marked at the fill
            // price when it is ahead.
            double held = PositionSize, heldMark = held == 0 ? 0 : held * (price - PositionAvgPrice) * _c.Symbol.PointValue;
            double fee = BookCommission(Math.Abs(signedQty), price);
            OpenCommission += fee;
            OpenTrades.Add(new StrategyTrade
            {
                EntryId = id,
                EntryComment = comment,
                EntryBar = _c.Bar,
                EntryTime = _c.time,
                EntryPrice = price,
                Size = signedQty,
                EntryCommission = fee,
                Position = position,
            });
            _minEntryEquity = Math.Min(_minEntryEquity, Settings.InitialCapital + NetProfit + Math.Max(heldMark, 0));
            _fillCount++;
            _pathNode = _walkNode;
            _lastFillPrice = price;
        }

        /// <summary>Closes qty of the given trades, oldest first (FIFO), splitting a trade that is closed in part.</summary>
        private void CloseQuantity(List<StrategyTrade> trades, double qty, double price, string? exitId, string? comment)
        {
            CheckRiskLimits();
            // Every booked fill sits on the tick grid (PyneCore lib/strategy _fill_order snaps each price it books).
            price = TickSnap(price);
            // One order books one commission over all the trades it closes (see BookCommission).
            bool ownPool = _pool is null;
            _pool ??= new CommissionPool();
            bool flat = Settings.CommissionType == "cash_per_order";
            var closedNow = new List<(StrategyTrade Trade, double Gross)>();
            double closedSize = 0;
            foreach (var t in trades)
            {
                if (qty <= 1e-12)
                    break;
                double size = Math.Abs(t.Size);
                double part = Math.Min(size, qty);
                _legs++;
                // The closed part's entry fee: its share on the cash grid over the exact lot counts, the open remainder
                // keeping the decimal difference (PyneCore _commission_share, measured: TradingView's plotted grossprofit
                // on 33679 of 33679 bars of Acrypto - Weighted Strategy). A whole close rounds the fee on the grid too.
                double entryFee = CommissionShare(t.EntryCommission, part, size);
                StrategyTrade closed;
                if (part < size - 1e-12)
                {
                    // The excursions split by the closed fraction, as 1 + size / trade size (PyneCore lib/strategy).
                    double ratio = 1 - part / size;
                    closed = new StrategyTrade
                    {
                        EntryId = t.EntryId, EntryComment = t.EntryComment, EntryBar = t.EntryBar, EntryTime = t.EntryTime,
                        EntryPrice = t.EntryPrice, Size = Math.Sign(t.Size) * part, EntryCommission = entryFee,
                        MaxRunup = t.MaxRunup * (1 - ratio), MaxDrawdown = t.MaxDrawdown * (1 - ratio),
                    };
                    t.MaxRunup *= ratio;
                    t.MaxDrawdown *= ratio;
                    t.EntryCommission = Cash.Sub(t.EntryCommission, entryFee);
                    t.Size -= closed.Size;
                }
                else
                {
                    closed = t;
                    closed.EntryCommission = entryFee;
                    OpenTrades.Remove(t);
                }
                OpenCommission -= entryFee;
                closed.ExitId = exitId;
                closed.ExitComment = comment;
                closed.ExitBar = _c.Bar;
                closed.ExitTime = _c.time;
                closed.ExitPrice = price;
                double gross = (price - closed.EntryPrice) * closed.Size * _c.Symbol.PointValue;
                if (!flat)
                {
                    // The two fee legs come off the gross result one at a time (PyneCore lib/strategy, measured: TV's
                    // plotted grossprofit of the Built-in Kelly ratio is gross - entry fee - exit fee, not gross less
                    // their sum).
                    closed.ExitCommission = BookCommission(part, price);
                    closed.Profit = gross - closed.EntryCommission - closed.ExitCommission;
                }
                closedNow.Add((closed, gross));
                closedSize += part;
                _fillCount++;
                _pathNode = _walkNode;
                _lastFillPrice = price;
                qty -= part;
            }
            if (flat && closedNow.Count > 0)
            {
                // A flat fee per order: the closing part books its share of the order's one fee, split over the closed
                // trades by quantity, and each trade takes its fees off at once (PyneCore lib/strategy, measured on
                // CommCashOrderProbe: a reversal's fee of 10 splits 5/5 between its closing and opening part).
                double leg = BookCommission(closedSize, price);
                foreach (var (closed, gross) in closedNow)
                {
                    closed.ExitCommission = leg * Math.Abs(closed.Size) / closedSize;
                    closed.Profit = gross - closed.Commission;
                }
            }
            foreach (var (closed, _) in closedNow)
            {
                if (closed.Profit > 0)
                {
                    GrossProfit += closed.Profit;
                    WinTrades++;
                }
                else if (closed.Profit < 0)
                {
                    GrossLoss -= closed.Profit;
                    LossTrades++;
                }
                else
                    EvenTrades++;
                ClosedTrades.Add(closed);
            }
            if (ownPool)
                _pool = null;
            // A position closed completely: the exits bound to it are spent (see NextTrigger) and their trailing
            // state goes.
            foreach (string entry in trades.Select(t => t.EntryId).Distinct().ToList())
            {
                if (OpenTrades.Any(t => t.EntryId == entry))
                    continue;
                _closedAt[entry] = ++_seq;
                foreach (int position in trades.Where(t => t.EntryId == entry).Select(t => t.Position).Distinct())
                {
                    _positionFilled.Remove(position);
                    foreach (var e in _exits.Values)
                        e.Reserved.Remove(position);
                }
                foreach (var e in _exits.Values)
                {
                    e.Trail.Remove(entry);
                    e.TrailNext.Remove(entry);
                }
            }
        }

        /// <summary>The closed trades, then the trades still open at the end of the run (TradingView leaves an open
        /// position open and lists it as an open trade), one row each. The comments are the entry's and the exit's
        /// <c>comment</c> arguments (TradingView's list of trades shows a fill's comment as its signal when there is one,
        /// else the order id).</summary>
        public string TradeListCsv()
        {
            var sb = new System.Text.StringBuilder();
            sb.AppendLine("trade,type,entry_id,entry_time,entry_price,exit_id,exit_time,exit_price,size,profit,commission,max_runup,max_drawdown,entry_comment,exit_comment");
            int n = 0;
            foreach (var t in ClosedTrades.Concat(OpenTrades))
            {
                n++;
                sb.Append(n).Append(',').Append(t.Size > 0 ? "long" : "short").Append(',').Append(Csv(t.EntryId)).Append(',')
                    .Append(Iso(t.EntryTime)).Append(',').Append(F(t.EntryPrice)).Append(',').Append(Csv(t.ExitId)).Append(',')
                    .Append(double.IsNaN(t.ExitTime) ? "" : Iso(t.ExitTime)).Append(',').Append(F(t.ExitPrice)).Append(',')
                    .Append(F(Math.Abs(t.Size))).Append(',').Append(F(t.Profit)).Append(',').Append(F(t.Commission)).Append(',')
                    .Append(F(t.MaxRunup)).Append(',').Append(F(t.MaxDrawdown)).Append(',').Append(Csv(t.EntryComment)).Append(',')
                    .Append(Csv(t.ExitComment)).AppendLine();
            }
            return sb.ToString();
        }

        private static string Iso(double ms) => DateTime.UnixEpoch.AddMilliseconds(ms).ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture);
        private static string F(double v) => double.IsNaN(v) ? "" : v.ToString("R", CultureInfo.InvariantCulture);

        /// <summary>An order id as a CSV field (RFC 4180): quoted when it holds a comma, a quote or a line break.</summary>
        private static string Csv(string? field) =>
            string.IsNullOrEmpty(field) ? "" : field.IndexOfAny(new[] { ',', '"', '\n', '\r' }) < 0 ? field : "\"" + field.Replace("\"", "\"\"") + "\"";
    }
}
