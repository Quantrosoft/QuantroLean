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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    // [MARGIN] What an entry may cost and when the broker cuts a position: the size of default-sized orders, the margin
    // checks when an entry is placed and when it fills, and the margin calls.
    //
    // TradingView works on amounts of ten significant decimal digits. A budget is rounded so before it is divided; from an
    // equity of 1e9 ticks on (1e7 USD where the tick is a cent, 1e4 USD where it is 0.00001) the margin checks and the
    // margin calls compare on that grid too, below it they compare plain numbers. Every rule here was measured on
    // TradingView by PyneSys (PyneCore, lib/strategy and its tests t20_sizing and t21_margin, 2026); the recorded
    // attempts and our own cases of each rule are in tests/PineRuntime.GateTest/MarginRules.cs.
    public sealed partial class StrategyEngine
    {
        /// <summary>The second margin-call stage a liquidation armed: its bar, deficit, checkpoint price, side and the
        /// liquidated position's trades (size, entry price) in FIFO order.</summary>
        private (int Bar, double Deficit, double Price, bool Short, (double Qty, double Entry)[] Legs)? _marginStage2;
        /// <summary>A margin call deferred from the bar's first extreme to its close: the side it judges (true: short).</summary>
        private bool? _deferredMarginCall;
        private bool _barCloseMarginChecked;
        /// <summary>The margin calls of the open position under close_entries_rule="ANY": the quantity each takes off a
        /// trade, and the trades it has cut.</summary>
        private readonly List<(double Qty, HashSet<StrategyTrade> Done)> _liveCalls = new List<(double, HashSet<StrategyTrade>)>();
        /// <summary>The side of the market entries that have filled at the running open, 0 before the first.</summary>
        private int _openedSide;

        // --- the size of a default-sized order ------------------------------------------------------------------------

        /// <summary>The money of a default-sized order: the cash value or the percent of the equity, on ten significant
        /// digits, less a commission per order.</summary>
        private double BudgetMoney()
        {
            if (Settings.DefaultQtyType == "cash")
                return Sig10(Settings.DefaultQtyValue);
            double target = Sig10(Equity * Settings.DefaultQtyValue * 0.01);
            return Settings.CommissionType == "cash_per_order" ? Math.Max(0, target - Settings.CommissionValue) : target;
        }

        /// <summary>The cost of one contract at the price, put on the tick grid. For percent-of-equity sizing a percent
        /// commission is part of it, the sum rounded to ten significant digits, and so is a commission per contract,
        /// unrounded; cash sizing leaves both out.</summary>
        private double UnitCost(double price)
        {
            double unit = TickSnap(price) * _c.Symbol.PointValue, fee = Settings.CommissionValue;
            if (Settings.DefaultQtyType != "percent_of_equity" || !(fee != 0))
                return unit;
            return Settings.CommissionType switch
            {
                "percent" => Sig10(unit * (1.0 + fee * 0.01)),
                "cash_per_contract" => unit + fee,
                _ => unit,
            };
        }

        /// <summary>The whole lots a budget (<see cref="BudgetMoney"/>) buys at a unit cost (<see cref="UnitCost"/>).
        /// No account size changes the rule. A part of a negative equity stops the script: a default-sized strategy.entry()
        /// or strategy.order() as well as strategy.default_entry_qty(); at no price, a price of 0 and 0 % it is nothing
        /// (measured on TradingView, helenananaa/pine-compat-runtime, MIT, docs/evidence, "equity" 30, v4 to v6).</summary>
        private double MoneyQty(double money, double unit)
        {
            if (money < 0 && unit > 0 && Settings.DefaultQtyType == "percent_of_equity")
                throw new PineRuntimeException("equity is less than 0");
            double qty = money / unit;
            return qty > 0 && !double.IsInfinity(qty) ? LotFloor(qty) : 0;
        }

        /// <summary>The quantity of a default-sized entry filling at the price now (strategy.default_entry_qty). It is negative
        /// at a negative price (measured, the same source, "fill price" 30: 25 at -100 give -0.25); how one is cut to whole lots
        /// is not measured.</summary>
        public double DefaultQty(double price)
        {
            if (Settings.DefaultQtyType is not ("cash" or "percent_of_equity"))
                return LotFloor(Settings.DefaultQtyValue);
            double money = BudgetMoney(), unit = UnitCost(price);
            if (!(money > 0 && unit < 0))
                return MoneyQty(money, unit);
            double qty = money / -unit;
            if (Math.Abs(LotFloor(qty) - qty) > 1e-12 * qty)
                throw new PineNotSupportedException("strategy.default_entry_qty() at a negative price that buys no whole number of lots (not measured)");
            return -LotFloor(qty);
        }

        /// <summary>A positive amount rounded half up to ten significant digits of its shortest decimal.</summary>
        internal static double Sig10(double money) => money > 0 ? Cash.Round10(money) : money;

        // --- the margin of an entry -----------------------------------------------------------------------------------

        /// <summary>The required margin as a part of the position value; 0 without margin.</summary>
        private double MarginRatio(int direction) => Math.Max(0, (direction > 0 ? Settings.MarginLong : Settings.MarginShort) / 100);

        /// <summary>Whether TradingView judges an account of this equity on its ten-digit grid.</summary>
        private bool OnMoneyGrid(double equity)
        {
            double tick = _c.Symbol.MinTick;
            return tick > 0 && equity / tick >= 1e9;
        }

        /// <summary>
        /// The margin check of a strategy.entry when the script places it: its quantity (a default-sized stop or limit
        /// entry's at the price it would execute at now) at the bar's close, a market entry's close pushed the adverse way
        /// by the slippage, against the equity at the close. The entry is refused when the equity does not cover it, also
        /// when its fill price would fit (a resting buy limit at 100 % of the equity never opens). An entry that adds to
        /// the position is judged with the position held, valued at the close.
        /// </summary>
        private bool EntryFitsAtPlacement(PendingOrder o)
        {
            double ratio = MarginRatio(o.Direction);
            double size = !double.IsNaN(o.BudgetMoney) ? MoneyQty(o.BudgetMoney, UnitCost(o.BudgetPrice)) : o.Qty;
            if (!(ratio > 0) || !(size > 0))
                return true;
            double tick = _c.Symbol.MinTick, pv = _c.Symbol.PointValue, equity = Equity, slip = 0;
            if (double.IsNaN(o.Limit) && double.IsNaN(o.Stop))
                slip = o.Direction * Settings.SlippageTicks;
            double held = PositionSize * o.Direction > 0 ? Math.Abs(PositionSize) : 0, heldMargin = held * _close * pv * ratio;
            if (held > 0)
                o.PlacedOn = (equity, heldMargin, held);
            if (!OnMoneyGrid(equity))
                return !(size * (_close + slip * tick) * pv * ratio + heldMargin > equity);
            double factor = LotFactor();
            double qty = double.IsNaN(factor) ? size + held : (Math.Round(size * factor) + Math.Round(held * factor)) / factor;
            double price = slip == 0 ? _close : (Cash.Exact(_close) + Cash.Exact(slip) * Cash.Exact(tick)).ToDouble();
            return GridAdmits(equity, qty, pv, ratio, tick, _close, price);
        }

        /// <summary>
        /// The check of a large account (<see cref="OnMoneyGrid"/>). The equity, unrounded, must reach two amounts: the
        /// margin at the close, rounded half up to ten digits; and the position value at the price the order would execute
        /// at, moved by half of that price's own ten-digit unit per contract - up when the price is not the double that
        /// its whole ticks times the tick size give, down when it is -, floored to ten digits, half a unit added, times the
        /// margin ratio. 4697 of 4697 recorded attempts follow it (EURUSD, DOGEUSDT, BTCUSDT, WIFUSDT, LTCUSDT, ETHUSDT).
        /// </summary>
        internal static bool GridAdmits(double equity, double qty, double pointValue, double ratio, double tick, double close, double price)
        {
            double onTick = Math.Round(price / tick) * tick;
            double margin = qty * (Math.Round(close / tick) * tick * (pointValue * ratio)), value = qty * (onTick * pointValue);
            if (!(margin > 0) || !(value > 0) || !double.IsFinite(margin) || !double.IsFinite(value))
                return equity >= margin;
            Cash.Dec worth = Cash.Exact(value), half = new Cash.Dec(5, Cash.TenthDigit(Cash.Exact(onTick)) - 1);
            var move = Cash.Exact(qty) * Cash.Exact(pointValue) * half;
            int unit = Cash.TenthDigit(worth);
            var floored = Cash.Floor(onTick != price ? worth + move : worth - move, unit);
            return equity >= Sig10(margin) && equity >= ((floored + new Cash.Dec(5, unit - 1)) * Cash.Exact(ratio)).ToDouble();
        }

        /// <summary>
        /// Whether the margin a position needs after a fill is more than the equity. Below the grid only float noise is
        /// tolerated; on it the equity rounded half up is compared with the margin floored, both on the margin's tenth
        /// digit, so that an entry the placement check admitted a fraction of a unit short still fills.
        /// </summary>
        private bool Unaffordable(double equity, double margin)
        {
            if (!OnMoneyGrid(equity))
                return margin - equity > Math.Abs(equity) * 1e-11;
            return GridRefuses(equity, margin);
        }

        internal static bool GridRefuses(double equity, double margin)
        {
            if (!(equity > 0) || !(margin > equity) || !double.IsFinite(margin))
                return margin > equity;
            var need = Cash.Exact(margin);
            int unit = Cash.TenthDigit(need);
            var half = new Cash.Dec(5, unit - 1);
            return (Cash.Floor(Cash.Exact(equity) + half, unit) - Cash.Floor(need, unit)).M.Sign < 0;
        }

        /// <summary>Whether a position of <paramref name="qty"/> held in direction <paramref name="dir"/> cannot be
        /// margined at the price; against the equity there when none is given (summed over the open trades only when a
        /// margin applies: a script whose orders stack thousands of open trades summed them for every order).</summary>
        private bool ExceedsMargin(int dir, double qty, double price, double equity = double.NaN)
        {
            double ratio = MarginRatio(dir);
            if (ratio <= 0 || qty <= Dust)
                return false;
            return Unaffordable(double.IsNaN(equity) ? EquityAt(price) : equity, qty * price * _c.Symbol.PointValue * ratio);
        }

        /// <summary>
        /// Whether a strategy.entry that fills now for <paramref name="traded"/> contracts leaves a position that cannot be
        /// margined. An add to the position it was placed on is judged against the account of its placement: the equity
        /// and the held position's margin at that close, and its own margin at the fill price.
        /// </summary>
        private bool FillExceedsMargin(PendingOrder o, double traded, double price)
        {
            double position = PositionSize;
            if (o.PlacedOn is { } then && position * o.Direction > 0 && Math.Abs(position) == then.Held)
                return Unaffordable(then.Equity, then.HeldMargin + traded * price * _c.Symbol.PointValue * MarginRatio(o.Direction));
            return ExceedsMargin(o.Direction, Math.Abs(position + o.Direction * traded), price);
        }

        /// <summary>
        /// An entry at the open that turns over the position a market entry opened at this very open: both positions need
        /// their margin at once, otherwise the later entry does not fill. (A position from an earlier bar frees its margin
        /// first.)
        /// </summary>
        private bool ReversesUnaffordably(PendingOrder o, double traded, double price)
        {
            double position = PositionSize;
            if (_openedSide == 0 || Math.Sign(position) != _openedSide || o.Direction != -_openedSide)
                return false;
            double unit = price * _c.Symbol.PointValue, equity = EquityAt(price);
            double both = Math.Abs(position) * unit * MarginRatio(_openedSide) + Math.Abs(position + o.Direction * traded) * unit * MarginRatio(o.Direction);
            return both - equity > Math.Abs(equity) * 1e-11;
        }

        /// <summary>An entry against the position has been refused at its fill: the closes the script placed on the same
        /// bar beside it do not fill either.</summary>
        private void DropClosesBeside(PendingOrder o)
        {
            if (PositionSize * o.Direction >= 0)
                return;
            bool Beside(PendingOrder x) => x.Bar == o.Bar && x.Direction == o.Direction
                && (x.Kind == OrderKind.CloseAll || x.Kind == OrderKind.Close && OpenTrades.Exists(t => t.EntryId == x.Id));
            _orders.RemoveAll(Beside);
            _waitingCloses.RemoveAll(Beside);
        }

        /// <summary>... and the exits of the position stay withdrawn until the script calls them again or a margin call
        /// changes the position (<see cref="RestoreExits"/>).</summary>
        private void WithdrawExits(PendingOrder o)
        {
            if (PositionSize * o.Direction >= 0)
                return;
            foreach (var leg in StandingLegs())
                if (!leg.Fired)
                    leg.Withdrawn = true;
        }

        /// <summary>A margin call at the price brings withdrawn exits back; a stop the price has passed fills there.</summary>
        private void RestoreExits(double price)
        {
            foreach (var leg in StandingLegs().Where(x => x.Withdrawn).ToList())
            {
                leg.Withdrawn = false;
                if (leg.Live && PositionSize * leg.Dir > 0 && (leg.Dir > 0 ? price <= leg.Stop : price >= leg.Stop))
                    FillLeg(leg, price, Cause.Stop);
            }
        }

        // --- margin calls ---------------------------------------------------------------------------------------------

        /// <summary>
        /// One margin checkpoint: the margin call at <paramref name="price"/>; when the leg ending here filled something
        /// (<paramref name="fillMark"/>) and nothing was liquidated at this price, the account is judged again with the
        /// position marked at that fill's price, liquidating here (a shortfall below one lot there liquidates nothing).
        /// Then the earlier margin calls of the position cut the trades opened since (close_entries_rule="ANY").
        /// </summary>
        /// <returns>Whether the call was deferred to the bar's close, which stops the bar's level walk.</returns>
        private bool CheckMarginCall(double price, bool forShort, bool atOpen = false, bool canDefer = true, double fillMark = double.NaN)
        {
            int fills = _fillCount;
            bool deferred = MarginCallAt(price, forShort, atOpen, canDefer, double.NaN);
            if (!double.IsNaN(fillMark) && !deferred && _fillCount == fills)
                MarginCallAt(price, forShort, true, false, fillMark);
            if (_liveCalls.Count > 0 && !deferred && PositionSize != 0 && PositionSize < 0 == forShort)
                CutNewTrades(price);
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
        /// The margin call at a price: when the margin of the position marked there exceeds the equity, four times the lots
        /// the shortfall covers are liquidated, at the price pushed by the slippage; a shortfall below one lot on a
        /// fractional-lot symbol closes one contract. On the ten-digit grid (<see cref="OnMoneyGrid"/>) the call fires
        /// once the equity is below the margin rounded half up, and from a margin of 1e10 ticks the shortfall is the
        /// rounded margin less the equity truncated to a tick. A one-lot call at the bar's first extreme is deferred to
        /// the close when the account is short of margin at the close too. The liquidation arms the second stage for the
        /// bar's next checkpoint.
        /// </summary>
        private bool MarginCallAt(double price, bool forShort, bool atOpen, bool canDefer, double markPrice)
        {
            double size = PositionSize;
            if (OpenTrades.Count == 0 || (forShort ? size >= 0 : size <= 0))
                return false;
            double ratio = MarginRatio(forShort ? -1 : 1);
            if (ratio <= 0)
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
            double value = quantity * mark * pv;
            double equity = Settings.InitialCapital + NetProfit + (forShort ? moneySpent - value : value - moneySpent);
            double margin = value * ratio, shortfall;
            if (OnMoneyGrid(equity))
            {
                // The rounding adds at most half a unit, 5e-10 of the margin.
                if (equity - margin > margin * 1e-9 || equity >= Sig10(margin))
                    return false;
                double tick = _c.Symbol.MinTick;
                shortfall = margin / tick >= 1e10
                    ? (Cash.Quotient(Sig10(margin), tick) - Math.Floor(equity / tick)) * tick
                    : Math.Abs(equity - margin);
            }
            else
            {
                shortfall = SmallLotMargin(margin, mark) - equity;
                if (shortfall <= 0)
                    return false;
            }
            double rfactor = MarginLotFactor();
            double coverLots = Math.Max(0, Math.Truncate(shortfall / ratio / (mark * pv) * rfactor));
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
                if (Settings.InitialCapital + NetProfit + closeProfit - SmallLotMargin(closeValue * ratio, _close) < 0)
                {
                    RefuseOrderFillsMarginCall();
                    _deferredMarginCall = forShort;
                    return true;
                }
            }
            _marginStage2 = (_c.Bar, shortfall, mark, forShort, OpenTrades.Select(x => (Math.Abs(x.Size), x.EntryPrice)).ToArray());
            FillMarginCall(callSize, price, forShort);
            return false;
        }

        /// <summary>
        /// A margin requirement below the grid of large accounts: on ten significant digits as well (half up) when one lot
        /// is worth less than one unit of the currency (pineforge engine source_margin_money, read for the rule). It
        /// reproduces TradingView's list of the pineforge probe anomaly-equity-mirror-strategy-equity-01: a long of all
        /// the equity at margin 100 (lot 0.0001 at about 1600) stays 0.00013 above its margin at every price, yet
        /// TradingView cuts one contract at the low 1606.17 of 2025-04-21 00:30Z, where the requirement 1000905.71571
        /// rounds to 1000905.716 above the equity 1000905.71584, and at none of the probe's other checkpoints, where it
        /// rounds below.
        /// </summary>
        private double SmallLotMargin(double margin, double price)
        {
            double factor = LotFactor();
            return !double.IsNaN(factor) && price * _c.Symbol.PointValue / factor < 1 ? Sig10(margin) : margin;
        }

        /// <summary>
        /// The second stage of a margin call at the bar's next checkpoint (measured, 848 of 848 margin-call bars): the
        /// liquidated position's trades are walked FIFO, each trade's entry cost credited at its step and its gain at the
        /// first stage's price (net of the exit commission) one step later, up to the last step whose credit still fits in
        /// the first stage's deficit; the rest of the deficit is covered four times, sized at the first stage's price. No
        /// second stage when the first trade's cost alone exceeds the deficit.
        /// </summary>
        private bool MarginCallStage2((int Bar, double Deficit, double Price, bool Short, (double Qty, double Entry)[] Legs) stage2,
            double price, bool forShort)
        {
            if (OpenTrades.Count == 0)
                return false;
            double ratio = MarginRatio(forShort ? -1 : 1), pv = _c.Symbol.PointValue;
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
            FillMarginCall(Math.Min(coverLots * 4 / rfactor, Math.Abs(PositionSize)), price, forShort);
            return true;
        }

        /// <summary>
        /// Books a margin-call liquidation, comment "Margin call", no exit id. By default one order closes the oldest
        /// trades first. Under close_entries_rule="ANY" the quantity comes off every open trade, one order each, and the
        /// call stays: every trade the position opens later loses the same quantity at its first checkpoint.
        /// </summary>
        private void FillMarginCall(double qty, double price, bool forShort)
        {
            RefuseOrderFillsMarginCall();
            if (_magnifying)
                throw new PineNotSupportedException("a margin call on a lower-timeframe bar of the bar magnifier (not measured)");
            if (MaxIntradayFilledOrders > 0)
                throw new PineNotSupportedException("a margin call with strategy.risk.max_intraday_filled_orders (whether it counts is not measured)");
            double fill = Slip(price, forShort ? 1 : -1);
            if (Settings.CloseEntriesRule == "ANY")
            {
                var open = OpenTrades.ToList();
                _liveCalls.Add((qty, new HashSet<StrategyTrade>(open)));
                foreach (var t in open)
                    CutTrade(t, qty, fill);
            }
            else
                CloseQuantity(qty, fill, null, MarginCallComment, marginCall: true);
            RestoreExits(price);
        }

        private const string MarginCallComment = "Margin call";

        private void CutNewTrades(double price)
        {
            bool cut = false;
            double fill = Slip(price, -Math.Sign(PositionSize));
            foreach (var (qty, done) in _liveCalls.ToList())
                foreach (var t in OpenTrades.ToList())
                    if (done.Add(t))
                    {
                        CutTrade(t, qty, fill);
                        cut = true;
                    }
            if (cut)
                RestoreExits(price);
        }

        /// <summary>Takes a margin call's quantity off one trade and off the entry it stands for.</summary>
        private void CutTrade(StrategyTrade t, double qty, double price)
        {
            if (!OpenTrades.Contains(t))
                return;
            int side = Math.Sign(t.Size);
            qty = CloseRows(new List<StrategyTrade> { t }, qty, price, null, MarginCallComment);
            if (t.Fill is { Spent: false } f)
            {
                f.Left = Grid(f.Left - Math.Min(f.Left, qty));
                if (f.Left <= 0)
                    Spend(f, true, null);
                else
                    CutLegs(f);
            }
            if (OpenTrades.Count == 0)
                Flattened(side);
        }

        /// <summary>
        /// The margin check at the bar's close after the script: a call deferred from the bar's first extreme, then the
        /// position at the close. It judges the position the price walk left, before the fills at the close, so with
        /// process_orders_on_close it runs before the bar's first such fill.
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
    }
}
