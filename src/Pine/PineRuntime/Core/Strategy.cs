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
        /// <summary>Entry ids this exit already closed (an exit fires once per entry).</summary>
        public readonly HashSet<string> Done = new HashSet<string>(StringComparer.Ordinal);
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
            Replace(new PendingOrder { Kind = OrderKind.Entry, Id = id, Direction = dir, Qty = qty, Limit = limit, Stop = stop, OcaName = ocaName, OcaType = ocaType, Comment = comment });
        }

        public void Order(string id, string direction, double qty, double limit, double stop, string? ocaName, string? ocaType, string? comment)
        {
            int dir = direction == "long" ? 1 : -1;
            Replace(new PendingOrder { Kind = OrderKind.Order, Id = id, Direction = dir, Qty = qty, Limit = limit, Stop = stop, OcaName = ocaName, OcaType = ocaType, Comment = comment });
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
            e.Qty = qty;
            e.QtyPercent = qtyPercent;
            e.ProfitTicks = profit;
            e.LimitPrice = limit;
            e.LossTicks = loss;
            e.StopPrice = stop;
            e.TrailPrice = trailPrice;
            e.TrailPoints = trailPoints;
            e.TrailOffset = trailOffset;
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
                        double level = atOpen && (o.Direction > 0 ? a >= o.Stop : a <= o.Stop) ? a : o.Stop;
                        var order = o;
                        Consider(level, level, p =>
                        {
                            if (double.IsNaN(order.Limit))
                            {
                                _orders.Remove(order);
                                Execute(order, Slip(p, order.Direction));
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
                        double level = atOpen && (o.Direction > 0 ? a <= o.Limit : a >= o.Limit) ? a : o.Limit;
                        var order = o;
                        Consider(level, level, p =>
                        {
                            _orders.Remove(order);
                            Execute(order, p);
                        });
                    }
                }
            }
            foreach (var e in _exits.Values.OrderBy(x => x.Seq))
            {
                foreach (var group in OpenTrades.GroupBy(t => t.EntryId).ToList())
                {
                    if (e.FromEntry is not null && e.FromEntry != group.Key || e.Done.Contains(group.Key))
                        continue;
                    var trades = group.ToList();
                    double size = trades.Sum(t => t.Size);
                    if (size == 0)
                        continue;
                    int dir = Math.Sign(size);
                    double avg = trades.Sum(t => t.EntryPrice * Math.Abs(t.Size)) / Math.Abs(size);
                    double tick = _c.Symbol.MinTick;
                    double tp = !double.IsNaN(e.LimitPrice) ? e.LimitPrice : !double.IsNaN(e.ProfitTicks) ? avg + dir * e.ProfitTicks * tick : double.NaN;
                    double sl = !double.IsNaN(e.StopPrice) ? e.StopPrice : !double.IsNaN(e.LossTicks) ? avg - dir * e.LossTicks * tick : double.NaN;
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
                            Consider(level, level, p => ExitFill(exit, key, p, exit.CommentProfit ?? exit.Comment));
                        }
                    }
                    if (!double.IsNaN(sl))
                    {
                        bool hit = dir > 0 ? (atOpen && a <= sl) || !up && sl >= b && sl <= a : (atOpen && a >= sl) || up && sl <= b && sl >= a;
                        if (hit)
                        {
                            double level = atOpen && (dir > 0 ? a <= sl : a >= sl) ? a : sl;
                            Consider(level, Slip(level, -dir), p => ExitFill(exit, key, p, exit.CommentLoss ?? exit.Comment));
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

        private void ExitFill(ExitOrder e, string entryId, double price, string? comment)
        {
            var trades = OpenTrades.Where(t => t.EntryId == entryId).ToList();
            double total = Math.Abs(trades.Sum(t => t.Size));
            double qty = !double.IsNaN(e.Qty) ? Math.Min(e.Qty, total) : !double.IsNaN(e.QtyPercent) ? total * e.QtyPercent / 100 : total;
            CloseQuantity(trades, qty, price, e.Id, comment);
            e.Done.Add(entryId);
            e.Trail.Remove(entryId);
        }

        private void Execute(PendingOrder o, double price)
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
            double qtyOrder = !double.IsNaN(o.Qty) ? o.Qty : DefaultQty(price);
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

        public double DefaultQty(double price)
        {
            double pv = _c.Symbol.PointValue;
            switch (Settings.DefaultQtyType)
            {
                case "cash":
                    return Settings.DefaultQtyValue / (price * pv);
                case "percent_of_equity":
                    return Equity * Settings.DefaultQtyValue / 100 / (price * pv);
                default:
                    return Settings.DefaultQtyValue;
            }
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

        private void Open(string id, double signedQty, double price, string? comment)
        {
            OpenTrades.Add(new StrategyTrade
            {
                EntryId = id,
                EntryComment = comment,
                EntryBar = _c.Bar,
                EntryTime = _c.time,
                EntryPrice = price,
                Size = signedQty,
                EntryCommission = Commission(signedQty, price),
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
            if (OpenTrades.Count == 0)
            {
                foreach (var e in _exits.Values)
                {
                    e.Done.Clear();
                    e.Trail.Clear();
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
