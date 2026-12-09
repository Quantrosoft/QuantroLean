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
        /// <summary>The positions (<see cref="StrategyTrade.Position"/>) this exit already closed: an exit fires once
        /// per position.</summary>
        public readonly HashSet<int> Done = new HashSet<int>();
        /// <summary>The sequence number of the script's last strategy.exit call with this id.</summary>
        public int LastCall;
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
        private readonly Dictionary<string, ExitOrder> _exits = new Dictionary<string, ExitOrder>(StringComparer.Ordinal);
        private PineContext _c = null!;
        private int _seq;
        /// <summary>Per entry id the sequence number at which its last position was closed completely.</summary>
        private readonly Dictionary<string, int> _closedAt = new Dictionary<string, int>(StringComparer.Ordinal);
        public string? AllowEntryIn;
        public double MaxPositionSize = double.NaN;

        public double NetProfit;
        public double GrossProfit;
        public double GrossLoss;
        public int WinTrades, LossTrades, EvenTrades;
        public double MaxDrawdown, MaxRunup, MaxDrawdownPercent, MaxRunupPercent;
        public double MaxContractsHeldAll, MaxContractsHeldLong, MaxContractsHeldShort;
        private double _peakEquity = double.NaN, _troughEquity = double.NaN;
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
            _peakEquity = _troughEquity = Settings.InitialCapital;
        }

        public double InitialCapital => Settings.InitialCapital;
        public double PositionSize => OpenTrades.Sum(t => t.Size);
        public double PositionAvgPrice
        {
            get
            {
                double size = OpenTrades.Sum(t => Math.Abs(t.Size));
                return size == 0 ? double.NaN : OpenTrades.Sum(t => t.EntryPrice * Math.Abs(t.Size)) / size;
            }
        }
        public string? PositionEntryName => OpenTrades.Count == 0 ? null : OpenTrades[0].EntryId;
        public double OpenProfit => OpenTrades.Sum(t => TradeProfit(t, _c.close));
        public double Equity => Settings.InitialCapital + NetProfit + OpenProfit;
        public double CapitalHeld => OpenTrades.Sum(t => Math.Abs(t.Size) * _c.close * _c.Symbol.PointValue * (t.Size > 0 ? Settings.MarginLong : Settings.MarginShort) / 100);

        public double AvgTrade(Func<StrategyTrade, bool> filter)
        {
            var list = ClosedTrades.Where(filter).ToList();
            return list.Count == 0 ? double.NaN : list.Average(t => t.Profit);
        }

        public double AvgTradePercent(Func<StrategyTrade, bool> filter)
        {
            var list = ClosedTrades.Where(filter).ToList();
            return list.Count == 0 ? double.NaN : list.Average(t => ProfitPercent(t));
        }

        public double ProfitPercent(StrategyTrade t) =>
            t.Profit / (Math.Abs(t.Size) * t.EntryPrice * _c.Symbol.PointValue) * 100;

        private double TradeProfit(StrategyTrade t, double price) =>
            (price - t.EntryPrice) * t.Size * _c.Symbol.PointValue - t.EntryCommission;

        // --- order placement (the script's calls) -----------------------------------------------------------------

        public void Entry(string id, string direction, double qty, double limit, double stop, string? ocaName, string? ocaType, string? comment)
        {
            int dir = direction == "long" ? 1 : -1;
            if (AllowEntryIn is "long" && dir < 0 || AllowEntryIn is "short" && dir > 0)
            {
                // With strategy.risk.allow_entry_in an entry in the other direction only closes the position.
                if (PositionSize * dir < 0)
                    Close("", comment, double.NaN, 100, false, closeAll: true);
                return;
            }
            Replace(Placed(new PendingOrder { Kind = OrderKind.Entry, Id = id, Direction = dir, Qty = qty, Limit = limit, Stop = stop, OcaName = ocaName, OcaType = ocaType, Comment = comment }));
        }

        public void Order(string id, string direction, double qty, double limit, double stop, string? ocaName, string? ocaType, string? comment)
        {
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
            double price = _c.close;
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
        /// BINANCE:SHIBUSDT and BINANCE:BTCUSDT). From 9e6 of budget TradingView judges the size again (PyneCore
        /// _judge_money_entry); that is not implemented and refused.</summary>
        private double MoneyQty(double money, double unit)
        {
            double budget = Sig10(money);
            if (budget >= 9e6)
                throw new PineNotSupportedException("a default-sized order with a budget of 9e6 or more (TradingView's big-money sizing judgment)");
            double qty = budget / unit;
            return qty > 0 && !double.IsInfinity(qty) ? LotFloor(qty) : 0;
        }

        private static double Sig10(double money)
        {
            if (!(money > 0) || double.IsInfinity(money))
                return money;
            decimal d = decimal.Parse(money.ToString("R", CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);
            int exponent = (int)Math.Floor(Math.Log10(money));
            decimal scale = Pow10(exponent - 9);
            if (d / scale >= 10_000_000_000m)
                scale *= 10;
            else if (d / scale < 1_000_000_000m)
                scale /= 10;
            return (double)(Math.Round(d / scale, MidpointRounding.AwayFromZero) * scale);
        }

        private static decimal Pow10(int e)
        {
            decimal r = 1;
            for (int i = 0; i < Math.Abs(e); i++)
                r = e > 0 ? r * 10 : r / 10;
            return r;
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
            if (Settings.ProcessOrdersOnClose && double.IsNaN(o.Limit) && double.IsNaN(o.Stop))
                FillMarketOrders(_c.close, onClose: true);
        }

        public void Close(string id, string? comment, double qty, double qtyPercent, bool immediately, bool closeAll = false)
        {
            if (!closeAll && !OpenTrades.Any(t => t.EntryId == id))
                return;
            var o = new PendingOrder { Kind = closeAll ? OrderKind.CloseAll : OrderKind.Close, Id = id, Qty = qty, QtyPercent = qtyPercent, Comment = comment, Seq = ++_seq };
            if (immediately || Settings.ProcessOrdersOnClose)
            {
                Execute(o, _c.close);
                return;
            }
            _orders.RemoveAll(x => x.Kind == o.Kind && x.Id == o.Id);
            _orders.Add(o);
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
            e.TrailOffset = double.IsNaN(trailOffset) ? double.NaN : Math.Truncate(trailOffset);
            e.Comment = comment;
            e.CommentProfit = commentProfit;
            e.CommentLoss = commentLoss;
            e.CommentTrailing = commentTrailing;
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
            double o = _c.open, h = _c.high, l = _c.low, cl = _c.close;
            FillMarketOrders(o, onClose: false);
            SamplePath(0, o);
            // The intrabar path: open, the extreme nearer to the open, the other extreme, close.
            bool highFirst = Math.Abs(h - o) < Math.Abs(o - l);
            double[] path = highFirst ? new[] { o, h, l, cl } : new[] { o, l, h, cl };
            for (int s = 0; s < 3; s++)
            {
                Walk(path[s], path[s + 1]);
                SamplePath(s + 1, path[s + 1]);
            }
            UpdateExtremes(h, l);
        }

        /// <summary>Called after the script ran on a bar (equity statistics at the close).</summary>
        public void EndBar()
        {
            SamplePath(4, _c.close);
            double size = Math.Abs(PositionSize);
            MaxContractsHeldAll = Math.Max(MaxContractsHeldAll, size);
            if (PositionSize > 0)
                MaxContractsHeldLong = Math.Max(MaxContractsHeldLong, size);
            if (PositionSize < 0)
                MaxContractsHeldShort = Math.Max(MaxContractsHeldShort, size);
        }

        private void UpdateExtremes(double high, double low)
        {
            foreach (var t in OpenTrades)
            {
                double best = t.Size > 0 ? high : low, worst = t.Size > 0 ? low : high;
                t.MaxRunup = Math.Max(t.MaxRunup, (best - t.EntryPrice) * t.Size * _c.Symbol.PointValue);
                t.MaxDrawdown = Math.Max(t.MaxDrawdown, -(worst - t.EntryPrice) * t.Size * _c.Symbol.PointValue);
            }
            double eqWorst = Settings.InitialCapital + NetProfit + OpenTrades.Sum(t => TradeProfit(t, t.Size > 0 ? low : high));
            double eqBest = Settings.InitialCapital + NetProfit + OpenTrades.Sum(t => TradeProfit(t, t.Size > 0 ? high : low));
            if (eqBest > _peakEquity)
            {
                _peakEquity = eqBest;
                _troughEquity = eqBest;
            }
            if (eqWorst < _troughEquity)
                _troughEquity = eqWorst;
            double dd = _peakEquity - eqWorst;
            if (dd > MaxDrawdown)
            {
                MaxDrawdown = dd;
                MaxDrawdownPercent = _peakEquity > 0 ? dd / _peakEquity * 100 : double.NaN;
            }
            double ru = eqBest - Settings.InitialCapital;
            if (ru > MaxRunup)
            {
                MaxRunup = ru;
                MaxRunupPercent = ru / Settings.InitialCapital * 100;
            }
        }

        private void FillMarketOrders(double price, bool onClose)
        {
            foreach (var o in _orders.Where(x => double.IsNaN(x.Limit) && double.IsNaN(x.Stop)).OrderBy(x => x.Seq).ToList())
            {
                if (!_orders.Contains(o))
                    continue;
                _orders.Remove(o);
                Execute(o, Slip(price, o.Kind is OrderKind.Entry or OrderKind.Order ? o.Direction : -Math.Sign(PositionSize)));
            }
        }

        private double Slip(double price, int direction) =>
            Settings.SlippageTicks == 0 || direction == 0 ? price : price + direction * Settings.SlippageTicks * _c.Symbol.MinTick;

        /// <summary>Fills every stop, limit and exit order the price crosses moving from a to b, in the order it
        /// reaches them.</summary>
        private void Walk(double a, double b)
        {
            for (int guard = 0; guard < 1000; guard++)
            {
                var next = NextTrigger(a, b);
                if (next is null)
                    return;
                var (price, action) = next.Value;
                action(price);
                a = price;
            }
            throw new PineRuntimeException("strategy: too many fills on one bar");
        }

        private (double Price, Action<double> Fill)? NextTrigger(double a, double b)
        {
            bool up = b >= a;
            double bestDistance = double.PositiveInfinity;
            (double, Action<double>)? best = null;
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
                    best = (fillPrice, fill);
                }
            }
            bool atOpen = a == _c.open;
            foreach (var o in _orders.OrderBy(x => x.Seq))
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
                                Execute(order, Slip(p, order.Direction), gapped);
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
                            Execute(order, p, gapped);
                        });
                    }
                }
            }
            foreach (var e in _exits.Values.OrderBy(x => x.Seq))
            {
                foreach (var group in OpenTrades.GroupBy(t => t.EntryId).ToList())
                {
                    // An exit covers a position of its entry id when the script called it after the id's previous
                    // position was closed: a position that closes takes the exits bound to it along (PyneCore
                    // lib/strategy _drop_binding, measured on TradingView), and a call made while the id is flat waits
                    // for its next fill.
                    int position = group.First().Position;
                    if (e.FromEntry is not null && e.FromEntry != group.Key || e.Done.Contains(position)
                        || e.LastCall < _closedAt.GetValueOrDefault(group.Key))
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
                    double trailStop = TrailStop(e, group.Key, dir, avg, a, b, up);
                    if (!double.IsNaN(trailStop) && (double.IsNaN(sl) || (dir > 0 ? trailStop > sl : trailStop < sl)))
                        sl = trailStop;
                    string key = group.Key;
                    var exit = e;
                    if (!double.IsNaN(tp))
                    {
                        bool hit = dir > 0 ? (atOpen && a >= tp) || up && tp <= b && tp >= a : (atOpen && a <= tp) || !up && tp >= b && tp <= a;
                        if (hit)
                        {
                            double level = atOpen && (dir > 0 ? a >= tp : a <= tp) ? a : tp;
                            Consider(level, level, p => ExitFill(exit, key, position, p, exit.CommentProfit ?? exit.Comment));
                        }
                    }
                    if (!double.IsNaN(sl))
                    {
                        bool hit = dir > 0 ? (atOpen && a <= sl) || !up && sl >= b && sl <= a : (atOpen && a >= sl) || up && sl <= b && sl >= a;
                        if (hit)
                        {
                            double level = atOpen && (dir > 0 ? a <= sl : a >= sl) ? a : sl;
                            Consider(level, Slip(level, -dir), p => ExitFill(exit, key, position, p, exit.CommentLoss ?? exit.Comment));
                        }
                    }
                }
            }
            return best;
        }

        /// <summary>The trailing stop of an exit for one entry after the move from a to b (na while not active).</summary>
        private double TrailStop(ExitOrder e, string entry, int dir, double avg, double a, double b, bool up)
        {
            if (double.IsNaN(e.TrailOffset) || double.IsNaN(e.TrailPrice) && double.IsNaN(e.TrailPoints))
                return double.NaN;
            double tick = _c.Symbol.MinTick;
            double activation = !double.IsNaN(e.TrailPrice) ? e.TrailPrice : avg + dir * e.TrailPoints * tick;
            e.Trail.TryGetValue(entry, out var state);
            double extreme = dir > 0 ? Math.Max(a, b) : Math.Min(a, b);
            if (!state.Active)
            {
                if (dir > 0 ? extreme >= activation : extreme <= activation)
                    state = (true, extreme);
            }
            else if (dir > 0 ? extreme > state.Best : extreme < state.Best)
                state.Best = extreme;
            e.Trail[entry] = state;
            return state.Active ? state.Best - dir * e.TrailOffset * tick : double.NaN;
        }

        private void ExitFill(ExitOrder e, string entryId, int position, double price, string? comment)
        {
            var trades = OpenTrades.Where(t => t.EntryId == entryId).ToList();
            double total = Math.Abs(trades.Sum(t => t.Size));
            double qty = !double.IsNaN(e.Qty) ? Math.Min(e.Qty, total) : !double.IsNaN(e.QtyPercent) ? total * e.QtyPercent / 100 : total;
            e.Done.Add(position);
            e.Trail.Remove(entryId);
            CloseQuantity(trades, qty, price, e.Id, comment);
        }

        /// <summary>Fills an order at the price. A default-sized stop or limit order buys its frozen budget at the fill
        /// price, or at the price it would have executed at when it was placed if the open gapped through it
        /// (<paramref name="gapped"/>; PyneCore lib/strategy _resolve_deferred_qty, measured on TradingView).</summary>
        private void Execute(PendingOrder o, double price, bool gapped = false)
        {
            switch (o.Kind)
            {
                case OrderKind.Close:
                {
                    var trades = OpenTrades.Where(t => t.EntryId == o.Id).ToList();
                    double total = Math.Abs(trades.Sum(t => t.Size));
                    double qty = !double.IsNaN(o.Qty) ? Math.Min(o.Qty, total) : !double.IsNaN(o.QtyPercent) ? total * o.QtyPercent / 100 : total;
                    CloseQuantity(trades, qty, price, o.Id, o.Comment);
                    return;
                }
                case OrderKind.CloseAll:
                    CloseQuantity(OpenTrades.ToList(), Math.Abs(PositionSize), price, "Close position order", o.Comment);
                    return;
            }
            double qtyOrder = !double.IsNaN(o.BudgetMoney) ? MoneyQty(o.BudgetMoney, UnitCost(gapped ? o.BudgetPrice : price)) : o.Qty;
            if (qtyOrder <= 0 || double.IsNaN(qtyOrder))
                return;
            double position = PositionSize;
            if (o.Kind == OrderKind.Entry)
            {
                if (position * o.Direction < 0)
                {
                    // An entry against the position closes it and opens the new one with the order's quantity.
                    CloseQuantity(OpenTrades.ToList(), Math.Abs(position), price, o.Id, o.Comment);
                }
                else if (position * o.Direction > 0)
                {
                    int sameDirection = OpenTrades.Select(t => t.EntryId + "#" + t.EntryBar).Distinct().Count();
                    if (sameDirection >= Settings.Pyramiding)
                        return;
                }
                Open(o.Id, o.Direction * qtyOrder, price, o.Comment);
            }
            else
            {
                // strategy.order: no reversal and no pyramiding rule; it changes the position by its quantity.
                double remaining = qtyOrder;
                if (position * o.Direction < 0)
                {
                    double close = Math.Min(Math.Abs(position), remaining);
                    CloseQuantity(OpenTrades.ToList(), close, price, o.Id, o.Comment);
                    remaining -= close;
                }
                if (remaining > 1e-12)
                    Open(o.Id, o.Direction * remaining, price, o.Comment);
            }
            if (o.OcaName is not null && o.OcaType == "cancel")
                _orders.RemoveAll(x => x.OcaName == o.OcaName);
        }

        /// <summary>The quantity of a default-sized entry filling at the price now (strategy.default_entry_qty).</summary>
        public double DefaultQty(double price) =>
            Settings.DefaultQtyType is "cash" or "percent_of_equity" ? MoneyQty(BudgetMoney(), UnitCost(price)) : LotFloor(Settings.DefaultQtyValue);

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

        private void Open(string id, double signedQty, double price, string? comment)
        {
            var open = OpenTrades.FirstOrDefault(t => t.EntryId == id);
            OpenTrades.Add(new StrategyTrade
            {
                EntryId = id,
                EntryComment = comment,
                EntryBar = _c.Bar,
                EntryTime = _c.time,
                EntryPrice = price,
                Size = signedQty,
                EntryCommission = Commission(signedQty, price),
                Position = open?.Position ?? ++_seq,
            });
        }

        /// <summary>Closes qty of the given trades, oldest first (FIFO), splitting a trade that is closed in part.</summary>
        private void CloseQuantity(List<StrategyTrade> trades, double qty, double price, string exitId, string? comment)
        {
            foreach (var t in trades)
            {
                if (qty <= 1e-12)
                    break;
                double size = Math.Abs(t.Size);
                double part = Math.Min(size, qty);
                StrategyTrade closed;
                if (part < size - 1e-12)
                {
                    double fraction = part / size;
                    closed = new StrategyTrade
                    {
                        EntryId = t.EntryId, EntryComment = t.EntryComment, EntryBar = t.EntryBar, EntryTime = t.EntryTime,
                        EntryPrice = t.EntryPrice, Size = Math.Sign(t.Size) * part, EntryCommission = t.EntryCommission * fraction,
                        MaxRunup = t.MaxRunup * fraction, MaxDrawdown = t.MaxDrawdown * fraction,
                    };
                    t.EntryCommission -= closed.EntryCommission;
                    t.Size -= closed.Size;
                }
                else
                {
                    closed = t;
                    OpenTrades.Remove(t);
                }
                closed.ExitId = exitId;
                closed.ExitComment = comment;
                closed.ExitBar = _c.Bar;
                closed.ExitTime = _c.time;
                closed.ExitPrice = price;
                closed.ExitCommission = Commission(closed.Size, price);
                closed.Profit = (price - closed.EntryPrice) * closed.Size * _c.Symbol.PointValue - closed.Commission;
                NetProfit += closed.Profit;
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
                qty -= part;
            }
            // A position closed completely: the exits bound to it are spent (see NextTrigger) and their trailing
            // state goes.
            foreach (string entry in trades.Select(t => t.EntryId).Distinct().ToList())
            {
                if (OpenTrades.Any(t => t.EntryId == entry))
                    continue;
                _closedAt[entry] = ++_seq;
                foreach (var e in _exits.Values)
                    e.Trail.Remove(entry);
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
