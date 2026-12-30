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
        /// <summary>The entry fill an open trade came from, its number among the run's fills and the point of the bar's
        /// path it filled at.</summary>
        internal StrategyEngine.EntryFill? Fill;
        internal int FillNo, Node;
    }

    internal enum OrderKind { Entry, Order, Close, CloseAll }

    internal sealed class PendingOrder
    {
        public OrderKind Kind;
        public string Id = "";
        public int Direction;
        public double Qty = double.NaN;
        public double Limit = double.NaN;
        public double Stop = double.NaN;
        public string? OcaName;
        public string? OcaType;
        public string? Comment;
        /// <summary>The place in the queue, and the number of the script's last call for the order.</summary>
        public int Seq, IssueSeq;
        public bool StopTriggered;
        /// <summary>A default-sized (cash or percent of equity) stop or limit order: the money budget frozen when it was
        /// placed and the price it would have executed at then; its quantity is resolved when it fills.</summary>
        public double BudgetMoney = double.NaN, BudgetPrice = double.NaN;
        /// <summary>What oca.reduce fills took off a default-sized order before its quantity is known at its fill.</summary>
        public double OcaReduced;
        /// <summary>The bar the script placed the order on, and the fills booked by then.</summary>
        public int Bar, FillsBefore;
        /// <summary>A stop or limit entry against the position: the opposite position it reverses, frozen when it was
        /// placed; the fill adds it to the order's quantity whatever the position is then.</summary>
        public double FlipExtra;
        /// <summary>An entry placed again under its id on the bar it was placed: the order is modified with the raw
        /// quantity and reverses nothing.</summary>
        public bool SkipFlip;
        /// <summary>An entry that adds to the position: the equity, the position's margin and its size when the script
        /// placed it.</summary>
        public (double Equity, double HeldMargin, double Held)? PlacedOn;
        /// <summary>A close: the statement that called it, the entry fills it was sized from, and whether an earlier
        /// order of the same moment has closed them.</summary>
        public object? Site;
        public StrategyEngine.EntryFill[]? SizedFrom;
        public bool Outlived;
    }

    /// <summary>
    /// TradingView's broker emulator for a backtest on bars. The script runs at the close of each bar; market orders
    /// it places fill at the next bar's open (with process_orders_on_close at the same bar's close); stop and limit
    /// orders and strategy.exit() brackets fill on the following bars along the assumed intrabar path: open, then the
    /// nearer of high and low, then the other, then close. Limit fills at the limit price or at a better open, stops
    /// at the stop price or at a worse open (a gap).
    /// </summary>
    public sealed partial class StrategyEngine
    {
        public StrategySettings Settings { get; } = new StrategySettings();
        public readonly List<StrategyTrade> OpenTrades = new List<StrategyTrade>();
        public readonly List<StrategyTrade> ClosedTrades = new List<StrategyTrade>();
        private readonly List<PendingOrder> _orders = new List<PendingOrder>();
        /// <summary>The closes with immediately=true placed on the bar, filled after the script.</summary>
        private readonly List<PendingOrder> _immediateCloses = new List<PendingOrder>();
        private PineContext _c = null!;
        private int _seq;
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
        /// <summary>The order whose fill turns the position over, while its closing part is booked.</summary>
        private PendingOrder? _turning;
        /// <summary>The price an execution that calc_on_order_fills repeats inside the bar is marked at; NaN otherwise.</summary>
        private double _passMark = double.NaN;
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
            if (!EntryFitsAtPlacement(o))
            {
                // A refusal to open: the call changes nothing, except that a market entry against the open position
                // still closes it at the next open and opens nothing (measured on accounts of either size, 498 of 498
                // cycles on BINANCE:BTCUSDT 30m). What becomes of the closing part of a stop or limit entry is not
                // measured on a large account.
                bool priced = !double.IsNaN(o.Limit) || !double.IsNaN(o.Stop);
                if (priced && PositionSize * dir < 0 && OnMoneyGrid(Equity))
                    throw new PineNotSupportedException("a stop or limit entry against the position that TradingView's margin check of a large account (1e9 ticks of equity) refuses to open (whether its closing part fills is not measured)");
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
                    // A market entry in the direction the bar's earlier market orders turn the position to is an add: it
                    // reverses nothing itself.
                    if (double.IsNaN(o.Limit) && double.IsNaN(o.Stop) && PositionSize * dir < 0)
                        o.SkipFlip = true;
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
                    case OrderKind.Close:
                        if (size * o.Direction < 0)
                            size = Math.Sign(size) * Math.Max(0, Grid(Math.Abs(size) - o.Qty));
                        break;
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

        /// <summary>The open entries the pyramiding gate counts when a new entry is placed: the entry fills with quantity
        /// left - also one whose trade rows another entry's close took - less those the market closes already placed on this
        /// bar spend, oldest first (PyneCore lib/strategy _pyramid_count_for_entry).</summary>
        private int PyramidCountForEntry()
        {
            var closes = _orders.Where(x => x.Kind is OrderKind.Close or OrderKind.CloseAll).OrderBy(x => x.Seq).ToList();
            if (closes.Count == 0)
                return _fills.Count;
            var left = _fills.ToDictionary(f => f, f => f.Left);
            foreach (var o in closes)
            {
                double qty = o.Qty;
                foreach (var f in _fills)
                {
                    if (o.Kind == OrderKind.Close && f.Id != o.Id)
                        continue;
                    double part = Math.Min(left[f], qty);
                    left[f] -= part;
                    qty -= part;
                    if (qty <= Dust)
                        break;
                }
            }
            return left.Values.Count(x => x > Dust);
        }

        public void Order(string id, string direction, double qty, double limit, double stop, string? ocaName, string? ocaType, string? comment)
        {
            if (DayCapReached)
                return;
            int dir = direction == "long" ? 1 : -1;
            Replace(Placed(new PendingOrder { Kind = OrderKind.Order, Id = id, Direction = dir, Qty = qty, Limit = limit, Stop = stop, OcaName = ocaName, OcaType = ocaType, Comment = comment }));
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
            o.FillsBefore = _fillCount;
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
            if (Settings.DefaultQtyType == "percent_of_equity" && Equity * Settings.DefaultQtyValue < 0)
            {
                // A market order stops the script here (MoneyQty). Not measured: when a stop or limit order does, and whether an
                // entry does that the pyramiding limit drops.
                if (!double.IsNaN(o.Stop) || !double.IsNaN(o.Limit))
                    throw new PineNotSupportedException("a stop or limit order sized as a percent of a negative equity (not measured)");
                if (o.Kind == OrderKind.Entry && PositionSize * o.Direction > 0 && PyramidCountForEntry() >= Settings.Pyramiding)
                    throw new PineNotSupportedException("an entry sized as a percent of a negative equity that the pyramiding limit drops (not measured)");
            }
            double price = PlacementClose;
            if (!double.IsNaN(o.Stop))
                price = o.Direction > 0 ? Math.Max(o.Stop, price) : Math.Min(o.Stop, price);
            if (!double.IsNaN(o.Limit))
                price = o.Direction > 0 ? Math.Min(o.Limit, price) : Math.Max(o.Limit, price);
            if (double.IsNaN(o.Limit) && double.IsNaN(o.Stop))
            {
                price += o.Direction * Settings.SlippageTicks * _c.Symbol.MinTick;
                o.Qty = MoneyQty(BudgetMoney(), UnitCost(price));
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

        /// <summary>A whole number of lots as a quantity on TradingView's 1e-8 unit grid.</summary>
        private static double LotsQty(double lots, double factor) => lots == 0 ? 0 : Units(lots * (1.0 / factor), factor);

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

        /// <summary>
        /// A new order with the id of a pending one modifies it. One that repeats its prices and its quantity keeps its
        /// place in the queue, any other goes behind all resting orders; a market order called again on its bar keeps its
        /// place too. A stop-limit order repeated with the same prices stays triggered (measured).
        /// </summary>
        private void Replace(PendingOrder o)
        {
            o.Seq = o.IssueSeq = ++_seq;
            int at = _orders.FindIndex(x => x.Kind is OrderKind.Entry or OrderKind.Order && x.Id == o.Id);
            if (at < 0)
            {
                _orders.Add(o);
                return;
            }
            var old = _orders[at];
            bool prices = o.Limit.Equals(old.Limit) && o.Stop.Equals(old.Stop), market = double.IsNaN(o.Limit) && double.IsNaN(o.Stop);
            if (prices && o.Direction == old.Direction)
            {
                if (old.StopTriggered && !double.IsNaN(o.Limit))
                    o.StopTriggered = true;
                if (market ? old.Bar == o.Bar : SizeNow(o) + o.FlipExtra == SizeNow(old) + old.FlipExtra)
                    o.Seq = old.Seq;
            }
            _orders[at] = o;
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
            FillBatch(o, Batch.Open);
            // The margin checkpoints (PyneCore lib/strategy _process_at_bar_open, _process_limit_stop_orders): at the
            // open after its fills; at the first extreme the side it is adverse to (a one-lot call may be deferred to
            // the close, which stops the level walk), then the other side with the leg's fill mark, and that side at
            // the far extreme before the second leg; after the second leg both sides at the far extreme.
            if (PositionSize != 0)
                CheckMarginCall(o, PositionSize < 0, atOpen: true);
            if (Settings.CalcOnOrderFills)
            {
                // A fill at the open ends this walk, the script runs again there (see ProcessPass).
                SamplePath(0, o);
                WalkLegs(o, h, l, cl, 1, _fillCount != fills ? 0 : 3, stepwise: true);
                UpdateExtremes(h, l);
                return;
            }
            SamplePath(0, o);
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
            double high = double.NegativeInfinity, low = double.PositiveInfinity;
            _magnifying = true;
            try
            {
                for (int k = first; k < first + count; k++)
                {
                    double so = BarPrice(sub.Open[k]), sh = BarPrice(sub.High[k]), sl = BarPrice(sub.Low[k]), sc = BarPrice(sub.Close[k]);
                    FillBatch(so, Batch.SubBar);
                    if (WalkPath(so, sh, sl, sc))
                        throw new PineNotSupportedException("a margin call deferred on a lower-timeframe bar of the bar magnifier (not measured)");
                    SamplePath(2, sc);
                    SettleTrails();
                    high = Math.Max(high, sh);
                    low = Math.Min(low, sl);
                }
                FillBatch(close, Batch.SubBar);
            }
            finally
            {
                _magnifying = false;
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
            if (deferred && StandingLegs().Any(x => x.Trailing && x.Live))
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
            FillBatch(node, Batch.Open);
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
                FillBatch(_close, Batch.Close);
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

        // --- margin calls ------------------------------------------------------------------------------------------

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
            DropExits();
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
            CloseQuantity(Math.Abs(PositionSize), close, null, "Close Position (Max number of filled orders in one day)");
        }

        private double EquityAt(double price) => Settings.InitialCapital + NetProfit + OpenTrades.Sum(t => TradeProfit(t, price));

        private double Slip(double price, int direction) =>
            Settings.SlippageTicks == 0 || direction == 0 ? price : price + direction * Settings.SlippageTicks * _c.Symbol.MinTick;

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
            _running = o;
            ExecuteOrder(o, price, gapped);
            _running = null;
            if (_legs != legs)
                Filled(raw, o);
        }

        private void ExecuteOrder(PendingOrder o, double price, bool gapped)
        {
            if (o.Kind is OrderKind.Close or OrderKind.CloseAll)
            {
                FillClose(o, price);
                return;
            }
            bool hasLimit = !double.IsNaN(o.Limit), hasStop = !double.IsNaN(o.Stop);
            double qtyOrder = o.Qty, flipExtra = o.FlipExtra;
            bool reversalOnly = false;
            if (!double.IsNaN(o.BudgetMoney))
            {
                // A default-sized stop or limit order: its quantity from the money frozen when it was placed at the price
                // it fills at. What oca.reduce fills took off comes off the whole order first: a reduction larger than
                // the money-sized part eats into the reversal the order froze (PyneSys measured on BINANCE:ETHUSDT.P
                // 15m), which then still fills.
                // The price: a stop-limit order's own, wherever it fills; a limit order's own when the open gapped
                // through it or its limit was past the close already; a stop order's with the slippage when the open
                // gapped through it; else the fill's (measured).
                double sizing = hasLimit ? hasStop || gapped || o.BudgetPrice != o.Limit ? o.BudgetPrice : price
                    : gapped ? Slip(o.BudgetPrice, o.Direction) : price;
                qtyOrder = MoneyQty(o.BudgetMoney, UnitCost(sizing)) - o.OcaReduced;
                if (o.OcaReduced > 0 && qtyOrder <= 1e-12)
                {
                    flipExtra = Math.Max(flipExtra + Math.Min(qtyOrder, 0), 0);
                    qtyOrder = 0;
                    reversalOnly = o.Kind == OrderKind.Entry && flipExtra > 1e-12;
                }
                // Whether the reversal such an order froze still fills when its own part resolves to no quantity is not
                // measured.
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
                bool priced = hasLimit || hasStop;
                if (!priced && position * o.Direction > 0 && _fills.Count >= Settings.Pyramiding)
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
                // when it fits against the bar-start position and only a same-bar fill pushed it over (measured).
                // Intrabar stop and limit entries are not judged at the fill.
                if ((_marginBatch || gapped) && !_atClose && ReversesUnaffordably(o, traded, price))
                {
                    DropClosesBeside(o);
                    return;
                }
                if ((_marginBatch || gapped) && FillExceedsMargin(o, traded, price))
                {
                    bool reversalLeg = _batchCloseFilled && _barStartSize != 0 && o.Direction == -Math.Sign(_barStartSize);
                    bool stacks = position != _barStartSize
                        && !ExceedsMargin(o.Direction, Math.Abs(_barStartSize + o.Direction * traded), price, _barStartEquity);
                    if (!reversalLeg && !stacks)
                    {
                        if (!_atClose)
                        {
                            DropClosesBeside(o);
                            WithdrawExits(o);
                        }
                        return;
                    }
                }
                FillGroup(o, traded);
                if (position * o.Direction < 0)
                {
                    // The opening part; computed so that a reversal of exactly the open position opens the order's own
                    // quantity without rounding dirt.
                    double opening = qtyOrder + (flip - Math.Abs(position));
                    double closing = opening > 0 ? Math.Abs(position) : Math.Abs(position) + opening;
                    // Both parts of a reversal are one TradingView order and book one commission over its whole quantity.
                    _pool = new CommissionPool { OrderQty = opening > 1e-12 ? (Cash.Exact(closing) + Cash.Exact(opening)).ToDouble() : 0 };
                    _turning = opening > 1e-12 ? o : null;
                    CloseQuantity(closing, price, o.Id, o.Comment, reversing: o.Id);
                    _turning = null;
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
                if (opens && ExceedsMargin(o.Direction, Math.Abs(after), price)
                    && (position == _barStartSize || ExceedsMargin(o.Direction, Math.Abs(_barStartSize + o.Direction * qtyOrder), price, _barStartEquity)))
                    return;
                FillGroup(o, traded);
                // One order, one commission over its quantity, also when it turns the position over.
                _pool = new CommissionPool();
                if (position * o.Direction < 0)
                {
                    double close = Math.Min(Math.Abs(position), remaining);
                    if (remaining - close > 1e-12)
                    {
                        _pool.OrderQty = (Cash.Exact(close) + Cash.Exact(remaining - close)).ToDouble();
                        _turning = o;
                    }
                    CloseQuantity(close, price, o.Id, o.Comment);
                    _turning = null;
                    remaining -= close;
                }
                if (remaining > 1e-12)
                    Open(o.Id, o.Direction * remaining, price, o.Comment);
                _pool = null;
            }
        }

        /// <summary>
        /// The other orders of a filling order's OCA group, the pair of name and type (PyneSys measured on TradingView,
        /// PyneCore lib/strategy _cancel_oca_group): an oca.cancel fill cancels them; an oca.reduce fill takes its
        /// quantity off each of them and cancels those it takes to zero (_reduce_oca_group; TradingView's list of the
        /// pineforge probe oca-raw-strategy-order-reduce-01: the stop of a filled take profit never opens a position),
        /// before the exits are cut to what the fill leaves of their entries. The fill of a market order leaves its
        /// group alone (measured).
        /// </summary>
        private void FillGroup(PendingOrder o, double traded)
        {
            if (string.IsNullOrEmpty(o.OcaName) || double.IsNaN(o.Limit) && double.IsNaN(o.Stop))
                return;
            if (o.OcaType == "cancel")
                _orders.RemoveAll(x => x.OcaName == o.OcaName && x.OcaType == "cancel");
            else if (o.OcaType == "reduce")
                ReduceGroup(o.OcaName, traded, o);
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

        private void Open(string id, double signedQty, double price, string? comment, bool fromExit = false)
        {
            _legs++;
            price = TickSnap(price);
            // The run-up anchor (PyneCore lib/strategy, the entry fill's low-water mark, measured on BINANCE:BTCUSDT 30m):
            // the equity at the fill with this entry's fee taken and the position already held marked at the fill
            // price when it is ahead.
            double held = PositionSize, heldMark = held == 0 ? 0 : held * (price - PositionAvgPrice) * _c.Symbol.PointValue;
            double fee = BookCommission(Math.Abs(signedQty), price);
            OpenCommission += fee;
            var trade = new StrategyTrade
            {
                EntryId = id,
                EntryComment = comment,
                EntryBar = _c.Bar,
                EntryTime = _c.time,
                EntryPrice = price,
                Size = signedQty,
                EntryCommission = fee,
            };
            OpenTrades.Add(trade);
            _minEntryEquity = Math.Min(_minEntryEquity, Settings.InitialCapital + NetProfit + Math.Max(heldMark, 0));
            trade.FillNo = ++_fillCount;
            trade.Node = _pathNode = _walkNode;
            _lastFillPrice = price;
            trade.Fill = Bind(id, signedQty, price, fromExit);
        }

        /// <summary>Closes qty of the position by an order that stands on no single entry: the oldest trades first, the
        /// quantity off the oldest entries (see <see cref="Settle"/>).</summary>
        private void CloseQuantity(double qty, double price, string? exitId, string? comment, string? reversing = null, bool marginCall = false) =>
            Settle(CloseRows(OpenTrades.ToList(), qty, price, exitId, comment), null, reversing, marginCall);

        /// <summary>
        /// Closes qty of the given trades, oldest first, splitting a trade that is closed in part; returns the quantity
        /// closed. When an order turns over a short that opened at the very same moment and price, both orders having
        /// waited together, there is no first and second: TradingView's record names the long order as the entry and the
        /// short one as the exit (measured on BINANCE:BTCUSDT 30m, whichever was placed first; a fill at another point of
        /// the bar's path, or of an order an execution after the short's fill placed, keeps the order of time).
        /// </summary>
        private double CloseRows(List<StrategyTrade> trades, double qty, double price, string? exitId, string? comment)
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
                bool longFirst = _turning is { } turning && t.Size < 0 && t.EntryBar == _c.Bar && t.Node == _walkNode
                    && turning.FillsBefore < t.FillNo && t.EntryPrice == price;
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
                if (longFirst)
                {
                    (closed.EntryId, closed.ExitId) = (closed.ExitId ?? "", closed.EntryId);
                    (closed.EntryComment, closed.ExitComment) = (closed.ExitComment, closed.EntryComment);
                    closed.Size = -closed.Size;
                }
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
            return closedSize;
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
